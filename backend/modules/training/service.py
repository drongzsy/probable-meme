"""实训模块服务

包含7种故障注入实现、评分引擎(操作规范60%+故障排除30%+用时10%)、
独立Lab模式和JSON Lines操作日志。
"""
import json
import re
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.logger import get_logger
from modules.training.models import (
    FaultType, FaultInjection, LabStatus, OperationLog,
    TrainingLab, TrainingSession,
)

logger = get_logger("training")

# ── 7种故障注入模板 ───────────────────────────────────────────────────
# 每个故障包含: inject(注入命令), rollback(回滚命令), verify(验证命令)
FAULT_TEMPLATES: dict[FaultType, dict] = {
    FaultType.INTERFACE_SHUTDOWN: {
        "description": "接口shutdown导致链路中断",
        "inject": [
            "interface {interface}",
            "shutdown",
        ],
        "rollback": [
            "interface {interface}",
            "undo shutdown",
        ],
        "verify": [
            "display interface {interface} | include {interface}",
        ],
    },
    FaultType.OSPF_NEIGHBOR_DOWN: {
        "description": "OSPF邻居关系断开",
        "inject": [
            "interface {interface}",
            "undo ospf {process_id} area {area_id}",
        ],
        "rollback": [
            "interface {interface}",
            "ospf {process_id} area {area_id}",
        ],
        "verify": [
            "display ospf peer",
        ],
    },
    FaultType.VLAN_MISMATCH: {
        "description": "VLAN配置错误导致二层隔离",
        "inject": [
            "interface {interface}",
            "port link-type access",
            "port default vlan {wrong_vlan}",
        ],
        "rollback": [
            "interface {interface}",
            "port default vlan {correct_vlan}",
        ],
        "verify": [
            "display vlan {correct_vlan}",
        ],
    },
    FaultType.ACL_BLOCK: {
        "description": "ACL策略阻断合法流量",
        "inject": [
            "acl {acl_number}",
            "rule deny ip source any destination any",
        ],
        "rollback": [
            "undo acl {acl_number}",
        ],
        "verify": [
            "display acl {acl_number}",
        ],
    },
    FaultType.ROUTE_BLACKHOLE: {
        "description": "静态路由指向不可达下一跳形成路由黑洞",
        "inject": [
            "ip route-static {dest_network} {dest_mask} {blackhole_nexthop}",
        ],
        "rollback": [
            "undo ip route-static {dest_network} {dest_mask} {blackhole_nexthop}",
            "ip route-static {dest_network} {dest_mask} {correct_nexthop}",
        ],
        "verify": [
            "display ip routing-table {dest_network}",
        ],
    },
    FaultType.MTU_MISMATCH: {
        "description": "MTU不匹配导致大包丢弃",
        "inject": [
            "interface {interface}",
            "mtu {wrong_mtu}",
        ],
        "rollback": [
            "interface {interface}",
            "mtu {correct_mtu}",
        ],
        "verify": [
            "display interface {interface} | include MTU",
        ],
    },
    FaultType.DNS_FAULT: {
        "description": "DNS配置错误导致域名解析失败",
        "inject": [
            "dns resolve",
            "dns server {wrong_dns}",
        ],
        "rollback": [
            "undo dns server {wrong_dns}",
            "dns server {correct_dns}",
        ],
        "verify": [
            "display dns server",
        ],
    },
}

# ── 评分权重 ──────────────────────────────────────────────────────────
DEFAULT_SCORING = {
    "operation_weight": 0.60,
    "fault_weight": 0.30,
    "time_weight": 0.10,
    "pass_threshold": 60,
}


class TrainingService:
    """实训核心服务"""

    # ── Lab 管理 ──────────────────────────────────────────────────────
    @staticmethod
    async def create_lab(
        db: AsyncSession,
        title: str,
        description: str,
        topology_id: int,
        instructor_id: int,
        objectives: list | None = None,
        scoring_rules: dict | None = None,
        time_limit_minutes: int = 60,
        is_sandbox: bool = False,
    ) -> TrainingLab:
        lab = TrainingLab(
            title=title,
            description=description,
            topology_id=topology_id,
            instructor_id=instructor_id,
            objectives=objectives,
            scoring_rules=scoring_rules or dict(DEFAULT_SCORING),
            time_limit_minutes=time_limit_minutes,
            is_sandbox=is_sandbox,
        )
        db.add(lab)
        await db.commit()
        await db.refresh(lab)
        return lab

    _UPDATABLE_LAB_FIELDS = frozenset({
        "title", "description", "status", "objectives",
        "scoring_rules", "time_limit_minutes", "is_sandbox",
    })

    @staticmethod
    async def update_lab(db: AsyncSession, lab_id: int, **fields) -> TrainingLab:
        lab = await db.get(TrainingLab, lab_id)
        if not lab:
            raise ValueError("Lab不存在")
        for key, value in fields.items():
            if value is not None and key in TrainingService._UPDATABLE_LAB_FIELDS:
                if key == "status" and not isinstance(value, LabStatus):
                    raise ValueError(f"无效的状态值: {value}")
                setattr(lab, key, value)
        await db.commit()
        await db.refresh(lab)
        return lab

    @staticmethod
    async def get_lab(db: AsyncSession, lab_id: int) -> TrainingLab | None:
        return await db.get(TrainingLab, lab_id)

    @staticmethod
    async def list_labs(db: AsyncSession) -> list[dict]:
        result = await db.execute(select(TrainingLab))
        labs = result.scalars().all()
        return [
            {
                "id": l.id,
                "title": l.title,
                "description": l.description,
                "status": l.status.value if l.status else "draft",
                "topology_id": l.topology_id,
                "objectives": l.objectives,
                "scoring_rules": l.scoring_rules,
                "time_limit_minutes": l.time_limit_minutes,
                "is_sandbox": l.is_sandbox,
                "created_at": l.created_at.isoformat() if l.created_at else None,
            }
            for l in labs
        ]

    @staticmethod
    async def delete_lab(db: AsyncSession, lab_id: int) -> None:
        lab = await db.get(TrainingLab, lab_id)
        if not lab:
            raise ValueError("Lab不存在")
        await db.delete(lab)
        await db.commit()

    # ── 会话管理 ──────────────────────────────────────────────────────
    @staticmethod
    async def start_session(db: AsyncSession, lab_id: int, trainee_id: int) -> TrainingSession:
        lab = await db.get(TrainingLab, lab_id)
        if not lab:
            raise ValueError("Lab不存在")
        if lab.status == LabStatus.DRAFT:
            raise ValueError("Lab尚未就绪，无法开始实训")

        session = TrainingSession(
            lab_id=lab_id,
            trainee_id=trainee_id,
            started_at=datetime.now(timezone.utc),
            status="in_progress",
        )
        db.add(session)
        await db.commit()
        await db.refresh(session)
        return session

    @staticmethod
    async def complete_session(db: AsyncSession, session_id: int) -> dict:
        session = await db.get(TrainingSession, session_id)
        if not session:
            raise ValueError("会话不存在")
        if session.status != "in_progress":
            raise ValueError("会话不在进行中")

        now = datetime.now(timezone.utc)
        session.completed_at = now
        if session.started_at:
            started_at = session.started_at
            if started_at.tzinfo is None:
                started_at = started_at.replace(tzinfo=timezone.utc)
            session.time_spent_seconds = int((now - started_at).total_seconds())
        session.status = "completed"
        await db.commit()
        return {"session_id": session_id, "time_spent_seconds": session.time_spent_seconds}

    @staticmethod
    async def get_session(db: AsyncSession, session_id: int) -> TrainingSession | None:
        return await db.get(TrainingSession, session_id)

    # ── 故障注入 ──────────────────────────────────────────────────────
    # 每种故障类型的必需配置参数
    _FAULT_REQUIRED_KEYS: dict[FaultType, set[str]] = {
        FaultType.INTERFACE_SHUTDOWN: {"interface"},
        FaultType.OSPF_NEIGHBOR_DOWN: {"interface", "process_id", "area_id"},
        FaultType.VLAN_MISMATCH: {"interface", "wrong_vlan", "correct_vlan"},
        FaultType.ACL_BLOCK: {"acl_number"},
        FaultType.ROUTE_BLACKHOLE: {"dest_network", "dest_mask", "blackhole_nexthop", "correct_nexthop"},
        FaultType.MTU_MISMATCH: {"interface", "wrong_mtu", "correct_mtu"},
        FaultType.DNS_FAULT: {"wrong_dns", "correct_dns"},
    }

    @staticmethod
    def _validate_config_keys(fault_type: FaultType, config: dict) -> None:
        """验证config包含模板所需的所有键,且无非法字符"""
        required = TrainingService._FAULT_REQUIRED_KEYS.get(fault_type, set())
        missing = required - set(config.keys())
        if missing:
            raise ValueError(f"故障类型 {fault_type.value} 缺少必需配置: {', '.join(sorted(missing))}")
        for key, value in config.items():
            if not isinstance(value, str):
                raise ValueError(f"配置值必须是字符串: {key}")
            if "{" in value or "}" in value:
                raise ValueError(f"配置值不能包含花括号: {key}")

    @staticmethod
    async def inject_faults(db: AsyncSession, session_id: int, fault_scenario: list) -> list:
        """批量注入故障场景"""
        injections = []
        for fault in fault_scenario:
            fault_type = FaultType(fault["fault_type"])
            config = fault.get("config", {})
            template = FAULT_TEMPLATES[fault_type]

            TrainingService._validate_config_keys(fault_type, config)

            inject_cmds = [cmd.format(**config) if config else cmd for cmd in template["inject"]]
            rollback_cmds = [cmd.format(**config) if config else cmd for cmd in template["rollback"]]

            injection = FaultInjection(
                session_id=session_id,
                device_id=fault["device_id"],
                fault_type=fault_type,
                fault_config=config,
                injected_commands="\n".join(inject_cmds),
                rollback_commands="\n".join(rollback_cmds),
            )
            db.add(injection)
            injections.append(injection)

        await db.commit()
        for inj in injections:
            await db.refresh(inj)
        return injections

    @staticmethod
    async def resolve_fault(
        db: AsyncSession, fault_id: int, resolved_correctly: bool
    ) -> FaultInjection:
        fault = await db.get(FaultInjection, fault_id)
        if not fault:
            raise ValueError("故障记录不存在")
        fault.resolved_at = datetime.now(timezone.utc)
        fault.resolved_correctly = resolved_correctly
        await db.commit()
        await db.refresh(fault)
        return fault

    # ── 评分引擎 ──────────────────────────────────────────────────────
    @staticmethod
    async def score_session(db: AsyncSession, session_id: int) -> dict:
        """评分引擎: 操作规范60% + 故障排除30% + 用时10%"""
        session = await db.get(TrainingSession, session_id)
        if not session:
            raise ValueError("会话不存在")

        lab = await db.get(TrainingLab, session.lab_id)
        scoring = {**DEFAULT_SCORING, **(lab.scoring_rules or {})}
        time_limit = (lab.time_limit_minutes or 60) * 60

        # 故障排除得分 (30%)
        result = await db.execute(
            select(FaultInjection).where(FaultInjection.session_id == session_id)
        )
        injection_list = result.scalars().all()
        total_faults = len(injection_list)
        resolved_faults = sum(1 for inj in injection_list if inj.resolved_correctly)
        fault_score = (resolved_faults / total_faults * 100) if total_faults > 0 else 100

        # 操作规范得分 (60%)
        operation_score = TrainingService._analyze_command_quality(session.command_log)

        # 用时效率得分 (10%)
        time_score = TrainingService._calculate_time_score(session.time_spent_seconds, time_limit)

        # 加权综合
        final_score = round(
            operation_score * scoring["operation_weight"]
            + fault_score * scoring["fault_weight"]
            + time_score * scoring["time_weight"],
            1,
        )

        session.score = final_score
        session.score_detail = {
            "operation_score": round(operation_score, 1),
            "fault_score": round(fault_score, 1),
            "time_score": round(time_score, 1),
            "weights": {
                "operation": scoring["operation_weight"],
                "fault": scoring["fault_weight"],
                "time": scoring["time_weight"],
            },
        }
        session.passed = final_score >= scoring["pass_threshold"]
        session.status = "completed"
        session.completed_at = datetime.now(timezone.utc)
        await db.commit()

        return {
            "session_id": session_id,
            "score": final_score,
            "passed": session.passed,
            "detail": session.score_detail,
        }

    @staticmethod
    def _analyze_command_quality(command_log: str | None) -> float:
        """操作规范分析: 扣分制, 基于undo/错误/无效命令"""
        if not command_log:
            return 50.0
        try:
            commands = [json.loads(line) for line in command_log.strip().splitlines()]
        except json.JSONDecodeError:
            return 50.0
        score = 100.0
        undo_count = sum(1 for cmd in commands if cmd.get("command", "").startswith("undo "))
        score -= min(20, undo_count * 2)
        error_count = sum(1 for cmd in commands if cmd.get("error"))
        score -= min(30, error_count * 5)
        repeated = TrainingService._find_repeated_commands(commands)
        score -= min(15, repeated * 3)
        return max(0.0, score)

    @staticmethod
    def _find_repeated_commands(commands: list[dict]) -> int:
        seen: dict[str, int] = {}
        for cmd in commands:
            c = cmd.get("command", "")
            if c:
                seen[c] = seen.get(c, 0) + 1
        return sum(v - 1 for v in seen.values() if v > 1)

    @staticmethod
    def _calculate_time_score(time_spent: int | None, time_limit: int) -> float:
        if not time_spent or time_limit <= 0:
            return 100.0
        ratio = time_spent / time_limit
        if ratio <= 1.0:
            return max(60.0, 100.0 - (ratio * 40))
        elif ratio <= 1.5:
            return max(30.0, 60.0 - ((ratio - 1.0) * 60))
        else:
            return max(0.0, 30.0 - ((ratio - 1.5) * 60))

    # ── 独立Lab模式(沙箱) ────────────────────────────────────────────
    @staticmethod
    async def start_sandbox_session(
        db: AsyncSession,
        lab_id: int,
        trainee_id: int,
        fault_types: list[str] | None = None,
    ) -> TrainingSession:
        """独立Lab模式: 自动注入预定义故障,允许学员自由排错"""
        lab = await db.get(TrainingLab, lab_id)
        if not lab:
            raise ValueError("Lab不存在")
        if not lab.is_sandbox:
            raise ValueError("该Lab未启用沙箱模式")

        session = TrainingSession(
            lab_id=lab_id,
            trainee_id=trainee_id,
            started_at=datetime.now(timezone.utc),
            status="in_progress",
        )
        db.add(session)
        await db.commit()
        await db.refresh(session)

        # 自动注入指定故障类型 (使用 topology_id 作为默认设备ID,实际应传入device_id)
        if fault_types:
            auto_faults = [
                {"device_id": lab.topology_id, "fault_type": ft}
                for ft in fault_types
            ]
            await TrainingService.inject_faults(db, session.id, auto_faults)

        return session

    # ── 操作日志(JSON Lines) ──────────────────────────────────────────
    @staticmethod
    async def log_operation(
        db: AsyncSession,
        session_id: int,
        lab_id: int,
        action: str,
        target_device: str | None = None,
        command: str | None = None,
        result: str | None = None,
        success: bool = True,
        meta: dict | None = None,
    ) -> OperationLog:
        """记录一条JSON Lines格式的操作日志"""
        session = await db.get(TrainingSession, session_id)
        if not session:
            raise ValueError("会话不存在")
        log_entry = OperationLog(
            session_id=session_id,
            lab_id=session.lab_id,
            timestamp=datetime.now(timezone.utc),
            action=action,
            target_device=target_device,
            command=command,
            result=result,
            success=success,
            meta=meta,
        )
        db.add(log_entry)
        command_line = json.dumps(
            {
                "timestamp": log_entry.timestamp.isoformat() if log_entry.timestamp else None,
                "action": action,
                "target_device": target_device,
                "command": command,
                "result": result,
                "success": success,
                "meta": meta or {},
            },
            ensure_ascii=False,
        )
        if session.command_log:
            session.command_log = f"{session.command_log}\n{command_line}"
        else:
            session.command_log = command_line
        # 防止 command_log 无限增长：保留最近 500 条
        lines = session.command_log.splitlines()
        if len(lines) > 500:
            session.command_log = "\n".join(lines[-500:])
        await db.commit()
        await db.refresh(log_entry)

        logger.info(
            "operation_logged",
            session_id=session_id,
            action=action,
            device=target_device,
            success=success,
        )
        return log_entry

    @staticmethod
    async def get_operation_logs(
        db: AsyncSession, session_id: int
    ) -> list[dict]:
        result = await db.execute(
            select(OperationLog)
            .where(OperationLog.session_id == session_id)
            .order_by(OperationLog.timestamp)
        )
        logs = result.scalars().all()
        return [
            {
                "id": log.id,
                "timestamp": log.timestamp.isoformat() if log.timestamp else None,
                "action": log.action,
                "target_device": log.target_device,
                "command": log.command,
                "result": log.result,
                "success": log.success,
                "meta": log.meta,
            }
            for log in logs
        ]

    @staticmethod
    async def export_operation_logs_jsonl(
        db: AsyncSession, session_id: int
    ) -> str:
        """导出操作日志为JSON Lines字符串"""
        logs = await TrainingService.get_operation_logs(db, session_id)
        lines = [json.dumps(log, ensure_ascii=False) for log in logs]
        return "\n".join(lines)

    # ── 训练提示 / 复盘报告 ───────────────────────────────────────────
    @staticmethod
    async def build_session_snapshot(db: AsyncSession, session_id: int) -> dict:
        session = await db.get(TrainingSession, session_id)
        if not session:
            raise ValueError("会话不存在")
        lab = await db.get(TrainingLab, session.lab_id)
        if not lab:
            raise ValueError("Lab不存在")
        logs = await TrainingService.get_operation_logs(db, session_id)
        fault_result = await db.execute(
            select(FaultInjection).where(FaultInjection.session_id == session_id)
        )
        faults = fault_result.scalars().all()
        return {
            "session": session,
            "lab": lab,
            "logs": logs,
            "faults": faults,
        }

    @staticmethod
    def _latest_log_line(logs: list[dict]) -> dict | None:
        return logs[-1] if logs else None

    @staticmethod
    def _summarize_faults(faults: list[FaultInjection]) -> list[str]:
        if not faults:
            return ["当前会话尚未注入故障，按正常操作流程训练。"]
        items = []
        for fault in faults[:5]:
            status = "已恢复" if fault.resolved_correctly else ("未恢复" if fault.resolved_correctly is False else "未处理")
            items.append(f"{fault.fault_type.value}: {status}")
        return items

    @staticmethod
    def build_training_hint(snapshot: dict) -> dict:
        session = snapshot["session"]
        lab = snapshot["lab"]
        logs = snapshot["logs"]
        faults = snapshot["faults"]
        latest = TrainingService._latest_log_line(logs)
        objectives = lab.objectives or []
        next_steps = []
        corrections = []
        explanations = []
        risk_notes = []
        if objectives:
            next_steps.append(f"先对照训练目标推进: {objectives[0]}")
        if latest and latest.get("success") is False:
            corrections.append(f"上一条操作失败: {latest.get('command') or latest.get('action')}")
            explanations.append(latest.get("result") or "请检查命令语法、接口状态和前置条件。")
        if faults:
            unresolved = [fault for fault in faults if fault.resolved_correctly is not True]
            if unresolved:
                next_steps.append(f"优先处理未恢复故障: {unresolved[0].fault_type.value}")
                risk_notes.append("存在未恢复故障，建议先恢复链路再继续后续步骤。")
        if not next_steps:
            next_steps.append("继续按实验步骤推进，并记录每一步命令和观察结果。")
        return {
            "session_id": session.id,
            "lab_id": lab.id,
            "goal": lab.title,
            "summary": "已根据当前训练进度生成步骤提示。",
            "next_steps": next_steps[:5],
            "corrections": corrections[:5],
            "explanations": explanations[:5] or ["参考训练目标和最近操作，保持步骤与目标一致。"],
            "risk_notes": risk_notes[:5],
            "coach_text": "\n".join([
                f"训练目标: {lab.title}",
                f"当前状态: {session.status}",
                f"最近操作: {latest.get('command') if latest else '无'}",
            ]).strip(),
        }

    @staticmethod
    def build_recap_report(snapshot: dict) -> dict:
        session = snapshot["session"]
        lab = snapshot["lab"]
        logs = snapshot["logs"]
        faults = snapshot["faults"]
        failed_logs = [log for log in logs if not log.get("success")]
        command_entries: list[dict] = []
        if session.command_log:
            for line in session.command_log.splitlines():
                if not line.strip():
                    continue
                try:
                    command_entries.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
        repeated_actions = TrainingService._find_repeated_commands(command_entries)
        key_findings = []
        if failed_logs:
            key_findings.append(f"存在 {len(failed_logs)} 条失败操作记录。")
        if faults:
            key_findings.append(f"已记录 {len(faults)} 个故障注入点。")
        if repeated_actions:
            key_findings.append(f"发现 {repeated_actions} 次重复操作，建议整理步骤后重试。")
        if not key_findings:
            key_findings.append("过程记录完整，未发现明显异常。")

        root_causes = []
        for fault in faults:
            if fault.resolved_correctly is False:
                root_causes.append(f"故障 {fault.fault_type.value} 未按预期恢复。")
        for log in failed_logs[:3]:
            root_causes.append(log.get("result") or log.get("command") or "命令执行失败。")
        if not root_causes:
            root_causes.append("当前复盘未识别到显著根因，建议结合操作细节进一步核对。")

        impact_analysis = [
            "训练过程已形成可追溯时间线，便于回看操作路径。",
            f"会话状态: {session.status}，得分: {session.score if session.score is not None else '未评分'}。",
        ]
        if session.passed is True:
            impact_analysis.append("本次训练达到通过标准。")
        elif session.passed is False:
            impact_analysis.append("本次训练未达到通过标准。")

        recommendations = [
            "先确认目标、故障和当前设备状态，再执行下一步命令。",
            "每次操作后记录命令、现象和结果，避免重复尝试。",
        ]
        if failed_logs:
            recommendations.append("对失败命令进行逐条回放和语法复核。")
        if faults:
            recommendations.append("对未恢复故障优先执行验证命令，确认链路恢复后再结束会话。")

        report_lines = [
            f"# {lab.title} 复盘报告",
            "",
            f"- 会话ID: {session.id}",
            f"- 状态: {session.status}",
            f"- 得分: {session.score if session.score is not None else '未评分'}",
            f"- 通过: {'是' if session.passed else '否' if session.passed is False else '未判定'}",
            "",
            "## 关键发现",
            *[f"- {item}" for item in key_findings],
            "",
            "## 根因分析",
            *[f"- {item}" for item in root_causes],
            "",
            "## 影响分析",
            *[f"- {item}" for item in impact_analysis],
            "",
            "## 建议",
            *[f"- {item}" for item in recommendations],
        ]

        return {
            "session_id": session.id,
            "lab_id": lab.id,
            "title": f"{lab.title} 复盘报告",
            "summary": "已根据训练过程、操作记录和故障注入生成复盘摘要。",
            "key_findings": key_findings,
            "root_causes": root_causes[:5],
            "impact_analysis": impact_analysis[:5],
            "recommendations": recommendations[:5],
            "timeline": logs,
            "faults": [
                {
                    "id": fault.id,
                    "fault_type": fault.fault_type.value,
                    "resolved_correctly": fault.resolved_correctly,
                    "device_id": fault.device_id,
                }
                for fault in faults
            ],
            "report_text": "\n".join(report_lines).strip(),
        }
