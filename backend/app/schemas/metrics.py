"""Схеми відповіді GET /metrics/summary."""
from pydantic import BaseModel


class FlowMetrics(BaseModel):
    """Мережеві потоки, оцінені моделлю."""

    total: int
    auto_completed: int  # завершені автоматично (оцінка нижче low), людина не потрібна
    flagged: int  # потрапили в чергу аналітика (сповіщення)
    automation_rate: float | None  # auto_completed / total
    manual_intervention_rate: float | None  # flagged / total


class CheckMetrics(BaseModel):
    """Перевірки URL і листів на фішинг (модуль phishing)."""

    total: int
    auto_completed: int  # вердикт legitimate: завершені автоматично, сповіщення немає
    flagged: int  # suspicious або phishing: потрапили в чергу аналітика
    by_verdict: dict[str, int]
    automation_rate: float | None
    manual_intervention_rate: float | None


class AlertCounts(BaseModel):
    total: int
    by_status: dict[str, int]
    by_severity: dict[str, int]


class ReviewMetrics(BaseModel):
    """Робота аналітиків зі сповіщеннями (Human-in-the-loop)."""

    pending: int  # чекають рішення (стан needs_review)
    decided: int
    confirmed: int
    false_positive: int
    override_rate: float | None  # false_positive / decided: як часто людина відхиляє висновок AI
    confirmation_rate: float | None  # confirmed / decided: частка сповіщень, підтверджених людиною
    mean_time_to_decision_seconds: float | None


class SeverityReview(BaseModel):
    severity: str
    decided: int
    false_positive: int
    override_rate: float | None


class MetricsSummary(BaseModel):
    flows: FlowMetrics
    checks: CheckMetrics
    alerts: AlertCounts
    review: ReviewMetrics
    override_by_severity: list[SeverityReview]
    batches: dict[str, int]  # завдання обробки за статусами
