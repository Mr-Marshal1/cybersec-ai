"""Тести Decision Engine: маршрутизація за порогами та метрики автоматизації."""
import numpy as np
import pytest

from app.services.decision import Thresholds, Zone, alert_fields, classify, routing_metrics, sweep, zone_for

T = Thresholds(0.2, 0.5)


@pytest.mark.parametrize("low,high", [(0.5, 0.5), (0.7, 0.3), (-0.1, 0.5), (0.2, 1.1)])
def test_invalid_thresholds_are_rejected(low, high):
    with pytest.raises(ValueError):
        Thresholds(low, high)


def test_zone_boundaries():
    assert zone_for(0.199, T) == Zone.AUTO
    assert zone_for(0.2, T) == Zone.REVIEW  # поріг low належить зоні перегляду
    assert zone_for(0.499, T) == Zone.REVIEW
    assert zone_for(0.5, T) == Zone.CRITICAL  # поріг high належить критичній зоні
    assert zone_for(1.0, T) == Zone.CRITICAL


def test_vectorised_classify_matches_scalar_version():
    scores = np.linspace(0, 1, 101)
    assert list(classify(scores, T)) == [zone_for(float(s), T).value for s in scores]


def test_critical_alert_requires_human_approval():
    fields = alert_fields(Zone.CRITICAL, 0.9, T)
    assert fields["severity"] == "critical"
    assert fields["requires_approval"] is True
    assert fields["recommended_action"].startswith("Рекомендація")


def test_review_alert_severity_depends_on_position_inside_review_zone():
    assert alert_fields(Zone.REVIEW, 0.25, T)["severity"] == "medium"
    assert alert_fields(Zone.REVIEW, 0.45, T)["severity"] == "high"
    assert alert_fields(Zone.REVIEW, 0.45, T)["requires_approval"] is False


def test_recommended_action_mentions_source_ip_when_known():
    assert "10.0.0.5" in alert_fields(Zone.CRITICAL, 0.9, T, src_ip="10.0.0.5")["recommended_action"]


def test_auto_zone_has_no_alert():
    with pytest.raises(ValueError):
        alert_fields(Zone.AUTO, 0.1, T)


def test_alert_field_values_are_valid_enum_members():
    from app.models.enums import AlertStatus, Severity

    for zone, score in ((Zone.REVIEW, 0.25), (Zone.REVIEW, 0.45), (Zone.CRITICAL, 0.9)):
        fields = alert_fields(zone, score, T)
        assert fields["severity"] in {s.value for s in Severity}
        assert fields["status"] in {s.value for s in AlertStatus}


def test_routing_metrics_on_hand_computed_example():
    y = [0, 0, 0, 0, 1, 1, 1, 1]
    scores = [0.05, 0.10, 0.25, 0.60, 0.15, 0.30, 0.70, 0.95]
    m = routing_metrics(y, scores, T)
    assert m["zone_counts"] == {"auto": 3, "review": 2, "critical": 3}
    assert m["automation_rate"] == 0.375
    assert m["manual_intervention_rate"] == 0.625
    assert m["missed_attack_rate"] == 0.25  # 1 з 4 атак потрапила в автоматичну зону
    assert m["auto_zone_normal_share"] == pytest.approx(0.6667, abs=1e-4)
    assert m["review_zone_attack_share"] == 0.5
    assert m["critical_zone_attack_share"] == pytest.approx(0.6667, abs=1e-4)
    assert m["false_alert_share"] == 0.4  # 2 нормальні з 5 сповіщень


def test_automation_and_manual_rates_add_up_to_one():
    rng = np.random.default_rng(0)
    m = routing_metrics(rng.integers(0, 2, 500), rng.random(500), T)
    assert m["automation_rate"] + m["manual_intervention_rate"] == pytest.approx(1.0, abs=1e-3)


def test_empty_zone_gives_none_not_error():
    m = routing_metrics([0, 1], [0.0, 0.1], T)  # усе в автоматичній зоні
    assert m["review_zone_attack_share"] is None and m["false_alert_share"] is None


def test_sweep_returns_only_valid_pairs():
    grid = sweep([0, 1, 0, 1], [0.1, 0.9, 0.3, 0.6], lows=[0.1, 0.5, 0.9], highs=[0.3, 0.5, 0.95])
    pairs = {(m["thresholds"]["low"], m["thresholds"]["high"]) for m in grid}
    assert pairs == {(0.1, 0.3), (0.1, 0.5), (0.1, 0.95), (0.5, 0.95), (0.9, 0.95)}
