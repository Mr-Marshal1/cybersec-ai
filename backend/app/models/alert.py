from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, enum_check, score_check
from app.models.enums import AlertStatus, DecisionType, DetectionModule, Severity


class Alert(Base):
    """Сповіщення — центральна сутність workflow (process instance зі станом)."""

    __tablename__ = "alerts"
    __table_args__ = (
        enum_check("module", DetectionModule, "module"),
        enum_check("severity", Severity, "severity"),
        enum_check("status", AlertStatus, "status"),
        score_check("score", "score_range"),
        # Сповіщення пов'язане рівно з одним джерелом: потоком трафіку або перевіркою фішингу
        CheckConstraint(
            "(source_flow_id IS NOT NULL AND source_check_id IS NULL) "
            "OR (source_flow_id IS NULL AND source_check_id IS NOT NULL)",
            name="exactly_one_source",
        ),
        Index("ix_alerts_status_created_at", "status", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    module: Mapped[str] = mapped_column(String(16))
    severity: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16), default=AlertStatus.NEW.value)
    score: Mapped[float]
    source_flow_id: Mapped[int | None] = mapped_column(
        ForeignKey("traffic_flows.id", ondelete="CASCADE"), index=True
    )
    source_check_id: Mapped[int | None] = mapped_column(
        ForeignKey("phishing_checks.id", ondelete="CASCADE"), index=True
    )
    model_id: Mapped[int | None] = mapped_column(ForeignKey("ml_models.id"))
    summary: Mapped[str] = mapped_column(String(500))
    # AI лише рекомендує дію; критичну дію підтверджує людина (принцип Human-in-the-loop)
    recommended_action: Mapped[str | None] = mapped_column(String(500))
    requires_approval: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    decision: Mapped["AlertDecision | None"] = relationship(back_populates="alert", uselist=False)


class AlertDecision(Base):
    """Рішення аналітика щодо сповіщення. З нього обчислюється override rate."""

    __tablename__ = "alert_decisions"
    __table_args__ = (enum_check("decision", DecisionType, "decision"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    alert_id: Mapped[int] = mapped_column(ForeignKey("alerts.id", ondelete="CASCADE"), unique=True)
    analyst_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    decision: Mapped[str] = mapped_column(String(16))
    comment: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    alert: Mapped[Alert] = relationship(back_populates="decision")
