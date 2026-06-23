"""设备管理模块服务"""
import asyncio
import socket
from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from core.security import credential_encryptor
from core.config import get_settings
from core.logger import get_logger
from modules.device.models import Device, Topology, TopologyLink, DeviceStatus, validate_status_transition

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
    async def discover_via_lldp(db: AsyncSession, topology_id: int) -> dict:
        """SSH连接所有设备执行 display lldp neighbor brief，解析结果，更新topology_link表"""
        import socket
        import paramiko
        import re
        from modules.device.lldp_parser import parse_lldp_neighbor_brief, build_neighbor_pairs

        # 获取拓扑下所有设备
        devices = await DeviceService.get_devices_by_topology(db, topology_id)
        if not devices:
            return {"discovered": 0, "imported": 0, "links": [], "errors": ["拓扑下无设备"]}

        settings = get_settings()
        loop = asyncio.get_event_loop()

        # 构建 hostname->device 映射
        hostname_map = {d.hostname: d for d in devices}

        # SSH连接每台设备获取LLDP邻居
        all_neighbors = {}  # hostname -> [neighbor_dicts]
        errors = []
        ssh_success = 0
        ssh_failed = 0

        async def _ssh_get_lldp(device):
            """SSH连接设备执行display lldp neighbor brief"""
            creds = await DeviceService.get_device_credentials(device)
            username = creds["username"]
            password = creds["password"]
            ip = device.mgmt_ip
            port = device.ssh_port
            timeout = settings.ssh_connect_timeout

            def _do_ssh():
                client = paramiko.SSHClient()
                client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
                try:
                    # 先尝试password认证
                    try:
                        client.connect(hostname=ip, port=port, username=username,
                                       password=password, timeout=timeout,
                                       allow_agent=False, look_for_keys=False)
                    except paramiko.AuthenticationException:
                        # 回退keyboard-interactive（华为路由器）
                        client.close()
                        sock = socket.create_connection((ip, port), timeout=timeout)
                        transport = paramiko.Transport(sock)
                        transport.connect()
                        def handler(title, instructions, prompt_list):
                            return [password] * len(prompt_list)
                        transport.auth_interactive(username, handler)
                        if not transport.is_authenticated():
                            transport.close()
                            raise paramiko.AuthenticationException("keyboard-interactive认证失败")
                        client._transport = transport

                    # 执行命令
                    stdin, stdout, stderr = client.exec_command(
                        "display lldp neighbor brief", timeout=settings.ssh_command_timeout
                    )
                    output = stdout.read().decode("utf-8", errors="replace")
                    return output
                finally:
                    client.close()

            return await loop.run_in_executor(None, _do_ssh)

        # 并发SSH获取LLDP信息
        sem = asyncio.Semaphore(settings.topology_concurrent_ssh)

        async def _fetch_with_semaphore(device):
            async with sem:
                try:
                    output = await _ssh_get_lldp(device)
                    return device.hostname, output
                except Exception as e:
                    return device.hostname, f"ERROR: {e}"

        tasks = [_fetch_with_semaphore(d) for d in devices]
        results = await asyncio.gather(*tasks)

        for hostname, output in results:
            if isinstance(output, str) and output.startswith("ERROR:"):
                ssh_failed += 1
                errors.append(f"{hostname}: {output}")
                continue
            if "Error" in output and "Unrecognized" in output:
                ssh_failed += 1
                errors.append(f"{hostname}: LLDP未启用")
                continue
            neighbors = parse_lldp_neighbor_brief(output)
            if neighbors:
                all_neighbors[hostname] = neighbors
                ssh_success += 1
            else:
                errors.append(f"{hostname}: 无LLDP邻居")
                ssh_success += 1

        logger.info("lldp_discovery_ssh_done", topology_id=topology_id,
                     success=ssh_success, failed=ssh_failed, neighbors=len(all_neighbors))

        # 构建链路对（去重）
        discovered_links = build_neighbor_pairs(all_neighbors)

        # 清空旧链路，导入新链路
        from sqlalchemy import text
        await db.execute(text("DELETE FROM topology_link WHERE topology_id=:tid"), {"tid": topology_id})
        await db.flush()

        imported = 0
        imported_links = []
        for link in discovered_links:
            src_hostname = link["src_dev"]
            dst_hostname = link["dst_dev"]
            if src_hostname not in hostname_map or dst_hostname not in hostname_map:
                errors.append(f"设备不在拓扑中: {src_hostname} -> {dst_hostname}")
                continue

            new_link = TopologyLink(
                topology_id=topology_id,
                source_device_id=hostname_map[src_hostname].id,
                source_interface=link["src_if"],
                target_device_id=hostname_map[dst_hostname].id,
                target_interface=link["dst_if"],
                link_type=link["link_type"],
                status="up",
                discovery_source="lldp",
            )
            db.add(new_link)
            imported += 1
            imported_links.append(link)

        await db.commit()

        logger.info("lldp_discovery_complete", topology_id=topology_id,
                     discovered=len(discovered_links), imported=imported)

        return {
            "discovered": len(discovered_links),
            "imported": imported,
            "ssh_success": ssh_success,
            "ssh_failed": ssh_failed,
            "links": imported_links,
            "errors": errors,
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
