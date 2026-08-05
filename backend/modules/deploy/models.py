"""配置下发模块数据模型"""
from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text, ForeignKey, Enum as SAEnum, Index, JSON
from sqlalchemy.orm import relationship
from datetime import datetime, timezone
import enum
from core.database import Base


class DeployStatus(str, enum.Enum):
    PENDING = "pending"
    AWAITING_CONFIRMATION = "awaiting_confirmation"
    CONFIRMED = "confirmed"
    VALIDATING = "validating"
    DEPLOYING = "deploying"
    VERIFYING = "verifying"
    SUCCESS = "success"
    FAILED = "failed"
    ROLLED_BACK = "rolled_back"
    CANCELLED = "cancelled"


class ChangeLevel(str, enum.Enum):
    EMERGENCY = "emergency"
    DAILY = "daily"
    HIGH_RISK = "high_risk"


class DeployBatch(Base):
    __tablename__ = "deploy_batch"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(128), nullable=False)
    description = Column(Text, nullable=True)
    source = Column(String(32), nullable=False, default="manual")
    planned_at = Column(DateTime, nullable=True)
    operator_id = Column(Integer, ForeignKey("user.id"), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)


class DeployTask(Base):
    __tablename__ = "deploy_task"
    __table_args__ = (
        Index("ix_deploy_device", "device_id"),
        Index("ix_deploy_transaction", "transaction_id"),
        Index("ix_deploy_status", "status"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    batch_id = Column(Integer, ForeignKey("deploy_batch.id"), nullable=True, index=True)
    transaction_id = Column(String(64), nullable=True, index=True)
    device_id = Column(Integer, ForeignKey("device.id"), nullable=False)
    template_id = Column(Integer, ForeignKey("config_template.id"), nullable=True)
    config_content = Column(Text, nullable=False)
    config_watermark = Column(String(256), nullable=True)
    status = Column(SAEnum(DeployStatus, values_callable=lambda x: [e.value for e in x]), default=DeployStatus.PENDING, nullable=False)
    engine = Column(String(16), default="netmiko")
    change_level = Column(SAEnum(ChangeLevel, values_callable=lambda x: [e.value for e in x]), default=ChangeLevel.DAILY)
    result_output = Column(Text, nullable=True)
    error_message = Column(Text, nullable=True)
    retry_count = Column(Integer, default=0)
    backup_config = Column(Text, nullable=True)
    rollback_output = Column(Text, nullable=True)
    verified = Column(Boolean, default=False)
    verify_diff = Column(Text, nullable=True)
    operator_id = Column(Integer, ForeignKey("user.id"), nullable=False)
    confirmed_by = Column(Integer, ForeignKey("user.id"), nullable=True)
    confirmed_at = Column(DateTime, nullable=True)
    risk_confirmed_by = Column(Integer, ForeignKey("user.id"), nullable=True)
    risk_confirmed_at = Column(DateTime, nullable=True)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    device = relationship("Device", back_populates="deploy_tasks")
    batch = relationship("DeployBatch")
    template = relationship("ConfigTemplate")
    operator = relationship("User", foreign_keys=[operator_id])


class DeviceWriteLock(Base):
    __tablename__ = "device_write_lock"

    device_id = Column(Integer, ForeignKey("device.id"), primary_key=True)
    task_id = Column(Integer, ForeignKey("deploy_task.id"), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)


class ConfigTemplate(Base):
    __tablename__ = "config_template"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(128), nullable=False, unique=True)
    description = Column(Text, nullable=True)
    content = Column(Text, nullable=False)
    variables = Column(JSON, nullable=True)
    category = Column(String(64), nullable=True)
    is_active = Column(Boolean, default=True)
    created_by = Column(Integer, ForeignKey("user.id"), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))


class ConfigVersion(Base):
    __tablename__ = "config_version"
    __table_args__ = (
        Index("ix_configver_device", "device_id"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    device_id = Column(Integer, ForeignKey("device.id"), nullable=False)
    deploy_task_id = Column(Integer, ForeignKey("deploy_task.id"), nullable=True)
    version_number = Column(Integer, nullable=False)
    config_snapshot = Column(Text, nullable=False)
    source = Column(String(32), nullable=False, default="post_readback")
    change_description = Column(Text, nullable=True)
    created_by = Column(Integer, ForeignKey("user.id"), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    device = relationship("Device", back_populates="config_versions")
