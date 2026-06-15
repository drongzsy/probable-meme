"""配置下发事务管理器 - SELECT FOR UPDATE行锁 + 分批下发 + 回滚"""
import uuid
import asyncio
from dataclasses import dataclass, field
from datetime import datetime
from typing import AsyncIterator
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from core.config import get_settings
from core.logger import get_logger
from modules.deploy.models import DeployTask, DeployStatus, ChangeLevel, ConfigVersion
from modules.deploy.vrp_validator import VRPValidator
from modules.device.models import Device, DeviceStatus
from modules.device.service import DeviceService

logger = get_logger("deploy.transaction")


@dataclass(frozen=True)
class DeviceDeployResult:
    device_id: int
    hostname: str
    status: str
    task_id: int | None = None
    error: str | None = None
    output: str | None = None


@dataclass
class TransactionState:
    transaction_id: str
    total: int
    success: int = 0
    failed: int = 0
    rolled_back: int = 0
    details: list[DeviceDeployResult] = field(default_factory=list)
    started_at: datetime = field(default_factory=datetime.utcnow)
    completed_at: datetime | None = None


class DeployTransactionManager:
    """配置下发事务管理器

    核心机制:
    1. SELECT FOR UPDATE 行锁 - 防止同一设备并发下发
    2. 分批下发 - 按 batch_size 分组执行
    3. 自动回滚 - 任一设备失败则回滚已成功的设备
    """

    @staticmethod
    async def acquire_device_locks(
        db: AsyncSession, device_ids: list[int]
    ) -> list[Device]:
        """SELECT FOR UPDATE 锁定设备行，防止并发下发"""
        if not device_ids:
            return []

        result = await db.execute(
            select(Device)
            .where(Device.id.in_(device_ids))
            .with_for_update(nowait=False, skip_locked=False)
        )
        devices = list(result.scalars().all())

        locked_ids = {d.id for d in devices}
        missing = set(device_ids) - locked_ids
        if missing:
            raise ValueError(f"设备不存在: {missing}")

        for device in devices:
            if device.status != DeviceStatus.ONLINE:
                raise ValueError(
                    f"设备 {device.hostname} 状态为 {device.status.value}，不允许下发"
                )

        return devices

    @staticmethod
    async def validate_preconditions(
        config_content: str,
        devices: list[Device],
        change_level: ChangeLevel,
    ) -> None:
        """下发前校验：高危命令 + VRP四层校验"""
        high_risk = VRPValidator.check_high_risk_commands(config_content)
        if high_risk and change_level != ChangeLevel.EMERGENCY:
            raise ValueError(f"检测到高危命令: {high_risk}，仅紧急变更允许执行")

        validator = VRPValidator()
        for device in devices:
            results = validator.validate(config_content, device.model or "unknown")
            failures = [r for r in results if not r["passed"]]
            if failures:
                raise ValueError(
                    f"设备 {device.hostname} VRP校验失败: {failures}"
                )

    @staticmethod
    async def execute_batch_deploy(
        db: AsyncSession,
        device_ids: list[int],
        config_content: str,
        template_id: int | None = None,
        change_level: ChangeLevel = ChangeLevel.DAILY,
        engine: str = "netmiko",
        operator_id: int | None = None,
    ) -> AsyncIterator[dict]:
        """分批下发配置，yield每批次进度事件

        流程:
        1. SELECT FOR UPDATE 锁定所有目标设备
        2. 前置校验（高危命令 + VRP四层）
        3. 按 batch_size 分批下发
        4. 每批串行执行，任一设备失败立即触发回滚
        5. yield 进度事件供SSE推送
        """
        settings = get_settings()
        transaction_id = str(uuid.uuid4())[:12]
        state = TransactionState(
            transaction_id=transaction_id,
            total=len(device_ids),
        )

        yield {
            "type": "transaction_start",
            "transaction_id": transaction_id,
            "total": len(device_ids),
            "timestamp": datetime.utcnow().isoformat(),
        }

        try:
            # 1. 锁定设备
            devices = await DeployTransactionManager.acquire_device_locks(
                db, device_ids
            )
            yield {
                "type": "locks_acquired",
                "transaction_id": transaction_id,
                "device_count": len(devices),
                "timestamp": datetime.utcnow().isoformat(),
            }

            # 2. 前置校验
            await DeployTransactionManager.validate_preconditions(
                config_content, devices, change_level
            )
            yield {
                "type": "validation_passed",
                "transaction_id": transaction_id,
                "timestamp": datetime.utcnow().isoformat(),
            }

            # 3. 分批下发
            batch_size = settings.deploy_batch_size
            batches = [
                devices[i : i + batch_size]
                for i in range(0, len(devices), batch_size)
            ]

            for batch_idx, batch in enumerate(batches):
                yield {
                    "type": "batch_start",
                    "transaction_id": transaction_id,
                    "batch_index": batch_idx,
                    "batch_size": len(batch),
                    "total_batches": len(batches),
                    "timestamp": datetime.utcnow().isoformat(),
                }

                for device in batch:
                    result = await DeployTransactionManager._deploy_single_device(
                        db, device, config_content, template_id,
                        change_level, engine, operator_id, transaction_id,
                    )
                    state.details.append(result)

                    if result.status == "success":
                        state.success += 1
                    else:
                        state.failed += 1
                        yield {
                            "type": "device_failed",
                            "transaction_id": transaction_id,
                            "device_id": device.id,
                            "hostname": device.hostname,
                            "error": result.error,
                            "timestamp": datetime.utcnow().isoformat(),
                        }

                        # 回滚已成功的设备
                        if state.success > 0:
                            rolled = await DeployTransactionManager._rollback_batch(
                                db, state.details, transaction_id
                            )
                            state.rolled_back = rolled
                            state.success = 0
                            yield {
                                "type": "rollback_complete",
                                "transaction_id": transaction_id,
                                "rolled_back_count": rolled,
                                "timestamp": datetime.utcnow().isoformat(),
                            }
                        break

                # 批次内有失败则终止后续批次
                if state.failed > 0:
                    break

                yield {
                    "type": "batch_complete",
                    "transaction_id": transaction_id,
                    "batch_index": batch_idx,
                    "timestamp": datetime.utcnow().isoformat(),
                }

                # 批次间间隔
                if batch_idx < len(batches) - 1:
                    await asyncio.sleep(settings.deploy_batch_interval)

        except Exception as e:
            logger.error(
                "transaction_error",
                transaction_id=transaction_id,
                error=str(e),
            )
            yield {
                "type": "transaction_error",
                "transaction_id": transaction_id,
                "error": str(e),
                "timestamp": datetime.utcnow().isoformat(),
            }

        state.completed_at = datetime.utcnow()
        yield {
            "type": "transaction_complete",
            "transaction_id": transaction_id,
            "total": state.total,
            "success": state.success,
            "failed": state.failed,
            "rolled_back": state.rolled_back,
            "details": [
                {
                    "device_id": d.device_id,
                    "hostname": d.hostname,
                    "status": d.status,
                    "task_id": d.task_id,
                    "error": d.error,
                }
                for d in state.details
            ],
            "timestamp": datetime.utcnow().isoformat(),
        }

    @staticmethod
    async def _deploy_single_device(
        db: AsyncSession,
        device: Device,
        config_content: str,
        template_id: int | None,
        change_level: ChangeLevel,
        engine: str,
        operator_id: int | None,
        transaction_id: str,
    ) -> DeviceDeployResult:
        """下发配置到单台设备"""
        # 备份当前配置
        backup = await DeployTransactionManager._backup_config(device)

        # 创建任务记录
        task = DeployTask(
            transaction_id=transaction_id,
            device_id=device.id,
            config_content=config_content,
            template_id=template_id,
            config_watermark=(
                f"# [SIM-ENV] Deployed by Simulation Workstation, TX:{transaction_id}"
            ),
            status=DeployStatus.DEPLOYING,
            engine=engine,
            change_level=change_level,
            backup_config=backup,
            operator_id=operator_id,
            started_at=datetime.utcnow(),
        )
        db.add(task)
        await db.commit()
        await db.refresh(task)

        try:
            settings = get_settings()
            credentials = await DeviceService.get_device_credentials(device)

            if engine == "netmiko":
                from engines.netmiko_exec import NetmikoExecutor

                executor = NetmikoExecutor(
                    host=device.mgmt_ip,
                    username=credentials["username"],
                    password=credentials["password"],
                    timeout=settings.ssh_connect_timeout,
                )
                await executor.connect()
                output = await executor.send_config_set(config_content.splitlines())
                await executor.save_config()
                await executor.disconnect()
            else:
                raise ValueError(f"不支持的引擎: {engine}")

            # 更新任务状态
            task.status = DeployStatus.SUCCESS
            task.result_output = output
            task.completed_at = datetime.utcnow()
            await db.commit()

            # 记录配置版本
            version = ConfigVersion(
                device_id=device.id,
                deploy_task_id=task.id,
                version_number=await DeployTransactionManager._next_version_number(
                    db, device.id
                ),
                config_snapshot=config_content,
                change_description=f"批量下发 TX:{transaction_id}",
                created_by=operator_id,
            )
            db.add(version)
            await db.commit()

            logger.info(
                "deploy_success",
                device=device.hostname,
                ip=device.mgmt_ip,
                transaction_id=transaction_id,
            )

            return DeviceDeployResult(
                device_id=device.id,
                hostname=device.hostname,
                status="success",
                task_id=task.id,
                output=output,
            )

        except Exception as e:
            task.status = DeployStatus.FAILED
            task.error_message = str(e)
            task.completed_at = datetime.utcnow()
            await db.commit()

            logger.error(
                "deploy_failed",
                device=device.hostname,
                error=str(e),
                transaction_id=transaction_id,
            )

            return DeviceDeployResult(
                device_id=device.id,
                hostname=device.hostname,
                status="failed",
                task_id=task.id,
                error=str(e),
            )

    @staticmethod
    async def _backup_config(device: Device) -> str:
        """备份设备当前配置"""
        try:
            credentials = await DeviceService.get_device_credentials(device)
            settings = get_settings()
            from engines.netmiko_exec import NetmikoExecutor

            executor = NetmikoExecutor(
                host=device.mgmt_ip,
                username=credentials["username"],
                password=credentials["password"],
                timeout=settings.ssh_connect_timeout,
            )
            await executor.connect()
            config = await executor.send_command("display current-configuration")
            await executor.disconnect()
            return config
        except Exception as e:
            logger.warning(
                "backup_failed", device=device.hostname, error=str(e)
            )
            return ""

    @staticmethod
    async def _rollback_batch(
        db: AsyncSession,
        details: list[DeviceDeployResult],
        transaction_id: str,
    ) -> int:
        """回滚已成功的设备，返回回滚数量"""
        rolled_back = 0
        for detail in details:
            if detail.status != "success" or not detail.task_id:
                continue

            task = await db.get(DeployTask, detail.task_id)
            if not task or not task.backup_config:
                continue

            try:
                device = await db.get(Device, detail.device_id)
                if not device:
                    continue

                credentials = await DeviceService.get_device_credentials(device)
                from engines.netmiko_exec import NetmikoExecutor

                executor = NetmikoExecutor(
                    host=device.mgmt_ip,
                    username=credentials["username"],
                    password=credentials["password"],
                )
                await executor.connect()
                await executor.send_config_set(task.backup_config.splitlines())
                await executor.save_config()
                await executor.disconnect()

                task.status = DeployStatus.ROLLED_BACK
                task.rollback_output = "回滚成功"
                await db.commit()

                rolled_back += 1
                logger.warning(
                    "deploy_rolled_back",
                    device=device.hostname,
                    transaction_id=transaction_id,
                )
            except Exception as e:
                logger.critical(
                    "rollback_failed",
                    device_id=detail.device_id,
                    error=str(e),
                    transaction_id=transaction_id,
                )

        return rolled_back

    @staticmethod
    async def _next_version_number(db: AsyncSession, device_id: int) -> int:
        """获取设备的下一个配置版本号"""
        result = await db.execute(
            select(ConfigVersion.version_number)
            .where(ConfigVersion.device_id == device_id)
            .order_by(ConfigVersion.version_number.desc())
            .limit(1)
        )
        row = result.scalar_one_or_none()
        return (row or 0) + 1
