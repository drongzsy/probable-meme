"""配置下发模块Schema"""
from pydantic import BaseModel, field_validator
from typing import Optional, List
from datetime import datetime

MAX_DEVICE_IDS = 50


class DeployRequest(BaseModel):
    device_ids: List[int]
    config_content: str
    template_id: Optional[int] = None
    change_level: str = "daily"
    engine: str = "netmiko"

    @field_validator("device_ids")
    @classmethod
    def validate_device_ids(cls, v: list[int]) -> list[int]:
        if not v:
            raise ValueError("device_ids不能为空")
        if len(v) > MAX_DEVICE_IDS:
            raise ValueError(f"单次下发设备数不能超过{MAX_DEVICE_IDS}台")
        if any(did <= 0 for did in v):
            raise ValueError("device_id必须为正整数")
        return v

    @field_validator("config_content")
    @classmethod
    def validate_config_content(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("config_content不能为空")
        if len(v) > 100_000:
            raise ValueError("config_content不能超过100KB")
        return v


class DeployResponse(BaseModel):
    transaction_id: str
    total: int
    success: int
    failed: int
    rolled_back: int
    details: list


class DeployConfirmRequest(BaseModel):
    risk_confirm: bool = False


class ExecuteResponse(BaseModel):
    task_id: int
    device_id: int
    mode: str
    steps: list[str] | None = None
    error_category: str | None = None


class TemplateCreate(BaseModel):
    name: str
    description: Optional[str] = None
    content: str
    variables: Optional[dict] = None
    category: Optional[str] = None


class TemplateResponse(BaseModel):
    id: int
    name: str
    description: Optional[str]
    content: str
    category: Optional[str]
    is_active: bool

    class Config:
        from_attributes = True


class ConfigVersionResponse(BaseModel):
    id: int
    device_id: int
    version_number: int
    config_snapshot: str
    change_description: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True


class VerifyBatchRequest(BaseModel):
    task_ids: List[int]


class TemplateRenderRequest(BaseModel):
    content: str
    variables: Optional[dict] = None
    declarations: Optional[dict] = None


class TemplateValidateRequest(BaseModel):
    content: str


class ConfigValidateRequest(BaseModel):
    config_content: str
    device_model: Optional[str] = "unknown"

    @field_validator("config_content")
    @classmethod
    def validate_config_content(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("config_content不能为空")
        if len(v) > 100_000:
            raise ValueError("config_content不能超过100KB")
        return v
