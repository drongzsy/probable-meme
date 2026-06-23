"""设备管理模块路由"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Optional
from core.database import get_async_session
from core.dependencies import get_current_user
from modules.device.service import DeviceService, TopologyService
from modules.device.schemas import DeviceCreate, DeviceUpdate, DeviceResponse, TopologyCreate, TopologyResponse, TopologyLinkResponse, TopologyLinkCreate
from modules.device.models import DeviceStatus

router = APIRouter(tags=["设备管理"])


@router.get("/devices", response_model=list[DeviceResponse])
async def list_devices(topology_id: Optional[int] = Query(None), status: Optional[str] = Query(None), db: AsyncSession = Depends(get_async_session), current_user: dict = Depends(get_current_user)):
    if topology_id:
        device_status = DeviceStatus(status) if status else None
        devices = await DeviceService.get_devices_by_topology(db, topology_id, device_status)
    else:
        from sqlalchemy import select
        from modules.device.models import Device
        query = select(Device)
        if status:
            query = query.where(Device.status == DeviceStatus(status))
        result = await db.execute(query)
        devices = list(result.scalars().all())
    return devices


@router.post("/devices", response_model=DeviceResponse)
async def create_device(data: DeviceCreate, db: AsyncSession = Depends(get_async_session), current_user: dict = Depends(get_current_user)):
    if current_user["role"] not in ["admin"]:
        raise HTTPException(status_code=403, detail="需要管理员权限")
    try:
        device = await DeviceService.create_device(db, data.model_dump())
        return device
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/devices/{device_id}", response_model=DeviceResponse)
async def get_device(device_id: int, db: AsyncSession = Depends(get_async_session), current_user: dict = Depends(get_current_user)):
    try:
        return await DeviceService.get_device(db, device_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.put("/devices/{device_id}", response_model=DeviceResponse)
async def update_device(device_id: int, data: DeviceUpdate, db: AsyncSession = Depends(get_async_session), current_user: dict = Depends(get_current_user)):
    if current_user["role"] not in ["admin"]:
        raise HTTPException(status_code=403, detail="需要管理员权限")
    try:
        return await DeviceService.update_device(db, device_id, data.model_dump(exclude_unset=True))
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.delete("/devices/{device_id}")
async def delete_device(device_id: int, db: AsyncSession = Depends(get_async_session), current_user: dict = Depends(get_current_user)):
    if current_user["role"] not in ["admin"]:
        raise HTTPException(status_code=403, detail="需要管理员权限")
    try:
        await DeviceService.delete_device(db, device_id)
        return {"message": "设备已删除"}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.put("/devices/{device_id}/status")
async def update_device_status(device_id: int, status: str, db: AsyncSession = Depends(get_async_session), current_user: dict = Depends(get_current_user)):
    if current_user["role"] != "admin":
        raise HTTPException(status_code=403, detail="需要管理员权限")
    try:
        return await DeviceService.update_device_status(db, device_id, DeviceStatus(status))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/topologies", response_model=list[TopologyResponse])
async def list_topologies(db: AsyncSession = Depends(get_async_session), current_user: dict = Depends(get_current_user)):
    return await TopologyService.list_topologies(db)


@router.post("/topologies", response_model=TopologyResponse)
async def create_topology(data: TopologyCreate, db: AsyncSession = Depends(get_async_session), current_user: dict = Depends(get_current_user)):
    if current_user["role"] not in ["admin"]:
        raise HTTPException(status_code=403, detail="需要管理员权限")
    return await TopologyService.create_topology(db, data.model_dump())


@router.get("/topologies/{topology_id}", response_model=TopologyResponse)
async def get_topology(topology_id: int, db: AsyncSession = Depends(get_async_session), current_user: dict = Depends(get_current_user)):
    try:
        return await TopologyService.get_topology(db, topology_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/devices/health-check")
async def check_all_devices_health(
    topology_id: Optional[int] = Query(None),
    db: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user)
):
    """批量检查所有设备SSH健康状态并更新（从配置获取凭证，不暴露密码）"""
    results = await DeviceService.check_all_devices_health(db, topology_id)
    return {"total": len(results), "results": results}


@router.get("/topologies/{topology_id}/links", response_model=list[TopologyLinkResponse])
async def get_topology_links(topology_id: int, db: AsyncSession = Depends(get_async_session), current_user: dict = Depends(get_current_user)):
    return await TopologyService.get_links(db, topology_id)


@router.post("/topologies/{topology_id}/discover")
async def discover_topology_links(topology_id: int, db: AsyncSession = Depends(get_async_session), current_user: dict = Depends(get_current_user)):
    """LLDP自动发现拓扑链路 - SSH连接所有设备执行display lldp neighbor brief，解析结果更新拓扑"""
    if current_user["role"] not in ["admin"]:
        raise HTTPException(status_code=403, detail="需要管理员权限")
    try:
        result = await TopologyService.discover_via_lldp(db, topology_id)
        return result
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"LLDP发现失败: {str(e)}")


@router.post("/topologies/{topology_id}/links")
async def create_topology_link(topology_id: int, data: TopologyLinkCreate, db: AsyncSession = Depends(get_async_session), current_user: dict = Depends(get_current_user)):
    """创建拓扑链路"""
    try:
        link = await TopologyService.add_link(
            db, topology_id,
            data.source_device_id, data.source_interface,
            data.target_device_id, data.target_interface,
            data.discovery_source
        )
        return {
            "id": link.id,
            "source_device_id": link.source_device_id,
            "source_interface": link.source_interface,
            "target_device_id": link.target_device_id,
            "target_interface": link.target_interface,
            "link_type": link.link_type,
            "status": link.status
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/topologies/{topology_id}/links/bulk-import")
async def bulk_import_topology_links(topology_id: int, db: AsyncSession = Depends(get_async_session), current_user: dict = Depends(get_current_user)):
    """批量导入拓扑链路 - 从预定义的互联关系数据导入"""
    if current_user["role"] not in ["admin"]:
        raise HTTPException(status_code=403, detail="需要管理员权限")

    # 检查是否已有链路
    existing = await TopologyService.get_links(db, topology_id)
    if existing:
        return {"message": f"拓扑已有{len(existing)}条链路，跳过导入", "imported": 0}

    # 获取所有设备，建立 hostname -> id 映射
    from sqlalchemy import select
    from modules.device.models import Device
    result = await db.execute(select(Device).where(Device.topology_id == topology_id))
    devices = {d.hostname: d.id for d in result.scalars().all()}

    # 预定义的互联关系（原始27条）
    links_data = [
        ("BB-1", "GE3/0/0", "BB-2", "GE3/0/0"),
        ("BB-1", "GE3/0/1", "PB-1", "GE3/0/1"),
        ("BB-1", "GE3/0/2", "C-1", "GE3/0/2"),
        ("BB-2", "GE3/0/1", "PB-2", "GE3/0/1"),
        ("BB-2", "GE3/0/2", "C-2", "GE3/0/2"),
        ("PB-1", "GE3/0/0", "PB-2", "GE3/0/0"),
        ("PB-1", "GE3/0/2", "A_MB_1", "GE3/0/2"),
        ("PB-1", "GE3/0/3", "B_MB_1", "GE3/0/3"),
        ("PB-1", "GE3/0/4", "PC-1", "GE3/0/4"),
        ("PB-1", "GE3/0/5", "VPN_RR-1", "GE3/0/5"),
        ("PB-2", "GE3/0/2", "A_MB_2", "GE3/0/2"),
        ("PB-2", "GE3/0/3", "B_MB_2", "GE3/0/3"),
        ("PB-2", "GE3/0/4", "PC-2", "GE3/0/4"),
        ("PB-2", "GE3/0/5", "VPN_RR-2", "GE3/0/5"),
        ("VPN_RR-1", "GE3/0/0", "VPN_RR-2", "GE3/0/0"),
        ("A_MB_1", "GE3/0/0", "A_MB_2", "GE3/0/0"),
        ("A_MB_1", "GE3/0/8", "A-BRAS", "GE3/0/0"),
        ("A_MB_2", "GE3/0/8", "A-BRAS", "GE3/0/1"),
        ("B_MB_1", "GE3/0/0", "B_MB_2", "GE3/0/0"),
        ("B_MB_1", "GE3/0/8", "B-BRAS", "GE3/0/0"),
        ("B_MB_2", "GE3/0/8", "B-BRAS", "GE3/0/1"),
        ("PC-1", "GE3/0/0", "PC-2", "GE3/0/0"),
        ("PC-1", "GE3/0/8", "S-11", "GE1/0/1"),
        ("PC-2", "GE3/0/8", "S-11", "GE1/0/2"),
        ("C-1", "GE3/0/0", "C-2", "GE3/0/0"),
        ("C-1", "GE3/0/8", "S-12", "GE1/0/1"),
        ("C-2", "GE3/0/8", "S-12", "GE1/0/2"),
    ]

    imported = 0
    errors = []
    for src_name, src_if, tgt_name, tgt_if in links_data:
        if src_name not in devices:
            errors.append(f"设备不存在: {src_name}")
            continue
        if tgt_name not in devices:
            errors.append(f"设备不存在: {tgt_name}")
            continue
        try:
            await TopologyService.add_link(db, topology_id, devices[src_name], src_if, devices[tgt_name], tgt_if, "import")
            imported += 1
        except Exception as e:
            errors.append(f"{src_name}<->{tgt_name}: {str(e)}")

    return {"imported": imported, "errors": errors}


@router.delete("/topologies/{topology_id}/links")
async def delete_all_topology_links(topology_id: int, db: AsyncSession = Depends(get_async_session), current_user: dict = Depends(get_current_user)):
    """清空拓扑所有链路"""
    if current_user["role"] not in ["admin"]:
        raise HTTPException(status_code=403, detail="需要管理员权限")
    from sqlalchemy import delete
    from modules.device.models import TopologyLink
    result = await db.execute(delete(TopologyLink).where(TopologyLink.topology_id == topology_id))
    await db.commit()
    return {"deleted": result.rowcount}


@router.post("/topologies/{topology_id}/links/lldp-import")
async def lldp_import_links(topology_id: int, links: list[dict], db: AsyncSession = Depends(get_async_session), current_user: dict = Depends(get_current_user)):
    """从LLDP扫描结果导入链路（接受动态数据）"""
    if current_user["role"] not in ["admin"]:
        raise HTTPException(status_code=403, detail="需要管理员权限")

    # 获取设备映射
    from sqlalchemy import select
    from modules.device.models import Device
    result = await db.execute(select(Device).where(Device.topology_id == topology_id))
    devices = {d.hostname: d.id for d in result.scalars().all()}

    # 获取已有链路（去重）
    existing = await TopologyService.get_links(db, topology_id)
    existing_keys = set()
    for l in existing:
        key1 = "%d:%s-%d:%s" % (l.source_device_id, l.source_interface, l.target_device_id, l.target_interface)
        key2 = "%d:%s-%d:%s" % (l.target_device_id, l.target_interface, l.source_device_id, l.source_interface)
        existing_keys.add(key1)
        existing_keys.add(key2)

    imported = 0
    skipped = 0
    errors = []
    for link in links:
        src_name = link.get("src") or link.get("source_device")
        src_intf = link.get("src_intf") or link.get("source_interface")
        tgt_name = link.get("dst") or link.get("target_device")
        tgt_intf = link.get("dst_intf") or link.get("target_interface")

        if src_name not in devices:
            errors.append("设备不存在: %s" % src_name)
            continue
        if tgt_name not in devices:
            errors.append("设备不存在: %s" % tgt_name)
            continue

        src_id = devices[src_name]
        tgt_id = devices[tgt_name]
        key1 = "%d:%s-%d:%s" % (src_id, src_intf, tgt_id, tgt_intf)
        key2 = "%d:%s-%d:%s" % (tgt_id, tgt_intf, src_id, src_intf)
        if key1 in existing_keys or key2 in existing_keys:
            skipped += 1
            continue

        try:
            await TopologyService.add_link(db, topology_id, src_id, src_intf, tgt_id, tgt_intf, "lldp")
            imported += 1
            existing_keys.add(key1)
        except Exception as e:
            errors.append("%s<->%s: %s" % (src_name, tgt_name, str(e)))

    return {"imported": imported, "skipped": skipped, "errors": errors}
