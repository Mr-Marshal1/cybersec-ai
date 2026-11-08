"""Допоміжні функції тестів: створення пакетів, потоків і сповіщень безпосередньо в БД (без ML-моделі)."""
from datetime import datetime

from sqlalchemy.orm import Session

from app.models import Alert, TrafficBatch, TrafficFlow, User


def make_batch(db: Session, user: User, status: str = "done") -> TrafficBatch:
    batch = TrafficBatch(created_by=user.id, filename="test.csv", status=status)
    db.add(batch)
    db.commit()
    return batch


def make_flow(db: Session, batch: TrafficBatch, score: float = 0.5, anomaly: bool | None = True) -> TrafficFlow:
    flow = TrafficFlow(batch_id=batch.id, features={}, anomaly_score=score, is_anomaly=anomaly)
    db.add(flow)
    db.commit()
    return flow


def make_alert(
    db: Session,
    batch: TrafficBatch,
    *,
    severity: str = "medium",
    score: float = 0.5,
    status: str = "needs_review",
    requires_approval: bool = False,
    created_at: datetime | None = None,
) -> Alert:
    """Сповіщення разом із потоком-джерелом (вимога exactly_one_source)."""
    flow = make_flow(db, batch, score=score, anomaly=True)
    alert = Alert(
        module="traffic",
        severity=severity,
        status=status,
        score=score,
        source_flow_id=flow.id,
        summary="Тестове сповіщення",
        requires_approval=requires_approval,
    )
    if created_at is not None:
        alert.created_at = created_at
    db.add(alert)
    db.commit()
    return alert
