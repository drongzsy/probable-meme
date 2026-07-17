"""监控调度器"""
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import select

from core.config import get_settings
from core.database import get_session_factory
from core.logger import get_logger
from modules.device.models import Topology

logger = get_logger("scheduler")
_scheduler: AsyncIOScheduler | None = None


async def _run_monitor_cycle():
    from modules.monitor.models import MonitorTriggerMode
    from modules.monitor.service import MonitorService

    session_factory = get_session_factory()
    if session_factory is None:
        logger.warning("monitor_scheduler_skipped", reason="session_factory_unavailable")
        return

    async with session_factory() as db:
        result = await db.execute(select(Topology.id).where(Topology.status == "active"))
        topology_ids = [row[0] for row in result.all()]
        for topology_id in topology_ids:
            try:
                await MonitorService.run_collection(db, topology_id, trigger_mode=MonitorTriggerMode.SCHEDULED)
            except Exception as exc:  # pragma: no cover - scheduler best effort
                logger.warning("monitor_scheduler_cycle_failed", topology_id=topology_id, error=type(exc).__name__)


def start_monitor_scheduler() -> None:
    global _scheduler
    settings = get_settings()
    if not settings.monitor_scheduler_enabled:
        logger.info("monitor_scheduler_disabled")
        return
    if _scheduler and _scheduler.running:
        return

    _scheduler = AsyncIOScheduler()
    _scheduler.add_job(
        _run_monitor_cycle,
        "interval",
        seconds=settings.monitor_collect_interval,
        id="monitor_collect_cycle",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    _scheduler.start()
    logger.info("monitor_scheduler_started", interval=settings.monitor_collect_interval)


def shutdown_monitor_scheduler() -> None:
    global _scheduler
    if _scheduler and _scheduler.running:
        _scheduler.shutdown(wait=False)
        logger.info("monitor_scheduler_stopped")
    _scheduler = None
