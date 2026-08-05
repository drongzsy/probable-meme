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
    risk_level: Optional[str] = None
    validation_suggestions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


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
    risk_level: Optional[str] = None
    validation_suggestions: list[str] = Field(default_factory=list)


class ConfigPlanDevice(BaseModel):
    device_id: int = Field(..., gt=0)
    hostname: str = Field(..., min_length=1, max_length=128)
    role: str = Field("unknown", max_length=64)


class ConfigPlanRequest(BaseModel):
    natural_language: str = Field(..., min_length=1, max_length=5000)
    devices: list[ConfigPlanDevice] = Field(..., min_length=1, max_length=50)


class ConfigPlanItem(BaseModel):
    device_id: int
    config_content: str


class ConfigPlanResponse(BaseModel):
    assumptions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    order: list[int] = Field(default_factory=list)
    items: list[ConfigPlanItem]


class ReportRequest(BaseModel):
    """AI报告助手请求"""
    title: str = Field(..., min_length=1, max_length=200, description="报告标题")
    source_text: str = Field(..., min_length=1, max_length=20000, description="日志、差异或事件原文")
    context: Optional[str] = Field(None, max_length=5000, description="附加上下文")


class ReportResponse(BaseModel):
    """AI报告助手响应"""
    title: str
    summary: str
    key_findings: list[str] = Field(default_factory=list)
    root_causes: list[str] = Field(default_factory=list)
    impact_analysis: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    report_text: str


class CoachRequest(BaseModel):
    """AI实训教练请求"""
    goal: str = Field(..., min_length=1, max_length=200, description="训练目标")
    scenario: str = Field(..., min_length=1, max_length=20000, description="训练场景或当前状态")
    current_step: Optional[str] = Field(None, max_length=5000, description="当前操作步骤")
    history: Optional[str] = Field(None, max_length=10000, description="历史操作记录")


class CoachResponse(BaseModel):
    """AI实训教练响应"""
    goal: str
    summary: str
    next_steps: list[str] = Field(default_factory=list)
    corrections: list[str] = Field(default_factory=list)
    explanations: list[str] = Field(default_factory=list)
    risk_notes: list[str] = Field(default_factory=list)
    coach_text: str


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
