"""Topology baseline import, versioning, diff, and rollback services."""
import json
from collections import Counter, defaultdict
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
    TopologyRuntimeCheck,
    TopologyVersion,
)
from modules.device.schemas import ImportIssue, TopologyImportPreview
from modules.device.topology_import import TopologyExcelParser
from modules.device.lldp_parser import normalize_interface_name


def _device_type(hostname: str) -> DeviceType:
    return DeviceType.SWITCH_L3 if hostname.upper().startswith("S-") else DeviceType.ROUTER


def _network_role(hostname: str) -> str:
    name = hostname.upper()
    if name.startswith(("BB-", "PB-")):
        return "core"
    if name.startswith("S-"):
        return "access"
    return "aggregation"


def _canonical_pair(link: dict) -> frozenset[str]:
    return frozenset((link["source_device"], link["target_device"]))


def _canonical_link(link: dict) -> tuple:
    source = (link["source_device"], normalize_interface_name(link["source_interface"]))
    target = (link["target_device"], normalize_interface_name(link["target_interface"]))
    source_ip, target_ip = link.get("source_ip"), link.get("target_ip")
    if target < source:
        source, target = target, source
        source_ip, target_ip = target_ip, source_ip
    return (
        *source,
        *target,
        source_ip,
        target_ip,
        link.get("link_type"),
        link.get("status"),
        link.get("discovery_source"),
        link.get("source_type"),
    )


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
    old_links = defaultdict(Counter)
    new_links = defaultdict(Counter)
    for item in previous["links"]:
        old_links[_canonical_pair(item)][_canonical_link(item)] += 1
    for item in current["links"]:
        new_links[_canonical_pair(item)][_canonical_link(item)] += 1
    common_devices = old_devices.keys() & new_devices.keys()
    added_links = removed_links = changed_links = 0
    for pair in old_links.keys() | new_links.keys():
        old_remaining = old_links[pair] - new_links[pair]
        new_remaining = new_links[pair] - old_links[pair]
        changed = min(old_remaining.total(), new_remaining.total())
        changed_links += changed
        removed_links += old_remaining.total() - changed
        added_links += new_remaining.total() - changed
    return {
        "added_devices": len(new_devices.keys() - old_devices.keys()),
        "removed_devices": len(old_devices.keys() - new_devices.keys()),
        "changed_devices": sum(old_devices[key] != new_devices[key] for key in common_devices),
        "added_links": added_links,
        "removed_links": removed_links,
        "changed_links": changed_links,
    }


class TopologyBaselineService:
    @staticmethod
    async def preview(db: AsyncSession, topology_id: int, content: bytes) -> TopologyImportPreview:
        if not await db.get(Topology, topology_id):
            raise ValueError(f"拓扑不存在: {topology_id}")
        preview = TopologyExcelParser.parse(content)

        imported_names = {item.hostname for item in preview.devices}
        imported_ips = {item.mgmt_ip: item.hostname for item in preview.devices}
        if imported_ips:
            result = await db.execute(select(Device).where(Device.mgmt_ip.in_(imported_ips)))
            for device in result.scalars():
                if device.hostname not in imported_names or imported_ips[device.mgmt_ip] != device.hostname:
                    preview.issues.append(ImportIssue(
                        code="database_ip_conflict",
                        message=f"管理IP已被其他设备使用: {device.mgmt_ip}",
                    ))
        preview.current_device_count = (await db.execute(
            select(func.count(Device.id)).where(Device.topology_id == topology_id)
        )).scalar_one()
        preview.current_link_count = (await db.execute(
            select(func.count(TopologyLink.id)).where(TopologyLink.topology_id == topology_id)
        )).scalar_one()
        preview.replaced_link_count = (await db.execute(
            select(func.count(TopologyLink.id)).where(
                TopologyLink.topology_id == topology_id,
                TopologyLink.source_type == "baseline",
                TopologyLink.link_type != "management",
            )
        )).scalar_one()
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
        snapshot_names = {item["hostname"] for item in snapshot["devices"]}
        await db.execute(delete(TopologyLink).where(TopologyLink.topology_id == topology_id))
        for device in existing:
            if device.hostname not in snapshot_names:
                await db.delete(device)
        devices = {device.hostname: device for device in existing if device.hostname in snapshot_names}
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
                source_type=item.get("source_type") or "baseline",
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

        await db.execute(select(Topology).where(Topology.id == topology_id).with_for_update())

        latest = await TopologyBaselineService._latest_version(db, topology_id)
        previous = json.loads(latest.snapshot_json) if latest else await TopologyBaselineService._snapshot(db, topology_id)
        if latest is None and (previous["devices"] or previous["links"]):
            latest = TopologyVersion(
                topology_id=topology_id,
                version=1,
                batch_id=str(uuid4()),
                source_name="pre-import-baseline",
                source_type="pre_import",
                snapshot_json=json.dumps(previous, ensure_ascii=False, sort_keys=True),
                summary_json=json.dumps(snapshot_diff(None, previous), ensure_ascii=False, sort_keys=True),
                created_by=user_id,
            )
            db.add(latest)
            await db.flush()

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
        await db.flush()
        return {
            "version": version_number,
            "batch_id": version.batch_id,
            "device_count": len(preview.devices),
            "link_count": len(preview.links),
            "diff": diff,
        }

    @staticmethod
    async def confirm_runtime_baseline(
        db: AsyncSession,
        topology_id: int,
        runtime_check_id: int,
        user_id: int,
    ) -> dict:
        """Promote one complete, user-confirmed eNSP runtime check to the baseline."""
        check = await db.get(TopologyRuntimeCheck, runtime_check_id)
        if not check or check.topology_id != topology_id:
            raise ValueError(f"运行态校验不存在: {runtime_check_id}")
        if check.version_id:
            raise ValueError("该运行态校验已固化为基线")
        if check.ssh_failed or not check.ssh_success:
            raise ValueError("运行态校验未完成，SSH必须全部成功后才能固化基线")

        await db.execute(select(Topology).where(Topology.id == topology_id).with_for_update())
        devices = {
            device.hostname: device
            for device in (await db.execute(
                select(Device).where(Device.topology_id == topology_id)
            )).scalars()
        }
        if check.ssh_success != len(devices):
            raise ValueError("运行态校验设备数与当前拓扑不一致，不能固化基线")
        observed_links = json.loads(check.observed_links_json)
        if not observed_links:
            raise ValueError("运行态校验没有可确认的链路")
        for link in observed_links:
            if link.get("source_device") not in devices or link.get("target_device") not in devices:
                raise ValueError("运行态校验包含当前拓扑未知设备")

        latest = await TopologyBaselineService._latest_version(db, topology_id)
        previous = json.loads(latest.snapshot_json) if latest else await TopologyBaselineService._snapshot(db, topology_id)
        if latest is None:
            previous_version = TopologyVersion(
                topology_id=topology_id,
                version=1,
                batch_id=str(uuid4()),
                source_name="pre-runtime-confirmation",
                source_type="pre_runtime_confirmation",
                snapshot_json=json.dumps(previous, ensure_ascii=False, sort_keys=True),
                summary_json=json.dumps(snapshot_diff(None, previous), ensure_ascii=False, sort_keys=True),
                created_by=user_id,
            )
            db.add(previous_version)
            await db.flush()
            latest = previous_version

        await db.execute(delete(TopologyLink).where(
            TopologyLink.topology_id == topology_id,
            TopologyLink.source_type == "baseline",
        ))
        for link in observed_links:
            db.add(TopologyLink(
                topology_id=topology_id,
                source_device_id=devices[link["source_device"]].id,
                source_interface=link["source_interface"],
                target_device_id=devices[link["target_device"]].id,
                target_interface=link["target_interface"],
                source_ip=link.get("source_ip"),
                target_ip=link.get("target_ip"),
                link_type=link.get("link_type") or "physical",
                status="up",
                discovery_source="ensp",
                source_type="baseline",
            ))
        await db.flush()

        current = await TopologyBaselineService._snapshot(db, topology_id)
        version = TopologyVersion(
            topology_id=topology_id,
            version=latest.version + 1,
            batch_id=str(uuid4()),
            source_name=f"ensp-runtime-check-{check.id}",
            source_type="ensp",
            snapshot_json=json.dumps(current, ensure_ascii=False, sort_keys=True),
            summary_json=json.dumps(snapshot_diff(previous, current), ensure_ascii=False, sort_keys=True),
            created_by=user_id,
        )
        db.add(version)
        await db.flush()
        check.version_id = version.id
        return {
            "version": version.version,
            "runtime_check_id": check.id,
            "device_count": len(devices),
            "link_count": len(observed_links),
            "diff": snapshot_diff(previous, current),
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
        await db.execute(select(Topology).where(Topology.id == topology_id).with_for_update())
        latest = await TopologyBaselineService._latest_version(db, topology_id)
        snapshot = json.loads(target.snapshot_json)
        await TopologyBaselineService._restore_snapshot(db, topology_id, snapshot)
        restored = await TopologyBaselineService._snapshot(db, topology_id)
        if any(snapshot_diff(snapshot, restored).values()):
            raise ValueError("拓扑回滚结果与目标版本不一致")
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
        await db.flush()
        return {
            "version": new_version_number,
            "rollback_of_version": version_number,
            "diff": diff,
        }
