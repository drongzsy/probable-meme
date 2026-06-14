"""监控模块路由"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from core.database import get_async_session
from core.dependencies import get_current_user
from modules.monitor.service import MetricCollector, AlarmService
from modules.monitor.models import MetricRecord, Alarm, AlarmStatus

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
    collector = MetricCollector(db)
    result = await collector.collect_all_devices(topology_id)
    return result


@router.get("/alarms")
async def list_alarms(status: str = None, device_id: int = None, db: AsyncSession = Depends(get_async_session), current_user: dict = Depends(get_current_user)):
    """获取告警列表"""
    query = select(Alarm)
    if status:
        query = query.where(Alarm.status == AlarmStatus(status))
    if device_id:
        query = query.where(Alarm.device_id == device_id)
    result = await db.execute(query.order_by(Alarm.created_at.desc()))
    return [{"id": a.id, "device_id": a.device_id, "alarm_type": a.alarm_type, "severity": a.severity, "message": a.message, "status": a.status.value, "fired_at": a.fired_at.isoformat()} for a in result.scalars().all()]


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
