"""实训模块数据模型"""
from sqlalchemy import Column, Integer, String, Float, DateTime, Text, Boolean, ForeignKey, Enum as SAEnum, Index, JSON
from sqlalchemy.orm import relationship
from datetime import datetime, timezone
import enum
from core.database import Base


class LabStatus(str, enum.Enum):
    DRAFT = "draft"
    READY = "ready"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"


class FaultType(str, enum.Enum):
    INTERFACE_SHUTDOWN = "interface_shutdown"
    OSPF_NEIGHBOR_DOWN = "ospf_neighbor_down"
    VLAN_MISMATCH = "vlan_mismatch"
    ACL_BLOCK = "acl_block"
    ROUTE_BLACKHOLE = "route_blackhole"
    MTU_MISMATCH = "mtu_mismatch"
    DNS_FAULT = "dns_fault"


class TrainingLab(Base):
    __tablename__ = "training_lab"
    __table_args__ = (Index("ix_lab_status", "status"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    title = Column(String(256), nullable=False)
    description = Column(Text, nullable=True)
    topology_id = Column(Integer, ForeignKey("topology.id"), nullable=False)
    instructor_id = Column(Integer, ForeignKey("user.id"), nullable=False)
    status = Column(SAEnum(LabStatus), default=LabStatus.DRAFT)
    objectives = Column(JSON, nullable=True)
    scoring_rules = Column(JSON, nullable=True)
    time_limit_minutes = Column(Integer, default=60)
    is_sandbox = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    topology = relationship("Topology")
    sessions = relationship("TrainingSession", back_populates="lab")
    operation_logs = relationship("OperationLog", back_populates="lab")


class TrainingSession(Base):
    __tablename__ = "training_session"
    __table_args__ = (Index("ix_session_lab", "lab_id"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    lab_id = Column(Integer, ForeignKey("training_lab.id"), nullable=False)
    trainee_id = Column(Integer, ForeignKey("user.id"), nullable=False)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    time_spent_seconds = Column(Integer, nullable=True)
    score = Column(Float, nullable=True)
    score_detail = Column(JSON, nullable=True)
    passed = Column(Boolean, nullable=True)
    command_log = Column(Text, nullable=True)
    status = Column(String(16), default="pending")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    lab = relationship("TrainingLab", back_populates="sessions")
    faults = relationship("FaultInjection", back_populates="session")
    operation_logs = relationship("OperationLog", back_populates="session")


class FaultInjection(Base):
    __tablename__ = "fault_injection"

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(Integer, ForeignKey("training_session.id"), nullable=False)
    device_id = Column(Integer, ForeignKey("device.id"), nullable=False)
    fault_type = Column(SAEnum(FaultType), nullable=False)
    fault_config = Column(JSON, nullable=True)
    injected_commands = Column(Text, nullable=True)
    rollback_commands = Column(Text, nullable=True)
    injected_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    resolved_at = Column(DateTime, nullable=True)
    resolved_correctly = Column(Boolean, nullable=True)

    session = relationship("TrainingSession", back_populates="faults")


class OperationLog(Base):
    """JSON Lines格式操作日志"""
    __tablename__ = "operation_log"
    __table_args__ = (Index("ix_oplog_session", "session_id"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(Integer, ForeignKey("training_session.id"), nullable=False)
    lab_id = Column(Integer, ForeignKey("training_lab.id"), nullable=False)
    timestamp = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    action = Column(String(64), nullable=False)
    target_device = Column(String(128), nullable=True)
    command = Column(Text, nullable=True)
    result = Column(Text, nullable=True)
    success = Column(Boolean, default=True)
    meta = Column(JSON, nullable=True)

    session = relationship("TrainingSession", back_populates="operation_logs")
    lab = relationship("TrainingLab", back_populates="operation_logs")
