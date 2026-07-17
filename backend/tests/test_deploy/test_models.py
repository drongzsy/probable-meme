"""配置下发模型测试"""
import pytest
from modules.deploy.models import DeployStatus, ChangeLevel, DeviceWriteLock


class TestDeployStatus:
    def test_enum_values(self):
        assert DeployStatus.PENDING.value == "pending"
        assert DeployStatus.VALIDATING.value == "validating"
        assert DeployStatus.DEPLOYING.value == "deploying"
        assert DeployStatus.VERIFYING.value == "verifying"
        assert DeployStatus.SUCCESS.value == "success"
        assert DeployStatus.FAILED.value == "failed"
        assert DeployStatus.ROLLED_BACK.value == "rolled_back"
        assert DeployStatus.CANCELLED.value == "cancelled"

    def test_enum_count(self):
        assert len(DeployStatus) == 10

    def test_confirmation_status_values(self):
        assert DeployStatus.AWAITING_CONFIRMATION.value == "awaiting_confirmation"
        assert DeployStatus.CONFIRMED.value == "confirmed"

    def test_device_write_lock_has_only_phase4c_columns(self):
        names = set(DeviceWriteLock.__table__.columns.keys())
        assert names == {"device_id", "task_id", "created_at"}


class TestChangeLevel:
    def test_enum_values(self):
        assert ChangeLevel.EMERGENCY.value == "emergency"
        assert ChangeLevel.DAILY.value == "daily"
        assert ChangeLevel.HIGH_RISK.value == "high_risk"

    def test_enum_count(self):
        assert len(ChangeLevel) == 3
