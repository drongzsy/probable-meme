"""AI模块Schema"""
from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime


class CLIRequest(BaseModel):
    natural_language: str
    device_model: Optional[str] = None


class CLIResponse(BaseModel):
    commands: List[str]
    explanation: str
    warnings: List[str]


class ReviewRequest(BaseModel):
    config_text: str
    device_model: Optional[str] = None


class ReviewResponse(BaseModel):
    issues: list
    summary: str


class AskRequest(BaseModel):
    question: str
    kb_id: Optional[str] = None
    top_k: int = 5


class GenerateValidateRequest(BaseModel):
    """配置生成闭环请求：自然语言→CLI→校验→预览"""
    natural_language: str
    device_model: str = "NE40E"


class ValidationResult(BaseModel):
    """单条命令校验结果"""
    level: str
    command: str
    passed: bool
    message: str


class GenerateValidateResponse(BaseModel):
    """配置生成闭环响应"""
    commands: List[str]
    explanation: str
    warnings: List[str]
    validation_results: List[ValidationResult]
    all_passed: bool
    high_risk_commands: List[str]


class FeedbackRequest(BaseModel):
    """AI交互反馈"""
    feedback: str  # "good" / "bad"


class AILogResponse(BaseModel):
    """AI日志条目"""
    model_config = {"from_attributes": True}

    id: int
    user_id: int
    request_type: str
    prompt: str
    response: Optional[str] = None
    model_used: Optional[str] = None
    tokens_input: Optional[int] = None
    tokens_output: Optional[int] = None
    latency_ms: Optional[int] = None
    feedback: Optional[str] = None
    created_at: Optional[datetime] = None


class AILogListResponse(BaseModel):
    """AI日志分页列表"""
    items: List[AILogResponse]
    total: int
    page: int
    page_size: int
