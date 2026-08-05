"""设备管理模块服务"""
import asyncio
import json
import socket
from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from core.security import credential_encryptor
from core.config import get_settings
from core.logger import get_logger
from modules.device.models import Device, Topology, TopologyLink, TopologyRuntimeCheck, TopologyVersion, DeviceStatus, validate_status_transition
from modules.system.service import SystemService

logger = get_logger("topology")


def _ssh_check_sync(ip: str, port: int, username: str, password: str, timeout: int = 8) -> bool:
    """同步SSH健康检查 - 支持keyboard-interactive和password两种认证"""
    import paramiko
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    try:
        # 先尝试普通password认证
        try:
            client.connect(hostname=ip, port=port, username=username, password=password,
                           timeout=timeout, allow_agent=False, look_for_keys=False,
                           auth_timeout=timeout)
            return True
        except paramiko.AuthenticationException:
            pass

        # 回退：使用transport做keyboard-interactive认证
        sock = socket.create_connection((ip, port), timeout=timeout)
        transport = paramiko.Transport(sock)
        transport.connect()
        try:
            def handler(title, instructions, prompt_list):
                return [password] * len(prompt_list)
            transport.auth_interactive(username, handler)
            if transport.is_authenticated():
                return True
        finally:
            transport.close()
        return False
    except Exception as e:
        logger.debug("ssh_check_failed", ip=ip, error=str(e))
        return False
    finally:
        client.close()


class DeviceService:
    @staticmethod
    async def create_device(db: AsyncSession, data: dict) -> Device:
        device = Device(**data, status=DeviceStatus.UNKNOWN)
        db.add(device)
        await db.commit()
        await db.refresh(device)
        return device

    @staticmethod
    async def get_device(db: AsyncSession, device_id: int) -> Device:
        device = await db.get(Device, device_id)
        if not device:
            raise ValueError(f"设备不存在: {device_id}")
        return device

    @staticmethod
    async def get_devices_by_topology(db: AsyncSession, topology_id: int, status: DeviceStatus = None) -> list:
        query = select(Device).where(Device.topology_id == topology_id)
        if status:
            query = query.where(Device.status == status)
        result = await db.execute(query)
        return list(result.scalars().all())

    _UPDATABLE_FIELDS = {"hostname", "mgmt_ip", "ssh_port", "device_type", "vendor", "model", "vrp_version", "network_role", "notes", "tags"}

    @staticmethod
    async def update_device(db: AsyncSession, device_id: int, data: dict) -> Device:
        device = await DeviceService.get_device(db, device_id)
        for key, value in data.items():
            if value is not None and key in DeviceService._UPDATABLE_FIELDS:
                setattr(device, key, value)
        await db.commit()
        await db.refresh(device)
        return device

    @staticmethod
    async def delete_device(db: AsyncSession, device_id: int):
        device = await DeviceService.get_device(db, device_id)
        await db.delete(device)
        await db.commit()

    @staticmethod
    async def update_device_status(db: AsyncSession, device_id: int, new_status: DeviceStatus) -> Device:
        device = await DeviceService.get_device(db, device_id)
        if not validate_status_transition(device.status, new_status):
            raise ValueError(f"非法状态流转: {device.status.value} -> {new_status.value}")
        device.status = new_status
        device.status_changed_at = datetime.now(timezone.utc)
        if new_status == DeviceStatus.ONLINE:
            device.last_seen_at = datetime.now(timezone.utc)
        await db.commit()
        await db.refresh(device)
        return device

    @staticmethod
    async def get_device_credentials(device: Device) -> dict:
        settings = get_settings()
        if device.username_encrypted:
            return {
                "username": credential_encryptor.decrypt(device.username_encrypted),
                "password": credential_encryptor.decrypt(device.password_encrypted),
                "enable": credential_encryptor.decrypt(device.enable_encrypted) if device.enable_encrypted else ""
            }
        return {
            "username": settings.device_default_username,
            "password": settings.device_default_password,
            "enable": settings.device_default_enable
        }

    @staticmethod
    async def check_device_health(db: AsyncSession, device_id: int, username: str = None, password: str = None) -> dict:
        """检查单台设备SSH连通性并更新状态"""
        device = await DeviceService.get_device(db, device_id)
        creds = await DeviceService.get_device_credentials(device)
        uname = username or creds["username"]
        pwd = password or creds["password"]
        if not uname or not pwd:
            return {"device_id": device_id, "hostname": device.hostname, "status": "unknown", "error": "无SSH凭证"}

        loop = asyncio.get_event_loop()
        settings = get_settings()
        is_alive = await loop.run_in_executor(None, _ssh_check_sync, device.mgmt_ip, device.ssh_port, uname, pwd, settings.ssh_connect_timeout)

        new_status = DeviceStatus.ONLINE if is_alive else DeviceStatus.OFFLINE
        old_status = device.status
        if old_status != new_status:
            device.status = new_status
            device.status_changed_at = datetime.now(timezone.utc)
            if new_status == DeviceStatus.ONLINE:
                device.last_seen_at = datetime.now(timezone.utc)
            await db.commit()

        logger.info("device_health_check", device_id=device_id, hostname=device.hostname, old=old_status.value, new=new_status.value)
        return {"device_id": device_id, "hostname": device.hostname, "status": new_status.value}

    @staticmethod
    async def check_all_devices_health(db: AsyncSession, topology_id: int = None, username: str = None, password: str = None) -> list:
        """批量获取设备健康状态（从数据库读取，不主动SSH连接）"""
        if topology_id:
            devices = await DeviceService.get_devices_by_topology(db, topology_id)
        else:
            result = await db.execute(select(Device))
            devices = list(result.scalars().all())

        return [
            {
                "device_id": d.id,
                "hostname": d.hostname,
                "status": d.status.value,
                "last_seen_at": d.last_seen_at.isoformat() if d.last_seen_at else None
            }
            for d in devices
        ]


class TopologyService:
    @staticmethod
    def _layout_key(topology_id: int, kind: str) -> str:
        return f"topology:{topology_id}:layout:{kind}"

    @staticmethod
    def _read_layout_positions(value: str | None, device_ids: set[int]) -> dict[str, dict[str, float]]:
        try:
            positions = json.loads(value or "{}")
        except json.JSONDecodeError:
            return {}
        if not isinstance(positions, dict):
            return {}
        return {
            str(device_id): {"x": position["x"], "y": position["y"]}
            for key, position in positions.items()
            if str(key).isdigit()
            and (device_id := int(key)) in device_ids
            and isinstance(position, dict)
            and isinstance(position.get("x"), (int, float))
            and isinstance(position.get("y"), (int, float))
            and 0 <= position["x"] <= 1
            and 0 <= position["y"] <= 1
        }

    @staticmethod
    async def get_layout(db: AsyncSession, topology_id: int) -> dict:
        await TopologyService.get_topology(db, topology_id)
        devices = await DeviceService.get_devices_by_topology(db, topology_id)
        device_ids = {device.id for device in devices}
        keys = [TopologyService._layout_key(topology_id, kind) for kind in ("draft", "published")]
        from modules.system.models import SystemConfig
        configs = (await db.execute(select(SystemConfig).where(SystemConfig.config_key.in_(keys)))).scalars().all()
        values = {config.config_key: config.config_value for config in configs}
        return {
            "draft_positions": TopologyService._read_layout_positions(values.get(keys[0]), device_ids),
            "published_positions": TopologyService._read_layout_positions(values.get(keys[1]), device_ids),
        }

    @staticmethod
    async def save_layout_draft(db: AsyncSession, topology_id: int, positions: dict[int, dict], username: str) -> dict:
        await TopologyService.get_topology(db, topology_id)
        device_ids = {device.id for device in await DeviceService.get_devices_by_topology(db, topology_id)}
        if not set(positions).issubset(device_ids):
            raise ValueError("布局包含不属于该拓扑的设备")
        serialized = {str(device_id): {"x": position.x, "y": position.y} for device_id, position in positions.items()}
        await SystemService.set_config(
            db,
            TopologyService._layout_key(topology_id, "draft"),
            json.dumps(serialized),
            "拓扑布局草稿",
            username,
        )
        return await TopologyService.get_layout(db, topology_id)

    @staticmethod
    async def publish_layout(db: AsyncSession, topology_id: int, username: str) -> dict:
        await TopologyService.get_topology(db, topology_id)
        from modules.system.models import SystemConfig
        draft = (await db.execute(select(SystemConfig).where(
            SystemConfig.config_key == TopologyService._layout_key(topology_id, "draft")
        ))).scalar_one_or_none()
        if draft is None:
            raise ValueError("没有可发布的布局草稿")
        await SystemService.set_config(
            db,
            TopologyService._layout_key(topology_id, "published"),
            draft.config_value,
            "已发布拓扑布局",
            username,
        )
        return await TopologyService.get_layout(db, topology_id)

    @staticmethod
    async def discover_via_lldp(db: AsyncSession, topology_id: int) -> dict:
        """Collect LLDP runtime state and record differences without changing baseline links."""
        from modules.device.topology_import import compare_topology_links

        devices = await DeviceService.get_devices_by_topology(db, topology_id)
        if not devices:
            return {"discovered": 0, "imported": 0, "links": [], "diff": {"missing": [], "unexpected": []}, "errors": ["拓扑下无设备"]}

        collected = await TopologyService._collect_lldp_observations(devices)
        names = {device.id: device.hostname for device in devices}
        baseline_links = [
            {
                "source_device": names[link.source_device_id],
                "source_interface": link.source_interface,
                "target_device": names[link.target_device_id],
                "target_interface": link.target_interface,
                "source_ip": link.source_ip,
                "target_ip": link.target_ip,
            }
            for link in await TopologyService.get_links(db, topology_id)
            if link.source_type == "baseline"
            and link.source_device_id in names
            and link.target_device_id in names
        ]
        diff = compare_topology_links(baseline_links, collected["observed_links"])
        diff_data = diff.model_dump()
        latest_version = (await db.execute(
            select(TopologyVersion)
            .where(TopologyVersion.topology_id == topology_id)
            .order_by(TopologyVersion.version.desc())
            .limit(1)
        )).scalar_one_or_none()
        status = "partial" if collected["ssh_failed"] else ("different" if diff.has_differences else "matched")
        check = TopologyRuntimeCheck(
            topology_id=topology_id,
            version_id=latest_version.id if latest_version else None,
            status=status,
            ssh_success=collected["ssh_success"],
            ssh_failed=collected["ssh_failed"],
            observed_links_json=json.dumps(collected["observed_links"], ensure_ascii=False),
            diff_json=json.dumps(diff_data, ensure_ascii=False),
            errors_json=json.dumps(collected["errors"], ensure_ascii=False),
        )
        db.add(check)
        await db.commit()
        logger.info(
            "lldp_runtime_check_complete",
            topology_id=topology_id,
            status=status,
            observed=len(collected["observed_links"]),
        )
        return {
            "check_id": check.id,
            "status": status,
            "discovered": len(collected["observed_links"]),
            "imported": 0,
            "ssh_success": collected["ssh_success"],
            "ssh_failed": collected["ssh_failed"],
            "links": collected["observed_links"],
            "diff": diff_data,
            "errors": collected["errors"],
        }

    @staticmethod
    async def _collect_lldp_observations(devices: list) -> dict:
        from engines.netmiko_exec import NetmikoExecutor
        from modules.device.lldp_parser import parse_lldp_neighbor_brief, build_neighbor_pairs
        from modules.device.readonly_commands import get_readonly_commands

        settings = get_settings()
        semaphore = asyncio.Semaphore(settings.topology_concurrent_ssh)

        async def collect(device):
            async with semaphore:
                credentials = await DeviceService.get_device_credentials(device)
                command = next(
                    item for item in get_readonly_commands(device.device_type.value, device.model)
                    if "lldp neighbor" in item
                )
                executor = NetmikoExecutor(
                    host=device.mgmt_ip,
                    port=device.ssh_port,
                    username=credentials["username"],
                    password=credentials["password"],
                    timeout=settings.ssh_connect_timeout,
                )
                try:
                    await executor.connect()
                    return device.hostname, await executor.send_command(command), None
                except Exception as exc:
                    return device.hostname, "", str(exc)
                finally:
                    await executor.disconnect()

        results = await asyncio.gather(*(collect(device) for device in devices))
        neighbors = {}
        errors = []
        ssh_success = 0
        known_hostnames = {device.hostname for device in devices}
        for hostname, output, error in results:
            if error:
                errors.append(f"{hostname}: {error}")
                continue
            ssh_success += 1
            parsed = [
                neighbor for neighbor in parse_lldp_neighbor_brief(output)
                if neighbor["neighbor_device"] in known_hostnames
            ]
            if parsed:
                neighbors[hostname] = parsed
        observed_links = [
            {
                "source_device": link["src_dev"],
                "source_interface": link["src_if"],
                "target_device": link["dst_dev"],
                "target_interface": link["dst_if"],
                "source_ip": None,
                "target_ip": None,
                "link_type": link["link_type"],
            }
            for link in build_neighbor_pairs(neighbors)
        ]
        return {
            "observed_links": observed_links,
            "ssh_success": ssh_success,
            "ssh_failed": len(devices) - ssh_success,
            "errors": errors,
        }

    @staticmethod
    async def get_latest_runtime_check(db: AsyncSession, topology_id: int) -> dict | None:
        check = (await db.execute(
            select(TopologyRuntimeCheck)
            .where(TopologyRuntimeCheck.topology_id == topology_id)
            .order_by(TopologyRuntimeCheck.created_at.desc(), TopologyRuntimeCheck.id.desc())
            .limit(1)
        )).scalar_one_or_none()
        if not check:
            return None
        errors = json.loads(check.errors_json or "[]")
        return {
            "check_id": check.id,
            "status": check.status,
            "ssh_success": check.ssh_success,
            "ssh_failed": check.ssh_failed,
            "links": json.loads(check.observed_links_json),
            "diff": json.loads(check.diff_json),
            "errors": errors if isinstance(errors, list) else [json.dumps(errors, ensure_ascii=False, sort_keys=True)],
            "created_at": check.created_at,
        }

    @staticmethod
    async def create_topology(db: AsyncSession, data: dict) -> Topology:
        topology = Topology(**data)
        db.add(topology)
        await db.commit()
        await db.refresh(topology)
        return topology

    @staticmethod
    async def get_topology(db: AsyncSession, topology_id: int) -> Topology:
        topology = await db.get(Topology, topology_id)
        if not topology:
            raise ValueError(f"拓扑不存在: {topology_id}")
        return topology

    @staticmethod
    async def list_topologies(db: AsyncSession) -> list:
        result = await db.execute(select(Topology).where(Topology.status == "active"))
        return list(result.scalars().all())

    @staticmethod
    async def add_link(db: AsyncSession, topology_id: int, source_id: int, source_if: str, target_id: int, target_if: str, discovery_source: str = "manual") -> TopologyLink:
        link = TopologyLink(topology_id=topology_id, source_device_id=source_id, source_interface=source_if, target_device_id=target_id, target_interface=target_if, discovery_source=discovery_source)
        db.add(link)
        await db.commit()
        await db.refresh(link)
        return link

    @staticmethod
    async def get_links(db: AsyncSession, topology_id: int) -> list:
        result = await db.execute(select(TopologyLink).where(TopologyLink.topology_id == topology_id))
        return list(result.scalars().all())
