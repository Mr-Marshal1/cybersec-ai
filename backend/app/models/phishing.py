from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, JsonType, enum_check, score_check
from app.models.enums import PhishingInputType, PhishingVerdict


class PhishingCheck(Base):
    """Запит на перевірку URL або тексту листа та результат оцінки."""

    __tablename__ = "phishing_checks"
    __table_args__ = (
        enum_check("input_type", PhishingInputType, "input_type"),
        enum_check("verdict", PhishingVerdict, "verdict"),
        score_check("phishing_score", "phishing_score_range"),
        # Для типу «url» має бути URL, для типу «email_text» — текст
        CheckConstraint(
            "(input_type = 'url' AND url IS NOT NULL) OR (input_type = 'email_text' AND email_text IS NOT NULL)",
            name="input_matches_type",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    model_id: Mapped[int | None] = mapped_column(ForeignKey("ml_models.id"))
    input_type: Mapped[str] = mapped_column(String(16))
    url: Mapped[str | None] = mapped_column(Text)
    email_text: Mapped[str | None] = mapped_column(Text)
    phishing_score: Mapped[float | None]
    verdict: Mapped[str | None] = mapped_column(String(16))
    # Пояснення рішення: оцінки моделі/правил/тексту, використані пороги, спрацьовані правила, оцінки кожного посилання
    details: Mapped[dict | None] = mapped_column(JsonType)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
