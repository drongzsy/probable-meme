"""Topology baseline import, versioning, diff, and rollback services."""
import json
from pathlib import Path
from uuid import uuid4

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from modules.device.models import (
    Device,
    DeviceStatus,
    DeviceType,
    DeviceVendor,
    Topology,
    TopologyLink,
    TopologyVersion,
)
from modules.device.schemas import ImportIssue, TopologyImportPreview
from modules.device.topology_import import TopologyExcelParser


def _device_type(hostname: str) -> DeviceType:
    return DeviceType.SWITCH_L2 if hostname.upper().startswith("S-") else DeviceType.ROUTER


def _network_role(hostname: str) -> str:
    name = hostname.upper()
    if name.startswith(("BB-", "PB-")):
        return "core"
    if name.startswith("S-"):
        return "access"
    return "aggregation"


def _canonical_pair(link: dict) -> frozenset[str]:
    return frozenset((link["source_device"], link["target_device"]))


def snapshot_diff(previous: dict | None, current: dict) -> dict:
    if not previous:
        return {
            "added_devices": len(current["devices"]),
            "removed_devices": 0,
            "changed_devices": 0,
            "added_links": len(current["links"]),
            "removed_links": 0,
            "changed_links": 0,
        }

    old_devices = {item["hostname"]: item for item in previous["devices"]}
    new_devices = {item["hostname"]: item for item in current["devices"]}
    old_links = {_canonical_pair(item): item for item in previous["links"]}
    new_links = {_canonical_pair(item): item for item in current["links"]}
    common_devices = old_devices.keys() & new_devices.keys()
    common_links = old_links.keys() & new_links.keys()
    return {
        "added_devices": len(new_devices.keys() - old_devices.keys()),
        "removed_devices": len(old_devices.keys() - new_devices.keys()),
        "changed_devices": sum(old_devices[key] != new_devices[key] for key in common_devices),
        "added_links": len(new_links.keys() - old_links.keys()),
        "removed_links": len(old_links.keys() - new_links.keys()),
        "changed_links": sum(old_links[key] != new_links[key] for key in common_links),
    }


class TopologyBaselineService:
    @staticmethod
    async def preview(db: AsyncSession, topology_id: int, content: bytes) -> TopologyImportPreview:
        if not await db.get(Topology, topology_id):
            raise ValueError(f"拓扑不存在: {topology_id}")
        preview = TopologyExcelParser.parse(content)
        if not preview.devices:
            return preview

        imported_names = {item.hostname for item in preview.devices}
        imported_ips = {item.mgmt_ip: item.hostname for item in preview.devices}
        result = await db.execute(select(Device).where(Device.mgmt_ip.in_(imported_ips)))
        for device in result.scalars():
            if device.hostname not in imported_names or imported_ips[device.mgmt_ip] != device.hostname:
                preview.issues.append(ImportIssue(
                    code="database_ip_conflict",
                    message=f"管理IP已被其他设备使用: {device.mgmt_ip}",
                ))
        preview.is_valid = not preview.issues
        return preview

    @staticmethod
    async def _snapshot(db: AsyncSession, topology_id: int) -> dict:
        devices = list((await db.execute(
            select(Device).where(Device.topology_id == topology_id).order_by(Device.hostname)
        )).scalars())
        links = list((await db.execute(
            select(TopologyLink).where(TopologyLink.topology_id == topology_id).order_by(TopologyLink.id)
        )).scalars())
        names = {device.id: device.hostname for device in devices}
        return {
            "devices": [
                {
                    "hostname": device.hostname,
                    "mgmt_ip": device.mgmt_ip,
                    "ssh_port": device.ssh_port,
                    "device_type": device.device_type.value,
                    "vendor": device.vendor.value,
                    "network_role": device.network_role,
                    "notes": device.notes,
                }
                for device in devices
            ],
            "links": [
                {
                    "source_device": names[link.source_device_id],
                    "source_interface": link.source_interface,
                    "target_device": names[link.target_device_id],
                    "target_interface": link.target_interface,
                    "source_ip": link.source_ip,
                    "target_ip": link.target_ip,
                    "link_type": link.link_type,
                    "status": link.status,
                    "discovery_source": link.discovery_source,
                    "source_type": link.source_type,
                }
                for link in links
                if link.source_device_id in names and link.target_device_id in names
            ],
        }

    @staticmethod
    async def _latest_version(db: AsyncSession, topology_id: int) -> TopologyVersion | None:
        return (await db.execute(
            select(TopologyVersion)
            .where(TopologyVersion.topology_id == topology_id)
            .order_by(TopologyVersion.version.desc())
            .limit(1)
        )).scalar_one_or_none()

    @staticmethod
    async def _restore_snapshot(db: AsyncSession, topology_id: int, snapshot: dict) -> None:
        existing = list((await db.execute(
            select(Device).where(Device.topology_id == topology_id)
        )).scalars())
        devices = {device.hostname: device for device in existing}
        for item in snapshot["devices"]:
            device = devices.get(item["hostname"])
            if device is None:
                device = Device(
                    hostname=item["hostname"],
                    mgmt_ip=item["mgmt_ip"],
                    topology_id=topology_id,
                    device_type=DeviceType(item["device_type"]),
                    vendor=DeviceVendor(item["vendor"]),
                    status=DeviceStatus.UNKNOWN,
                )
                db.add(device)
                devices[device.hostname] = device
            device.mgmt_ip = item["mgmt_ip"]
            device.ssh_port = item.get("ssh_port", 22)
            device.device_type = DeviceType(item["device_type"])
            device.vendor = DeviceVendor(item["vendor"])
            device.network_role = item.get("network_role") or "access"
            device.notes = item.get("notes")
        await db.flush()

        await db.execute(delete(TopologyLink).where(
            TopologyLink.topology_id == topology_id,
            TopologyLink.source_type == "baseline",
        ))
        for item in snapshot["links"]:
            source = devices.get(item["source_device"])
            target = devices.get(item["target_device"])
            if not source or not target:
                continue
            db.add(TopologyLink(
                topology_id=topology_id,
                source_device_id=source.id,
                source_interface=item["source_interface"],
                target_device_id=target.id,
                target_interface=item["target_interface"],
                source_ip=item.get("source_ip"),
                target_ip=item.get("target_ip"),
                link_type=item.get("link_type") or "physical",
                status=item.get("status") or "up",
                discovery_source=item.get("discovery_source") or "excel",
                source_type="baseline",
            ))
        topology = await db.get(Topology, topology_id)
        topology.device_count = len(snapshot["devices"])
        await db.flush()

    @staticmethod
    async def import_workbook(
        db: AsyncSession,
        topology_id: int,
        content: bytes,
        source_name: str,
        user_id: int,
    ) -> dict:
        preview = await TopologyBaselineService.preview(db, topology_id, content)
        if not preview.is_valid:
            raise ValueError("; ".join(issue.message for issue in preview.issues))

        existing = list((await db.execute(
            select(Device).where(Device.topology_id == topology_id)
        )).scalars())
        devices = {device.hostname: device for device in existing}
        for item in preview.devices:
            device = devices.get(item.hostname)
            if device is None:
                device = Device(
                    hostname=item.hostname,
                    mgmt_ip=item.mgmt_ip,
                    topology_id=topology_id,
                    device_type=_device_type(item.hostname),
                    vendor=DeviceVendor.HUAWEI,
                    status=DeviceStatus.UNKNOWN,
                    network_role=_network_role(item.hostname),
                )
                db.add(device)
                devices[item.hostname] = device
            device.mgmt_ip = item.mgmt_ip
            device.notes = item.notes
        await db.flush()

        await db.execute(delete(TopologyLink).where(
            TopologyLink.topology_id == topology_id,
            TopologyLink.source_type == "baseline",
            TopologyLink.link_type != "management",
        ))
        for item in preview.links:
            db.add(TopologyLink(
                topology_id=topology_id,
                source_device_id=devices[item.source_device].id,
                source_interface=item.source_interface,
                target_device_id=devices[item.target_device].id,
                target_interface=item.target_interface,
                source_ip=item.source_ip,
                target_ip=item.target_ip,
                link_type="physical",
                status="up",
                discovery_source="excel",
                source_type="baseline",
            ))
        topology = await db.get(Topology, topology_id)
        topology.device_count = len(preview.devices)
        await db.flush()

        current = await TopologyBaselineService._snapshot(db, topology_id)
        latest = await TopologyBaselineService._latest_version(db, topology_id)
        previous = json.loads(latest.snapshot_json) if latest else None
        diff = snapshot_diff(previous, current)
        version_number = (latest.version + 1) if latest else 1
        version = TopologyVersion(
            topology_id=topology_id,
            version=version_number,
            batch_id=str(uuid4()),
            source_name=Path(source_name).name[:255] or "baseline.xlsx",
            source_type="excel",
            snapshot_json=json.dumps(current, ensure_ascii=False, sort_keys=True),
            summary_json=json.dumps(diff, ensure_ascii=False, sort_keys=True),
            created_by=user_id,
        )
        db.add(version)
        await db.commit()
        return {
            "version": version_number,
            "batch_id": version.batch_id,
            "device_count": len(preview.devices),
            "link_count": len(preview.links),
            "diff": diff,
        }

    @staticmethod
    async def list_versions(db: AsyncSession, topology_id: int) -> list[dict]:
        versions = list((await db.execute(
            select(TopologyVersion)
            .where(TopologyVersion.topology_id == topology_id)
            .order_by(TopologyVersion.version.desc())
        )).scalars())
        version_by_id = {item.id: item.version for item in versions}
        return [
            {
                "id": item.id,
                "version": item.version,
                "batch_id": item.batch_id,
                "source_name": item.source_name,
                "source_type": item.source_type,
                "summary": json.loads(item.summary_json or "{}"),
                "rollback_of_version": version_by_id.get(item.rollback_of_id),
                "created_at": item.created_at,
            }
            for item in versions
        ]

    @staticmethod
    async def diff_version(db: AsyncSession, topology_id: int, version_number: int) -> dict:
        version = (await db.execute(select(TopologyVersion).where(
            TopologyVersion.topology_id == topology_id,
            TopologyVersion.version == version_number,
        ))).scalar_one_or_none()
        if not version:
            raise ValueError(f"拓扑版本不存在: {version_number}")
        current = await TopologyBaselineService._snapshot(db, topology_id)
        return snapshot_diff(json.loads(version.snapshot_json), current)

    @staticmethod
    async def rollback(
        db: AsyncSession,
        topology_id: int,
        version_number: int,
        user_id: int,
    ) -> dict:
        target = (await db.execute(select(TopologyVersion).where(
            TopologyVersion.topology_id == topology_id,
            TopologyVersion.version == version_number,
        ))).scalar_one_or_none()
        if not target:
            raise ValueError(f"拓扑版本不存在: {version_number}")
        latest = await TopologyBaselineService._latest_version(db, topology_id)
        snapshot = json.loads(target.snapshot_json)
        await TopologyBaselineService._restore_snapshot(db, topology_id, snapshot)
        restored = await TopologyBaselineService._snapshot(db, topology_id)
        diff = snapshot_diff(json.loads(latest.snapshot_json) if latest else None, restored)
        new_version_number = (latest.version + 1) if latest else 1
        version = TopologyVersion(
            topology_id=topology_id,
            version=new_version_number,
            batch_id=str(uuid4()),
            source_name=f"rollback-v{version_number}",
            source_type="rollback",
            snapshot_json=json.dumps(restored, ensure_ascii=False, sort_keys=True),
            summary_json=json.dumps(diff, ensure_ascii=False, sort_keys=True),
            created_by=user_id,
            rollback_of_id=target.id,
        )
        db.add(version)
        await db.commit()
        return {
            "version": new_version_number,
            "rollback_of_version": version_number,
            "diff": diff,
        }
