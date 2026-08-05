"""首页运维指挥中心只读聚合服务。"""
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.config import get_settings
from modules.auth.models import AuditLog
from modules.deploy.models import ChangeLevel, DeployStatus, DeployTask
from modules.device.models import Device, DeviceStatus, Topology, TopologyLink, TopologyType
from modules.device.service import TopologyService
from modules.monitor.models import Alarm, AlarmStatus
from modules.system.models import BackgroundTask, TaskStatus
from modules.training.models import TrainingSession


def _value(value):
    return value.value if hasattr(value, "value") else value


class DashboardService:
    @staticmethod
    async def get_summary(db: AsyncSession) -> dict:
        settings = get_settings()

        devices = list((await db.execute(select(Device))).scalars().all())
        device_names = {device.id: device.hostname for device in devices}
        device_statuses = [_value(device.status) for device in devices]

        topology = (
            await db.execute(
                select(Topology)
                .where(
                    Topology.topology_type == TopologyType.MAIN,
                    Topology.status == "active",
                )
                .order_by(Topology.id)
                .limit(1)
            )
        ).scalar_one_or_none()
        topology_summary = None
        if topology:
            topology_devices = [d for d in devices if d.topology_id == topology.id]
            links = list(
                (
                    await db.execute(
                        select(TopologyLink)
                        .where(TopologyLink.topology_id == topology.id)
                        .order_by(TopologyLink.id)
                    )
                ).scalars().all()
            )
            topology_summary = {
                "id": topology.id,
                "name": topology.name,
                "status": topology.status,
                "device_count": len(topology_devices),
                "link_count": len(links),
                "nodes": [
                    {
                        "id": d.id,
                        "hostname": d.hostname,
                        "status": _value(d.status),
                        "device_type": _value(d.device_type),
                        "network_role": d.network_role,
                    }
                    for d in topology_devices
                ],
                "links": [
                    {
                        "id": link.id,
                        "source_device_id": link.source_device_id,
                        "source_interface": link.source_interface,
                        "target_device_id": link.target_device_id,
                        "target_interface": link.target_interface,
                        "status": link.status,
                    }
                    for link in links
                ],
            }
            topology_summary["published_positions"] = (
                await TopologyService.get_layout(db, topology.id)
            )["published_positions"]

        deploy_tasks = list(
            (
                await db.execute(select(DeployTask).order_by(DeployTask.created_at.desc()))
            ).scalars().all()
        )
        background_tasks = list(
            (
                await db.execute(
                    select(BackgroundTask).order_by(BackgroundTask.created_at.desc())
                )
            ).scalars().all()
        )
        training_sessions = list(
            (
                await db.execute(
                    select(TrainingSession).order_by(TrainingSession.created_at.desc())
                )
            ).scalars().all()
        )

        deploy_progress = {
            "pending": 10,
            "validating": 30,
            "deploying": 60,
            "verifying": 80,
            "success": 100,
            "failed": 100,
            "rolled_back": 100,
            "cancelled": 100,
        }
        task_items = [
            {
                "id": task.id,
                "kind": "deploy",
                "name": f"配置下发 · {device_names.get(task.device_id, f'设备 {task.device_id}')}",
                "status": _value(task.status),
                "progress": deploy_progress.get(_value(task.status), 0),
                "device_name": device_names.get(task.device_id),
                "high_risk": task.change_level == ChangeLevel.HIGH_RISK,
                "has_diff": bool(task.verify_diff),
                "created_at": task.created_at,
            }
            for task in deploy_tasks
        ]
        task_items.extend(
            {
                "id": task.id,
                "kind": task.task_type or "background",
                "name": task.task_name,
                "status": _value(task.status),
                "progress": task.progress or 0,
                "created_at": task.created_at,
            }
            for task in background_tasks
        )
        task_items.extend(
            {
                "id": session.id,
                "kind": "training",
                "name": f"实训会话 #{session.id}",
                "status": session.status,
                "progress": 100 if session.status == "completed" else 50 if session.status == "in_progress" else 0,
                "created_at": session.created_at,
            }
            for session in training_sessions
        )
        task_items.sort(key=lambda item: item["created_at"], reverse=True)
        task_items = task_items[:10]

        all_task_statuses = [
            *[_value(task.status) for task in deploy_tasks],
            *[_value(task.status) for task in background_tasks],
            *[session.status for session in training_sessions],
        ]
        active_statuses = {"validating", "deploying", "verifying", "running", "in_progress"}
        pending_statuses = {"pending"}
        failed_statuses = {"failed"}

        active_alarms = list(
            (
                await db.execute(
                    select(Alarm)
                    .where(Alarm.status.in_([AlarmStatus.FIRED, AlarmStatus.ACKNOWLEDGED]))
                    .order_by(Alarm.fired_at.desc())
                )
            ).scalars().all()
        )
        alarm_items = [
            {
                "id": alarm.id,
                "device_id": alarm.device_id,
                "device_name": device_names.get(alarm.device_id, f"设备 {alarm.device_id}"),
                "severity": alarm.severity,
                "message": alarm.message,
                "status": _value(alarm.status),
                "fired_at": alarm.fired_at,
            }
            for alarm in active_alarms[:8]
        ]

        pending_approval = sum(
            task.change_level == ChangeLevel.HIGH_RISK
            and _value(task.status) in {"pending", "validating"}
            for task in deploy_tasks
        )
        offline_count = device_statuses.count(DeviceStatus.OFFLINE.value)
        critical_count = sum(alarm.severity == "critical" for alarm in active_alarms)
        risks = []
        if critical_count:
            risks.append({
                "level": "critical",
                "title": "严重告警待处理",
                "detail": f"当前有 {critical_count} 条严重告警",
                "recommendation": "优先进入告警中心确认影响范围并安排处置",
                "route": "/alarms",
            })
        if offline_count:
            risks.append({
                "level": "warning",
                "title": "设备离线",
                "detail": f"当前有 {offline_count} 台设备离线",
                "recommendation": "复核最近一次 SSH 健康检查和设备管理地址",
                "route": "/devices",
            })
        if pending_approval:
            risks.append({
                "level": "warning",
                "title": "高风险变更待审批",
                "detail": f"当前有 {pending_approval} 项高风险配置任务待确认",
                "recommendation": "完成审批并核对配置差异后再执行下发",
                "route": "/deploy",
            })

        audit_logs = list(
            (
                await db.execute(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(12))
            ).scalars().all()
        )
        llm_configured = bool(settings.llm_base_url and settings.llm_model)
        knowledge_configured = bool(settings.rag_jwt_token or settings.rag_password)

        return {
            "generated_at": datetime.now(timezone.utc),
            "environment_name": settings.app_name,
            "environment_status": "degraded" if offline_count or active_alarms else "operational",
            "devices": {
                "total": len(devices),
                "online": device_statuses.count(DeviceStatus.ONLINE.value),
                "ssh_reachable": device_statuses.count(DeviceStatus.ONLINE.value),
                "offline": offline_count,
                "maintenance": device_statuses.count(DeviceStatus.MAINTENANCE.value),
                "unknown": device_statuses.count(DeviceStatus.UNKNOWN.value),
            },
            "topology": topology_summary,
            "tasks": {
                "active": sum(status in active_statuses for status in all_task_statuses),
                "pending": sum(status in pending_statuses for status in all_task_statuses),
                "failed": sum(status in failed_statuses for status in all_task_statuses),
                "with_diff": sum(bool(task.verify_diff) for task in deploy_tasks),
                "items": task_items,
            },
            "alarms": {
                "active": len(active_alarms),
                "critical": critical_count,
                "items": alarm_items,
            },
            "services": {
                "database": {"status": "healthy"},
                "llm": {
                    "status": "configured" if llm_configured else "not_configured",
                    "provider": settings.llm_provider,
                    "model": settings.llm_model,
                },
                "knowledge": {
                    "status": "configured" if knowledge_configured else "not_configured",
                },
            },
            "risks": {"pending_approval": pending_approval, "items": risks},
            "activity": [
                {
                    "id": log.id,
                    "module": log.module,
                    "action": log.action,
                    "result": log.result,
                    "created_at": log.created_at,
                }
                for log in audit_logs
            ],
        }
