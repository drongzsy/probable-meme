"""配置下发服务"""
import uuid
from datetime import datetime
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from core.config import get_settings
from core.logger import get_logger
from modules.deploy.models import DeployTask, DeployStatus, ChangeLevel, ConfigTemplate, ConfigVersion, DeviceWriteLock
from modules.auth.service import AuditService
from modules.deploy.vrp_validator import VRPValidator
from modules.deploy.config_verifier import ConfigVerifier
from modules.device.models import Device, DeviceStatus, TopologyVersion
from modules.device.service import DeviceService

logger = get_logger("deploy")


class DeployService:
    @staticmethod
    async def _is_authorized_stage4_target(db: AsyncSession, device: Device | None) -> bool:
        """真实设备动作只允许用户授权的v3基线中的S-3。"""
        if not device or device.id != 39 or device.topology_id != 1 or device.mgmt_ip != "192.168.100.253":
            return False
        baseline = await db.get(TopologyVersion, 5)
        return bool(baseline and baseline.topology_id == 1 and baseline.version == 3)

    @staticmethod
    async def verify_task(db: AsyncSession, task_id: int, user: dict) -> dict:
        """4E：使用4D持久化回读完成差异、受控回滚和脱敏报告。"""
        task = await db.get(DeployTask, task_id)
        if not task or task.status != DeployStatus.DEPLOYING:
            raise ValueError("任务状态不允许验证")
        lock = await db.get(DeviceWriteLock, task.device_id)
        if not lock or lock.task_id != task.id:
            raise ValueError("当前任务没有设备写锁")
        device = await db.get(Device, task.device_id)
        if not task.result_output:
            await AuditService.log(db, user["user_id"], user.get("username", ""), "deploy", "deploy_task_verified", "deploy_task", str(task.id), {"task_id": task.id, "device_id": task.device_id, "mode": "simulated", "result": "no_readback"})
            return {"task_id": task.id, "device_id": task.device_id, "mode": "simulated", "verification": "not_performed", "result": "no_readback"}

        diff = ConfigVerifier._compare_config(task.config_content, task.result_output)
        if diff is None:
            task.verified = True
            task.status = DeployStatus.SUCCESS
            task.verify_diff = None
            db.add(ConfigVersion(
                device_id=task.device_id,
                deploy_task_id=task.id,
                version_number=await DeployService._next_version_number(db, task.device_id),
                config_snapshot=task.result_output,
                change_description="4E verified running-config",
                created_by=user["user_id"],
            ))
            await db.delete(lock)
            await db.commit()
            await AuditService.log(db, user["user_id"], user.get("username", ""), "deploy", "device_write_lock_released", "deploy_task", str(task.id), {"task_id": task.id, "device_id": task.device_id, "result": "success"})
            await AuditService.log(db, user["user_id"], user.get("username", ""), "deploy", "deploy_task_verified", "deploy_task", str(task.id), {"task_id": task.id, "device_id": task.device_id, "result": "success"})
            return {"task_id": task.id, "device_id": task.device_id, "mode": "real", "verification": "passed", "result": "success"}

        task.verified = False
        task.verify_diff = diff
        if not task.backup_config:
            task.status = DeployStatus.FAILED
            await db.commit()
            await AuditService.log(db, user["user_id"], user.get("username", ""), "deploy", "deploy_task_verified", "deploy_task", str(task.id), {"task_id": task.id, "device_id": task.device_id, "mode": "real", "result": "rollback_unavailable"}, result="failed")
            return {"task_id": task.id, "device_id": task.device_id, "mode": "real", "verification": "failed", "rollback": "unavailable"}
        if get_settings().deploy_simulate_only:
            await db.commit()
            await AuditService.log(db, user["user_id"], user.get("username", ""), "deploy", "deploy_task_verified", "deploy_task", str(task.id), {"task_id": task.id, "device_id": task.device_id, "mode": "simulated", "result": "rollback_required"}, result="failed")
            return {"task_id": task.id, "device_id": task.device_id, "mode": "simulated", "verification": "failed", "rollback": "required"}
        if not await DeployService._is_authorized_stage4_target(db, device):
            raise ValueError("设备不在受控回滚白名单")
        credentials = await DeviceService.get_device_credentials(device)
        from engines.netmiko_exec import NetmikoExecutor
        executor = NetmikoExecutor(device.mgmt_ip, credentials["username"], credentials["password"], timeout=get_settings().ssh_connect_timeout)
        try:
            await executor.connect()
            await executor.send_config_set(task.backup_config.splitlines())
            await executor.save_config()
            task.rollback_output = "rollback_completed"
            task.status = DeployStatus.ROLLED_BACK
            await db.delete(lock)
            await db.commit()
            await AuditService.log(db, user["user_id"], user.get("username", ""), "deploy", "device_write_lock_released", "deploy_task", str(task.id), {"task_id": task.id, "device_id": task.device_id, "result": "rolled_back"})
            result = "rolled_back"
        except Exception as exc:
            task.status = DeployStatus.FAILED
            task.error_message = type(exc).__name__
            await db.delete(lock)
            await db.commit()
            await AuditService.log(db, user["user_id"], user.get("username", ""), "deploy", "device_write_lock_released", "deploy_task", str(task.id), {"task_id": task.id, "device_id": task.device_id, "result": "rollback_failed"}, result="failed")
            result = "rollback_failed"
        finally:
            try:
                await executor.disconnect()
            except Exception:
                pass
        await AuditService.log(db, user["user_id"], user.get("username", ""), "deploy", "deploy_task_rollback", "deploy_task", str(task.id), {"task_id": task.id, "device_id": task.device_id, "result": result}, result="failed" if result == "rollback_failed" else "success")
        return {"task_id": task.id, "device_id": task.device_id, "mode": "real", "verification": "failed", "rollback": result}

    @staticmethod
    async def confirm_task(db: AsyncSession, task_id: int, user: dict, risk_confirm: bool) -> DeployTask:
        task = await db.get(DeployTask, task_id)
        if not task:
            raise ValueError("任务不存在")
        if task.status != DeployStatus.AWAITING_CONFIRMATION:
            raise ValueError("任务不处于待确认状态")
        if task.operator_id != user["user_id"] and user.get("role") != "admin":
            raise PermissionError("无权确认此任务")
        device = await db.get(Device, task.device_id)
        report = VRPValidator().assess(task.config_content, device.model or "unknown")
        requires_risk_confirm = report["requires_confirmation"] or task.change_level == ChangeLevel.HIGH_RISK
        if task.confirmed_at is None:
            task.confirmed_by = user["user_id"]
            task.confirmed_at = datetime.utcnow()
            await AuditService.log(db, user["user_id"], user.get("username", ""), "deploy", "deploy_task_confirmed", "deploy_task", str(task.id), {"task_id": task.id, "device_id": task.device_id, "risk_level": "risk" if requires_risk_confirm else "safe", "result": "confirmed"})
            if requires_risk_confirm:
                return task
        if requires_risk_confirm:
            if not risk_confirm:
                raise ValueError("高风险任务需要二次确认")
            task.risk_confirmed_by = user["user_id"]
            task.risk_confirmed_at = datetime.utcnow()
        device_id = task.device_id
        db.add(DeviceWriteLock(device_id=device_id, task_id=task.id))
        task.status = DeployStatus.CONFIRMED
        try:
            await db.commit()
        except IntegrityError:
            await db.rollback()
            from core.exceptions import DeviceLockError
            raise DeviceLockError(str(device_id))
        return task

    @staticmethod
    async def execute_task(db: AsyncSession, task_id: int, user: dict) -> dict:
        """执行4C已确认且持锁的任务；默认模拟，真实路径仅mock测试。"""
        task = await db.get(DeployTask, task_id)
        if not task or task.status != DeployStatus.CONFIRMED:
            raise ValueError("任务状态不允许执行")
        lock = await db.get(DeviceWriteLock, task.device_id)
        if not lock or lock.task_id != task.id:
            raise ValueError("当前任务没有设备写锁")

        settings = get_settings()
        if settings.deploy_simulate_only:
            result = {
                "task_id": task.id, "device_id": task.device_id, "mode": "simulated",
                "steps": ["validate confirmed task", "would send config", "would read running-config"],
            }
            task.status = DeployStatus.DEPLOYING
            await AuditService.log(
                db, user["user_id"], user.get("username", ""), "deploy",
                "deploy_task_executed", "deploy_task", str(task.id),
                {"task_id": task.id, "device_id": task.device_id, "mode": "simulated", "result": "simulated"},
            )
            await db.commit()
            return result

        # 真实路径只在服务端显式关闭模拟开关后可达；测试始终使用mock执行器。
        device = await db.get(Device, task.device_id)
        if not await DeployService._is_authorized_stage4_target(db, device):
            raise ValueError("设备不在受控执行白名单")
        credentials = await DeviceService.get_device_credentials(device)
        from engines.netmiko_exec import NetmikoExecutor
        executor = NetmikoExecutor(
            device.mgmt_ip, credentials["username"], credentials["password"],
            timeout=settings.ssh_connect_timeout,
        )
        try:
            await executor.connect()
            task.backup_config = await executor.send_command("display current-configuration")
            await executor.send_config_set(task.config_content.splitlines())
            await executor.save_config()
            task.result_output = await executor.send_command("display current-configuration")
            result = {
                "task_id": task.id, "device_id": task.device_id, "mode": "real",
                "steps": ["config sent", "running-config read"],
            }
            audit_result = "executed"
        except Exception as exc:
            result = {
                "task_id": task.id, "device_id": task.device_id, "mode": "real",
                "error_category": type(exc).__name__,
            }
            audit_result = "error"
        finally:
            try:
                await executor.disconnect()
            except Exception:
                pass
        task.status = DeployStatus.DEPLOYING
        await AuditService.log(
            db, user["user_id"], user.get("username", ""), "deploy",
            "deploy_task_executed", "deploy_task", str(task.id),
            {"task_id": task.id, "device_id": task.device_id, "mode": "real", "result": audit_result},
            result=audit_result,
        )
        await db.commit()
        return result

    @staticmethod
    async def create_pending_tasks(db: AsyncSession, device_ids: list, config_content: str, template_id: int = None, change_level: ChangeLevel = ChangeLevel.DAILY, engine: str = "netmiko", operator_id: int = None) -> dict:
        """创建待人工确认的任务；阶段4C不连接或操作设备。"""
        devices = []
        for dev_id in device_ids:
            device = await db.get(Device, dev_id)
            if not device:
                raise ValueError(f"设备不存在: {dev_id}")
            if device.status != DeviceStatus.ONLINE:
                raise ValueError(f"设备 {device.hostname} 状态为 {device.status.value}，不允许下发")
            devices.append(device)

        transaction_id = str(uuid.uuid4())[:12]
        results = {"transaction_id": transaction_id, "total": len(devices), "success": 0, "failed": 0, "rolled_back": 0, "details": []}
        validator = VRPValidator()
        for device in devices:
            report = validator.assess(config_content, device.model or "unknown")
            if not report["valid"]:
                raise ValueError(f"设备 {device.hostname} 配置被阻断: {report['errors']}")
            task = DeployTask(
                transaction_id=transaction_id, device_id=device.id, config_content=config_content,
                template_id=template_id, status=DeployStatus.AWAITING_CONFIRMATION,
                engine=engine, change_level=change_level, operator_id=operator_id,
            )
            db.add(task)
            await db.flush()
            results["details"].append({"device_id": device.id, "hostname": device.hostname, "status": task.status.value, "task_id": task.id, "risk_level": next((d["risk_level"] for d in report["details"] if d["risk_level"] != "safe"), "safe")})
        await db.commit()
        return results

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
        # 获取设备列表
        devices = []
        for dev_id in device_ids:
            device = await db.get(Device, dev_id)
            if not device:
                raise ValueError(f"设备不存在: {dev_id}")
            if device.status != DeviceStatus.ONLINE:
                raise ValueError(f"设备 {device.hostname} 状态为 {device.status.value}，不允许下发")
            devices.append(device)

        # 阶段4A：所有下发路径在人工确认功能完成前仅允许 safe 配置。
        validator = VRPValidator()
        for device in devices:
            report = validator.assess(config_content, device.model or "unknown")
            if not report["deploy_allowed"]:
                reason = "需要人工确认" if report["requires_confirmation"] else "命令被阻断"
                raise ValueError(f"设备 {device.hostname} 配置{reason}: {report['errors']}")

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
