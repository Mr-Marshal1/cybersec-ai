from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, JsonType, enum_check
from app.models.enums import DetectionModule


class MLModel(Base):
    """Реєстр навчених моделей: версія, алгоритм, метрики якості (для Розділу 6 ПЗ)."""

    __tablename__ = "ml_models"
    __table_args__ = (
        UniqueConstraint("name", "version"),
        enum_check("module", DetectionModule, "module"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    module: Mapped[str] = mapped_column(String(16))
    name: Mapped[str] = mapped_column(String(100))
    version: Mapped[str] = mapped_column(String(32))
    algorithm: Mapped[str] = mapped_column(String(100))
    metrics: Mapped[dict | None] = mapped_column(JsonType)  # precision, recall, F1 тощо
    artifact_path: Mapped[str | None] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DetectionThreshold(Base):
    """Пороги Decision Engine для кожного модуля: нижче low — автозбереження,
    між low і high — черга аналітика, вище high — критичне сповіщення."""

    __tablename__ = "detection_thresholds"
    __table_args__ = (
        enum_check("module", DetectionModule, "module"),
        CheckConstraint("low_threshold >= 0 AND low_threshold < high_threshold AND high_threshold <= 1", name="order"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    module: Mapped[str] = mapped_column(String(16), unique=True)
    low_threshold: Mapped[float]
    high_threshold: Mapped[float]
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
