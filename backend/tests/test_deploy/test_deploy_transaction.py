"""事务管理器测试 - SELECT FOR UPDATE行锁 + 分批下发 + 回滚"""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from sqlalchemy.ext.asyncio import AsyncSession
from dataclasses import dataclass

from modules.deploy.deploy_transaction import (
    DeployTransactionManager,
    DeviceDeployResult,
    TransactionState,
)
from modules.deploy.models import DeployStatus, ChangeLevel
from modules.device.models import DeviceStatus


@dataclass
class FakeDevice:
    id: int
    hostname: str
    mgmt_ip: str
    status: DeviceStatus
    model: str = "NE40E"


class TestDeviceDeployResult:
    """DeviceDeployResult数据类测试"""

    def test_success_result(self):
        result = DeviceDeployResult(
            device_id=1, hostname="R1", status="success", task_id=10
        )
        assert result.device_id == 1
        assert result.status == "success"
        assert result.error is None

    def test_failed_result(self):
        result = DeviceDeployResult(
            device_id=2, hostname="R2", status="failed", error="连接超时"
        )
        assert result.status == "failed"
        assert result.error == "连接超时"

    def test_frozen(self):
        result = DeviceDeployResult(
            device_id=1, hostname="R1", status="success"
        )
        with pytest.raises(AttributeError):
            result.device_id = 2


class TestTransactionState:
    """TransactionState数据类测试"""

    def test_initial_state(self):
        state = TransactionState(transaction_id="abc123", total=5)
        assert state.success == 0
        assert state.failed == 0
        assert state.rolled_back == 0
        assert state.details == []
        assert state.completed_at is None

    def test_mutable_details(self):
        state = TransactionState(transaction_id="abc123", total=2)
        detail = DeviceDeployResult(
            device_id=1, hostname="R1", status="success"
        )
        state.details.append(detail)
        assert len(state.details) == 1


class TestAcquireDeviceLocks:
    """SELECT FOR UPDATE行锁测试"""

    @pytest.mark.asyncio
    async def test_acquire_locks_success(self):
        db = AsyncMock(spec=AsyncSession)
        devices = [FakeDevice(id=1, hostname="R1", mgmt_ip="10.0.0.1", status=DeviceStatus.ONLINE)]

        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = devices
        db.execute = AsyncMock(return_value=mock_result)

        result = await DeployTransactionManager.acquire_device_locks(db, [1])
        assert len(result) == 1
        assert result[0].id == 1
        db.execute.assert_called_once()

    @pytest.mark.asyncio
    async def test_acquire_locks_device_not_found(self):
        db = AsyncMock(spec=AsyncSession)
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = []
        db.execute = AsyncMock(return_value=mock_result)

        with pytest.raises(ValueError, match="设备不存在"):
            await DeployTransactionManager.acquire_device_locks(db, [999])

    @pytest.mark.asyncio
    async def test_acquire_locks_device_offline(self):
        db = AsyncMock(spec=AsyncSession)
        devices = [FakeDevice(id=1, hostname="R1", mgmt_ip="10.0.0.1", status=DeviceStatus.OFFLINE)]

        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = devices
        db.execute = AsyncMock(return_value=mock_result)

        with pytest.raises(ValueError, match="状态为"):
            await DeployTransactionManager.acquire_device_locks(db, [1])

    @pytest.mark.asyncio
    async def test_acquire_locks_empty_list(self):
        db = AsyncMock(spec=AsyncSession)
        result = await DeployTransactionManager.acquire_device_locks(db, [])
        assert result == []


class TestValidatePreconditions:
    """前置校验测试"""

    @pytest.mark.asyncio
    async def test_validate_passes(self):
        config = "sysname Router01"
        devices = [FakeDevice(id=1, hostname="R1", mgmt_ip="10.0.0.1", status=DeviceStatus.ONLINE)]
        await DeployTransactionManager.validate_preconditions(
            config, devices, ChangeLevel.DAILY
        )

    @pytest.mark.asyncio
    async def test_validate_high_risk_blocks_daily(self):
        config = "reset ip routing-table"
        devices = [FakeDevice(id=1, hostname="R1", mgmt_ip="10.0.0.1", status=DeviceStatus.ONLINE)]
        with pytest.raises(ValueError, match="高危命令"):
            await DeployTransactionManager.validate_preconditions(
                config, devices, ChangeLevel.DAILY
            )

    @pytest.mark.asyncio
    async def test_validate_high_risk_allows_emergency(self):
        config = "reset ip routing-table"
        devices = [FakeDevice(id=1, hostname="R1", mgmt_ip="10.0.0.1", status=DeviceStatus.ONLINE)]
        try:
            await DeployTransactionManager.validate_preconditions(
                config, devices, ChangeLevel.EMERGENCY
            )
        except ValueError as e:
            assert "高危命令" not in str(e)


class TestNextVersionNumber:
    """版本号递增测试"""

    @pytest.mark.asyncio
    async def test_next_version_first(self):
        db = AsyncMock(spec=AsyncSession)
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        db.execute = AsyncMock(return_value=mock_result)

        result = await DeployTransactionManager._next_version_number(db, 1)
        assert result == 1

    @pytest.mark.asyncio
    async def test_next_version_increment(self):
        db = AsyncMock(spec=AsyncSession)
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = 5
        db.execute = AsyncMock(return_value=mock_result)

        result = await DeployTransactionManager._next_version_number(db, 1)
        assert result == 6


class TestConfigVerifierIntegration:
    """事务管理器与配置验证器集成测试"""

    def test_verify_uses_config_verifier(self):
        from modules.deploy.config_verifier import ConfigVerifier
        config = "sysname R1\ninterface GigabitEthernet0/0/1"
        result = ConfigVerifier._compare_config(config, config)
        assert result is None

    def test_verify_detects_diff(self):
        from modules.deploy.config_verifier import ConfigVerifier
        expected = "sysname R1\ninterface GigabitEthernet0/0/1"
        actual = "sysname R1"
        result = ConfigVerifier._compare_config(expected, actual)
        assert result is not None
        assert "缺失" in result
