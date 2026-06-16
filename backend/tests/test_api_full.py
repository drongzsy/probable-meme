"""全量API集成测试 - 覆盖所有模块的路由端点"""
import pytest
import pytest_asyncio
import json
from unittest.mock import AsyncMock, MagicMock, patch
from httpx import AsyncClient
from starlette.testclient import TestClient
from core.security import hash_password, create_access_token


async def _setup_admin_user(session_factory):
    """在数据库中创建admin用户"""
    from modules.auth.models import User, UserRole
    from sqlalchemy import select

    async with session_factory() as db:
        result = await db.execute(select(User).where(User.username == "admin"))
        user = result.scalar_one_or_none()
        if not user:
            user = User(
                username="admin",
                hashed_password=hash_password("admin123"),
                display_name="系统管理员",
                role=UserRole.ADMIN,
            )
            db.add(user)
            await db.commit()
            await db.refresh(user)
        return create_access_token(user.id, user.username, user.role.value)


async def _setup_test_user(session_factory):
    """在数据库中创建测试用户"""
    from modules.auth.models import User, UserRole
    from sqlalchemy import select

    async with session_factory() as db:
        result = await db.execute(select(User).where(User.username == "testuser"))
        user = result.scalar_one_or_none()
        if not user:
            user = User(
                username="testuser",
                hashed_password=hash_password("test123"),
                display_name="测试用户",
                role=UserRole.USER,
            )
            db.add(user)
            await db.commit()
            await db.refresh(user)
        return create_access_token(user.id, user.username, user.role.value)


def auth_header(token):
    return {"Authorization": f"Bearer {token}"}


# ═══════════════════════════════════════════════════════════════════
# 1. 认证模块 (Auth)
# ═══════════════════════════════════════════════════════════════════

class TestAuth:
    @pytest.mark.asyncio
    async def test_login_success(self, client, test_session_factory):
        """登录成功"""
        await _setup_admin_user(test_session_factory)
        resp = await client.post("/api/v1/auth/login", json={
            "username": "admin", "password": "admin123"
        })
        assert resp.status_code == 200
        data = resp.json()
        assert "access_token" in data
        assert data["token_type"] == "bearer"
        assert data["user"]["username"] == "admin"

    @pytest.mark.asyncio
    async def test_login_wrong_password(self, client, test_session_factory):
        """登录失败 - 错误密码"""
        await _setup_admin_user(test_session_factory)
        resp = await client.post("/api/v1/auth/login", json={
            "username": "admin", "password": "wrongpassword"
        })
        assert resp.status_code == 401

    @pytest.mark.asyncio
    async def test_login_nonexistent_user(self, client):
        """登录失败 - 用户不存在"""
        resp = await client.post("/api/v1/auth/login", json={
            "username": "nonexistent", "password": "any"
        })
        assert resp.status_code == 401

    @pytest.mark.asyncio
    async def test_get_me(self, client, test_session_factory):
        """获取当前用户信息"""
        token = await _setup_admin_user(test_session_factory)
        resp = await client.get("/api/v1/auth/me", headers=auth_header(token))
        assert resp.status_code == 200
        data = resp.json()
        assert data["username"] == "admin"
        assert data["role"] == "admin"

    @pytest.mark.asyncio
    async def test_get_me_no_token(self, client):
        """未认证访问"""
        resp = await client.get("/api/v1/auth/me")
        assert resp.status_code in [401, 403]

    @pytest.mark.asyncio
    async def test_create_user(self, client, test_session_factory):
        """管理员创建用户"""
        token = await _setup_admin_user(test_session_factory)
        resp = await client.post("/api/v1/auth/users", json={
            "username": "newuser", "password": "pass123", "display_name": "新用户"
        }, headers=auth_header(token))
        assert resp.status_code == 200
        data = resp.json()
        assert data["username"] == "newuser"
        assert data["role"] == "user"

    @pytest.mark.asyncio
    async def test_create_user_duplicate(self, client, test_session_factory):
        """创建重复用户"""
        token = await _setup_admin_user(test_session_factory)
        await client.post("/api/v1/auth/users", json={
            "username": "dupuser", "password": "pass123"
        }, headers=auth_header(token))
        resp = await client.post("/api/v1/auth/users", json={
            "username": "dupuser", "password": "pass456"
        }, headers=auth_header(token))
        assert resp.status_code == 400

    @pytest.mark.asyncio
    async def test_create_user_non_admin(self, client, test_session_factory):
        """非管理员创建用户"""
        token = await _setup_test_user(test_session_factory)
        resp = await client.post("/api/v1/auth/users", json={
            "username": "hacker", "password": "pass123"
        }, headers=auth_header(token))
        assert resp.status_code == 403

    @pytest.mark.asyncio
    async def test_change_password(self, client, test_session_factory):
        """修改密码"""
        token = await _setup_admin_user(test_session_factory)
        resp = await client.put("/api/v1/auth/password", json={
            "old_password": "admin123", "new_password": "newpass456"
        }, headers=auth_header(token))
        assert resp.status_code == 200
        assert resp.json()["message"] == "密码修改成功"

    @pytest.mark.asyncio
    async def test_change_password_wrong_old(self, client, test_session_factory):
        """修改密码 - 旧密码错误"""
        token = await _setup_admin_user(test_session_factory)
        resp = await client.put("/api/v1/auth/password", json={
            "old_password": "wrongold", "new_password": "newpass"
        }, headers=auth_header(token))
        assert resp.status_code == 400


# ═══════════════════════════════════════════════════════════════════
# 2. 设备管理模块 (Device)
# ═══════════════════════════════════════════════════════════════════

class TestDevice:
    @pytest_asyncio.fixture
    async def topology_id(self, client, test_session_factory):
        """创建测试拓扑"""
        token = await _setup_admin_user(test_session_factory)
        resp = await client.post("/api/v1/topologies", json={
            "name": "测试拓扑", "description": "集成测试用拓扑"
        }, headers=auth_header(token))
        assert resp.status_code == 200
        return resp.json()["id"], token

    @pytest.mark.asyncio
    async def test_create_device(self, client, test_session_factory):
        """创建设备"""
        token = await _setup_admin_user(test_session_factory)
        topo_resp = await client.post("/api/v1/topologies", json={
            "name": "设备测试拓扑"
        }, headers=auth_header(token))
        topo_id = topo_resp.json()["id"]
        resp = await client.post("/api/v1/devices", json={
            "hostname": "Router01",
            "mgmt_ip": "192.168.100.1",
            "device_type": "router",
            "vendor": "huawei",
            "topology_id": topo_id,
        }, headers=auth_header(token))
        assert resp.status_code == 200
        data = resp.json()
        assert data["hostname"] == "Router01"
        assert data["mgmt_ip"] == "192.168.100.1"

    @pytest.mark.asyncio
    async def test_list_devices(self, client, test_session_factory):
        """获取设备列表"""
        token = await _setup_admin_user(test_session_factory)
        topo_resp = await client.post("/api/v1/topologies", json={
            "name": "列表拓扑"
        }, headers=auth_header(token))
        topo_id = topo_resp.json()["id"]
        await client.post("/api/v1/devices", json={
            "hostname": "Switch01", "mgmt_ip": "192.168.100.2",
            "device_type": "switch_l2", "topology_id": topo_id,
        }, headers=auth_header(token))
        resp = await client.get("/api/v1/devices", headers=auth_header(token))
        assert resp.status_code == 200
        assert len(resp.json()) >= 1

    @pytest.mark.asyncio
    async def test_get_device(self, client, test_session_factory):
        """获取单个设备"""
        token = await _setup_admin_user(test_session_factory)
        topo_resp = await client.post("/api/v1/topologies", json={
            "name": "详情拓扑"
        }, headers=auth_header(token))
        topo_id = topo_resp.json()["id"]
        create_resp = await client.post("/api/v1/devices", json={
            "hostname": "FW01", "mgmt_ip": "192.168.100.3",
            "device_type": "firewall", "topology_id": topo_id,
        }, headers=auth_header(token))
        device_id = create_resp.json()["id"]
        resp = await client.get(f"/api/v1/devices/{device_id}", headers=auth_header(token))
        assert resp.status_code == 200
        assert resp.json()["hostname"] == "FW01"

    @pytest.mark.asyncio
    async def test_get_device_not_found(self, client, test_session_factory):
        """获取不存在的设备"""
        token = await _setup_admin_user(test_session_factory)
        resp = await client.get("/api/v1/devices/99999", headers=auth_header(token))
        assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_update_device(self, client, test_session_factory):
        """更新设备"""
        token = await _setup_admin_user(test_session_factory)
        topo_resp = await client.post("/api/v1/topologies", json={
            "name": "更新拓扑"
        }, headers=auth_header(token))
        topo_id = topo_resp.json()["id"]
        create_resp = await client.post("/api/v1/devices", json={
            "hostname": "UpdateMe", "mgmt_ip": "192.168.100.4",
            "device_type": "router", "topology_id": topo_id,
        }, headers=auth_header(token))
        device_id = create_resp.json()["id"]
        resp = await client.put(f"/api/v1/devices/{device_id}", json={
            "hostname": "UpdatedRouter",
        }, headers=auth_header(token))
        assert resp.status_code == 200
        assert resp.json()["hostname"] == "UpdatedRouter"

    @pytest.mark.asyncio
    async def test_delete_device(self, client, test_session_factory):
        """删除设备"""
        token = await _setup_admin_user(test_session_factory)
        topo_resp = await client.post("/api/v1/topologies", json={
            "name": "删除拓扑"
        }, headers=auth_header(token))
        topo_id = topo_resp.json()["id"]
        create_resp = await client.post("/api/v1/devices", json={
            "hostname": "DeleteMe", "mgmt_ip": "192.168.100.5",
            "device_type": "server", "topology_id": topo_id,
        }, headers=auth_header(token))
        device_id = create_resp.json()["id"]
        resp = await client.delete(f"/api/v1/devices/{device_id}", headers=auth_header(token))
        assert resp.status_code == 200

    @pytest.mark.asyncio
    async def test_update_device_status(self, client, test_session_factory):
        """更新设备状态"""
        token = await _setup_admin_user(test_session_factory)
        topo_resp = await client.post("/api/v1/topologies", json={
            "name": "状态拓扑"
        }, headers=auth_header(token))
        topo_id = topo_resp.json()["id"]
        create_resp = await client.post("/api/v1/devices", json={
            "hostname": "StatusDevice", "mgmt_ip": "192.168.100.6",
            "device_type": "router", "topology_id": topo_id,
        }, headers=auth_header(token))
        device_id = create_resp.json()["id"]
        resp = await client.put(f"/api/v1/devices/{device_id}/status",
                                params={"status": "online"},
                                headers=auth_header(token))
        assert resp.status_code == 200

    @pytest.mark.asyncio
    async def test_filter_devices_by_topology(self, client, test_session_factory):
        """按拓扑过滤设备"""
        token = await _setup_admin_user(test_session_factory)
        topo_resp = await client.post("/api/v1/topologies", json={
            "name": "过滤拓扑"
        }, headers=auth_header(token))
        topo_id = topo_resp.json()["id"]
        await client.post("/api/v1/devices", json={
            "hostname": "FilteredDevice", "mgmt_ip": "192.168.100.7",
            "device_type": "router", "topology_id": topo_id,
        }, headers=auth_header(token))
        resp = await client.get("/api/v1/devices",
                                params={"topology_id": topo_id},
                                headers=auth_header(token))
        assert resp.status_code == 200

    @pytest.mark.asyncio
    async def test_filter_devices_by_status(self, client, test_session_factory):
        """按状态过滤设备"""
        token = await _setup_admin_user(test_session_factory)
        topo_resp = await client.post("/api/v1/topologies", json={
            "name": "状态过滤拓扑"
        }, headers=auth_header(token))
        topo_id = topo_resp.json()["id"]
        await client.post("/api/v1/devices", json={
            "hostname": "StatusFilter", "mgmt_ip": "192.168.100.8",
            "device_type": "router", "topology_id": topo_id,
        }, headers=auth_header(token))
        resp = await client.get("/api/v1/devices",
                                params={"status": "unknown"},
                                headers=auth_header(token))
        assert resp.status_code == 200


# ═══════════════════════════════════════════════════════════════════
# 3. 拓扑管理模块 (Topology)
# ═══════════════════════════════════════════════════════════════════

class TestTopology:
    @pytest.mark.asyncio
    async def test_create_topology(self, client, test_session_factory):
        """创建拓扑"""
        token = await _setup_admin_user(test_session_factory)
        resp = await client.post("/api/v1/topologies", json={
            "name": "核心拓扑", "description": "核心网络拓扑"
        }, headers=auth_header(token))
        assert resp.status_code == 200
        data = resp.json()
        assert data["name"] == "核心拓扑"

    @pytest.mark.asyncio
    async def test_list_topologies(self, client, test_session_factory):
        """获取拓扑列表"""
        token = await _setup_admin_user(test_session_factory)
        await client.post("/api/v1/topologies", json={
            "name": "列表测试拓扑"
        }, headers=auth_header(token))
        resp = await client.get("/api/v1/topologies", headers=auth_header(token))
        assert resp.status_code == 200
        assert len(resp.json()) >= 1

    @pytest.mark.asyncio
    async def test_get_topology(self, client, test_session_factory):
        """获取单个拓扑"""
        token = await _setup_admin_user(test_session_factory)
        create_resp = await client.post("/api/v1/topologies", json={
            "name": "详情拓扑"
        }, headers=auth_header(token))
        topo_id = create_resp.json()["id"]
        resp = await client.get(f"/api/v1/topologies/{topo_id}", headers=auth_header(token))
        assert resp.status_code == 200
        assert resp.json()["name"] == "详情拓扑"

    @pytest.mark.asyncio
    async def test_get_topology_not_found(self, client, test_session_factory):
        """获取不存在的拓扑"""
        token = await _setup_admin_user(test_session_factory)
        resp = await client.get("/api/v1/topologies/99999", headers=auth_header(token))
        assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_create_topology_link(self, client, test_session_factory):
        """创建拓扑链路"""
        token = await _setup_admin_user(test_session_factory)
        topo_resp = await client.post("/api/v1/topologies", json={
            "name": "链路测试拓扑"
        }, headers=auth_header(token))
        topo_id = topo_resp.json()["id"]

        dev1_resp = await client.post("/api/v1/devices", json={
            "hostname": "LinkDev1", "mgmt_ip": "192.168.200.1",
            "device_type": "router", "topology_id": topo_id,
        }, headers=auth_header(token))
        dev2_resp = await client.post("/api/v1/devices", json={
            "hostname": "LinkDev2", "mgmt_ip": "192.168.200.2",
            "device_type": "switch_l2", "topology_id": topo_id,
        }, headers=auth_header(token))

        resp = await client.post(f"/api/v1/topologies/{topo_id}/links", json={
            "source_device_id": dev1_resp.json()["id"],
            "source_interface": "GigabitEthernet0/0/1",
            "target_device_id": dev2_resp.json()["id"],
            "target_interface": "GigabitEthernet0/0/24",
        }, headers=auth_header(token))
        assert resp.status_code == 200
        data = resp.json()
        assert data["source_interface"] == "GigabitEthernet0/0/1"

    @pytest.mark.asyncio
    async def test_get_topology_links(self, client, test_session_factory):
        """获取拓扑链路"""
        token = await _setup_admin_user(test_session_factory)
        topo_resp = await client.post("/api/v1/topologies", json={
            "name": "链路列表拓扑"
        }, headers=auth_header(token))
        topo_id = topo_resp.json()["id"]
        resp = await client.get(f"/api/v1/topologies/{topo_id}/links",
                                headers=auth_header(token))
        assert resp.status_code == 200


# ═══════════════════════════════════════════════════════════════════
# 4. 配置下发模块 (Deploy)
# ═══════════════════════════════════════════════════════════════════

class TestDeploy:
    @pytest.mark.asyncio
    async def test_create_deploy_task(self, client, test_session_factory):
        """创建配置下发任务"""
        token = await _setup_admin_user(test_session_factory)
        topo_resp = await client.post("/api/v1/topologies", json={
            "name": "部署测试拓扑"
        }, headers=auth_header(token))
        topo_id = topo_resp.json()["id"]
        dev_resp = await client.post("/api/v1/devices", json={
            "hostname": "DeployRouter", "mgmt_ip": "192.168.100.10",
            "device_type": "router", "topology_id": topo_id,
        }, headers=auth_header(token))
        device_id = dev_resp.json()["id"]
        # 设置设备状态为online
        await client.put(f"/api/v1/devices/{device_id}/status",
                         params={"status": "online"}, headers=auth_header(token))
        resp = await client.post("/api/v1/deploy", json={
            "device_ids": [device_id],
            "config_content": "sysname TestRouter",
            "change_level": "daily",
            "engine": "netmiko",
        }, headers=auth_header(token))
        assert resp.status_code == 200
        data = resp.json()
        assert "transaction_id" in data

    @pytest.mark.asyncio
    async def test_list_deploy_tasks(self, client, test_session_factory):
        """获取下发任务列表"""
        token = await _setup_admin_user(test_session_factory)
        topo_resp = await client.post("/api/v1/topologies", json={
            "name": "任务列表拓扑"
        }, headers=auth_header(token))
        topo_id = topo_resp.json()["id"]
        dev_resp = await client.post("/api/v1/devices", json={
            "hostname": "ListRouter", "mgmt_ip": "192.168.100.11",
            "device_type": "router", "topology_id": topo_id,
        }, headers=auth_header(token))
        device_id = dev_resp.json()["id"]
        await client.put(f"/api/v1/devices/{device_id}/status",
                         params={"status": "online"}, headers=auth_header(token))
        await client.post("/api/v1/deploy", json={
            "device_ids": [device_id],
            "config_content": "sysname ListTest",
            "change_level": "daily",
            "engine": "netmiko",
        }, headers=auth_header(token))
        resp = await client.get("/api/v1/deploy/tasks", headers=auth_header(token))
        assert resp.status_code == 200
        assert len(resp.json()) >= 1

    @pytest.mark.asyncio
    async def test_validate_config(self, client, test_session_factory):
        """VRP配置校验"""
        token = await _setup_admin_user(test_session_factory)
        resp = await client.post("/api/v1/deploy/validate", json={
            "config_content": "interface GigabitEthernet0/0/1\nip address 192.168.1.1 255.255.255.0",
            "device_model": "AR2240",
        }, headers=auth_header(token))
        assert resp.status_code == 200
        data = resp.json()
        assert "valid" in data
        assert "errors" in data
        assert "details" in data

    @pytest.mark.asyncio
    async def test_create_template(self, client, test_session_factory):
        """创建配置模板"""
        token = await _setup_admin_user(test_session_factory)
        resp = await client.post("/api/v1/config-templates", json={
            "name": "接口配置模板",
            "description": "配置接口IP地址",
            "content": "interface {{interface_name}}\nip address {{ip_address}} {{subnet_mask}}",
            "variables": {"interface_name": "GigabitEthernet0/0/1", "ip_address": "192.168.1.1", "subnet_mask": "255.255.255.0"},
            "category": "interface",
        }, headers=auth_header(token))
        assert resp.status_code == 200
        data = resp.json()
        assert data["name"] == "接口配置模板"

    @pytest.mark.asyncio
    async def test_list_templates(self, client, test_session_factory):
        """获取模板列表"""
        token = await _setup_admin_user(test_session_factory)
        await client.post("/api/v1/config-templates", json={
            "name": "列表模板", "content": "sysname {{hostname}}",
        }, headers=auth_header(token))
        resp = await client.get("/api/v1/config-templates", headers=auth_header(token))
        assert resp.status_code == 200

    @pytest.mark.asyncio
    async def test_render_template(self, client, test_session_factory):
        """渲染配置模板"""
        token = await _setup_admin_user(test_session_factory)
        resp = await client.post("/api/v1/config-templates/render", json={
            "content": "sysname {{hostname}}",
            "variables": {"hostname": "CoreRouter"},
        }, headers=auth_header(token))
        assert resp.status_code == 200
        data = resp.json()
        assert "CoreRouter" in data["rendered"]

    @pytest.mark.asyncio
    async def test_validate_template(self, client, test_session_factory):
        """校验模板语法"""
        token = await _setup_admin_user(test_session_factory)
        resp = await client.post("/api/v1/config-templates/validate", json={
            "content": "interface {{ intf }}\nip address {{ ip }} {{ mask }}",
        }, headers=auth_header(token))
        assert resp.status_code == 200
        data = resp.json()
        assert data["valid"] is True
        assert len(data["variables"]) == 3

    @pytest.mark.asyncio
    async def test_validate_template_invalid(self, client, test_session_factory):
        """校验无效模板"""
        token = await _setup_admin_user(test_session_factory)
        resp = await client.post("/api/v1/config-templates/validate", json={
            "content": "{% if %}{% endif %}",
        }, headers=auth_header(token))
        assert resp.status_code == 200
        data = resp.json()
        assert data["valid"] is False

    @pytest.mark.asyncio
    async def test_list_config_versions(self, client, test_session_factory):
        """获取配置版本列表"""
        token = await _setup_admin_user(test_session_factory)
        resp = await client.get("/api/v1/config-versions", headers=auth_header(token))
        assert resp.status_code == 200


# ═══════════════════════════════════════════════════════════════════
# 5. 监控告警模块 (Monitor)
# ═══════════════════════════════════════════════════════════════════

class TestMonitor:
    @pytest.mark.asyncio
    async def test_get_monitor_stats(self, client, test_session_factory):
        """获取监控统计数据"""
        token = await _setup_admin_user(test_session_factory)
        resp = await client.get("/api/v1/monitor/stats", headers=auth_header(token))
        assert resp.status_code == 200
        data = resp.json()
        assert "totalDevices" in data
        assert "onlineDevices" in data
        assert "activeAlarms" in data

    @pytest.mark.asyncio
    async def test_list_alarms(self, client, test_session_factory):
        """获取告警列表"""
        token = await _setup_admin_user(test_session_factory)
        resp = await client.get("/api/v1/alarms", headers=auth_header(token))
        assert resp.status_code == 200

    @pytest.mark.asyncio
    async def test_get_device_metrics(self, client, test_session_factory):
        """获取设备指标"""
        token = await _setup_admin_user(test_session_factory)
        resp = await client.get("/api/v1/monitor/metrics/1", headers=auth_header(token))
        assert resp.status_code == 200


# ═══════════════════════════════════════════════════════════════════
# 6. 实训考核模块 (Training)
# ═══════════════════════════════════════════════════════════════════

class TestTraining:
    @pytest.mark.asyncio
    async def test_create_lab(self, client, test_session_factory):
        """创建实训Lab"""
        token = await _setup_admin_user(test_session_factory)
        topo_resp = await client.post("/api/v1/topologies", json={
            "name": "实训拓扑"
        }, headers=auth_header(token))
        topo_id = topo_resp.json()["id"]
        resp = await client.post("/api/v1/training/labs", json={
            "title": "OSPF基础配置",
            "description": "学习OSPF路由协议基础配置",
            "topology_id": topo_id,
            "objectives": ["完成OSPF区域配置"],
            "time_limit_minutes": 60,
        }, headers=auth_header(token))
        assert resp.status_code == 200
        data = resp.json()
        assert data["title"] == "OSPF基础配置"

    @pytest.mark.asyncio
    async def test_list_labs(self, client, test_session_factory):
        """获取Lab列表"""
        token = await _setup_admin_user(test_session_factory)
        topo_resp = await client.post("/api/v1/topologies", json={
            "name": "列表实训拓扑"
        }, headers=auth_header(token))
        topo_id = topo_resp.json()["id"]
        await client.post("/api/v1/training/labs", json={
            "title": "列表测试Lab", "topology_id": topo_id,
        }, headers=auth_header(token))
        resp = await client.get("/api/v1/training/labs", headers=auth_header(token))
        assert resp.status_code == 200
        assert len(resp.json()) >= 1

    @pytest.mark.asyncio
    async def test_get_lab(self, client, test_session_factory):
        """获取Lab详情"""
        token = await _setup_admin_user(test_session_factory)
        topo_resp = await client.post("/api/v1/topologies", json={
            "name": "详情实训拓扑"
        }, headers=auth_header(token))
        topo_id = topo_resp.json()["id"]
        create_resp = await client.post("/api/v1/training/labs", json={
            "title": "详情测试Lab", "topology_id": topo_id,
        }, headers=auth_header(token))
        lab_id = create_resp.json()["id"]
        resp = await client.get(f"/api/v1/training/labs/{lab_id}",
                                headers=auth_header(token))
        assert resp.status_code == 200
        assert resp.json()["title"] == "详情测试Lab"

    @pytest.mark.asyncio
    async def test_update_lab(self, client, test_session_factory):
        """更新Lab"""
        token = await _setup_admin_user(test_session_factory)
        topo_resp = await client.post("/api/v1/topologies", json={
            "name": "更新实训拓扑"
        }, headers=auth_header(token))
        topo_id = topo_resp.json()["id"]
        create_resp = await client.post("/api/v1/training/labs", json={
            "title": "更新前Lab", "topology_id": topo_id,
        }, headers=auth_header(token))
        lab_id = create_resp.json()["id"]
        resp = await client.put(f"/api/v1/training/labs/{lab_id}", json={
            "title": "更新后Lab",
        }, headers=auth_header(token))
        assert resp.status_code == 200
        assert resp.json()["title"] == "更新后Lab"

    @pytest.mark.asyncio
    async def test_delete_lab(self, client, test_session_factory):
        """删除Lab"""
        token = await _setup_admin_user(test_session_factory)
        topo_resp = await client.post("/api/v1/topologies", json={
            "name": "删除实训拓扑"
        }, headers=auth_header(token))
        topo_id = topo_resp.json()["id"]
        create_resp = await client.post("/api/v1/training/labs", json={
            "title": "删除测试Lab", "topology_id": topo_id,
        }, headers=auth_header(token))
        lab_id = create_resp.json()["id"]
        resp = await client.delete(f"/api/v1/training/labs/{lab_id}",
                                   headers=auth_header(token))
        assert resp.status_code == 200

    @pytest.mark.asyncio
    async def test_start_session(self, client, test_session_factory):
        """开始实训会话"""
        token = await _setup_admin_user(test_session_factory)
        topo_resp = await client.post("/api/v1/topologies", json={
            "name": "会话实训拓扑"
        }, headers=auth_header(token))
        topo_id = topo_resp.json()["id"]
        lab_resp = await client.post("/api/v1/training/labs", json={
            "title": "会话测试Lab", "topology_id": topo_id,
        }, headers=auth_header(token))
        lab_id = lab_resp.json()["id"]
        # 更新Lab状态为ready
        await client.put(f"/api/v1/training/labs/{lab_id}", json={
            "status": "ready",
        }, headers=auth_header(token))
        resp = await client.post("/api/v1/training/sessions", json={
            "lab_id": lab_id,
        }, headers=auth_header(token))
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "in_progress"

    @pytest.mark.asyncio
    async def test_get_session(self, client, test_session_factory):
        """获取会话详情"""
        token = await _setup_admin_user(test_session_factory)
        topo_resp = await client.post("/api/v1/topologies", json={
            "name": "会话详情拓扑"
        }, headers=auth_header(token))
        topo_id = topo_resp.json()["id"]
        lab_resp = await client.post("/api/v1/training/labs", json={
            "title": "会话详情Lab", "topology_id": topo_id,
        }, headers=auth_header(token))
        lab_id = lab_resp.json()["id"]
        await client.put(f"/api/v1/training/labs/{lab_id}", json={"status": "ready"}, headers=auth_header(token))
        sess_resp = await client.post("/api/v1/training/sessions", json={
            "lab_id": lab_id,
        }, headers=auth_header(token))
        session_id = sess_resp.json()["id"]
        resp = await client.get(f"/api/v1/training/sessions/{session_id}",
                                headers=auth_header(token))
        assert resp.status_code == 200

    @pytest.mark.asyncio
    async def test_inject_fault(self, client, test_session_factory):
        """故障注入"""
        token = await _setup_admin_user(test_session_factory)
        topo_resp = await client.post("/api/v1/topologies", json={
            "name": "故障注入拓扑"
        }, headers=auth_header(token))
        topo_id = topo_resp.json()["id"]
        dev_resp = await client.post("/api/v1/devices", json={
            "hostname": "FaultDev", "mgmt_ip": "192.168.100.30",
            "device_type": "router", "topology_id": topo_id,
        }, headers=auth_header(token))
        device_id = dev_resp.json()["id"]
        lab_resp = await client.post("/api/v1/training/labs", json={
            "title": "故障注入Lab", "topology_id": topo_id,
        }, headers=auth_header(token))
        lab_id = lab_resp.json()["id"]
        await client.put(f"/api/v1/training/labs/{lab_id}", json={"status": "ready"}, headers=auth_header(token))
        sess_resp = await client.post("/api/v1/training/sessions", json={
            "lab_id": lab_id,
        }, headers=auth_header(token))
        session_id = sess_resp.json()["id"]
        resp = await client.post(f"/api/v1/training/sessions/{session_id}/inject", json={
            "fault_scenario": [{
                "device_id": device_id,
                "fault_type": "interface_shutdown",
                "config": {"interface": "GigabitEthernet0/0/1"},
            }],
        }, headers=auth_header(token))
        assert resp.status_code == 200
        assert resp.json()["injected"] == 1

    @pytest.mark.asyncio
    async def test_score_session(self, client, test_session_factory):
        """评分"""
        token = await _setup_admin_user(test_session_factory)
        topo_resp = await client.post("/api/v1/topologies", json={
            "name": "评分实训拓扑"
        }, headers=auth_header(token))
        topo_id = topo_resp.json()["id"]
        lab_resp = await client.post("/api/v1/training/labs", json={
            "title": "评分测试Lab", "topology_id": topo_id,
            "scoring_rules": {"correct_config": 50, "no_errors": 30, "speed": 20},
        }, headers=auth_header(token))
        lab_id = lab_resp.json()["id"]
        await client.put(f"/api/v1/training/labs/{lab_id}", json={"status": "ready"}, headers=auth_header(token))
        sess_resp = await client.post("/api/v1/training/sessions", json={
            "lab_id": lab_id,
        }, headers=auth_header(token))
        session_id = sess_resp.json()["id"]
        resp = await client.post(f"/api/v1/training/sessions/{session_id}/score",
                                 headers=auth_header(token))
        assert resp.status_code == 200
        data = resp.json()
        assert "score" in data

    @pytest.mark.asyncio
    async def test_start_sandbox(self, client, test_session_factory):
        """沙箱模式 - 仅测试会话创建，不测试故障注入"""
        token = await _setup_admin_user(test_session_factory)
        topo_resp = await client.post("/api/v1/topologies", json={
            "name": "沙箱实训拓扑"
        }, headers=auth_header(token))
        topo_id = topo_resp.json()["id"]
        lab_resp = await client.post("/api/v1/training/labs", json={
            "title": "沙箱测试Lab", "topology_id": topo_id,
            "is_sandbox": True,
        }, headers=auth_header(token))
        lab_id = lab_resp.json()["id"]
        await client.put(f"/api/v1/training/labs/{lab_id}", json={"status": "ready"}, headers=auth_header(token))
        resp = await client.post("/api/v1/training/sandbox/start", json={
            "lab_id": lab_id,
        }, headers=auth_header(token))
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "in_progress"


# ═══════════════════════════════════════════════════════════════════
# 7. AI服务模块 (AI)
# ═══════════════════════════════════════════════════════════════════

class TestAI:
    @pytest.mark.asyncio
    async def test_get_ai_logs(self, client, test_session_factory):
        """获取AI交互日志"""
        token = await _setup_admin_user(test_session_factory)
        resp = await client.get("/api/v1/ai/logs", headers=auth_header(token))
        assert resp.status_code == 200

    @pytest.mark.asyncio
    async def test_get_ai_logs_with_type(self, client, test_session_factory):
        """按类型过滤AI日志"""
        token = await _setup_admin_user(test_session_factory)
        resp = await client.get("/api/v1/ai/logs",
                                params={"request_type": "generate_cli"},
                                headers=auth_header(token))
        assert resp.status_code == 200


# ═══════════════════════════════════════════════════════════════════
# 8. 系统管理模块 (System)
# ═══════════════════════════════════════════════════════════════════

class TestSystem:
    @pytest.mark.asyncio
    async def test_system_info(self, client, test_session_factory):
        """获取系统信息"""
        token = await _setup_admin_user(test_session_factory)
        resp = await client.get("/api/v1/system/info", headers=auth_header(token))
        assert resp.status_code == 200

    @pytest.mark.asyncio
    async def test_list_system_config(self, client, test_session_factory):
        """获取系统配置"""
        token = await _setup_admin_user(test_session_factory)
        resp = await client.get("/api/v1/system/config", headers=auth_header(token))
        assert resp.status_code == 200

    @pytest.mark.asyncio
    async def test_create_system_config(self, client, test_session_factory):
        """创建系统配置"""
        token = await _setup_admin_user(test_session_factory)
        resp = await client.post("/api/v1/system/config", json={
            "config_key": "test_config_key",
            "config_value": "test_config_value",
            "description": "测试配置",
        }, headers=auth_header(token))
        assert resp.status_code == 200

    @pytest.mark.asyncio
    async def test_get_audit_logs(self, client, test_session_factory):
        """获取审计日志"""
        token = await _setup_admin_user(test_session_factory)
        resp = await client.get("/api/v1/system/audit-logs", headers=auth_header(token))
        assert resp.status_code == 200

    @pytest.mark.asyncio
    async def test_get_log_files(self, client, test_session_factory):
        """获取日志文件列表"""
        token = await _setup_admin_user(test_session_factory)
        resp = await client.get("/api/v1/system/logs", headers=auth_header(token))
        assert resp.status_code == 200

    @pytest.mark.asyncio
    async def test_get_background_tasks(self, client, test_session_factory):
        """获取后台任务列表"""
        token = await _setup_admin_user(test_session_factory)
        resp = await client.get("/api/v1/system/tasks", headers=auth_header(token))
        assert resp.status_code == 200

    @pytest.mark.asyncio
    async def test_health_check(self, client):
        """健康检查"""
        resp = await client.get("/api/v1/health")
        assert resp.status_code in [200, 503]


# ═══════════════════════════════════════════════════════════════════
# 9. 事务性配置下发 (Deploy Transaction)
# ═══════════════════════════════════════════════════════════════════

class TestDeployTransaction:
    @pytest.mark.asyncio
    async def test_transaction_deploy(self, client, test_session_factory):
        """事务性配置下发"""
        token = await _setup_admin_user(test_session_factory)
        topo_resp = await client.post("/api/v1/topologies", json={
            "name": "事务部署拓扑"
        }, headers=auth_header(token))
        topo_id = topo_resp.json()["id"]
        dev_resp = await client.post("/api/v1/devices", json={
            "hostname": "TxRouter", "mgmt_ip": "192.168.100.20",
            "device_type": "router", "topology_id": topo_id,
        }, headers=auth_header(token))
        device_id = dev_resp.json()["id"]

        resp = await client.post("/api/v1/deploy/transaction", json={
            "device_ids": [device_id],
            "config_content": "sysname TxRouter",
            "change_level": "daily",
            "engine": "netmiko",
        }, headers=auth_header(token))
        assert resp.status_code == 200


# ═══════════════════════════════════════════════════════════════════
# 10. 权限测试 (Authorization)
# ═══════════════════════════════════════════════════════════════════

class TestAuthorization:
    @pytest.mark.asyncio
    async def test_user_cannot_create_device(self, client, test_session_factory):
        """普通用户不能创建设备"""
        admin_token = await _setup_admin_user(test_session_factory)
        user_token = await _setup_test_user(test_session_factory)
        topo_resp = await client.post("/api/v1/topologies", json={
            "name": "权限测试拓扑"
        }, headers=auth_header(admin_token))
        topo_id = topo_resp.json()["id"]
        resp = await client.post("/api/v1/devices", json={
            "hostname": "NoPerm", "mgmt_ip": "192.168.100.99",
            "device_type": "router", "topology_id": topo_id,
        }, headers=auth_header(user_token))
        assert resp.status_code == 403

    @pytest.mark.asyncio
    async def test_user_cannot_delete_device(self, client, test_session_factory):
        """普通用户不能删除设备"""
        admin_token = await _setup_admin_user(test_session_factory)
        user_token = await _setup_test_user(test_session_factory)
        topo_resp = await client.post("/api/v1/topologies", json={
            "name": "删除权限拓扑"
        }, headers=auth_header(admin_token))
        topo_id = topo_resp.json()["id"]
        dev_resp = await client.post("/api/v1/devices", json={
            "hostname": "ProtectMe", "mgmt_ip": "192.168.100.98",
            "device_type": "router", "topology_id": topo_id,
        }, headers=auth_header(admin_token))
        device_id = dev_resp.json()["id"]
        resp = await client.delete(f"/api/v1/devices/{device_id}",
                                   headers=auth_header(user_token))
        assert resp.status_code == 403

    @pytest.mark.asyncio
    async def test_unauthenticated_access(self, client):
        """未认证访问"""
        resp = await client.get("/api/v1/devices")
        assert resp.status_code in [401, 403]


# ═══════════════════════════════════════════════════════════════════
# 11. 边界条件测试 (Edge Cases)
# ═══════════════════════════════════════════════════════════════════

class TestEdgeCases:
    @pytest.mark.asyncio
    async def test_deploy_invalid_change_level(self, client, test_session_factory):
        """无效的变更级别"""
        token = await _setup_admin_user(test_session_factory)
        resp = await client.post("/api/v1/deploy", json={
            "device_ids": [1],
            "config_content": "test",
            "change_level": "invalid_level",
            "engine": "netmiko",
        }, headers=auth_header(token))
        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_get_nonexistent_deploy_task(self, client, test_session_factory):
        """获取不存在的部署任务"""
        token = await _setup_admin_user(test_session_factory)
        resp = await client.get("/api/v1/deploy/tasks/99999",
                                headers=auth_header(token))
        assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_render_invalid_template(self, client, test_session_factory):
        """渲染无效模板"""
        token = await _setup_admin_user(test_session_factory)
        resp = await client.post("/api/v1/config-templates/render", json={
            "content": "{% if %}{% endif %}",
            "variables": {},
        }, headers=auth_header(token))
        assert resp.status_code == 422


class TestWebSSH:
    """WebSSH终端WebSocket测试"""

    def test_websocket_auth_failure_invalid_token(self, client, test_session_factory):
        """WebSocket连接 - 无效token认证失败"""
        from main import app
        with TestClient(app) as ws_client:
            with ws_client.websocket_connect("/api/v1/ws/ssh/1?token=invalid_token") as ws:
                data = ws.receive_text()
                msg = json.loads(data)
                assert msg["type"] == "error"
                assert "认证失败" in msg["message"]

    def test_websocket_auth_failure_no_token(self, client, test_session_factory):
        """WebSocket连接 - 无token认证失败"""
        from main import app
        with TestClient(app) as ws_client:
            with ws_client.websocket_connect("/api/v1/ws/ssh/1") as ws:
                data = ws.receive_text()
                msg = json.loads(data)
                assert msg["type"] == "error"
                assert "认证失败" in msg["message"]

    def test_websocket_device_not_found(self, client, test_session_factory):
        """WebSocket连接 - 设备不存在"""
        token = create_access_token(1, "admin", "admin")
        from main import app
        with TestClient(app) as ws_client:
            with patch("modules.webssh.router.get_session_factory", return_value=test_session_factory):
                with ws_client.websocket_connect(f"/api/v1/ws/ssh/99999?token={token}") as ws:
                    data = ws.receive_text()
                    msg = json.loads(data)
                    assert msg["type"] == "error"
                    assert "设备不存在" in msg["message"]

    def test_websocket_connected_success(self, client, test_session_factory):
        """WebSocket连接 - 成功连接设备（mock SSH）"""
        token = create_access_token(1, "admin", "admin")

        import asyncio
        loop = asyncio.get_event_loop()

        async def setup_device():
            from modules.device.models import Device, DeviceStatus, DeviceType, Topology, TopologyType
            async with test_session_factory() as db:
                topo = Topology(name="webssh_test_topo", topology_type=TopologyType.LAB)
                db.add(topo)
                await db.commit()
                await db.refresh(topo)
                device = Device(
                    hostname="test-router",
                    mgmt_ip="192.168.100.1",
                    ssh_port=22,
                    device_type=DeviceType.ROUTER,
                    topology_id=topo.id,
                    status=DeviceStatus.ONLINE,
                )
                db.add(device)
                await db.commit()
                await db.refresh(device)
                return device.id

        device_id = loop.run_until_complete(setup_device())

        mock_ssh_client = MagicMock()
        mock_channel = MagicMock()
        mock_channel.recv_ready.return_value = False
        mock_ssh_client.invoke_shell.return_value = mock_channel

        from main import app
        with TestClient(app) as ws_client:
            with patch("modules.webssh.router.get_session_factory", return_value=test_session_factory):
                with patch("modules.webssh.proxy.paramiko.SSHClient", return_value=mock_ssh_client):
                    with ws_client.websocket_connect(f"/api/v1/ws/ssh/{device_id}?token={token}") as ws:
                        data = ws.receive_text()
                        msg = json.loads(data)
                        assert msg["type"] == "connected"
                        assert "已连接到" in msg["message"]

    def test_websocket_input_message(self, client, test_session_factory):
        """WebSocket输入消息处理"""
        import time
        import uuid
        token = create_access_token(1, "admin", "admin")

        import asyncio
        loop = asyncio.get_event_loop()

        async def setup_device():
            from modules.device.models import Device, DeviceStatus, DeviceType, Topology, TopologyType
            async with test_session_factory() as db:
                topo = Topology(name=f"webssh_input_topo_{uuid.uuid4().hex[:8]}", topology_type=TopologyType.LAB)
                db.add(topo)
                await db.commit()
                await db.refresh(topo)
                device = Device(
                    hostname="test-input-router",
                    mgmt_ip=f"192.168.100.{hash(uuid.uuid4()) % 200 + 10}",
                    ssh_port=22,
                    device_type=DeviceType.ROUTER,
                    topology_id=topo.id,
                    status=DeviceStatus.ONLINE,
                )
                db.add(device)
                await db.commit()
                await db.refresh(device)
                return device.id

        device_id = loop.run_until_complete(setup_device())

        mock_ssh_client = MagicMock()
        mock_channel = MagicMock()
        mock_channel.recv_ready.return_value = False
        mock_ssh_client.invoke_shell.return_value = mock_channel

        from main import app
        with TestClient(app) as ws_client:
            with patch("modules.webssh.router.get_session_factory", return_value=test_session_factory):
                with patch("modules.webssh.proxy.paramiko.SSHClient", return_value=mock_ssh_client):
                    with ws_client.websocket_connect(f"/api/v1/ws/ssh/{device_id}?token={token}") as ws:
                        ws.receive_text()  # connected message

                        ws.send_text(json.dumps({"type": "input", "data": "ls\n"}))
                        time.sleep(0.2)  # 等待异步处理
                        mock_channel.send.assert_called()

    def test_websocket_resize_message(self, client, test_session_factory):
        """WebSocket窗口大小调整消息"""
        import time
        import uuid
        token = create_access_token(1, "admin", "admin")

        import asyncio
        loop = asyncio.get_event_loop()

        async def setup_device():
            from modules.device.models import Device, DeviceStatus, DeviceType, Topology, TopologyType
            async with test_session_factory() as db:
                topo = Topology(name=f"webssh_resize_topo_{uuid.uuid4().hex[:8]}", topology_type=TopologyType.LAB)
                db.add(topo)
                await db.commit()
                await db.refresh(topo)
                device = Device(
                    hostname="test-resize-router",
                    mgmt_ip=f"192.168.100.{hash(uuid.uuid4()) % 200 + 10}",
                    ssh_port=22,
                    device_type=DeviceType.ROUTER,
                    topology_id=topo.id,
                    status=DeviceStatus.ONLINE,
                )
                db.add(device)
                await db.commit()
                await db.refresh(device)
                return device.id

        device_id = loop.run_until_complete(setup_device())

        mock_ssh_client = MagicMock()
        mock_channel = MagicMock()
        mock_channel.recv_ready.return_value = False
        mock_ssh_client.invoke_shell.return_value = mock_channel

        from main import app
        with TestClient(app) as ws_client:
            with patch("modules.webssh.router.get_session_factory", return_value=test_session_factory):
                with patch("modules.webssh.proxy.paramiko.SSHClient", return_value=mock_ssh_client):
                    with ws_client.websocket_connect(f"/api/v1/ws/ssh/{device_id}?token={token}") as ws:
                        ws.receive_text()  # connected message

                        ws.send_text(json.dumps({"type": "resize", "cols": 120, "rows": 40}))
                        time.sleep(0.2)  # 等待异步处理
                        mock_channel.resize_pty.assert_called_once_with(width=120, height=40)
