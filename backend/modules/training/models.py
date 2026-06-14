"""实训模块数据模型"""
from sqlalchemy import Column, Integer, String, Float, DateTime, Text, Boolean, ForeignKey, Enum as SAEnum, Index, JSON
from sqlalchemy.orm import relationship
from datetime import datetime
import enum
from core.database import Base


class LabStatus(str, enum.Enum):
    DRAFT = "draft"
    READY = "ready"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"


class FaultType(str, enum.Enum):
    INTERFACE_DOWN = "interface_down"
    WRONG_IP = "wrong_ip"
    OSPF_MISMATCH = "ospf_mismatch"
    ACL_BLOCK = "acl_block"
    VLAN_ERROR = "vlan_error"
    ROUTE_MISSING = "route_missing"
    CUSTOM = "custom"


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
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    topology = relationship("Topology")
    sessions = relationship("TrainingSession", back_populates="lab")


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
    created_at = Column(DateTime, default=datetime.utcnow)

    lab = relationship("TrainingLab", back_populates="sessions")


class FaultInjection(Base):
    __tablename__ = "fault_injection"

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(Integer, ForeignKey("training_session.id"), nullable=False)
    device_id = Column(Integer, ForeignKey("device.id"), nullable=False)
    fault_type = Column(SAEnum(FaultType), nullable=False)
    fault_config = Column(JSON, nullable=True)
    injected_commands = Column(Text, nullable=True)
    rollback_commands = Column(Text, nullable=True)
    injected_at = Column(DateTime, default=datetime.utcnow)
    resolved_at = Column(DateTime, nullable=True)
    resolved_correctly = Column(Boolean, nullable=True)
