"""Схеми сповіщень: читання, рішення аналітика, закриття."""
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import DecisionType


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


class DecisionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    decision: str
    comment: str | None
    analyst_id: int
    created_at: datetime


class AlertDetail(AlertOut):
    """Сповіщення з ознаками потоку (для пояснення рішення аналітику) і рішенням, якщо воно вже є."""

    src_ip: str | None = None
    dst_ip: str | None = None
    protocol: str | None = None
    features: dict | None = None
    decision: DecisionOut | None = None


class AlertPage(BaseModel):
    total: int
    items: list[AlertOut]


def _blank_to_none(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


class DecisionIn(BaseModel):
    decision: DecisionType = Field(description="confirmed — атаку підтверджено; false_positive — хибне спрацювання")
    comment: str | None = Field(
        default=None,
        max_length=1000,
        description="Обґрунтування. Обов'язкове для критичних сповіщень (requires_approval)",
    )

    clean_comment = field_validator("comment")(_blank_to_none)


class ResolveIn(BaseModel):
    comment: str | None = Field(default=None, max_length=1000, description="Що було зроблено (необов'язково)")

    clean_comment = field_validator("comment")(_blank_to_none)
