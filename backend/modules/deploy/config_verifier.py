"""配置双写验证引擎 - 下发后SSH回读对比"""
from dataclasses import dataclass
from sqlalchemy.ext.asyncio import AsyncSession
from core.logger import get_logger
from core.config import get_settings
from modules.deploy.models import DeployTask, DeployStatus
from modules.device.models import Device
from modules.device.service import DeviceService

logger = get_logger("deploy.verifier")


@dataclass(frozen=True)
class VerifyResult:
    device_id: int
    hostname: str
    task_id: int
    verified: bool
    diff: str | None = None
    error: str | None = None


class ConfigVerifier:
    """配置双写验证引擎

    流程:
    1. 下发后通过SSH回读设备当前配置
    2. 逐行对比下发内容与回读内容
    3. 标记验证结果到 DeployTask.verified / verify_diff
    """

    @staticmethod
    async def verify_deploy(
        db: AsyncSession, task_id: int
    ) -> VerifyResult:
        """验证单个下发任务的配置一致性"""
        task = await db.get(DeployTask, task_id)
        if not task:
            raise ValueError(f"任务不存在: {task_id}")

        if task.status != DeployStatus.SUCCESS:
            raise ValueError(
                f"任务 {task_id} 状态为 {task.status.value}，无法验证"
            )

        device = await db.get(Device, task.device_id)
        if not device:
            raise ValueError(f"设备不存在: {task.device_id}")

        try:
            credentials = await DeviceService.get_device_credentials(device)
            settings = get_settings()
            from engines.netmiko_exec import NetmikoExecutor

            executor = NetmikoExecutor(
                host=device.mgmt_ip,
                username=credentials["username"],
                password=credentials["password"],
                timeout=settings.ssh_command_timeout,
            )
            await executor.connect()
            actual_config = await executor.send_command(
                "display current-configuration"
            )
            await executor.disconnect()

            # 对比配置
            diff = ConfigVerifier._compare_config(
                task.config_content, actual_config
            )
            verified = diff is None

            # 更新任务验证状态
            task.verified = verified
            task.verify_diff = diff
            await db.commit()

            result = VerifyResult(
                device_id=device.id,
                hostname=device.hostname,
                task_id=task.id,
                verified=verified,
                diff=diff,
            )

            if verified:
                logger.info(
                    "verify_passed",
                    device=device.hostname,
                    task_id=task_id,
                )
            else:
                logger.warning(
                    "verify_failed",
                    device=device.hostname,
                    task_id=task_id,
                    diff=diff[:200] if diff else "",
                )

            return result

        except Exception as e:
            task.verified = False
            task.verify_diff = f"验证异常: {e}"
            await db.commit()

            logger.error(
                "verify_error",
                device=device.hostname,
                task_id=task_id,
                error=str(e),
            )

            return VerifyResult(
                device_id=device.id,
                hostname=device.hostname,
                task_id=task.id,
                verified=False,
                error=str(e),
            )

    @staticmethod
    async def verify_batch(
        db: AsyncSession, task_ids: list[int]
    ) -> list[VerifyResult]:
        """批量验证多个下发任务"""
        results = []
        for task_id in task_ids:
            result = await ConfigVerifier.verify_deploy(db, task_id)
            results.append(result)
        return results

    @staticmethod
    def _compare_config(
        expected: str, actual: str
    ) -> str | None:
        """对比期望配置与实际配置

        Returns:
            None 表示一致，否则返回差异描述
        """
        expected_lines = ConfigVerifier._normalize_config(expected)
        actual_lines = ConfigVerifier._normalize_config(actual)

        # 逐行对比
        missing = set(expected_lines) - set(actual_lines)
        extra = set(actual_lines) - set(expected_lines)

        if not missing and not extra:
            return None

        diff_parts = []
        if missing:
            diff_parts.append(f"缺失配置行: {sorted(missing)}")
        if extra:
            diff_parts.append(f"多余配置行: {sorted(extra)}")

        return "; ".join(diff_parts)

    @staticmethod
    def _normalize_config(config_text: str) -> set[str]:
        """标准化配置文本：去注释、去空行、去首尾空白、小写"""
        lines = set()
        for line in config_text.splitlines():
            stripped = line.strip()
            # 跳过空行和注释
            if not stripped or stripped.startswith("#") or stripped.startswith("!"):
                continue
            # 跳过水印行
            if "[SIM-ENV]" in stripped:
                continue
            # 跳过华为配置文件头尾标记
            if stripped in ("#", "!"):
                continue
            # 合并内部多余空白
            normalized = " ".join(stripped.split()).lower()
            lines.add(normalized)
        return lines
