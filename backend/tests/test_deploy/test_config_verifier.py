"""配置双写验证引擎测试"""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from sqlalchemy.ext.asyncio import AsyncSession

from modules.deploy.config_verifier import ConfigVerifier, VerifyResult
from modules.deploy.models import DeployTask, DeployStatus
from modules.device.models import Device, DeviceStatus


class TestVerifyResult:
    """VerifyResult数据类测试"""

    def test_success(self):
        result = VerifyResult(
            device_id=1, hostname="R1", task_id=10, verified=True
        )
        assert result.verified is True
        assert result.diff is None

    def test_failure_with_diff(self):
        result = VerifyResult(
            device_id=1,
            hostname="R1",
            task_id=10,
            verified=False,
            diff="缺失配置行: ['interface GigabitEthernet0/0/1']",
        )
        assert result.verified is False
        assert result.diff is not None

    def test_error(self):
        result = VerifyResult(
            device_id=1,
            hostname="R1",
            task_id=10,
            verified=False,
            error="SSH连接失败",
        )
        assert result.error == "SSH连接失败"


class TestNormalizeConfig:
    """配置标准化测试"""

    def test_basic_normalize(self):
        config = "sysname R1\ninterface GigabitEthernet0/0/1"
        result = ConfigVerifier._normalize_config(config)
        assert "sysname r1" in result
        assert "interface gigabitethernet0/0/1" in result

    def test_skip_comments(self):
        config = "# comment line\n! another comment\nsysname R1"
        result = ConfigVerifier._normalize_config(config)
        assert len(result) == 1
        assert "sysname r1" in result

    def test_skip_empty_lines(self):
        config = "sysname R1\n\n\ninterface GigabitEthernet0/0/1"
        result = ConfigVerifier._normalize_config(config)
        assert len(result) == 2

    def test_skip_watermark(self):
        config = "# [SIM-ENV] Deployed by Simulation Workstation\nsysname R1"
        result = ConfigVerifier._normalize_config(config)
        assert len(result) == 1

    def test_skip_standalone_hash(self):
        config = "#\nsysname R1\n!"
        result = ConfigVerifier._normalize_config(config)
        assert len(result) == 1

    def test_empty_config(self):
        result = ConfigVerifier._normalize_config("")
        assert len(result) == 0

    def test_whitespace_normalization(self):
        config = "  sysname  R1  \n  interface  Gi0/0/1  "
        result = ConfigVerifier._normalize_config(config)
        assert "sysname r1" in result
        assert "interface gi0/0/1" in result


class TestCompareConfig:
    """配置对比测试"""

    def test_identical(self):
        config = "sysname R1\ninterface GigabitEthernet0/0/1"
        result = ConfigVerifier._compare_config(config, config)
        assert result is None

    def test_missing_lines(self):
        expected = "sysname R1\ninterface GigabitEthernet0/0/1"
        actual = "sysname R1"
        result = ConfigVerifier._compare_config(expected, actual)
        assert result is not None
        assert "缺失" in result

    def test_extra_lines(self):
        expected = "sysname R1"
        actual = "sysname R1\nundo interface GigabitEthernet0/0/1"
        result = ConfigVerifier._compare_config(expected, actual)
        assert result is not None
        assert "多余" in result

    def test_both_missing_and_extra(self):
        expected = "sysname R1\ninterface GigabitEthernet0/0/1"
        actual = "sysname R2\ninterface GigabitEthernet0/0/2"
        result = ConfigVerifier._compare_config(expected, actual)
        assert result is not None
        assert "缺失" in result
        assert "多余" in result

    def test_case_insensitive_compare(self):
        expected = "SYSNAME R1"
        actual = "sysname r1"
        result = ConfigVerifier._compare_config(expected, actual)
        assert result is None


class TestVerifyDeploy:
    """verify_deploy集成测试（mock SSH）"""

    @pytest.mark.asyncio
    async def test_verify_task_not_found(self):
        db = AsyncMock(spec=AsyncSession)
        db.get = AsyncMock(return_value=None)

        with pytest.raises(ValueError, match="任务不存在"):
            await ConfigVerifier.verify_deploy(db, 999)

    @pytest.mark.asyncio
    async def test_verify_task_not_success(self):
        db = AsyncMock(spec=AsyncSession)
        task = MagicMock(spec=DeployTask)
        task.status = DeployStatus.DEPLOYING
        db.get = AsyncMock(return_value=task)

        with pytest.raises(ValueError, match="状态为"):
            await ConfigVerifier.verify_deploy(db, 1)

    @pytest.mark.asyncio
    async def test_verify_success(self):
        db = AsyncMock(spec=AsyncSession)
        task = MagicMock(spec=DeployTask)
        task.status = DeployStatus.SUCCESS
        task.config_content = "sysname R1"
        task.device_id = 1
        task.id = 10

        device = MagicMock(spec=Device)
        device.id = 1
        device.hostname = "R1"
        device.mgmt_ip = "10.0.0.1"

        def get_side_effect(model, id_val):
            if model == DeployTask:
                return task
            if model == Device:
                return device
            return None

        db.get = AsyncMock(side_effect=get_side_effect)

        mock_exec = AsyncMock()
        mock_exec.send_command = AsyncMock(return_value="sysname R1")
        mock_exec.disconnect = AsyncMock()

        with patch("modules.deploy.config_verifier.DeviceService") as mock_svc, \
             patch("modules.deploy.config_verifier.get_settings") as mock_settings, \
             patch("engines.netmiko_exec.NetmikoExecutor") as mock_exec_cls:
            mock_svc.get_device_credentials = AsyncMock(
                return_value={"username": "admin", "password": "pass"}
            )
            mock_settings.return_value = MagicMock(ssh_command_timeout=30)
            mock_exec_cls.return_value = mock_exec

            result = await ConfigVerifier.verify_deploy(db, 10)

            assert result.verified is True
            assert result.diff is None
            assert task.verified is True
