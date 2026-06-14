"""AI模块Schema"""
from pydantic import BaseModel
from typing import Optional, List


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
