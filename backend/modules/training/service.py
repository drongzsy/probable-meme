"""实训模块服务"""
from datetime import datetime
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from core.logger import get_logger
from modules.training.models import TrainingLab, TrainingSession, FaultInjection, FaultType, LabStatus
from modules.device.models import Device
from modules.device.service import DeviceService

logger = get_logger("training")

# 预定义故障场景
FAULT_SCENARIOS = {
    FaultType.INTERFACE_DOWN: {
        "inject": ["interface {interface}", "shutdown"],
        "rollback": ["interface {interface}", "undo shutdown"]
    },
    FaultType.WRONG_IP: {
        "inject": ["interface {interface}", "undo ip address", "ip address {wrong_ip} {mask}"],
        "rollback": ["interface {interface}", "undo ip address", "ip address {correct_ip} {mask}"]
    },
    FaultType.OSPF_MISMATCH: {
        "inject": ["ospf {process_id}", "undo area {area_id}"],
        "rollback": ["ospf {process_id}", "area {area_id}"]
    },
    FaultType.ACL_BLOCK: {
        "inject": ["acl {acl_id}", "rule deny ip source any"],
        "rollback": ["acl {acl_id}", "undo rule deny ip source any"]
    },
    FaultType.VLAN_ERROR: {
        "inject": ["interface {interface}", "port default vlan {wrong_vlan}"],
        "rollback": ["interface {interface}", "port default vlan {correct_vlan}"]
    },
    FaultType.ROUTE_MISSING: {
        "inject": ["ip route-static {dest} {mask} {wrong_next_hop}"],
        "rollback": ["undo ip route-static {dest} {mask} {wrong_next_hop}", "ip route-static {dest} {mask} {correct_next_hop}"]
    }
}


class TrainingService:
    @staticmethod
    async def create_lab(db: AsyncSession, title: str, description: str, topology_id: int, instructor_id: int, objectives: list = None, scoring_rules: dict = None) -> TrainingLab:
        lab = TrainingLab(title=title, description=description, topology_id=topology_id, instructor_id=instructor_id, objectives=objectives, scoring_rules=scoring_rules or {"fault_weight": 0.6, "operation_weight": 0.2, "time_weight": 0.2})
        db.add(lab)
        await db.commit()
        await db.refresh(lab)
        return lab

    @staticmethod
    async def start_session(db: AsyncSession, lab_id: int, trainee_id: int) -> TrainingSession:
        session = TrainingSession(lab_id=lab_id, trainee_id=trainee_id, started_at=datetime.utcnow(), status="in_progress")
        db.add(session)
        await db.commit()
        await db.refresh(session)
        return session

    @staticmethod
    async def inject_faults(db: AsyncSession, session_id: int, fault_scenario: list) -> list:
        """注入故障"""
        injections = []
        for fault in fault_scenario:
            injection = FaultInjection(
                session_id=session_id, device_id=fault["device_id"],
                fault_type=FaultType(fault["fault_type"]),
                fault_config=fault.get("config"),
                injected_commands="\n".join(fault.get("inject_commands", [])),
                rollback_commands="\n".join(fault.get("rollback_commands", []))
            )
            # SSH注入故障
            device = await db.get(Device, fault["device_id"])
            if device:
                try:
                    credentials = await DeviceService.get_device_credentials(device)
                    from engines.netmiko_exec import NetmikoExecutor
                    executor = NetmikoExecutor(host=device.mgmt_ip, username=credentials["username"], password=credentials["password"])
                    await executor.connect()
                    await executor.send_config_set(fault.get("inject_commands", []))
                    await executor.save_config()
                    await executor.disconnect()
                except Exception as e:
                    logger.error("fault_inject_failed", device=device.hostname, error=str(e))

            db.add(injection)
            injections.append(injection)

        await db.commit()
        return injections

    @staticmethod
    async def score_session(db: AsyncSession, session_id: int) -> dict:
        """评分"""
        session = await db.get(TrainingSession, session_id)
        if not session:
            raise ValueError("会话不存在")

        lab = await db.get(TrainingLab, session.lab_id)
        scoring_rules = lab.scoring_rules or {}

        injections = await db.execute(select(FaultInjection).where(FaultInjection.session_id == session_id))
        injection_list = injections.scalars().all()

        # 故障排除得分
        total_faults = len(injection_list)
        resolved_faults = sum(1 for inj in injection_list if inj.resolved_correctly)
        fault_score = (resolved_faults / total_faults * 100) if total_faults > 0 else 100

        # 操作规范得分
        operation_score = TrainingService._analyze_command_quality(session.command_log)

        # 用时效率得分
        time_score = 100
        if lab.objectives and session.time_spent_seconds:
            time_limit = 3600  # 默认1小时
            ratio = session.time_spent_seconds / time_limit
            if ratio <= 1.0:
                time_score = 100
            elif ratio <= 1.5:
                time_score = max(60, 100 - (ratio - 1.0) * 80)
            else:
                time_score = max(0, 60 - (ratio - 1.5) * 40)

        # 综合得分
        fault_weight = scoring_rules.get("fault_weight", 0.6)
        operation_weight = scoring_rules.get("operation_weight", 0.2)
        time_weight = scoring_rules.get("time_weight", 0.2)

        final_score = round(fault_score * fault_weight + operation_score * operation_weight + time_score * time_weight, 1)

        session.score = final_score
        session.score_detail = {
            "fault_score": round(fault_score, 1),
            "operation_score": round(operation_score, 1),
            "time_score": round(time_score, 1)
        }
        session.passed = final_score >= scoring_rules.get("pass_threshold", 60)
        session.status = "completed"
        session.completed_at = datetime.utcnow()
        await db.commit()

        return {"session_id": session_id, "score": final_score, "passed": session.passed, "detail": session.score_detail}

    @staticmethod
    def _analyze_command_quality(command_log: str) -> float:
        if not command_log:
            return 50.0
        import json
        try:
            commands = [json.loads(line) for line in command_log.strip().splitlines()]
        except json.JSONDecodeError:
            return 50.0
        score = 100.0
        undo_count = sum(1 for cmd in commands if cmd.get("command", "").startswith("undo "))
        score -= min(20, undo_count * 2)
        error_count = sum(1 for cmd in commands if cmd.get("error"))
        score -= min(30, error_count * 5)
        return max(0, score)
