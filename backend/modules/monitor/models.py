"""监控模块数据模型"""
from sqlalchemy import Column, Integer, String, Float, DateTime, Text, ForeignKey, Enum as SAEnum, Index, BigInteger
from sqlalchemy.orm import relationship
from datetime import datetime
import enum
from core.database import Base


class MetricType(str, enum.Enum):
    CPU_USAGE = "cpu_usage"
    MEMORY_USAGE = "memory_usage"
    INTERFACE_IN_BPS = "interface_in_bps"
    INTERFACE_OUT_BPS = "interface_out_bps"


class AlarmStatus(str, enum.Enum):
    FIRED = "fired"
    ACKNOWLEDGED = "acknowledged"
    RESOLVED = "resolved"
    CLOSED = "closed"


class MetricRecord(Base):
    __tablename__ = "metric_record"
    __table_args__ = (
        Index("ix_metric_device_time", "device_id", "collected_at"),
        Index("ix_metric_type", "metric_type"),
    )

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    device_id = Column(Integer, ForeignKey("device.id"), nullable=False)
    metric_type = Column(SAEnum(MetricType), nullable=False)
    metric_name = Column(String(128), nullable=True)
    value = Column(Float, nullable=False)
    unit = Column(String(32), nullable=True)
    collected_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    device = relationship("Device", back_populates="metric_records")


class Alarm(Base):
    __tablename__ = "alarm"
    __table_args__ = (
        Index("ix_alarm_device", "device_id"),
        Index("ix_alarm_status", "status"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    device_id = Column(Integer, ForeignKey("device.id"), nullable=False)
    alarm_type = Column(String(64), nullable=False)
    severity = Column(String(16), nullable=False)
    message = Column(Text, nullable=False)
    metric_value = Column(Float, nullable=True)
    threshold = Column(Float, nullable=True)
    status = Column(SAEnum(AlarmStatus), default=AlarmStatus.FIRED, nullable=False)
    fired_at = Column(DateTime, default=datetime.utcnow)
    acknowledged_at = Column(DateTime, nullable=True)
    resolved_at = Column(DateTime, nullable=True)
    closed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    device = relationship("Device", back_populates="alarms")
