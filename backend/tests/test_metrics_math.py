"""Обчислення метрик (чиста логіка, без БД)."""
from datetime import datetime, timedelta, timezone

import pytest

from app.services.metrics import ratio, seconds_between, summarize


def summary(**overrides):
    base = dict(
        flow_counts={},
        alert_by_status={},
        alert_by_severity={},
        decision_counts={},
        decision_by_severity={},
        decision_seconds=[],
        batch_counts={},
    )
    base.update(overrides)
    return summarize(**base)


def test_ratio_handles_zero_denominator_and_rounds():
    assert ratio(1, 0) is None
    assert ratio(0, 5) == 0.0
    assert ratio(1, 3) == 0.3333
    assert ratio(2, 3, digits=2) == 0.67


def test_seconds_between_mixes_naive_and_aware_dates_as_utc():
    start = datetime(2026, 11, 1, 10, 0, 0)
    end = datetime(2026, 11, 1, 12, 30, 0, tzinfo=timezone.utc)
    assert seconds_between(start, end) == 9000.0
    assert seconds_between(start, start + timedelta(seconds=5)) == 5.0


def test_negative_interval_becomes_zero():
    now = datetime(2026, 11, 1, 10, 0, 0, tzinfo=timezone.utc)
    assert seconds_between(now, now - timedelta(seconds=30)) == 0.0


def test_empty_system_has_zeros_and_no_rates():
    result = summary()
    assert result.flows.total == 0 and result.flows.automation_rate is None
    assert result.flows.manual_intervention_rate is None
    assert result.review.decided == 0 and result.review.override_rate is None
    assert result.review.confirmation_rate is None
    assert result.review.mean_time_to_decision_seconds is None
    assert result.alerts.total == 0
    assert set(result.alerts.by_status) == {
        "new", "scored", "auto_logged", "needs_review", "confirmed", "false_positive", "resolved",
    }
    assert set(result.batches) == {"queued", "processing", "done", "failed"}


def test_flow_rates_ignore_unscored_flows():
    result = summary(flow_counts={False: 70, True: 30, None: 50})
    assert result.flows.total == 100
    assert (result.flows.auto_completed, result.flows.flagged) == (70, 30)
    assert result.flows.automation_rate == 0.7
    assert result.flows.manual_intervention_rate == 0.3


def test_override_rate_is_share_of_false_positives_among_decisions():
    result = summary(
        alert_by_status={"needs_review": 4, "confirmed": 3, "false_positive": 1},
        decision_counts={"confirmed": 3, "false_positive": 1},
    )
    assert result.review.pending == 4
    assert result.review.decided == 4
    assert result.review.override_rate == 0.25
    assert result.review.confirmation_rate == 0.75
    assert result.alerts.total == 8


def test_override_by_severity_is_ordered_and_complete():
    result = summary(
        decision_by_severity={
            ("critical", "confirmed"): 5,
            ("medium", "confirmed"): 1,
            ("medium", "false_positive"): 3,
        }
    )
    rows = result.override_by_severity
    assert [row.severity for row in rows] == ["critical", "high", "medium", "low"]
    by_name = {row.severity: row for row in rows}
    assert (by_name["critical"].decided, by_name["critical"].override_rate) == (5, 0.0)
    assert (by_name["medium"].decided, by_name["medium"].false_positive, by_name["medium"].override_rate) == (4, 3, 0.75)
    assert by_name["high"].decided == 0 and by_name["high"].override_rate is None


def test_mean_time_to_decision_is_rounded():
    result = summary(decision_seconds=[10.0, 20.0, 31.0])
    assert result.review.mean_time_to_decision_seconds == pytest.approx(20.3)


def test_phishing_checks_default_to_zero_without_counts():
    checks = summary().checks
    assert (checks.total, checks.auto_completed, checks.flagged) == (0, 0, 0)
    assert checks.automation_rate is None and checks.manual_intervention_rate is None
    assert checks.by_verdict == {"legitimate": 0, "suspicious": 0, "phishing": 0}


def test_phishing_check_rates_follow_verdicts():
    checks = summary(check_counts={"legitimate": 6, "suspicious": 3, "phishing": 1}).checks
    assert (checks.total, checks.auto_completed, checks.flagged) == (10, 6, 4)
    assert checks.automation_rate == 0.6 and checks.manual_intervention_rate == 0.4
    assert checks.by_verdict == {"legitimate": 6, "suspicious": 3, "phishing": 1}
