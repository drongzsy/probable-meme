"""设备管理模块服务"""
import asyncio
import socket
from datetime import datetime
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

    @staticmethod
    async def update_device(db: AsyncSession, device_id: int, data: dict) -> Device:
        device = await DeviceService.get_device(db, device_id)
        for key, value in data.items():
            if value is not None and hasattr(device, key):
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
        device.status_changed_at = datetime.utcnow()
        if new_status == DeviceStatus.ONLINE:
            device.last_seen_at = datetime.utcnow()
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
            device.status_changed_at = datetime.utcnow()
            if new_status == DeviceStatus.ONLINE:
                device.last_seen_at = datetime.utcnow()
            await db.commit()

        logger.info("device_health_check", device_id=device_id, hostname=device.hostname, old=old_status.value, new=new_status.value)
        return {"device_id": device_id, "hostname": device.hostname, "status": new_status.value}

    @staticmethod
    async def check_all_devices_health(db: AsyncSession, topology_id: int = None, username: str = None, password: str = None) -> list:
        """批量检查所有设备健康状态"""
        if topology_id:
            devices = await DeviceService.get_devices_by_topology(db, topology_id)
        else:
            result = await db.execute(select(Device))
            devices = list(result.scalars().all())

        results = []
        for device in devices:
            try:
                r = await DeviceService.check_device_health(db, device.id, username, password)
                results.append(r)
            except Exception as e:
                results.append({"device_id": device.id, "hostname": device.hostname, "status": "error", "error": str(e)})
        return results


class TopologyService:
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
