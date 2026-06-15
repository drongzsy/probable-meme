"""AI模块Schema"""
from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field


class CLIRequest(BaseModel):
    natural_language: str = Field(..., min_length=1, max_length=5000, description="自然语言描述的运维需求")
    device_model: Optional[str] = Field(None, max_length=64, description="设备型号，如NE40E")


class CLIResponse(BaseModel):
    commands: list[str]
    explanation: str
    warnings: list[str]


class ReviewIssue(BaseModel):
    severity: str
    description: str
    suggestion: str


class ReviewRequest(BaseModel):
    config_text: str = Field(..., min_length=1, max_length=50000, description="VRP设备配置内容")
    device_model: Optional[str] = Field(None, max_length=64, description="设备型号")


class ReviewResponse(BaseModel):
    issues: list[ReviewIssue]
    summary: str


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=5000, description="知识库问答问题")
    kb_id: Optional[str] = Field(None, max_length=64, description="知识库ID")
    top_k: int = Field(5, ge=1, le=50, description="返回结果数量")


class GenerateValidateRequest(BaseModel):
    """配置生成闭环请求：自然语言→CLI→校验→预览"""
    natural_language: str = Field(..., min_length=1, max_length=5000, description="自然语言描述的运维需求")
    device_model: str = Field("NE40E", max_length=64, description="设备型号")


class ValidationResult(BaseModel):
    """单条命令校验结果"""
    level: str
    command: str
    passed: bool
    message: str


class GenerateValidateResponse(BaseModel):
    """配置生成闭环响应"""
    commands: list[str]
    explanation: str
    warnings: list[str]
    validation_results: list[ValidationResult]
    all_passed: bool
    high_risk_commands: list[str]


class FeedbackRequest(BaseModel):
    """AI交互反馈"""
    feedback: Literal["good", "bad"]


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
    items: list[AILogResponse]
    total: int
    page: int
    page_size: int
