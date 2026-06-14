"""设备管理模块数据模型"""
from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text, Float, ForeignKey, Enum as SAEnum, Index
from sqlalchemy.orm import relationship
from datetime import datetime
import enum
from core.database import Base


class DeviceStatus(str, enum.Enum):
    UNKNOWN = "unknown"
    ONLINE = "online"
    OFFLINE = "offline"
    MAINTENANCE = "maintenance"


VALID_TRANSITIONS = {
    DeviceStatus.UNKNOWN: [DeviceStatus.ONLINE],
    DeviceStatus.ONLINE: [DeviceStatus.OFFLINE, DeviceStatus.MAINTENANCE],
    DeviceStatus.OFFLINE: [DeviceStatus.ONLINE, DeviceStatus.MAINTENANCE],
    DeviceStatus.MAINTENANCE: [DeviceStatus.ONLINE],
}


def validate_status_transition(current: DeviceStatus, target: DeviceStatus) -> bool:
    return target in VALID_TRANSITIONS.get(current, [])


class DeviceType(str, enum.Enum):
    ROUTER = "router"
    SWITCH_L2 = "switch_l2"
    SWITCH_L3 = "switch_l3"
    FIREWALL = "firewall"
    SERVER = "server"
    OTHER = "other"


class DeviceVendor(str, enum.Enum):
    HUAWEI = "huawei"
    H3C = "h3c"
    OTHER = "other"


class TopologyType(str, enum.Enum):
    MAIN = "main"
    LAB = "lab"


class Topology(Base):
    __tablename__ = "topology"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(128), nullable=False)
    description = Column(Text, nullable=True)
    topology_type = Column(SAEnum(TopologyType), nullable=False, default=TopologyType.MAIN)
    parent_id = Column(Integer, ForeignKey("topology.id"), nullable=True)
    owner_id = Column(Integer, ForeignKey("user.id"), nullable=True)
    device_count = Column(Integer, default=0)
    status = Column(String(16), default="active")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    devices = relationship("Device", back_populates="topology")
    links = relationship("TopologyLink", back_populates="topology", foreign_keys="TopologyLink.topology_id")


class Device(Base):
    __tablename__ = "device"
    __table_args__ = (
        Index("ix_device_mgmt_ip", "mgmt_ip"),
        Index("ix_device_topology", "topology_id"),
        Index("ix_device_status", "status"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    hostname = Column(String(128), nullable=False)
    mgmt_ip = Column(String(45), nullable=False)
    ssh_port = Column(Integer, default=22)
    device_type = Column(SAEnum(DeviceType), nullable=False)
    vendor = Column(SAEnum(DeviceVendor), default=DeviceVendor.HUAWEI)
    model = Column(String(64), nullable=True)
    vrp_version = Column(String(64), nullable=True)

    username_encrypted = Column(String(512), nullable=True)
    password_encrypted = Column(String(512), nullable=True)
    enable_encrypted = Column(String(512), nullable=True)

    status = Column(SAEnum(DeviceStatus), default=DeviceStatus.UNKNOWN, nullable=False)
    last_seen_at = Column(DateTime, nullable=True)
    status_changed_at = Column(DateTime, nullable=True)

    topology_id = Column(Integer, ForeignKey("topology.id"), nullable=False)
    network_role = Column(String(32), default="access")
    notes = Column(Text, nullable=True)
    tags = Column(String(512), nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    topology = relationship("Topology", back_populates="devices")
    config_versions = relationship("ConfigVersion", back_populates="device")
    deploy_tasks = relationship("DeployTask", back_populates="device")
    metric_records = relationship("MetricRecord", back_populates="device")
    alarms = relationship("Alarm", back_populates="device")


class TopologyLink(Base):
    __tablename__ = "topology_link"
    __table_args__ = (Index("ix_link_topology", "topology_id"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    topology_id = Column(Integer, ForeignKey("topology.id"), nullable=False)
    source_device_id = Column(Integer, ForeignKey("device.id"), nullable=False)
    source_interface = Column(String(64), nullable=False)
    target_device_id = Column(Integer, ForeignKey("device.id"), nullable=False)
    target_interface = Column(String(64), nullable=False)
    link_type = Column(String(32), default="physical")
    bandwidth = Column(String(32), nullable=True)
    status = Column(String(16), default="up")
    discovery_source = Column(String(32), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    topology = relationship("Topology", back_populates="links")
    source_device = relationship("Device", foreign_keys=[source_device_id])
    target_device = relationship("Device", foreign_keys=[target_device_id])


class Site(Base):
    __tablename__ = "site"
    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(128), nullable=False)
    address = Column(String(256), nullable=True)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    devices = relationship("Device", backref="site")


class DeviceGroup(Base):
    __tablename__ = "device_group"
    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(128), nullable=False)
    description = Column(Text, nullable=True)
    parent_id = Column(Integer, ForeignKey("device_group.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    devices = relationship("Device", backref="group")
    parent = relationship("DeviceGroup", remote_side=[id], backref="children")
