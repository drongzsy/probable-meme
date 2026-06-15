"""配置下发服务"""
import uuid
from datetime import datetime
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from core.config import get_settings
from core.logger import get_logger
from core.retry_engine import RetryEngine
from modules.deploy.models import DeployTask, DeployStatus, ChangeLevel, ConfigTemplate, ConfigVersion
from modules.deploy.vrp_validator import VRPValidator
from modules.device.models import Device, DeviceStatus
from modules.device.service import DeviceService

logger = get_logger("deploy")


class DeployService:
    @staticmethod
    async def _next_version_number(db: AsyncSession, device_id: int) -> int:
        """获取设备下一个配置版本号"""
        result = await db.execute(
            select(ConfigVersion.version_number)
            .where(ConfigVersion.device_id == device_id)
            .order_by(ConfigVersion.version_number.desc())
            .limit(1)
        )
        last = result.scalar_one_or_none()
        return (last or 0) + 1

    @staticmethod
    async def create_deploy_task(db: AsyncSession, device_ids: list, config_content: str, template_id: int = None, change_level: ChangeLevel = ChangeLevel.DAILY, engine: str = "netmiko", operator_id: int = None) -> dict:
        """创建配置下发任务"""
        # 高危命令拦截
        high_risk = VRPValidator.check_high_risk_commands(config_content)
        if high_risk and change_level != ChangeLevel.EMERGENCY:
            raise ValueError(f"检测到高危命令: {high_risk}，仅紧急变更允许执行")

        # 获取设备列表
        devices = []
        for dev_id in device_ids:
            device = await db.get(Device, dev_id)
            if not device:
                raise ValueError(f"设备不存在: {dev_id}")
            if device.status != DeviceStatus.ONLINE:
                raise ValueError(f"设备 {device.hostname} 状态为 {device.status.value}，不允许下发")
            devices.append(device)

        # VRP四层校验
        validator = VRPValidator()
        for device in devices:
            results = validator.validate(config_content, device.model or "unknown")
            failures = [r for r in results if not r["passed"]]
            if failures:
                raise ValueError(f"设备 {device.hostname} VRP校验失败: {failures}")

        # 创建事务
        transaction_id = str(uuid.uuid4())[:12]
        results = {"transaction_id": transaction_id, "total": len(devices), "success": 0, "failed": 0, "rolled_back": 0, "details": []}

        for device in devices:
            # 备份当前配置
            backup = await DeployService._backup_config(device)

            # 创建任务记录
            task = DeployTask(
                transaction_id=transaction_id, device_id=device.id,
                config_content=config_content, template_id=template_id,
                config_watermark=f"# [SIM-ENV] Deployed by Simulation Workstation, TX:{transaction_id}",
                status=DeployStatus.DEPLOYING, engine=engine, change_level=change_level,
                backup_config=backup, operator_id=operator_id, started_at=datetime.utcnow()
            )
            db.add(task)
            await db.commit()

            try:
                # 执行下发
                settings = get_settings()
                retry = RetryEngine(max_retries=3, backoff_base=1.0)
                credentials = await DeviceService.get_device_credentials(device)

                if engine == "netmiko":
                    from engines.netmiko_exec import NetmikoExecutor
                    executor = NetmikoExecutor(host=device.mgmt_ip, username=credentials["username"], password=credentials["password"], timeout=settings.ssh_connect_timeout)
                    await executor.connect()
                    output = await executor.send_config_set(config_content.splitlines())
                    await executor.save_config()
                    await executor.disconnect()
                else:
                    raise ValueError(f"不支持的引擎: {engine}")

                task.status = DeployStatus.SUCCESS
                task.result_output = output
                task.completed_at = datetime.utcnow()
                await db.commit()

                results["success"] += 1
                results["details"].append({"device_id": device.id, "hostname": device.hostname, "status": "success", "task_id": task.id})

                # 记录配置版本（递增版本号）
                version_number = await DeployService._next_version_number(db, device.id)
                version = ConfigVersion(device_id=device.id, deploy_task_id=task.id, version_number=version_number, config_snapshot=config_content, change_description=f"批量下发 TX:{transaction_id}", created_by=operator_id)
                db.add(version)
                await db.commit()

                logger.info("deploy_success", device=device.hostname, ip=device.mgmt_ip, transaction_id=transaction_id)

            except Exception as e:
                task.status = DeployStatus.FAILED
                task.error_message = str(e)
                task.completed_at = datetime.utcnow()
                await db.commit()

                results["failed"] += 1
                results["details"].append({"device_id": device.id, "hostname": device.hostname, "status": "failed", "error": str(e), "task_id": task.id})

                logger.error("deploy_failed", device=device.hostname, error=str(e))

                # 回滚已成功的设备
                if results["success"] > 0:
                    await DeployService._rollback_batch(db, results["details"], transaction_id)
                    results["rolled_back"] = results["success"]
                    results["success"] = 0
                    break

        return results

    @staticmethod
    async def _backup_config(device: Device) -> str:
        """备份设备当前配置"""
        try:
            credentials = await DeviceService.get_device_credentials(device)
            settings = get_settings()
            from engines.netmiko_exec import NetmikoExecutor
            executor = NetmikoExecutor(host=device.mgmt_ip, username=credentials["username"], password=credentials["password"], timeout=settings.ssh_connect_timeout)
            await executor.connect()
            config = await executor.send_command("display current-configuration")
            await executor.disconnect()
            return config
        except Exception as e:
            logger.warning("backup_failed", device=device.hostname, error=str(e))
            return ""

    @staticmethod
    async def _rollback_batch(db: AsyncSession, details: list, transaction_id: str):
        """回滚已成功的设备"""
        for detail in details:
            if detail["status"] == "success":
                task = await db.get(DeployTask, detail["task_id"])
                if task and task.backup_config:
                    try:
                        device = await db.get(Device, detail["device_id"])
                        credentials = await DeviceService.get_device_credentials(device)
                        from engines.netmiko_exec import NetmikoExecutor
                        executor = NetmikoExecutor(host=device.mgmt_ip, username=credentials["username"], password=credentials["password"])
                        await executor.connect()
                        await executor.send_config_set(task.backup_config.splitlines())
                        await executor.save_config()
                        await executor.disconnect()
                        task.status = DeployStatus.ROLLED_BACK
                        await db.commit()
                        logger.warning("deploy_rolled_back", device=device.hostname)
                    except Exception as e:
                        logger.critical("rollback_failed", device_id=detail["device_id"], error=str(e))
