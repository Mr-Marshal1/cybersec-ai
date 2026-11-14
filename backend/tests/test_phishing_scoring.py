"""Тести оцінювання фішингу (модель + правила + Decision Engine) без БД."""
import json

import pytest

from app.ml import phishing
from app.models.enums import PhishingVerdict
from app.services.decision import VERDICT_FOR_ZONE, Thresholds, Zone, phishing_alert_fields
from app.services.phishing_scoring import ADVICE, assess_email, assess_url, excerpt
from tests.phishing_helpers import BAD, EMAIL, LEGIT, SHORTENER, fake_artifact
from tests.synthetic_urls import make_synthetic_urls

THRESHOLDS = Thresholds(0.25, 0.7)


# ------------------------------------------------------------ URL


def test_clean_url_is_legitimate_and_rules_do_not_change_model_score():
    result = assess_url(fake_artifact(0.1), LEGIT, THRESHOLDS)
    assert result.score == 0.1 and result.verdict == "legitimate" and result.zone == Zone.AUTO
    assert result.ml_score == 0.1 and result.rule_score == 0.0 and result.urls[0].signals == ()


def test_rules_raise_the_score_into_review_zone():
    result = assess_url(fake_artifact(0.1), SHORTENER, THRESHOLDS)
    assert result.score == pytest.approx(1 - 0.9 * 0.8, abs=1e-4)  # модель 0.1 + правило shortener 0.2
    assert result.zone == Zone.REVIEW and result.verdict == "suspicious"
    assert [signal.name for signal in result.urls[0].signals] == ["shortener"]


def test_strong_tricks_reach_critical_zone_even_when_model_is_unsure():
    result = assess_url(fake_artifact(0.1), BAD, THRESHOLDS)
    assert result.zone == Zone.CRITICAL and result.verdict == "phishing"
    assert {signal.name for signal in result.urls[0].signals} == {"userinfo_trick", "brand_mismatch"}
    assert result.ml_score == 0.1 and result.rule_score == pytest.approx(1 - 0.40 * 0.55, abs=1e-4)


def test_rules_never_lower_the_model_score():
    for probability in (0.0, 0.3, 0.9):
        for url in (LEGIT, SHORTENER, BAD, "http://192.168.0.1/login"):
            result = assess_url(fake_artifact(probability), url, THRESHOLDS)
            assert result.score >= result.ml_score - 1e-9


def test_score_is_rounded_and_zone_matches_stored_score():
    # якщо оцінка після округлення стає рівною порогу, зона має відповідати збереженому значенню
    result = assess_url(fake_artifact(0.1), SHORTENER, Thresholds(0.28, 0.7))
    assert result.score == 0.28 and result.zone == Zone.REVIEW


def test_model_threshold_changes_verdict():
    low = assess_url(fake_artifact(0.1), LEGIT, Thresholds(0.05, 0.09))
    assert low.verdict == "phishing"
    high = assess_url(fake_artifact(0.1), LEGIT, Thresholds(0.5, 0.9))
    assert high.verdict == "legitimate"


def test_assessment_never_crashes_on_weird_input():
    for url in ["", "http://", "@", "a@b@c.com", "http://[::1", "x" * 5000, "javascript:alert(1)", "http://пример.рф/путь"]:
        result = assess_url(fake_artifact(0.2), url, THRESHOLDS)
        assert 0.0 <= result.score <= 1.0


def test_details_are_json_serializable_and_complete():
    result = assess_url(fake_artifact(0.1), BAD, THRESHOLDS)
    details = json.loads(json.dumps(result.to_details()))
    assert details["zone"] == "critical" and details["thresholds"] == {"low": 0.25, "high": 0.7}
    assert details["text_score"] is None and details["text_signals"] == []
    assert details["urls"][0]["url"] == BAD and details["urls"][0]["signals"][0]["weight"] > 0


# ------------------------------------------------------------ лист


def test_email_combines_url_score_and_text_signals():
    result = assess_email(fake_artifact(0.1), EMAIL, THRESHOLDS)
    expected_text = 1 - 0.9 * 0.85 * 0.75 * 0.8
    assert result.text_score == pytest.approx(expected_text, abs=1e-4)
    assert result.score == pytest.approx(1 - (1 - 0.1) * (1 - expected_text), abs=1e-4)
    assert result.zone == Zone.REVIEW and result.input_type == "email_text"
    assert [item.url for item in result.urls] == ["https://secure-bank-verify.xyz/login"]
    assert {signal.name for signal in result.text_signals} == {
        "generic_greeting", "urgency", "credentials_request", "account_threat"}


def test_email_takes_the_most_suspicious_link():
    text = f"Дивіться {LEGIT} або {BAD}"
    result = assess_email(fake_artifact(0.1), text, THRESHOLDS)
    assert len(result.urls) == 2 and result.top_url.url == BAD
    assert result.zone == Zone.CRITICAL and result.rule_score == result.top_url.rule_score


def test_email_without_links_and_signals_is_legitimate():
    result = assess_email(fake_artifact(0.9), "Привіт! Зустрічаємось завтра о 10:00 в офісі.", THRESHOLDS)
    assert result.score == 0.0 and result.verdict == "legitimate"
    assert result.urls == () and result.ml_score is None and result.text_score == 0.0


def test_email_text_signals_alone_can_send_the_letter_to_review():
    result = assess_email(fake_artifact(0.9), "Терміново підтвердіть пароль, інакше акаунт буде заблоковано.", THRESHOLDS)
    assert result.urls == () and result.zone == Zone.REVIEW


def test_email_scores_at_most_the_link_limit():
    text = " ".join(f"https://site{i}.com" for i in range(60))
    assert len(assess_email(fake_artifact(0.1), text, THRESHOLDS).urls) == 20


# ------------------------------------------------------------ зони, вердикти, сповіщення


def test_verdicts_match_the_database_enum():
    assert set(VERDICT_FOR_ZONE.values()) == {verdict.value for verdict in PhishingVerdict}
    assert set(ADVICE) == {verdict.value for verdict in PhishingVerdict}
    assert VERDICT_FOR_ZONE == {Zone.AUTO: "legitimate", Zone.REVIEW: "suspicious", Zone.CRITICAL: "phishing"}


def test_phishing_alert_fields_by_zone():
    critical = phishing_alert_fields(Zone.CRITICAL, 0.9, THRESHOLDS, domain="evil.top")
    assert critical["severity"] == "critical" and critical["requires_approval"] is True
    assert "evil.top" in critical["recommended_action"] and "підтвердження аналітиком" in critical["recommended_action"]
    assert critical["status"] == "needs_review"
    assert "відправника" in phishing_alert_fields(Zone.CRITICAL, 0.9, THRESHOLDS)["recommended_action"]

    medium = phishing_alert_fields(Zone.REVIEW, 0.3, THRESHOLDS)
    high = phishing_alert_fields(Zone.REVIEW, 0.6, THRESHOLDS)
    assert (medium["severity"], high["severity"]) == ("medium", "high")
    assert medium["requires_approval"] is False and medium["status"] == "needs_review"


def test_no_alert_for_auto_zone():
    with pytest.raises(ValueError):
        phishing_alert_fields(Zone.AUTO, 0.1, THRESHOLDS)


def test_excerpt_shortens_and_collapses_whitespace():
    assert excerpt(None) is None and excerpt("") == ""
    assert excerpt("a  b\n\nc") == "a b c"
    shortened = excerpt("слово " * 100, limit=20)
    assert len(shortened) <= 21 and shortened.endswith("…")


# ------------------------------------------------------------ справжня модель


def test_with_a_trained_model_obvious_phishing_scores_higher_than_obvious_legit(tmp_path):
    train = make_synthetic_urls(500, 500, seed=21)
    X = phishing.features_frame(train["url"])
    models = phishing.train_models(X, train["label"], n_estimators=30)
    path = phishing.save_artifact(models, {"low": 0.2, "high": 0.6, "source": "test"}, tmp_path, variant="host")
    artifact = phishing.load_artifact(path)
    legit = assess_url(artifact, "https://www.gardenxyzq.com/", Thresholds(0.2, 0.6))
    bad = assess_url(artifact, "http://192.168.4.7:8080/paypal/login/verify?id=88", Thresholds(0.2, 0.6))
    assert bad.score > legit.score
    assert bad.zone != Zone.AUTO
