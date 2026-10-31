from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, JsonType, enum_check, score_check
from app.models.enums import BatchStatus


class TrafficBatch(Base):
    """Завдання обробки завантаженого файлу з мережевими потоками (асинхронний крок)."""

    __tablename__ = "traffic_batches"
    __table_args__ = (
        # Повторне надсилання з тим самим ключем не створює дубль (ідемпотентність)
        UniqueConstraint("created_by", "idempotency_key"),
        enum_check("status", BatchStatus, "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    model_id: Mapped[int | None] = mapped_column(ForeignKey("ml_models.id"))
    filename: Mapped[str] = mapped_column(String(255))
    idempotency_key: Mapped[str | None] = mapped_column(String(128))
    status: Mapped[str] = mapped_column(String(16), default=BatchStatus.QUEUED.value)
    total_records: Mapped[int] = mapped_column(default=0)
    anomalies_count: Mapped[int] = mapped_column(default=0)
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    flows: Mapped[list["TrafficFlow"]] = relationship(
        back_populates="batch", cascade="all, delete-orphan", passive_deletes=True
    )


class TrafficFlow(Base):
    """Один мережевий потік (flow) з оцінкою аномальності."""

    __tablename__ = "traffic_flows"
    __table_args__ = (score_check("anomaly_score", "anomaly_score_range"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("traffic_batches.id", ondelete="CASCADE"), index=True)
    src_ip: Mapped[str | None] = mapped_column(String(45))
    dst_ip: Mapped[str | None] = mapped_column(String(45))
    dst_port: Mapped[int | None]
    protocol: Mapped[str | None] = mapped_column(String(16))
    features: Mapped[dict] = mapped_column(JsonType)  # ознаки потоку з датасету
    anomaly_score: Mapped[float | None]  # NULL, поки потік не оцінено
    is_anomaly: Mapped[bool | None]
    true_label: Mapped[str | None] = mapped_column(String(64))  # мітка з датасету, для метрик якості
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    batch: Mapped[TrafficBatch] = relationship(back_populates="flows")
