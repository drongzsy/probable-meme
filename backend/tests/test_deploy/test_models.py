"""配置下发模型测试"""
import pytest
from modules.deploy.models import DeployStatus, ChangeLevel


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
        assert len(DeployStatus) == 8


class TestChangeLevel:
    def test_enum_values(self):
        assert ChangeLevel.EMERGENCY.value == "emergency"
        assert ChangeLevel.DAILY.value == "daily"
        assert ChangeLevel.HIGH_RISK.value == "high_risk"

    def test_enum_count(self):
        assert len(ChangeLevel) == 3
