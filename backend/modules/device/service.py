"""设备管理模块服务"""
from datetime import datetime
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from core.security import credential_encryptor
from core.config import get_settings
from core.logger import get_logger
from modules.device.models import Device, Topology, TopologyLink, DeviceStatus, validate_status_transition

logger = get_logger("topology")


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
