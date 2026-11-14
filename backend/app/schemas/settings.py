"""Схеми керування порогами Decision Engine."""
from datetime import datetime

from pydantic import BaseModel, Field, field_validator, model_validator


class ThresholdOut(BaseModel):
    module: str = Field(description="traffic або phishing")
    low: float = Field(description="Нижче цієї оцінки: автоматичне завершення, сповіщення немає")
    high: float = Field(description="Від цієї оцінки: критичне сповіщення (дію підтверджує людина)")
    updated_by: int | None
    updated_at: datetime | None


def _clean_comment(value: str | None) -> str | None:
    if value is None:
        return None
    return value.strip() or None


class ThresholdIn(BaseModel):
    """Нові пороги. Має виконуватись 0 ≤ low < high ≤ 1."""

    low: float = Field(ge=0, le=1, description="Нижній поріг: оцінки нижче нього завершуються автоматично")
    high: float = Field(ge=0, le=1, description="Верхній поріг: оцінки від нього дають критичне сповіщення")
    comment: str | None = Field(default=None, max_length=500, description="Причина зміни (потрапляє в журнал аудиту)")

    clean_comment = field_validator("comment")(_clean_comment)

    @model_validator(mode="after")
    def low_below_high(self):
        if not self.low < self.high:
            raise ValueError("Нижній поріг (low) має бути меншим за верхній (high)")
        return self


class ZonePreview(BaseModel):
    """Як би збережені оцінки розподілилися за зонами при цих порогах (сповіщення, що вже існують, не змінюються)."""

    module: str
    low: float
    high: float
    scored: int = Field(description="Скільки збережених оцінок враховано")
    auto: int = Field(description="Зона AUTO: нижче low")
    review: int = Field(description="Зона REVIEW: від low до high")
    critical: int = Field(description="Зона CRITICAL: від high")
    automation_rate: float | None = Field(description="auto / scored")
    manual_intervention_rate: float | None = Field(description="(review + critical) / scored")
