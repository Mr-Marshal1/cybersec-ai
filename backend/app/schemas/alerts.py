"""Схеми сповіщень (читання)."""
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class AlertOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    module: str
    severity: str
    status: str
    score: float
    source_flow_id: int | None
    source_check_id: int | None
    summary: str
    recommended_action: str | None
    requires_approval: bool
    created_at: datetime


class AlertDetail(AlertOut):
    """Сповіщення з ознаками потоку (для пояснення рішення аналітику)."""

    src_ip: str | None = None
    dst_ip: str | None = None
    protocol: str | None = None
    features: dict | None = None


class AlertPage(BaseModel):
    total: int
    items: list[AlertOut]
