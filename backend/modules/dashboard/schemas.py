"""首页运维指挥中心响应契约。"""
from datetime import datetime

from pydantic import BaseModel, Field


class DeviceSummary(BaseModel):
    total: int
    online: int
    ssh_reachable: int
    offline: int
    maintenance: int
    unknown: int


class TopologyNode(BaseModel):
    id: int
    hostname: str
    status: str
    device_type: str
    network_role: str


class TopologyEdge(BaseModel):
    id: int
    source_device_id: int
    source_interface: str
    target_device_id: int
    target_interface: str
    status: str


class TopologySummary(BaseModel):
    id: int
    name: str
    status: str
    device_count: int
    link_count: int
    nodes: list[TopologyNode]
    links: list[TopologyEdge]
    published_positions: dict[str, dict[str, float]] = Field(default_factory=dict)


class TaskItem(BaseModel):
    id: int
    kind: str
    name: str
    status: str
    progress: int
    device_name: str | None = None
    high_risk: bool = False
    has_diff: bool = False
    created_at: datetime


class TaskSummary(BaseModel):
    active: int
    pending: int
    failed: int
    with_diff: int
    items: list[TaskItem]


class AlarmItem(BaseModel):
    id: int
    device_id: int
    device_name: str
    severity: str
    message: str
    status: str
    fired_at: datetime


class AlarmSummary(BaseModel):
    active: int
    critical: int
    items: list[AlarmItem]


class ServiceState(BaseModel):
    status: str
    provider: str | None = None
    model: str | None = None


class ServicesSummary(BaseModel):
    database: ServiceState
    llm: ServiceState
    knowledge: ServiceState


class RiskItem(BaseModel):
    level: str
    title: str
    detail: str
    recommendation: str
    route: str


class RiskSummary(BaseModel):
    pending_approval: int
    items: list[RiskItem]


class ActivityItem(BaseModel):
    id: int
    module: str
    action: str
    result: str
    created_at: datetime


class DashboardSummary(BaseModel):
    generated_at: datetime
    environment_name: str
    environment_status: str
    devices: DeviceSummary
    topology: TopologySummary | None
    tasks: TaskSummary
    alarms: AlarmSummary
    services: ServicesSummary
    risks: RiskSummary
    activity: list[ActivityItem]
