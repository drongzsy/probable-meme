"""监控模块路由"""
import asyncio
import json
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from core.database import get_async_session
from core.dependencies import get_current_user
from core.logger import get_logger
from modules.monitor.service import MetricCollector, AlarmService, MonitorService
from modules.monitor.models import MetricRecord, Alarm, AlarmStatus, MonitorJobType, MonitorTriggerMode
from modules.device.models import Device, DeviceStatus

logger = get_logger("monitor")
router = APIRouter(tags=["监控告警"])


@router.get("/monitor/metrics/{device_id}")
async def get_device_metrics(device_id: int, metric_type: str = None, limit: int = Query(100, le=1000), db: AsyncSession = Depends(get_async_session), current_user: dict = Depends(get_current_user)):
    """获取设备指标"""
    query = select(MetricRecord).where(MetricRecord.device_id == device_id)
    if metric_type:
        query = query.where(MetricRecord.metric_type == metric_type)
    query = query.order_by(MetricRecord.collected_at.desc()).limit(limit)
    result = await db.execute(query)
    return [{"id": r.id, "metric_type": r.metric_type.value, "value": r.value, "unit": r.unit, "collected_at": r.collected_at.isoformat()} for r in result.scalars().all()]


@router.post("/monitor/collect/{topology_id}")
async def trigger_collection(topology_id: int, db: AsyncSession = Depends(get_async_session), current_user: dict = Depends(get_current_user)):
    """触发指标采集"""
    if current_user["role"] not in ["admin"]:
        raise HTTPException(status_code=403, detail="需要管理员权限")
    return await MonitorService.run_collection(db, topology_id, current_user["user_id"], MonitorTriggerMode.MANUAL)


@router.post("/monitor/inspections/{topology_id}")
async def run_inspection(topology_id: int, db: AsyncSession = Depends(get_async_session), current_user: dict = Depends(get_current_user)):
    """触发巡检任务"""
    if current_user["role"] not in ["admin"]:
        raise HTTPException(status_code=403, detail="需要管理员权限")
    return await MonitorService.run_inspection(db, topology_id, current_user["user_id"], MonitorTriggerMode.MANUAL)


@router.get("/monitor/trends")
async def get_monitor_trends(
    topology_id: int | None = None,
    device_id: int | None = None,
    metric_type: str | None = None,
    limit: int = Query(50, le=200),
    db: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user),
):
    """获取监控趋势"""
    return await MonitorService.get_trend_series(db, topology_id=topology_id, device_id=device_id, metric_type=metric_type, limit=limit)


@router.get("/monitor/tasks")
async def list_monitor_tasks(
    topology_id: int | None = None,
    job_type: str | None = None,
    limit: int = Query(50, le=200),
    db: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user),
):
    """获取监控任务列表"""
    parsed_job_type = None
    if job_type:
        parsed_job_type = MonitorJobType(job_type)
    return await MonitorService.list_jobs(db, topology_id=topology_id, job_type=parsed_job_type, limit=limit)


@router.get("/alarms")
async def list_alarms(status: str = None, device_id: int = None, limit: int = Query(100, le=1000), db: AsyncSession = Depends(get_async_session), current_user: dict = Depends(get_current_user)):
    """获取告警列表"""
    query = select(Alarm, Device.hostname).join(Device, Device.id == Alarm.device_id)
    if status:
        query = query.where(Alarm.status == AlarmStatus(status))
    if device_id:
        query = query.where(Alarm.device_id == device_id)
    query = query.order_by(Alarm.created_at.desc()).limit(limit)
    result = await db.execute(query)
    return [
        {
            "id": alarm.id,
            "device_id": alarm.device_id,
            "device_name": hostname,
            "alarm_type": alarm.alarm_type,
            "severity": alarm.severity,
            "message": alarm.message,
            "metric_value": alarm.metric_value,
            "threshold": alarm.threshold,
            "status": alarm.status.value,
            "fired_at": alarm.fired_at.isoformat() if alarm.fired_at else None,
            "acknowledged_at": alarm.acknowledged_at.isoformat() if alarm.acknowledged_at else None,
            "resolved_at": alarm.resolved_at.isoformat() if alarm.resolved_at else None,
            "closed_at": alarm.closed_at.isoformat() if alarm.closed_at else None,
        }
        for alarm, hostname in result.all()
    ]


@router.put("/alarms/{alarm_id}/acknowledge")
async def acknowledge_alarm(alarm_id: int, db: AsyncSession = Depends(get_async_session), current_user: dict = Depends(get_current_user)):
    """确认告警"""
    try:
        alarm = await AlarmService.acknowledge_alarm(db, alarm_id, current_user["user_id"])
        return {"id": alarm.id, "status": alarm.status.value}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.put("/alarms/{alarm_id}/close")
async def close_alarm(alarm_id: int, db: AsyncSession = Depends(get_async_session), current_user: dict = Depends(get_current_user)):
    """关闭告警"""
    try:
        alarm = await AlarmService.close_alarm(db, alarm_id, current_user["user_id"])
        return {"id": alarm.id, "status": alarm.status.value}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/monitor/stats")
async def get_monitor_stats(db: AsyncSession = Depends(get_async_session), current_user: dict = Depends(get_current_user)):
    """获取监控统计数据"""
    # 设备统计
    total_devices = await db.scalar(select(func.count()).select_from(Device))
    online_devices = await db.scalar(select(func.count()).select_from(Device).where(Device.status == DeviceStatus.ONLINE))

    # 告警统计
    active_alarms = await db.scalar(select(func.count()).select_from(Alarm).where(Alarm.status == AlarmStatus.FIRED))
    warning_alarms = await db.scalar(select(func.count()).select_from(Alarm).where(Alarm.severity.in_(["warning", "minor"])))

    return {
        "totalDevices": total_devices or 0,
        "onlineDevices": online_devices or 0,
        "activeAlarms": active_alarms or 0,
        "warningAlarms": warning_alarms or 0
    }


@router.get("/monitor/stream")
async def monitor_stream(current_user: dict = Depends(get_current_user)):
    """SSE实时监控流"""
    async def generate():
        try:
            while True:
                # 这里应该从数据库或缓存获取最新数据
                # 暂时发送心跳
                yield f"data: {json.dumps({'type': 'heartbeat'})}\n\n"
                await asyncio.sleep(5)
        except asyncio.CancelledError:
            logger.info("SSE connection closed", user=current_user.get("username"))

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    )
