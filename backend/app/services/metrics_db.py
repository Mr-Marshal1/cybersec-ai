"""Запити до БД для метрик. Обчислення підсумку виконує services/metrics.py."""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Alert, AlertDecision, PhishingCheck, TrafficBatch, TrafficFlow
from app.schemas.metrics import MetricsSummary
from app.services.metrics import seconds_between, summarize


def collect_summary(db: Session) -> MetricsSummary:
    """Усі підрахунки робить СУБД (GROUP BY), у пам'ять потрапляють лише невеликі таблиці результатів."""
    flow_counts = {
        flag: count
        for flag, count in db.execute(select(TrafficFlow.is_anomaly, func.count()).group_by(TrafficFlow.is_anomaly))
    }
    alert_by_status = {
        status: count for status, count in db.execute(select(Alert.status, func.count()).group_by(Alert.status))
    }
    alert_by_severity = {
        severity: count
        for severity, count in db.execute(select(Alert.severity, func.count()).group_by(Alert.severity))
    }
    decision_counts = {
        decision: count
        for decision, count in db.execute(select(AlertDecision.decision, func.count()).group_by(AlertDecision.decision))
    }
    decision_by_severity = {
        (severity, decision): count
        for severity, decision, count in db.execute(
            select(Alert.severity, AlertDecision.decision, func.count())
            .select_from(Alert)
            .join(AlertDecision, AlertDecision.alert_id == Alert.id)
            .group_by(Alert.severity, AlertDecision.decision)
        )
    }
    decision_seconds = [
        seconds_between(created, decided)
        for created, decided in db.execute(
            select(Alert.created_at, AlertDecision.created_at)
            .select_from(Alert)
            .join(AlertDecision, AlertDecision.alert_id == Alert.id)
        )
    ]
    batch_counts = {
        status: count
        for status, count in db.execute(select(TrafficBatch.status, func.count()).group_by(TrafficBatch.status))
    }
    check_counts = {
        verdict: count
        for verdict, count in db.execute(select(PhishingCheck.verdict, func.count()).group_by(PhishingCheck.verdict))
        if verdict is not None
    }
    return summarize(
        flow_counts=flow_counts,
        alert_by_status=alert_by_status,
        alert_by_severity=alert_by_severity,
        decision_counts=decision_counts,
        decision_by_severity=decision_by_severity,
        decision_seconds=decision_seconds,
        batch_counts=batch_counts,
        check_counts=check_counts,
    )
