"""Схеми відповідей для завантаження та обробки трафіку."""
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class BatchOut(BaseModel):
    """Стан завдання обробки файлу з трафіком (шаблон «Run a Job»: старт → опитування статусу)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    filename: str
    status: str  # queued → processing → done | failed
    total_records: int
    anomalies_count: int
    error_message: str | None
    created_by: int
    model_id: int | None
    created_at: datetime
    finished_at: datetime | None
    automation_rate: float | None = None  # частка потоків, завершених автоматично (лише для done)
    alerts_by_severity: dict[str, int] = Field(default_factory=dict)
