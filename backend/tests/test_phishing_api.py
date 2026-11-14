"""Тести перевірки фішингу через API: вердикти, сповіщення в спільній черзі, права доступу, аудит, реєстрація моделі."""
import json

import joblib
import pytest
from sqlalchemy import select

from app.main import app
from app.ml import phishing
from app.ml.register_phishing_model import register
from app.models import Alert, AuditLog, DetectionThreshold, MLModel, PhishingCheck
from app.models.enums import UserRole
from app.services.inference import LoadedModel, get_phishing_model
from tests.phishing_helpers import BAD, EMAIL, LEGIT, SHORTENER, fake_artifact
from tests.synthetic_urls import make_synthetic_urls

CHECKS = "/api/v1/phishing/checks"
ALERTS = "/api/v1/alerts"
METRICS = "/api/v1/metrics/summary"


@pytest.fixture()
def setup(client, db_session):
    """Активна модель (ймовірність фішингу завжди 0.1) і пороги 0.25 / 0.7. Вердикт залежить лише від правил:
    LEGIT → legitimate (0.10), SHORTENER → suspicious (0.28), BAD → phishing (0.80)."""
    model = MLModel(module="phishing", name="test_phishing", version="1", algorithm="RandomForest",
                    artifact_path="memory", is_active=True)
    db_session.add_all([model, DetectionThreshold(module="phishing", low_threshold=0.25, high_threshold=0.7)])
    db_session.commit()
    app.dependency_overrides[get_phishing_model] = lambda: LoadedModel(model.id, fake_artifact(0.1))
    return model


@pytest.fixture()
def user(make_user):
    return make_user("user@example.com", UserRole.USER)


@pytest.fixture()
def user_headers(user, auth_header):
    return auth_header(user)


@pytest.fixture()
def analyst_headers(make_user, auth_header):
    return auth_header(make_user("analyst@example.com", UserRole.ANALYST))


def check(client, headers, **payload):
    return client.post(CHECKS, json=payload, headers=headers)


# ------------------------------------------------------------ доступ


def test_check_requires_authentication(client, setup):
    assert client.post(CHECKS, json={"url": LEGIT}).status_code == 401
    assert client.get(CHECKS).status_code == 401
    assert client.get(f"{CHECKS}/1").status_code == 401


def test_regular_user_can_check_but_not_read_the_alert_queue(client, setup, user_headers):
    response = check(client, user_headers, url=BAD)
    assert response.status_code == 201 and response.json()["alert_id"] is not None
    assert client.get(ALERTS, headers=user_headers).status_code == 403


# ------------------------------------------------------------ вердикти й сповіщення


def test_legitimate_url_is_completed_automatically_without_alert(client, db_session, setup, user_headers):
    response = check(client, user_headers, url=LEGIT)
    body = response.json()
    assert response.status_code == 201
    assert body["verdict"] == "legitimate" and body["phishing_score"] == 0.1 and body["alert_id"] is None
    assert body["input_type"] == "url" and body["url"] == LEGIT and body["email_excerpt"] is None
    assert body["ml_score"] == 0.1 and body["rule_score"] == 0.0 and body["text_score"] is None
    assert body["thresholds"] == {"low": 0.25, "high": 0.7} and body["advice"]
    assert body["model_id"] == setup.id
    assert db_session.scalar(select(Alert.id)) is None
    stored = db_session.scalar(select(PhishingCheck))
    assert stored.verdict == "legitimate" and stored.email_text is None and stored.details["zone"] == "auto"


def test_suspicious_url_creates_a_review_alert(client, db_session, setup, user_headers):
    body = check(client, user_headers, url=SHORTENER).json()
    assert body["verdict"] == "suspicious" and body["phishing_score"] == 0.28
    assert [signal["name"] for signal in body["urls"][0]["signals"]] == ["shortener"]
    alert = db_session.get(Alert, body["alert_id"])
    assert alert.module == "phishing" and alert.status == "needs_review" and alert.severity == "medium"
    assert alert.requires_approval is False and alert.score == 0.28
    assert alert.source_check_id == body["id"] and alert.source_flow_id is None
    assert alert.model_id == setup.id and "bit.ly" in alert.summary


def test_phishing_url_creates_a_critical_alert_that_needs_approval(client, db_session, setup, user_headers):
    body = check(client, user_headers, url=BAD).json()
    assert body["verdict"] == "phishing" and body["phishing_score"] == 0.802
    assert {signal["name"] for signal in body["urls"][0]["signals"]} == {"userinfo_trick", "brand_mismatch"}
    alert = db_session.get(Alert, body["alert_id"])
    assert alert.severity == "critical" and alert.requires_approval is True and alert.status == "needs_review"
    assert "qwertyuiop4711.top" in alert.recommended_action and "підтвердження" in alert.recommended_action


def test_email_text_is_scored_by_links_and_wording(client, db_session, setup, user_headers):
    response = check(client, user_headers, email_text=EMAIL)
    body = response.json()
    assert response.status_code == 201 and body["input_type"] == "email_text"
    assert body["verdict"] == "suspicious" and body["alert_id"] is not None
    assert body["url"] is None and body["email_excerpt"].startswith("Шановний клієнт")
    assert [item["url"] for item in body["urls"]] == ["https://secure-bank-verify.xyz/login"]
    assert {signal["name"] for signal in body["text_signals"]} == {
        "generic_greeting", "urgency", "credentials_request", "account_threat"}
    assert body["text_score"] > 0.5
    alert = db_session.get(Alert, body["alert_id"])
    assert "лист" in alert.summary and "secure-bank-verify.xyz" in alert.summary
    assert db_session.scalar(select(PhishingCheck)).email_text == EMAIL  # повний текст зберігається в БД


def test_long_email_excerpt_is_shortened_in_the_response(client, setup, user_headers):
    body = check(client, user_headers, email_text="Привіт, колего! " * 100).json()
    assert len(body["email_excerpt"]) <= 201 and body["email_excerpt"].endswith("…")


def test_email_without_links_or_signals_is_legitimate(client, setup, user_headers):
    body = check(client, user_headers, email_text="Привіт! Зустрічаємось завтра о 10:00 в офісі.").json()
    assert body["verdict"] == "legitimate" and body["phishing_score"] == 0.0
    assert body["urls"] == [] and body["alert_id"] is None


def test_thresholds_are_read_from_the_database_on_every_request(client, db_session, setup, user_headers):
    row = db_session.scalar(select(DetectionThreshold).where(DetectionThreshold.module == "phishing"))
    row.low_threshold, row.high_threshold = 0.05, 0.09
    db_session.commit()
    body = check(client, user_headers, url=LEGIT).json()
    assert body["verdict"] == "phishing" and body["thresholds"] == {"low": 0.05, "high": 0.09}


def test_thresholds_fall_back_to_the_model_file_without_a_database_row(client, db_session, setup, user_headers):
    artifact = fake_artifact(0.1)
    artifact["recommended_thresholds"] = {"low": 0.4, "high": 0.9, "source": "test"}
    app.dependency_overrides[get_phishing_model] = lambda: LoadedModel(setup.id, artifact)
    db_session.delete(db_session.scalar(select(DetectionThreshold).where(DetectionThreshold.module == "phishing")))
    db_session.commit()
    body = check(client, user_headers, url=SHORTENER).json()
    assert body["thresholds"] == {"low": 0.4, "high": 0.9} and body["verdict"] == "legitimate"


# ------------------------------------------------------------ спільна черга з трафіком і рішення аналітика


def test_phishing_alert_is_in_the_shared_queue_with_source_details(client, setup, user_headers, analyst_headers):
    created = check(client, user_headers, url=BAD).json()
    queue = client.get(ALERTS, params={"module": "phishing"}, headers=analyst_headers).json()
    assert queue["total"] == 1 and queue["items"][0]["source_check_id"] == created["id"]
    assert queue["items"][0]["source_flow_id"] is None and queue["items"][0]["severity"] == "critical"

    detail = client.get(f"{ALERTS}/{created['alert_id']}", headers=analyst_headers).json()
    assert detail["url"] == BAD and detail["email_excerpt"] is None and detail["features"] is None
    assert detail["check_details"]["zone"] == "critical"
    assert detail["check_details"]["urls"][0]["signals"][0]["name"] == "userinfo_trick"


def test_email_alert_detail_has_an_excerpt_instead_of_a_url(client, setup, user_headers, analyst_headers):
    created = check(client, user_headers, email_text=EMAIL).json()
    detail = client.get(f"{ALERTS}/{created['alert_id']}", headers=analyst_headers).json()
    assert detail["url"] is None and detail["email_excerpt"].startswith("Шановний клієнт")
    assert detail["check_details"]["text_score"] > 0.5


def test_critical_phishing_alert_needs_a_comment_for_the_decision(client, setup, user_headers, analyst_headers):
    alert_id = check(client, user_headers, url=BAD).json()["alert_id"]
    url = f"{ALERTS}/{alert_id}/decision"
    assert client.post(url, json={"decision": "confirmed"}, headers=analyst_headers).status_code == 422
    decided = client.post(url, json={"decision": "confirmed", "comment": "Домен заблоковано"}, headers=analyst_headers)
    assert decided.status_code == 200 and decided.json()["status"] == "confirmed"
    assert client.post(url, json={"decision": "false_positive"}, headers=analyst_headers).status_code == 409


def test_review_alert_can_be_marked_as_false_positive_without_comment(client, setup, user_headers, analyst_headers):
    alert_id = check(client, user_headers, url=SHORTENER).json()["alert_id"]
    response = client.post(f"{ALERTS}/{alert_id}/decision", json={"decision": "false_positive"}, headers=analyst_headers)
    assert response.status_code == 200 and response.json()["status"] == "false_positive"


def test_traffic_and_phishing_alerts_share_one_queue_and_one_override_rate(
    client, db_session, setup, user_headers, analyst_headers, make_user
):
    from tests.factories import make_alert, make_batch

    traffic_alert = make_alert(db_session, make_batch(db_session, make_user("owner@example.com", UserRole.ANALYST)),
                               severity="medium", score=0.5)
    phishing_alert_id = check(client, user_headers, url=SHORTENER).json()["alert_id"]
    assert client.get(ALERTS, headers=analyst_headers).json()["total"] == 2

    client.post(f"{ALERTS}/{traffic_alert.id}/decision", json={"decision": "confirmed"}, headers=analyst_headers)
    client.post(f"{ALERTS}/{phishing_alert_id}/decision", json={"decision": "false_positive"}, headers=analyst_headers)
    review = client.get(METRICS, headers=analyst_headers).json()["review"]
    assert review["decided"] == 2 and review["override_rate"] == 0.5


# ------------------------------------------------------------ історія перевірок і приватність


def test_user_sees_only_own_checks_and_staff_sees_all(client, setup, user_headers, analyst_headers, make_user, auth_header):
    other_headers = auth_header(make_user("other@example.com", UserRole.USER))
    mine = check(client, user_headers, url=LEGIT).json()
    theirs = check(client, other_headers, url=SHORTENER).json()

    own_list = client.get(CHECKS, headers=user_headers).json()
    assert own_list["total"] == 1 and own_list["items"][0]["id"] == mine["id"]
    assert client.get(f"{CHECKS}/{mine['id']}", headers=user_headers).status_code == 200
    # чужа перевірка недоступна й виглядає так само, як неіснуюча
    foreign = client.get(f"{CHECKS}/{theirs['id']}", headers=user_headers)
    assert foreign.status_code == 404 and foreign.json()["code"] == "not_found"
    assert client.get(f"{CHECKS}/9999", headers=user_headers).status_code == 404

    staff_list = client.get(CHECKS, headers=analyst_headers).json()
    assert staff_list["total"] == 2
    assert client.get(f"{CHECKS}/{theirs['id']}", headers=analyst_headers).status_code == 200


def test_history_is_newest_first_filterable_and_paginated(client, setup, user_headers):
    ids = [check(client, user_headers, url=url).json()["id"] for url in (LEGIT, SHORTENER, BAD)]
    page = client.get(CHECKS, headers=user_headers).json()
    assert [item["id"] for item in page["items"]] == ids[::-1] and page["total"] == 3
    assert page["items"][0]["alert_id"] is not None and page["items"][2]["alert_id"] is None

    only_bad = client.get(CHECKS, params={"verdict": "phishing"}, headers=user_headers).json()
    assert only_bad["total"] == 1 and only_bad["items"][0]["id"] == ids[2]
    second = client.get(CHECKS, params={"limit": 1, "offset": 1}, headers=user_headers).json()
    assert second["total"] == 3 and [item["id"] for item in second["items"]] == [ids[1]]
    assert client.get(CHECKS, params={"verdict": "unknown"}, headers=user_headers).status_code == 422
    assert client.get(CHECKS, params={"limit": 101}, headers=user_headers).status_code == 422


def test_check_detail_repeats_the_explanation(client, setup, user_headers):
    created = check(client, user_headers, url=BAD).json()
    again = client.get(f"{CHECKS}/{created['id']}", headers=user_headers).json()
    assert again == created


# ------------------------------------------------------------ вхідні дані


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"url": LEGIT, "email_text": EMAIL},
        {"url": "   "},
        {"url": "http://example .com/with space"},
        {"email_text": "  \n "},
        {"url": "http://a.com/" + "x" * 2100},
        {"email_text": "a" * 20_001},
        {"url": 123},
    ],
)
def test_invalid_input_is_rejected(client, db_session, setup, user_headers, payload):
    response = client.post(CHECKS, json=payload, headers=user_headers)
    assert response.status_code == 422 and response.json()["code"] == "validation_error"
    assert db_session.scalar(select(PhishingCheck.id)) is None


def test_url_without_scheme_is_accepted_and_trimmed(client, setup, user_headers):
    body = check(client, user_headers, url="  bit.ly/abc  ").json()
    assert body["url"] == "bit.ly/abc" and body["urls"][0]["signals"][0]["name"] == "shortener"


# ------------------------------------------------------------ модель не зареєстрована


def test_returns_503_when_no_model_is_registered(client, make_user, auth_header):
    headers = auth_header(make_user("user@example.com", UserRole.USER))
    response = client.post(CHECKS, json={"url": LEGIT}, headers=headers)
    assert response.status_code == 503 and response.json()["code"] == "service_unavailable"
    assert "register_phishing_model" in response.json()["message"]


def test_returns_503_when_the_model_file_is_missing(client, db_session, make_user, auth_header, tmp_path):
    db_session.add(MLModel(module="phishing", name="x", version="1", algorithm="RF",
                           artifact_path=str(tmp_path / "missing.joblib"), is_active=True))
    db_session.commit()
    headers = auth_header(make_user("user@example.com", UserRole.USER))
    assert client.post(CHECKS, json={"url": LEGIT}, headers=headers).status_code == 503


def test_returns_503_when_the_model_does_not_match_the_code(client, db_session, make_user, auth_header, tmp_path):
    path = tmp_path / "old.joblib"
    joblib.dump({"kind": "phishing_random_forest", "features_version": "url-lexical-v0", "feature_columns": []}, path)
    db_session.add(MLModel(module="phishing", name="x", version="1", algorithm="RF", artifact_path=str(path),
                           is_active=True))
    db_session.commit()
    headers = auth_header(make_user("user@example.com", UserRole.USER))
    response = client.post(CHECKS, json={"url": LEGIT}, headers=headers)
    assert response.status_code == 503 and "Повторіть навчання" in response.json()["message"]


def test_only_the_phishing_model_is_used_for_phishing_checks(client, db_session, make_user, auth_header):
    db_session.add(MLModel(module="traffic", name="t", version="1", algorithm="RF", artifact_path="x", is_active=True))
    db_session.commit()
    headers = auth_header(make_user("user@example.com", UserRole.USER))
    assert client.post(CHECKS, json={"url": LEGIT}, headers=headers).status_code == 503


# ------------------------------------------------------------ аудит і метрики


def test_audit_log_records_checks_without_the_email_text(client, db_session, setup, user, user_headers):
    created = check(client, user_headers, email_text=EMAIL).json()
    event = db_session.scalar(select(AuditLog).where(AuditLog.action == "phishing.check"))
    assert event.actor_id == user.id and event.entity_type == "phishing_check" and event.entity_id == created["id"]
    assert event.details == {"input_type": "email_text", "verdict": "suspicious",
                             "score": created["phishing_score"], "alert_id": created["alert_id"]}
    assert "Шановний" not in json.dumps(event.details, ensure_ascii=False)


def test_metrics_include_phishing_checks(client, setup, user_headers, analyst_headers):
    for url in (LEGIT, LEGIT, SHORTENER, BAD):
        check(client, user_headers, url=url)
    checks = client.get(METRICS, headers=analyst_headers).json()["checks"]
    assert checks["total"] == 4 and checks["by_verdict"] == {"legitimate": 2, "suspicious": 1, "phishing": 1}
    assert checks["automation_rate"] == 0.5 and checks["manual_intervention_rate"] == 0.5
    assert client.get(METRICS, headers=analyst_headers).json()["alerts"]["total"] == 2


def test_openapi_documents_phishing_endpoints(client):
    paths = client.get("/openapi.json").json()["paths"]
    assert {"post"} <= set(paths["/api/v1/phishing/checks"]) and "get" in paths["/api/v1/phishing/checks"]
    assert "get" in paths["/api/v1/phishing/checks/{check_id}"]
    responses = paths["/api/v1/phishing/checks"]["post"]["responses"]
    assert {"201", "401", "422", "503"} <= set(responses) and "403" not in responses


# ------------------------------------------------------------ реєстрація моделі


@pytest.fixture()
def saved_model(tmp_path):
    train = make_synthetic_urls(150, 150, seed=5)
    models = phishing.train_models(phishing.features_frame(train["url"]), train["label"], n_estimators=10)
    path = phishing.save_artifact(models, {"low": 0.2, "high": 0.6, "source": "test"}, tmp_path, variant="host")
    metrics = tmp_path / "metrics.json"
    metrics.write_text(json.dumps({
        "created_at": "2026-11-09T01:20:00+00:00",
        "primary_protocol": "domain",
        "dataset": {"source": "тест", "cleaning": {"rows": 1}, "used": {"rows": 2}, "path_presence": {"phishing": 0.3},
                    "features": ["не зберігається"]},
        "results": {"forest": {"f1": 0.7}, "forest_host": {"f1": 0.59}},
        "results_without_path": {"rows": 10, "results": {"forest": {"f1": 0.5}, "forest_host": {"f1": 0.53}}},
        "hybrid": {"combination": "noisy-OR"},
    }), encoding="utf-8")
    return path, metrics


def test_register_creates_active_model_and_thresholds(db_session, saved_model):
    path, metrics = saved_model
    result = register(db_session, path, metrics)
    model = db_session.get(MLModel, result["model_id"])
    assert model.module == "phishing" and model.is_active and model.version == "20261109012000"
    assert model.artifact_path == str(path) and "host" in model.algorithm
    assert model.metrics["results"] == {"f1": 0.59} and model.metrics["results_without_path"] == {"f1": 0.53}
    assert model.metrics["variant"] == "host" and model.metrics["hybrid"] == {"combination": "noisy-OR"}
    assert "features" not in model.metrics["dataset"] and model.metrics["dataset"]["path_presence"] == {"phishing": 0.3}
    row = db_session.scalar(select(DetectionThreshold).where(DetectionThreshold.module == "phishing"))
    assert (row.low_threshold, row.high_threshold) == (0.2, 0.6)
    assert (result["low"], result["high"]) == (0.2, 0.6)
    event = db_session.scalar(select(AuditLog).where(AuditLog.action == "model.register"))
    assert event.actor_id is None and event.details["module"] == "phishing"


def test_register_is_idempotent_and_updates_existing_thresholds(db_session, saved_model):
    path, metrics = saved_model
    db_session.add(DetectionThreshold(module="phishing", low_threshold=0.4, high_threshold=0.8))
    db_session.commit()
    first = register(db_session, path, metrics)
    second = register(db_session, path, metrics)
    assert first["model_id"] == second["model_id"]
    assert len(db_session.scalars(select(MLModel)).all()) == 1
    rows = db_session.scalars(select(DetectionThreshold).where(DetectionThreshold.module == "phishing")).all()
    assert len(rows) == 1 and (rows[0].low_threshold, rows[0].high_threshold) == (0.2, 0.6)


def test_register_deactivates_previous_phishing_models_only(db_session, saved_model):
    path, metrics = saved_model
    old = MLModel(module="phishing", name="phishing_random_forest", version="old", algorithm="RF", is_active=True)
    traffic_model = MLModel(module="traffic", name="traffic_random_forest", version="1", algorithm="RF", is_active=True)
    db_session.add_all([old, traffic_model])
    db_session.commit()
    result = register(db_session, path, metrics)
    db_session.refresh(old)
    db_session.refresh(traffic_model)
    assert old.is_active is False and traffic_model.is_active is True
    assert db_session.get(MLModel, result["model_id"]).is_active is True


def test_register_works_without_a_metrics_file(db_session, saved_model):
    path, _ = saved_model
    result = register(db_session, path, None)
    model = db_session.get(MLModel, result["model_id"])
    assert model.metrics is None and model.is_active and len(model.version) == 14


def test_register_rejects_a_model_of_another_kind(db_session, tmp_path):
    path = tmp_path / "other.joblib"
    joblib.dump({"kind": "traffic_random_forest"}, path)
    with pytest.raises(ValueError):
        register(db_session, path, None)
