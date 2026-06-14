"""监控模块服务"""
import asyncio
from datetime import datetime
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from core.config import get_settings
from core.retry_engine import RetryEngine
from core.logger import get_logger
from modules.monitor.models import MetricRecord, MetricType, Alarm, AlarmStatus
from modules.device.models import Device, DeviceStatus
from modules.device.service import DeviceService

logger = get_logger("monitor")

# 告警阈值
THRESHOLDS = {
    "cpu_usage": {"warning": 70, "minor": 80, "major": 90, "critical": 95},
    "memory_usage": {"warning": 75, "minor": 85, "major": 92, "critical": 97},
}


class MetricCollector:
    """监控指标采集器"""

    def __init__(self, db: AsyncSession):
        self.db = db
        self.settings = get_settings()
        self.retry = RetryEngine(max_retries=2, backoff_base=1.0)
        self._semaphore = asyncio.Semaphore(self.settings.monitor_batch_size)

    async def collect_all_devices(self, topology_id: int) -> dict:
        """采集拓扑下所有在线设备的指标"""
        from modules.device.models import DeviceStatus
        devices = await DeviceService.get_devices_by_topology(self.db, topology_id, status=DeviceStatus.ONLINE)
        results = {"success": 0, "failed": 0, "skipped": 0, "errors": []}

        batch_size = self.settings.monitor_batch_size
        for i in range(0, len(devices), batch_size):
            batch = devices[i:i + batch_size]
            tasks = [self._collect_single_device(device) for device in batch]
            batch_results = await asyncio.gather(*tasks, return_exceptions=True)

            for device, result in zip(batch, batch_results):
                if isinstance(result, Exception):
                    results["failed"] += 1
                    results["errors"].append(f"{device.hostname}: {result}")
                elif result:
                    results["success"] += 1
                else:
                    results["skipped"] += 1

            if i + batch_size < len(devices):
                await asyncio.sleep(self.settings.monitor_batch_interval)

        logger.info("metric_collection_complete", topology_id=topology_id, **results)
        return results

    async def _collect_single_device(self, device: Device) -> bool:
        """采集单台设备"""
        async with self._semaphore:
            try:
                # SNMP采集
                snmp_metrics = await asyncio.wait_for(
                    self._collect_via_snmp(device), timeout=self.settings.monitor_device_timeout
                )
                # SSH采集
                await asyncio.sleep(0.5)
                ssh_metrics = await asyncio.wait_for(
                    self._collect_via_ssh(device), timeout=self.settings.monitor_device_timeout
                )
                # 保存
                all_metrics = {**snmp_metrics, **ssh_metrics}
                await self._save_metrics(device, all_metrics)
                return True
            except asyncio.TimeoutError:
                logger.warning("collect_timeout", device=device.hostname)
                return False
            except Exception as e:
                logger.error("collect_failed", device=device.hostname, error=str(e))
                raise

    async def _collect_via_snmp(self, device: Device) -> dict:
        """SNMP采集"""
        from engines.snmp_exec import SNMPExecutor
        executor = SNMPExecutor(host=device.mgmt_ip, community="public", timeout=self.settings.monitor_device_timeout)
        metrics = {}
        try:
            cpu = await executor.get("1.3.6.1.4.1.2011.5.25.31.1.1.1.1.5.0")
            if cpu is not None:
                metrics["cpu_usage"] = {"value": float(cpu), "unit": "%"}
            mem_used = await executor.get("1.3.6.1.4.1.2011.5.25.31.1.1.1.1.7.0")
            mem_total = await executor.get("1.3.6.1.4.1.2011.5.25.31.1.1.1.1.4.0")
            if mem_used and mem_total and float(mem_total) > 0:
                metrics["memory_usage"] = {"value": round(float(mem_used) / float(mem_total) * 100, 2), "unit": "%"}
        finally:
            await executor.close()
        return metrics

    async def _collect_via_ssh(self, device: Device) -> dict:
        """SSH采集"""
        from engines.netmiko_exec import NetmikoExecutor
        credentials = await DeviceService.get_device_credentials(device)
        executor = NetmikoExecutor(host=device.mgmt_ip, username=credentials["username"], password=credentials["password"], timeout=self.settings.ssh_connect_timeout)
        metrics = {}
        try:
            await executor.connect()
            ospf_output = await executor.send_command("display ospf peer brief")
            count = sum(1 for line in ospf_output.strip().splitlines() if "Full" in line or "2-Way" in line)
            metrics["ospf_neighbor_count"] = {"value": count, "unit": "count"}
        finally:
            await executor.disconnect()
        return metrics

    async def _save_metrics(self, device: Device, metrics: dict):
        """保存指标"""
        now = datetime.utcnow()
        records = []
        for metric_type, data in metrics.items():
            record = MetricRecord(device_id=device.id, metric_type=metric_type, metric_name=data.get("name", ""), value=data["value"], unit=data.get("unit", ""), collected_at=now)
            records.append(record)
        if records:
            self.db.add_all(records)
            await self.db.commit()
            # 评估告警
            for metric_type, data in metrics.items():
                await AlarmService.evaluate_and_alarm(self.db, device, metric_type, data["value"])


class AlarmService:
    """告警管理服务"""

    @classmethod
    async def evaluate_and_alarm(cls, db: AsyncSession, device: Device, metric_type: str, value: float) -> Alarm | None:
        thresholds = THRESHOLDS.get(metric_type)
        if not thresholds:
            return None

        severity = None
        if value >= thresholds.get("critical", 999):
            severity = "critical"
        elif value >= thresholds.get("major", 999):
            severity = "major"
        elif value >= thresholds.get("minor", 999):
            severity = "minor"
        elif value >= thresholds.get("warning", 999):
            severity = "warning"

        if severity is None:
            await cls._auto_resolve(db, device, metric_type)
            return None

        # 检查已有告警
        existing = await db.execute(
            select(Alarm).where(
                Alarm.device_id == device.id,
                Alarm.alarm_type == f"{metric_type}_high",
                Alarm.status.in_([AlarmStatus.FIRED, AlarmStatus.ACKNOWLEDGED])
            )
        )
        existing_alarm = existing.scalar_one_or_none()

        if existing_alarm:
            existing_alarm.severity = severity
            existing_alarm.metric_value = value
            existing_alarm.message = f"{device.hostname} {metric_type} = {value}，超过{severity}阈值"
            await db.commit()
            return existing_alarm

        alarm = Alarm(
            device_id=device.id, alarm_type=f"{metric_type}_high", severity=severity,
            message=f"{device.hostname} {metric_type} = {value}，超过{severity}阈值",
            metric_value=value, threshold=thresholds[severity], status=AlarmStatus.FIRED
        )
        db.add(alarm)
        await db.commit()
        await db.refresh(alarm)

        logger.warning("alarm_fired", device=device.hostname, type=metric_type, value=value, severity=severity)
        return alarm

    @classmethod
    async def _auto_resolve(cls, db: AsyncSession, device: Device, metric_type: str):
        result = await db.execute(
            select(Alarm).where(
                Alarm.device_id == device.id,
                Alarm.alarm_type == f"{metric_type}_high",
                Alarm.status.in_([AlarmStatus.FIRED, AlarmStatus.ACKNOWLEDGED])
            )
        )
        alarms = result.scalars().all()
        for alarm in alarms:
            alarm.status = AlarmStatus.RESOLVED
            alarm.resolved_at = datetime.utcnow()
        if alarms:
            await db.commit()
            logger.info("alarm_auto_resolved", device=device.hostname, count=len(alarms))

    @staticmethod
    async def acknowledge_alarm(db: AsyncSession, alarm_id: int, user_id: int) -> Alarm:
        alarm = await db.get(Alarm, alarm_id)
        if not alarm:
            raise ValueError("告警不存在")
        if alarm.status != AlarmStatus.FIRED:
            raise ValueError(f"当前状态不允许确认")
        alarm.status = AlarmStatus.ACKNOWLEDGED
        alarm.acknowledged_at = datetime.utcnow()
        await db.commit()
        return alarm

    @staticmethod
    async def close_alarm(db: AsyncSession, alarm_id: int, user_id: int) -> Alarm:
        alarm = await db.get(Alarm, alarm_id)
        if not alarm:
            raise ValueError("告警不存在")
        if alarm.status not in (AlarmStatus.RESOLVED, AlarmStatus.ACKNOWLEDGED):
            raise ValueError(f"当前状态不允许关闭")
        alarm.status = AlarmStatus.CLOSED
        alarm.closed_at = datetime.utcnow()
        await db.commit()
        return alarm
