"""Схеми перегляду журналу аудиту."""
from datetime import datetime

from pydantic import BaseModel


class AuditEntry(BaseModel):
    id: int
    actor_id: int | None  # None = дія системи або невдалий вхід
    actor_email: str | None
    action: str
    entity_type: str
    entity_id: int | None
    details: dict | None
    created_at: datetime


class AuditPage(BaseModel):
    total: int
    items: list[AuditEntry]
