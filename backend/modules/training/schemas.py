"""实训模块Schema"""
import re
from pydantic import BaseModel, Field, field_validator
from typing import Optional, List

from modules.training.models import LabStatus


class LabCreate(BaseModel):
    title: str = Field(max_length=256)
    description: Optional[str] = Field(default=None, max_length=10000)
    topology_id: int
    objectives: Optional[list] = None
    scoring_rules: Optional[dict] = None
    time_limit_minutes: Optional[int] = 60
    is_sandbox: Optional[bool] = False

    @field_validator("time_limit_minutes")
    @classmethod
    def validate_time_limit(cls, v: int) -> int:
        if v < 5 or v > 480:
            raise ValueError("时间限制必须在5-480分钟之间")
        return v


class LabUpdate(BaseModel):
    title: Optional[str] = Field(default=None, max_length=256)
    description: Optional[str] = Field(default=None, max_length=10000)
    status: Optional[LabStatus] = None
    objectives: Optional[list] = None
    scoring_rules: Optional[dict] = None
    time_limit_minutes: Optional[int] = None
    is_sandbox: Optional[bool] = None


class SessionCreate(BaseModel):
    lab_id: int


# ── 故障注入配置值白名单正则 ──────────────────────────────────────────
_FAULT_VALUE_PATTERNS = {
    "interface": re.compile(r"^[A-Za-z0-9/]+$"),
    "process_id": re.compile(r"^\d{1,4}$"),
    "area_id": re.compile(r"^\d{1,4}$"),
    "acl_number": re.compile(r"^\d{1,5}$"),
    "wrong_vlan": re.compile(r"^\d{1,4}$"),
    "correct_vlan": re.compile(r"^\d{1,4}$"),
    "dest_network": re.compile(r"^\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}$"),
    "dest_mask": re.compile(r"^\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}$"),
    "blackhole_nexthop": re.compile(r"^\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}$"),
    "correct_nexthop": re.compile(r"^\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}$"),
    "wrong_mtu": re.compile(r"^\d{3,5}$"),
    "correct_mtu": re.compile(r"^\d{3,5}$"),
    "wrong_dns": re.compile(r"^\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}$"),
    "correct_dns": re.compile(r"^\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}$"),
}


class FaultItem(BaseModel):
    """单个故障注入项，带严格输入校验"""
    device_id: int
    fault_type: str
    config: Optional[dict] = None

    @field_validator("fault_type")
    @classmethod
    def validate_fault_type(cls, v: str) -> str:
        from modules.training.models import FaultType
        valid = {ft.value for ft in FaultType}
        if v not in valid:
            raise ValueError(f"无效的故障类型: {v}，可选: {', '.join(sorted(valid))}")
        return v

    @field_validator("config")
    @classmethod
    def validate_config(cls, v: dict | None) -> dict | None:
        if v is None:
            return v
        for key, value in v.items():
            if not isinstance(value, str):
                raise ValueError(f"配置值必须是字符串: {key}")
            if len(value) > 64:
                raise ValueError(f"配置值过长(最大64字符): {key}")
            if "\n" in value or "\r" in value:
                raise ValueError(f"配置值不能包含换行符: {key}")
            pattern = _FAULT_VALUE_PATTERNS.get(key)
            if pattern and not pattern.match(value):
                raise ValueError(f"配置值格式无效: {key}={value}")
        return v


class FaultInjectRequest(BaseModel):
    fault_scenario: List[FaultItem]


class ScoreRequest(BaseModel):
    session_id: int


class OperationLogCreate(BaseModel):
    session_id: int
    lab_id: int = Field(default=0, description="从session派生,客户端可忽略")
    action: str = Field(max_length=64)
    target_device: Optional[str] = Field(default=None, max_length=128)
    command: Optional[str] = Field(default=None, max_length=10000)
    result: Optional[str] = Field(default=None, max_length=10000)
    success: Optional[bool] = True
    meta: Optional[dict] = None


class SandboxStartRequest(BaseModel):
    lab_id: int
    fault_types: Optional[List[str]] = None

    @field_validator("fault_types")
    @classmethod
    def validate_fault_types(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return v
        if len(v) > 10:
            raise ValueError("一次最多注入10种故障类型")
        from modules.training.models import FaultType
        valid = {ft.value for ft in FaultType}
        for ft in v:
            if ft not in valid:
                raise ValueError(f"无效的故障类型: {ft}，可选: {', '.join(sorted(valid))}")
        return v


class LabResponse(BaseModel):
    model_config = {"from_attributes": True}

    id: int
    title: str
    description: Optional[str]
    topology_id: int
    instructor_id: int
    status: str
    objectives: Optional[list]
    scoring_rules: Optional[dict]
    time_limit_minutes: int
    is_sandbox: bool
    created_at: Optional[str]


class SessionResponse(BaseModel):
    model_config = {"from_attributes": True}

    id: int
    lab_id: int
    trainee_id: int
    status: str
    score: Optional[float]
    score_detail: Optional[dict]
    passed: Optional[bool]
    started_at: Optional[str]
    completed_at: Optional[str]
    time_spent_seconds: Optional[int]


class TrainingHintResponse(BaseModel):
    session_id: int
    lab_id: int
    goal: str
    summary: str
    next_steps: list[str] = Field(default_factory=list)
    corrections: list[str] = Field(default_factory=list)
    explanations: list[str] = Field(default_factory=list)
    risk_notes: list[str] = Field(default_factory=list)
    coach_text: str
    sources: list[dict] = Field(default_factory=list)


class TrainingReportResponse(BaseModel):
    session_id: int
    lab_id: int
    title: str
    summary: str
    key_findings: list[str] = Field(default_factory=list)
    root_causes: list[str] = Field(default_factory=list)
    impact_analysis: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    timeline: list[dict] = Field(default_factory=list)
    faults: list[dict] = Field(default_factory=list)
    report_text: str
