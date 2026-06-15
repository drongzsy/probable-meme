"""监控模块服务 - SSH采集"""
import asyncio
import re
from datetime import datetime, timedelta
from sqlalchemy import select, func, delete
from sqlalchemy.ext.asyncio import AsyncSession
from core.config import get_settings
from core.retry_engine import RetryEngine
from core.logger import get_logger
from modules.monitor.models import MetricRecord, MetricType, Alarm, AlarmStatus, MetricAggregated, AggLevel
from modules.device.models import Device, DeviceStatus
from modules.device.service import DeviceService

logger = get_logger("monitor")

THRESHOLDS = {
    "cpu_usage": {"warning": 70, "minor": 80, "major": 90, "critical": 95},
    "memory_usage": {"warning": 75, "minor": 85, "major": 92, "critical": 97},
}


class MetricCollector:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.settings = get_settings()
        self.retry = RetryEngine(max_retries=2, backoff_base=1.0)
        self._semaphore = asyncio.Semaphore(self.settings.monitor_batch_size)

    async def collect_all_devices(self, topology_id: int) -> dict:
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

        # 一次性提交所有数据
        try:
            await self.db.commit()
        except Exception as e:
            logger.warning("commit_warning", error=str(e))

        logger.info("metric_collection_complete", topology_id=topology_id, **results)
        return results

    async def _collect_single_device(self, device: Device) -> bool:
        async with self._semaphore:
            try:
                metrics = await asyncio.wait_for(
                    self._collect_via_ssh(device), timeout=self.settings.monitor_device_timeout
                )
                await self._save_metrics(device, metrics)
                return True
            except asyncio.TimeoutError:
                logger.warning("collect_timeout", device=device.hostname)
                return False
            except Exception as e:
                logger.error("collect_failed", device=device.hostname, error=str(e))
                return False

    async def _collect_via_ssh(self, device: Device) -> dict:
        from engines.netmiko_exec import NetmikoExecutor
        credentials = await DeviceService.get_device_credentials(device)
        executor = NetmikoExecutor(
            host=device.mgmt_ip, username=credentials["username"],
            password=credentials["password"], timeout=self.settings.ssh_connect_timeout
        )

        metrics = {}
        try:
            await executor.connect()

            cpu_output = await executor.send_command("display cpu-usage")
            cpu_value = self._parse_cpu(cpu_output)
            if cpu_value is not None:
                metrics["cpu_usage"] = {"value": cpu_value, "unit": "%"}

            mem_output = await executor.send_command("display memory-usage")
            mem_value = self._parse_memory(mem_output)
            if mem_value is not None:
                metrics["memory_usage"] = {"value": mem_value, "unit": "%"}

            intf_output = await executor.send_command("display interface brief")
            intf_stats = self._parse_interfaces(intf_output)
            metrics.update(intf_stats)

            ospf_output = await executor.send_command("display ospf peer brief")
            ospf_count = self._parse_ospf_neighbors(ospf_output)
            metrics["ospf_neighbor_count"] = {"value": ospf_count, "unit": "count"}

        finally:
            await executor.disconnect()

        return metrics

    async def _save_metrics(self, device: Device, metrics: dict):
        now = datetime.utcnow()
        for metric_type, data in metrics.items():
            record = MetricRecord(
                device_id=device.id, metric_type=metric_type,
                metric_name=data.get("name", ""), value=data["value"],
                unit=data.get("unit", ""), collected_at=now
            )
            self.db.add(record)

        # 评估告警（不单独提交）
        for metric_type, data in metrics.items():
            await self._evaluate_alarm(device, metric_type, data["value"])

    async def _evaluate_alarm(self, device: Device, metric_type: str, value: float):
        thresholds = THRESHOLDS.get(metric_type)
        if not thresholds:
            return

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
            return

        # 检查已有告警
        existing = await self.db.execute(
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
        else:
            alarm = Alarm(
                device_id=device.id, alarm_type=f"{metric_type}_high", severity=severity,
                message=f"{device.hostname} {metric_type} = {value}，超过{severity}阈值",
                metric_value=value, threshold=thresholds[severity], status=AlarmStatus.FIRED
            )
            self.db.add(alarm)

    @staticmethod
    def _parse_cpu(output: str) -> float | None:
        match = re.search(r'CPU\s*Usage[:\s]*(\d+(?:\.\d+)?)\s*%', output, re.IGNORECASE)
        if match:
            return float(match.group(1))
        match = re.search(r'Max\s*CPU.*?(\d+(?:\.\d+)?)\s*%', output, re.IGNORECASE)
        if match:
            return float(match.group(1))
        return None

    @staticmethod
    def _parse_memory(output: str) -> float | None:
        match = re.search(r'Memory\s*Using\s*Percentage.*?(\d+(?:\.\d+)?)\s*%', output, re.IGNORECASE)
        if match:
            return float(match.group(1))
        used_match = re.search(r'Used[:\s]*(\d+)\s*MB', output, re.IGNORECASE)
        total_match = re.search(r'Total[:\s]*(\d+)\s*MB', output, re.IGNORECASE)
        if used_match and total_match:
            used = int(used_match.group(1))
            total = int(total_match.group(1))
            if total > 0:
                return round(used / total * 100, 2)
        return None

    @staticmethod
    def _parse_interfaces(output: str) -> dict:
        stats = {"interface_up": {"value": 0, "unit": "count"}, "interface_down": {"value": 0, "unit": "count"}}
        for line in output.strip().splitlines():
            if "up" in line.lower() and "down" not in line.lower():
                stats["interface_up"]["value"] += 1
            elif "down" in line.lower():
                stats["interface_down"]["value"] += 1
        return stats

    @staticmethod
    def _parse_ospf_neighbors(output: str) -> int:
        count = 0
        for line in output.strip().splitlines():
            if "Full" in line or "2-Way" in line:
                count += 1
        return count


class AlarmService:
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

    @staticmethod
    async def acknowledge_alarm(db: AsyncSession, alarm_id: int, user_id: int) -> Alarm:
        alarm = await db.get(Alarm, alarm_id)
        if not alarm:
            raise ValueError("告警不存在")
        if alarm.status != AlarmStatus.FIRED:
            raise ValueError("当前状态不允许确认")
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
            raise ValueError("当前状态不允许关闭")
        alarm.status = AlarmStatus.CLOSED
        alarm.closed_at = datetime.utcnow()
        await db.commit()
        return alarm


class MetricAggregator:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.settings = get_settings()

    async def aggregate_hourly(self, target_hour: datetime | None = None) -> int:
        if target_hour is None:
            target_hour = datetime.utcnow().replace(minute=0, second=0, microsecond=0)
        period_start = target_hour
        period_end = target_hour.replace(minute=59, second=59)

        result = await self.db.execute(
            select(
                MetricRecord.device_id,
                MetricRecord.metric_type,
                func.min(MetricRecord.value).label("min_v"),
                func.max(MetricRecord.value).label("max_v"),
                func.avg(MetricRecord.value).label("avg_v"),
                func.count(MetricRecord.id).label("cnt"),
            ).where(
                MetricRecord.collected_at >= period_start,
                MetricRecord.collected_at <= period_end,
            ).group_by(MetricRecord.device_id, MetricRecord.metric_type)
        )
        rows = result.all()
        created = 0
        for row in rows:
            agg = MetricAggregated(
                device_id=row.device_id,
                metric_type=row.metric_type,
                agg_level=AggLevel.HOURLY,
                period_start=period_start,
                period_end=period_end,
                min_value=round(row.min_v, 2),
                max_value=round(row.max_v, 2),
                avg_value=round(float(row.avg_v), 2),
                sample_count=row.cnt,
            )
            self.db.add(agg)
            created += 1
        if created:
            await self.db.commit()
        logger.info("hourly_aggregation_complete", period=period_start.isoformat(), records=created)
        return created

    async def aggregate_daily(self, target_date: datetime | None = None) -> int:
        if target_date is None:
            target_date = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
        period_start = target_date
        period_end = target_date.replace(hour=23, minute=59, second=59)

        result = await self.db.execute(
            select(
                MetricAggregated.device_id,
                MetricAggregated.metric_type,
                func.min(MetricAggregated.min_value).label("min_v"),
                func.max(MetricAggregated.max_value).label("max_v"),
                func.avg(MetricAggregated.avg_value).label("avg_v"),
                func.sum(MetricAggregated.sample_count).label("cnt"),
            ).where(
                MetricAggregated.agg_level == AggLevel.HOURLY,
                MetricAggregated.period_start >= period_start,
                MetricAggregated.period_start <= period_end,
            ).group_by(MetricAggregated.device_id, MetricAggregated.metric_type)
        )
        rows = result.all()
        created = 0
        for row in rows:
            agg = MetricAggregated(
                device_id=row.device_id,
                metric_type=row.metric_type,
                agg_level=AggLevel.DAILY,
                period_start=period_start,
                period_end=period_end,
                min_value=round(row.min_v, 2),
                max_value=round(row.max_v, 2),
                avg_value=round(float(row.avg_v), 2),
                sample_count=row.cnt,
            )
            self.db.add(agg)
            created += 1
        if created:
            await self.db.commit()
        logger.info("daily_aggregation_complete", period=period_start.isoformat(), records=created)
        return created

    async def cleanup_old_records(self) -> dict:
        retention_days = self.settings.monitor_retention_days
        now = datetime.utcnow()
        raw_cutoff = now - timedelta(days=retention_days)
        agg_cutoff = now - timedelta(days=retention_days * 2)

        raw_result = await self.db.execute(
            delete(MetricRecord).where(MetricRecord.collected_at < raw_cutoff)
        )
        raw_deleted = raw_result.rowcount

        agg_result = await self.db.execute(
            delete(MetricAggregated).where(MetricAggregated.created_at < agg_cutoff)
        )
        agg_deleted = agg_result.rowcount

        await self.db.commit()
        logger.info(
            "data_cleanup_complete",
            raw_deleted=raw_deleted,
            agg_deleted=agg_deleted,
            raw_cutoff=raw_cutoff.isoformat(),
            agg_cutoff=agg_cutoff.isoformat(),
        )
        return {"raw_deleted": raw_deleted, "agg_deleted": agg_deleted}
