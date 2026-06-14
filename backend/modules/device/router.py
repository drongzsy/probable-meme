"""设备管理模块路由"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Optional
from core.database import get_async_session
from core.dependencies import get_current_user
from modules.device.service import DeviceService, TopologyService
from modules.device.schemas import DeviceCreate, DeviceUpdate, DeviceResponse, TopologyCreate, TopologyResponse, TopologyLinkResponse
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


@router.get("/topologies/{topology_id}/links", response_model=list[TopologyLinkResponse])
async def get_topology_links(topology_id: int, db: AsyncSession = Depends(get_async_session), current_user: dict = Depends(get_current_user)):
    return await TopologyService.get_links(db, topology_id)


@router.post("/topologies/{topology_id}/links")
async def create_topology_link(topology_id: int, data: dict, db: AsyncSession = Depends(get_async_session), current_user: dict = Depends(get_current_user)):
    """创建拓扑链路"""
    try:
        link = await TopologyService.add_link(
            db, topology_id,
            data["source_device_id"], data["source_interface"],
            data["target_device_id"], data["target_interface"],
            data.get("discovery_source", "manual")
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
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
