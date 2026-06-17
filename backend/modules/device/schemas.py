"""设备管理模块Schema"""
from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime


class DeviceCreate(BaseModel):
    hostname: str
    mgmt_ip: str
    ssh_port: int = 22
    device_type: str = "router"
    vendor: str = "huawei"
    model: Optional[str] = None
    vrp_version: Optional[str] = None
    topology_id: int
    network_role: str = "access"
    notes: Optional[str] = None
    tags: Optional[str] = None


class DeviceUpdate(BaseModel):
    hostname: Optional[str] = None
    mgmt_ip: Optional[str] = None
    ssh_port: Optional[int] = None
    device_type: Optional[str] = None
    vendor: Optional[str] = None
    model: Optional[str] = None
    vrp_version: Optional[str] = None
    network_role: Optional[str] = None
    notes: Optional[str] = None
    tags: Optional[str] = None


class DeviceResponse(BaseModel):
    id: int
    hostname: str
    mgmt_ip: str
    ssh_port: int
    device_type: str
    vendor: str
    model: Optional[str]
    vrp_version: Optional[str]
    status: str
    topology_id: int
    network_role: str
    last_seen_at: Optional[datetime]
    created_at: datetime

    class Config:
        from_attributes = True


class TopologyCreate(BaseModel):
    name: str
    description: Optional[str] = None
    topology_type: str = "main"
    parent_id: Optional[int] = None


class TopologyResponse(BaseModel):
    id: int
    name: str
    description: Optional[str]
    topology_type: str
    device_count: int
    status: str
    created_at: datetime

    class Config:
        from_attributes = True


class TopologyLinkResponse(BaseModel):
    id: int
    source_device_id: int
    source_interface: str
    target_device_id: int
    target_interface: str
    link_type: str
    status: str
    bandwidth: Optional[str] = None
    discovery_source: Optional[str] = None

    class Config:
        from_attributes = True
