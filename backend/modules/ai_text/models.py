"""AI模块数据模型"""
from sqlalchemy import Column, Integer, String, DateTime, Text, ForeignKey, Index
from datetime import datetime
from core.database import Base


class AILog(Base):
    __tablename__ = "ai_log"
    __table_args__ = (
        Index("ix_ai_user", "user_id"),
        Index("ix_ai_created", "created_at"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("user.id"), nullable=False)
    request_type = Column(String(32), nullable=False)
    prompt = Column(Text, nullable=False)
    response = Column(Text, nullable=True)
    model_used = Column(String(64), nullable=True)
    tokens_input = Column(Integer, nullable=True)
    tokens_output = Column(Integer, nullable=True)
    latency_ms = Column(Integer, nullable=True)
    feedback = Column(String(16), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
