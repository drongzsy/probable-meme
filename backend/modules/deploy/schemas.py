"""配置下发模块Schema"""
from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime


class DeployRequest(BaseModel):
    device_ids: List[int]
    config_content: str
    template_id: Optional[int] = None
    change_level: str = "daily"
    engine: str = "netmiko"


class DeployResponse(BaseModel):
    transaction_id: str
    total: int
    success: int
    failed: int
    rolled_back: int
    details: list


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
