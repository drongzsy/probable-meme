"""MetricAggregator聚合与清理测试"""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime
# Ensure all ORM relationships resolve for mapper initialization
from modules.auth.models import User  # noqa: F401
from modules.deploy.models import ConfigVersion, DeployTask  # noqa: F401


@pytest.fixture
def mock_db():
    db = AsyncMock()
    db.add = MagicMock()
    db.commit = AsyncMock()
    return db


@pytest.fixture
def aggregator(mock_db):
    with patch("modules.monitor.service.get_settings") as mock_settings:
        settings = MagicMock()
        settings.monitor_retention_days = 30
        mock_settings.return_value = settings
        from modules.monitor.service import MetricAggregator
        return MetricAggregator(mock_db)


class TestAggregateHourly:
    @pytest.mark.asyncio
    @patch("modules.monitor.service.MetricAggregated")
    async def test_aggregate_hourly_creates_records(self, MockAgg, aggregator, mock_db):
        row = MagicMock()
        row.device_id = 1
        row.metric_type = "cpu_usage"
        row.min_v = 40.0
        row.max_v = 80.0
        row.avg_v = 60.0
        row.cnt = 10

        mock_result = MagicMock()
        mock_result.all.return_value = [row]
        mock_db.execute.return_value = mock_result

        target = datetime(2026, 6, 15, 10, 0, 0)
        count = await aggregator.aggregate_hourly(target)

        assert count == 1
        mock_db.add.assert_called_once()
        MockAgg.assert_called_once()
        call_kwargs = MockAgg.call_args[1]
        assert call_kwargs["device_id"] == 1
        assert call_kwargs["agg_level"].value == "hourly"
        assert call_kwargs["min_value"] == 40.0
        assert call_kwargs["max_value"] == 80.0
        assert call_kwargs["avg_value"] == 60.0
        assert call_kwargs["sample_count"] == 10

    @pytest.mark.asyncio
    async def test_aggregate_hourly_no_data(self, aggregator, mock_db):
        mock_result = MagicMock()
        mock_result.all.return_value = []
        mock_db.execute.return_value = mock_result

        count = await aggregator.aggregate_hourly(datetime(2026, 6, 15, 10, 0, 0))
        assert count == 0
        mock_db.commit.assert_not_called()

    @pytest.mark.asyncio
    @patch("modules.monitor.service.MetricAggregated")
    async def test_aggregate_hourly_multiple_devices(self, MockAgg, aggregator, mock_db):
        rows = []
        for dev_id in [1, 2, 3]:
            row = MagicMock()
            row.device_id = dev_id
            row.metric_type = "cpu_usage"
            row.min_v = 30.0
            row.max_v = 70.0
            row.avg_v = 50.0
            row.cnt = 5
            rows.append(row)

        mock_result = MagicMock()
        mock_result.all.return_value = rows
        mock_db.execute.return_value = mock_result

        count = await aggregator.aggregate_hourly(datetime(2026, 6, 15, 10, 0, 0))
        assert count == 3
        assert mock_db.add.call_count == 3
        assert MockAgg.call_count == 3


class TestAggregateDaily:
    @pytest.mark.asyncio
    @patch("modules.monitor.service.select")
    async def test_aggregate_daily_creates_records(self, mock_select, aggregator, mock_db):
        row = MagicMock()
        row.device_id = 1
        row.metric_type = "cpu_usage"
        row.min_v = 20.0
        row.max_v = 90.0
        row.avg_v = 55.0
        row.cnt = 24

        mock_result = MagicMock()
        mock_result.all.return_value = [row]
        mock_db.execute.return_value = mock_result

        target = datetime(2026, 6, 15, 0, 0, 0)
        count = await aggregator.aggregate_daily(target)

        assert count == 1
        mock_db.add.assert_called_once()
        added = mock_db.add.call_args[0][0]
        assert added.agg_level.value == "daily"

    @pytest.mark.asyncio
    async def test_aggregate_daily_no_hourly_data(self, aggregator, mock_db):
        mock_result = MagicMock()
        mock_result.all.return_value = []
        mock_db.execute.return_value = mock_result

        count = await aggregator.aggregate_daily(datetime(2026, 6, 15, 0, 0, 0))
        assert count == 0


class TestCleanupOldRecords:
    @pytest.mark.asyncio
    async def test_cleanup_deletes_old_records(self, aggregator, mock_db):
        raw_result = MagicMock()
        raw_result.rowcount = 150
        agg_result = MagicMock()
        agg_result.rowcount = 30

        mock_db.execute.side_effect = [raw_result, agg_result]

        result = await aggregator.cleanup_old_records()

        assert result["raw_deleted"] == 150
        assert result["agg_deleted"] == 30
        assert mock_db.commit.call_count == 1

    @pytest.mark.asyncio
    async def test_cleanup_no_old_records(self, aggregator, mock_db):
        raw_result = MagicMock()
        raw_result.rowcount = 0
        agg_result = MagicMock()
        agg_result.rowcount = 0

        mock_db.execute.side_effect = [raw_result, agg_result]

        result = await aggregator.cleanup_old_records()

        assert result["raw_deleted"] == 0
        assert result["agg_deleted"] == 0
