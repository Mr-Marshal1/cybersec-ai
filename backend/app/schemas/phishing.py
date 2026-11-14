"""Схеми перевірки URL і листів на фішинг."""
import re
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.ml.phishing_rules import MAX_URL_LENGTH

EMAIL_MAX_CHARS = 20_000


def _clean_url(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    if not value:
        return None
    if re.search(r"\s", value):
        raise ValueError("URL не може містити пробілів")
    return value


def _clean_text(value: str | None) -> str | None:
    if value is None:
        return None
    return value.strip() or None


class PhishingCheckIn(BaseModel):
    """Подайте рівно одне з полів: `url` (посилання) або `email_text` (текст листа)."""

    url: str | None = Field(
        default=None,
        max_length=MAX_URL_LENGTH,
        description="Підозріле посилання. Схема (http/https) необов'язкова. Сторінку за посиланням система не відкриває",
    )
    email_text: str | None = Field(
        default=None,
        max_length=EMAIL_MAX_CHARS,
        description="Текст підозрілого листа: оцінюються посилання в ньому та ознаки соціальної інженерії",
    )

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {"url": "http://paypal.com@secure-login.example-verify.xyz/account?id=1"},
                {
                    "email_text": "Шановний клієнт! Терміново підтвердіть пароль, інакше акаунт буде заблоковано: "
                    "https://secure-bank-verify.xyz/login"
                },
            ]
        }
    )

    clean_url = field_validator("url")(_clean_url)
    clean_email_text = field_validator("email_text")(_clean_text)

    @model_validator(mode="after")
    def exactly_one_input(self):
        if (self.url is None) == (self.email_text is None):
            raise ValueError("Вкажіть рівно одне з полів: url або email_text")
        return self


class SignalOut(BaseModel):
    """Причина підвищення оцінки: яке правило спрацювало й наскільки воно підвищує підозру."""

    name: str
    weight: float
    description: str


class UrlResultOut(BaseModel):
    url: str
    ml_score: float = Field(description="Оцінка моделі (ймовірність фішингу)")
    rule_score: float = Field(description="Оцінка правил (0, якщо жодне не спрацювало)")
    score: float = Field(description="Підсумок: 1 - (1 - ml_score) * (1 - rule_score)")
    signals: list[SignalOut] = Field(default_factory=list)


class PhishingCheckOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    input_type: str
    url: str | None
    email_excerpt: str | None = Field(description="Початок тексту листа (повний текст у відповідь не повертається)")
    phishing_score: float | None
    verdict: str | None = Field(description="legitimate — ознак не виявлено; suspicious — на перевірку; phishing — високий ризик")
    advice: str = Field(description="Порада користувачу")
    ml_score: float | None
    rule_score: float | None
    text_score: float | None
    thresholds: dict[str, float] | None = Field(description="Пороги Decision Engine, за якими визначено вердикт")
    urls: list[UrlResultOut] = Field(default_factory=list, description="Оцінки кожного посилання (для листа — усіх знайдених)")
    text_signals: list[SignalOut] = Field(default_factory=list)
    alert_id: int | None = Field(description="Сповіщення в черзі аналітика (немає для вердикту legitimate)")
    model_id: int | None
    created_by: int
    created_at: datetime


class PhishingCheckPage(BaseModel):
    total: int
    items: list[PhishingCheckOut]
