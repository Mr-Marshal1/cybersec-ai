"""Метрики ефективності автоматизації й роботи аналітиків (чиста логіка, без доступу до БД).

Показники взято з лекції «Інтелектуальна автоматизація» (Пара 2):

    automation rate           = потоки, завершені автоматично / усі оцінені потоки
    manual intervention rate  = потоки, що потрапили до аналітика / усі оцінені потоки
    override rate             = сповіщення, відхилені аналітиком (false_positive) / усі, щодо яких ухвалено рішення
                                (як часто людина не погоджується з висновком AI)

Запити до БД виконує services/metrics_db.py, а цей модуль лише обчислює підсумок із підрахованих значень.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime, timezone

from app.models.enums import AlertStatus, BatchStatus, DecisionType, PhishingVerdict, Severity
from app.schemas.metrics import AlertCounts, CheckMetrics, FlowMetrics, MetricsSummary, ReviewMetrics, SeverityReview

# Від найважливішого до найменш важливого: так зручніше читати таблицю в Swagger і в ПЗ
SEVERITY_ORDER = [Severity.CRITICAL, Severity.HIGH, Severity.MEDIUM, Severity.LOW]


def ratio(numerator: int | float, denominator: int | float, digits: int = 4) -> float | None:
    """Частка; None, якщо знаменник дорівнює нулю (показник ще неможливо обчислити)."""
    if not denominator:
        return None
    return round(numerator / denominator, digits)


def seconds_between(start: datetime, end: datetime) -> float:
    """Кількість секунд між двома моментами; від'ємне значення (розбіжність годинників) стає нулем.
    Дати без часового поясу вважаються UTC (так їх повертає SQLite у тестах)."""
    if start.tzinfo is None:
        start = start.replace(tzinfo=timezone.utc)
    if end.tzinfo is None:
        end = end.replace(tzinfo=timezone.utc)
    return max((end - start).total_seconds(), 0.0)


def summarize(
    *,
    flow_counts: Mapping[bool | None, int],
    alert_by_status: Mapping[str, int],
    alert_by_severity: Mapping[str, int],
    decision_counts: Mapping[str, int],
    decision_by_severity: Mapping[tuple[str, str], int],
    decision_seconds: Sequence[float],
    batch_counts: Mapping[str, int],
    check_counts: Mapping[str, int] | None = None,
) -> MetricsSummary:
    """Складає підсумок із підрахованих значень.

    flow_counts: {True: позначені як аномалія, False: завершені автоматично, None: ще не оцінені}
    decision_by_severity: {(severity, decision): кількість}
    check_counts: {вердикт перевірки фішингу: кількість}; без нього показники фішингу нульові
    """
    check_counts = check_counts or {}
    by_verdict = {verdict.value: check_counts.get(verdict.value, 0) for verdict in PhishingVerdict}
    checks_total = sum(by_verdict.values())
    checks_auto = by_verdict[PhishingVerdict.LEGITIMATE.value]

    auto = flow_counts.get(False, 0)
    flagged = flow_counts.get(True, 0)
    scored = auto + flagged

    confirmed = decision_counts.get(DecisionType.CONFIRMED.value, 0)
    false_positive = decision_counts.get(DecisionType.FALSE_POSITIVE.value, 0)
    decided = confirmed + false_positive

    by_status = {status.value: alert_by_status.get(status.value, 0) for status in AlertStatus}
    by_severity = {severity.value: alert_by_severity.get(severity.value, 0) for severity in SEVERITY_ORDER}

    per_severity = []
    for severity in SEVERITY_ORDER:
        fp = decision_by_severity.get((severity.value, DecisionType.FALSE_POSITIVE.value), 0)
        ok = decision_by_severity.get((severity.value, DecisionType.CONFIRMED.value), 0)
        per_severity.append(
            SeverityReview(
                severity=severity.value, decided=fp + ok, false_positive=fp, override_rate=ratio(fp, fp + ok)
            )
        )

    return MetricsSummary(
        flows=FlowMetrics(
            total=scored,
            auto_completed=auto,
            flagged=flagged,
            automation_rate=ratio(auto, scored),
            manual_intervention_rate=ratio(flagged, scored),
        ),
        checks=CheckMetrics(
            total=checks_total,
            auto_completed=checks_auto,
            flagged=checks_total - checks_auto,
            by_verdict=by_verdict,
            automation_rate=ratio(checks_auto, checks_total),
            manual_intervention_rate=ratio(checks_total - checks_auto, checks_total),
        ),
        alerts=AlertCounts(total=sum(by_status.values()), by_status=by_status, by_severity=by_severity),
        review=ReviewMetrics(
            pending=by_status[AlertStatus.NEEDS_REVIEW.value],
            decided=decided,
            confirmed=confirmed,
            false_positive=false_positive,
            override_rate=ratio(false_positive, decided),
            confirmation_rate=ratio(confirmed, decided),
            mean_time_to_decision_seconds=(
                round(sum(decision_seconds) / len(decision_seconds), 1) if decision_seconds else None
            ),
        ),
        override_by_severity=per_severity,
        batches={status.value: batch_counts.get(status.value, 0) for status in BatchStatus},
    )
