"""首页运维指挥中心聚合接口测试。"""
from datetime import datetime, timezone

import pytest
from sqlalchemy import update

from core.security import create_access_token
from modules.auth.models import AuditLog, User, UserRole
from modules.deploy.models import ChangeLevel, DeployStatus, DeployTask
from modules.device.models import (
    Device,
    DeviceStatus,
    DeviceType,
    DeviceVendor,
    Topology,
    TopologyLink,
    TopologyType,
)
from modules.monitor.models import Alarm, AlarmStatus
from modules.system.models import BackgroundTask, SystemConfig, TaskStatus
from modules.dashboard.service import DashboardService


@pytest.mark.asyncio
async def test_dashboard_requires_authentication(client):
    response = await client.get("/api/v1/dashboard/summary")

    assert response.status_code in (401, 403)


@pytest.mark.asyncio
async def test_dashboard_summary_aggregates_operational_state(
    client, test_session_factory
):
    now = datetime.now(timezone.utc)
    async with test_session_factory() as db:
        await db.execute(update(Topology).values(status="inactive"))
        user = User(
            username="dashboard-admin",
            hashed_password="not-used-by-dashboard-tests",
            display_name="Dashboard Admin",
            role=UserRole.ADMIN,
        )
        db.add(user)
        await db.flush()

        topology = Topology(
            name="Dashboard Test Topology",
            topology_type=TopologyType.MAIN,
            status="active",
        )
        db.add(topology)
        await db.flush()

        online = Device(
            hostname="dashboard-online",
            mgmt_ip="198.51.100.10",
            device_type=DeviceType.ROUTER,
            vendor=DeviceVendor.HUAWEI,
            status=DeviceStatus.ONLINE,
            topology_id=topology.id,
            network_role="core",
        )
        offline = Device(
            hostname="dashboard-offline",
            mgmt_ip="198.51.100.11",
            device_type=DeviceType.SWITCH_L3,
            vendor=DeviceVendor.HUAWEI,
            status=DeviceStatus.OFFLINE,
            topology_id=topology.id,
            network_role="access",
        )
        db.add_all([online, offline])
        await db.flush()

        db.add_all([
            TopologyLink(
                topology_id=topology.id,
                source_device_id=online.id,
                source_interface="GE0/0/1",
                target_device_id=offline.id,
                target_interface="GE0/0/1",
                status="down",
            ),
            DeployTask(
                device_id=offline.id,
                config_content="interface GE0/0/1",
                status=DeployStatus.PENDING,
                change_level=ChangeLevel.HIGH_RISK,
                operator_id=user.id,
                verify_diff="interface GE0/0/1: expected up, actual down",
                created_at=now,
            ),
            BackgroundTask(
                task_type="inspection",
                task_name="Dashboard inspection task",
                status=TaskStatus.RUNNING,
                progress=50,
                created_at=now,
            ),
            BackgroundTask(
                task_type="ai",
                task_name="Dashboard AI task",
                status=TaskStatus.PENDING,
                created_at=now,
            ),
            Alarm(
                device_id=offline.id,
                alarm_type="device_offline",
                severity="critical",
                message="Dashboard test alarm",
                status=AlarmStatus.FIRED,
                fired_at=now,
            ),
            AuditLog(
                user_id=user.id,
                username=user.username,
                module="device",
                action="health_check",
                resource_type="device",
                resource_id=str(offline.id),
                result="success",
                created_at=now,
            ),
        ])
        await db.commit()

    token = create_access_token(user.id, user.username, user.role.value)
    response = await client.get(
        "/api/v1/dashboard/summary",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["devices"]["total"] >= 2
    assert data["devices"]["online"] >= 1
    assert data["devices"]["ssh_reachable"] == data["devices"]["online"]
    assert data["devices"]["offline"] >= 1
    assert data["topology"]["name"] == "Dashboard Test Topology"
    assert data["topology"]["device_count"] == 2
    assert data["topology"]["link_count"] == 1
    assert {node["hostname"] for node in data["topology"]["nodes"]} == {
        "dashboard-online",
        "dashboard-offline",
    }
    assert data["tasks"]["pending"] >= 1
    task_kinds = {item["kind"] for item in data["tasks"]["items"]}
    assert {"deploy", "inspection", "ai"} <= task_kinds
    assert data["tasks"]["with_diff"] >= 1
    assert any(
        item["kind"] == "deploy" and item["has_diff"]
        for item in data["tasks"]["items"]
    )
    assert data["alarms"]["active"] >= 1
    assert data["alarms"]["items"][0]["device_name"] == "dashboard-offline"
    assert data["risks"]["pending_approval"] >= 1
    assert all(item["recommendation"] for item in data["risks"]["items"])
    assert data["services"]["knowledge"]["status"] in {
        "configured",
        "not_configured",
    }
    assert data["activity"][0]["action"] == "health_check"


@pytest.mark.asyncio
async def test_dashboard_task_counts_are_not_limited_to_visible_items(
    test_session_factory,
):
    async with test_session_factory() as db:
        db.add_all([
            BackgroundTask(
                task_type="dashboard-test",
                task_name=f"Dashboard task {index}",
                status=TaskStatus.PENDING,
            )
            for index in range(11)
        ])
        await db.commit()

        summary = await DashboardService.get_summary(db)

    assert summary["tasks"]["pending"] >= 11
    assert len(summary["tasks"]["items"]) <= 10


@pytest.mark.asyncio
async def test_dashboard_summary_exposes_published_topology_layout(test_session_factory):
    async with test_session_factory() as db:
        await db.execute(update(Topology).values(status="inactive"))
        topology = Topology(name="Published Layout", topology_type=TopologyType.MAIN, status="active")
        db.add(topology)
        await db.flush()
        device = Device(
            hostname="published-layout-device",
            mgmt_ip="198.51.100.250",
            device_type=DeviceType.ROUTER,
            vendor=DeviceVendor.HUAWEI,
            status=DeviceStatus.UNKNOWN,
            topology_id=topology.id,
        )
        db.add(device)
        await db.flush()
        db.add(SystemConfig(
            config_key=f"topology:{topology.id}:layout:published",
            config_value=f'{{"{device.id}": {{"x": 0.25, "y": 0.5}}}}',
        ))
        await db.commit()

        summary = await DashboardService.get_summary(db)

    assert summary["topology"]["published_positions"] == {
        str(device.id): {"x": 0.25, "y": 0.5}
    }
