"""实训模块Schema"""
from pydantic import BaseModel
from typing import Optional, List


class LabCreate(BaseModel):
    title: str
    description: Optional[str] = None
    topology_id: int
    objectives: Optional[list] = None
    scoring_rules: Optional[dict] = None


class SessionCreate(BaseModel):
    lab_id: int


class FaultInjectRequest(BaseModel):
    session_id: int
    fault_scenario: list


class ScoreRequest(BaseModel):
    session_id: int
