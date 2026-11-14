"""Тести керування порогами Decision Engine: права доступу, валідація, аудит, миттєва дія, попередня оцінка."""
import pytest
from sqlalchemy import select

from app.main import app
from app.models import AuditLog, DetectionThreshold, MLModel, PhishingCheck
from app.models.enums import DetectionModule, UserRole
from app.services.decision import Thresholds, zone_for
from app.services.inference import LoadedModel, get_phishing_model
from app.services.thresholds import preview_from_counts
from tests.factories import make_batch, make_flow
from tests.phishing_helpers import SHORTENER, fake_artifact

SETTINGS = "/api/v1/settings/thresholds"


@pytest.fixture()
def admin(make_user):
    return make_user("admin@example.com", UserRole.ADMIN)


@pytest.fixture()
def admin_headers(admin, auth_header):
    return auth_header(admin)


@pytest.fixture()
def analyst_headers(make_user, auth_header):
    return auth_header(make_user("analyst@example.com", UserRole.ANALYST))


@pytest.fixture()
def user_headers(make_user, auth_header):
    return auth_header(make_user("user@example.com", UserRole.USER))


@pytest.fixture()
def seeded(db_session):
    """Початкові пороги, як після python -m app.seed."""
    db_session.add_all([
        DetectionThreshold(module="traffic", low_threshold=0.5, high_threshold=0.8),
        DetectionThreshold(module="phishing", low_threshold=0.4, high_threshold=0.8),
    ])
    db_session.commit()


def put(client, headers, module, **payload):
    return client.put(f"{SETTINGS}/{module}", json=payload, headers=headers)


# ------------------------------------------------------------ доступ


def test_anonymous_requests_are_rejected(client, seeded):
    assert client.get(SETTINGS).status_code == 401
    assert client.put(f"{SETTINGS}/traffic", json={"low": 0.1, "high": 0.9}).status_code == 401
    assert client.get(f"{SETTINGS}/traffic/preview").status_code == 401


def test_regular_user_cannot_read_or_change_thresholds(client, seeded, user_headers):
    assert client.get(SETTINGS, headers=user_headers).status_code == 403
    assert put(client, user_headers, "traffic", low=0.1, high=0.9).status_code == 403
    assert client.get(f"{SETTINGS}/traffic/preview", headers=user_headers).status_code == 403


def test_analyst_can_read_and_preview_but_not_change(client, db_session, seeded, analyst_headers):
    listing = client.get(SETTINGS, headers=analyst_headers)
    assert listing.status_code == 200 and {item["module"] for item in listing.json()} == {"traffic", "phishing"}
    assert client.get(f"{SETTINGS}/traffic/preview", headers=analyst_headers).status_code == 200
    denied = put(client, analyst_headers, "traffic", low=0.1, high=0.9)
    assert denied.status_code == 403 and denied.json()["code"] == "forbidden"
    row = db_session.scalar(select(DetectionThreshold).where(DetectionThreshold.module == "traffic"))
    assert (row.low_threshold, row.high_threshold) == (0.5, 0.8)


# ------------------------------------------------------------ читання й зміна


def test_listing_shows_current_thresholds(client, seeded, admin_headers):
    items = {item["module"]: item for item in client.get(SETTINGS, headers=admin_headers).json()}
    assert (items["traffic"]["low"], items["traffic"]["high"]) == (0.5, 0.8)
    assert (items["phishing"]["low"], items["phishing"]["high"]) == (0.4, 0.8)
    assert items["traffic"]["updated_by"] is None


def test_admin_updates_thresholds_and_the_change_is_audited(client, db_session, seeded, admin, admin_headers):
    response = put(client, admin_headers, "phishing", low=0.3, high=0.64, comment="  Менше хибних тривог  ")
    body = response.json()
    assert response.status_code == 200
    assert (body["module"], body["low"], body["high"], body["updated_by"]) == ("phishing", 0.3, 0.64, admin.id)
    assert body["updated_at"] is not None

    row = db_session.scalar(select(DetectionThreshold).where(DetectionThreshold.module == "phishing"))
    assert (row.low_threshold, row.high_threshold, row.updated_by) == (0.3, 0.64, admin.id)
    other = db_session.scalar(select(DetectionThreshold).where(DetectionThreshold.module == "traffic"))
    assert (other.low_threshold, other.high_threshold) == (0.5, 0.8)  # інший модуль не змінюється

    event = db_session.scalar(select(AuditLog).where(AuditLog.action == "threshold.update"))
    assert event.actor_id == admin.id and event.entity_type == "detection_threshold" and event.entity_id == row.id
    assert event.details == {"module": "phishing", "previous": {"low": 0.4, "high": 0.8},
                             "new": {"low": 0.3, "high": 0.64}, "comment": "Менше хибних тривог"}


def test_same_values_change_nothing_and_are_not_audited(client, db_session, seeded, admin_headers):
    response = put(client, admin_headers, "traffic", low=0.5, high=0.8)
    assert response.status_code == 200 and response.json()["updated_by"] is None
    assert db_session.scalar(select(AuditLog.id).where(AuditLog.action == "threshold.update")) is None


def test_missing_row_is_created(client, db_session, admin, admin_headers):
    response = put(client, admin_headers, "traffic", low=0.2, high=0.7)
    assert response.status_code == 200
    row = db_session.scalar(select(DetectionThreshold).where(DetectionThreshold.module == "traffic"))
    assert (row.low_threshold, row.high_threshold, row.updated_by) == (0.2, 0.7, admin.id)
    event = db_session.scalar(select(AuditLog).where(AuditLog.action == "threshold.update"))
    assert event.details["previous"] is None


def test_updates_are_visible_in_the_audit_log_api(client, seeded, admin_headers):
    put(client, admin_headers, "traffic", low=0.1, high=0.9)
    log = client.get("/api/v1/audit-log", params={"action": "threshold.update"}, headers=admin_headers).json()
    assert log["total"] == 1 and log["items"][0]["details"]["new"] == {"low": 0.1, "high": 0.9}


@pytest.mark.parametrize(
    "payload",
    [
        {"low": 0.8, "high": 0.5},
        {"low": 0.5, "high": 0.5},
        {"low": -0.1, "high": 0.5},
        {"low": 0.2, "high": 1.5},
        {"low": 0.2},
        {"high": 0.9},
        {},
        {"low": "abc", "high": 0.9},
        {"low": 0.2, "high": 0.9, "comment": "x" * 501},
    ],
)
def test_invalid_thresholds_are_rejected_and_nothing_changes(client, db_session, seeded, admin_headers, payload):
    response = put(client, admin_headers, "traffic", **payload)
    assert response.status_code == 422 and response.json()["code"] == "validation_error"
    row = db_session.scalar(select(DetectionThreshold).where(DetectionThreshold.module == "traffic"))
    assert (row.low_threshold, row.high_threshold) == (0.5, 0.8)


def test_boundary_values_zero_and_one_are_allowed(client, seeded, admin_headers):
    assert put(client, admin_headers, "traffic", low=0, high=1).status_code == 200


def test_unknown_module_is_rejected(client, seeded, admin_headers):
    assert put(client, admin_headers, "email", low=0.1, high=0.9).status_code == 422
    assert client.get(f"{SETTINGS}/email/preview", headers=admin_headers).status_code == 422


# ------------------------------------------------------------ зміна діє одразу


def test_new_phishing_thresholds_change_the_next_verdict_immediately(client, db_session, seeded, admin_headers, make_user, auth_header):
    model = MLModel(module="phishing", name="test", version="1", algorithm="RF", artifact_path="memory", is_active=True)
    db_session.add(model)
    db_session.commit()
    app.dependency_overrides[get_phishing_model] = lambda: LoadedModel(model.id, fake_artifact(0.1))
    user_headers = auth_header(make_user("worker@example.com", UserRole.USER))
    url = "/api/v1/phishing/checks"

    # пороги 0.4 / 0.8: SHORTENER має оцінку 0.28 і завершується автоматично
    assert client.post(url, json={"url": SHORTENER}, headers=user_headers).json()["verdict"] == "legitimate"
    put(client, admin_headers, "phishing", low=0.2, high=0.9)
    after = client.post(url, json={"url": SHORTENER}, headers=user_headers).json()
    assert after["verdict"] == "suspicious" and after["thresholds"] == {"low": 0.2, "high": 0.9}
    put(client, admin_headers, "phishing", low=0.2, high=0.25)
    assert client.post(url, json={"url": SHORTENER}, headers=user_headers).json()["verdict"] == "phishing"


# ------------------------------------------------------------ попередня оцінка наслідків


def test_preview_is_empty_without_scores(client, seeded, admin_headers):
    body = client.get(f"{SETTINGS}/traffic/preview", headers=admin_headers).json()
    assert body["scored"] == 0 and body["automation_rate"] is None and body["manual_intervention_rate"] is None
    assert (body["low"], body["high"]) == (0.5, 0.8)  # без параметрів беруться поточні пороги


def test_traffic_preview_counts_zones_like_the_decision_engine(client, db_session, seeded, admin, admin_headers):
    batch = make_batch(db_session, admin)
    scores = [0.05, 0.1, 0.3, 0.3, 0.5, 0.6, 0.79, 0.8, 0.95, None]
    for score in scores:
        make_flow(db_session, batch, score=score, anomaly=None if score is None else score >= 0.3)

    body = client.get(f"{SETTINGS}/traffic/preview", params={"low": 0.3, "high": 0.8}, headers=admin_headers).json()
    zones = [zone_for(score, Thresholds(0.3, 0.8)).value for score in scores if score is not None]
    assert body["scored"] == 9  # оцінку без значення не враховано
    assert (body["auto"], body["review"], body["critical"]) == (zones.count("auto"), zones.count("review"), zones.count("critical"))
    assert (body["auto"], body["review"], body["critical"]) == (2, 5, 2)
    assert body["automation_rate"] == round(2 / 9, 4) and body["manual_intervention_rate"] == round(7 / 9, 4)
    assert (body["module"], body["low"], body["high"]) == ("traffic", 0.3, 0.8)


def test_preview_with_current_thresholds_and_stricter_ones(client, db_session, seeded, admin, admin_headers):
    batch = make_batch(db_session, admin)
    for score in (0.1, 0.2, 0.4, 0.45, 0.6, 0.9):
        make_flow(db_session, batch, score=score)
    current = client.get(f"{SETTINGS}/traffic/preview", headers=admin_headers).json()  # 0.5 / 0.8
    assert (current["auto"], current["review"], current["critical"]) == (4, 1, 1)
    looser = client.get(f"{SETTINGS}/traffic/preview", params={"low": 0.7, "high": 0.95}, headers=admin_headers).json()
    assert (looser["auto"], looser["review"], looser["critical"]) == (5, 1, 0)
    stricter = client.get(f"{SETTINGS}/traffic/preview", params={"low": 0.15, "high": 0.5}, headers=admin_headers).json()
    assert (stricter["auto"], stricter["review"], stricter["critical"]) == (1, 3, 2)


def test_phishing_preview_uses_check_scores_and_ignores_traffic(client, db_session, seeded, admin, admin_headers):
    for score, verdict in ((0.1, "legitimate"), (0.3, "suspicious"), (0.9, "phishing")):
        db_session.add(PhishingCheck(created_by=admin.id, input_type="url", url="http://x.example",
                                     phishing_score=score, verdict=verdict))
    make_flow(db_session, make_batch(db_session, admin), score=0.99)  # потік трафіку не впливає на фішинг
    db_session.commit()
    body = client.get(f"{SETTINGS}/phishing/preview", params={"low": 0.25, "high": 0.7}, headers=admin_headers).json()
    assert (body["scored"], body["auto"], body["review"], body["critical"]) == (3, 1, 1, 1)


def test_preview_changes_nothing(client, db_session, seeded, admin_headers):
    client.get(f"{SETTINGS}/traffic/preview", params={"low": 0.1, "high": 0.2}, headers=admin_headers)
    row = db_session.scalar(select(DetectionThreshold).where(DetectionThreshold.module == "traffic"))
    assert (row.low_threshold, row.high_threshold) == (0.5, 0.8)
    assert db_session.scalar(select(AuditLog.id)) is None


@pytest.mark.parametrize(
    "params",
    [{"low": 0.5}, {"high": 0.5}, {"low": 0.8, "high": 0.2}, {"low": 0.4, "high": 0.4}, {"low": -1, "high": 0.5},
     {"low": 0.1, "high": 1.2}],
)
def test_preview_rejects_invalid_parameters(client, seeded, admin_headers, params):
    response = client.get(f"{SETTINGS}/traffic/preview", params=params, headers=admin_headers)
    assert response.status_code == 422 and response.json()["code"] == "validation_error"


def test_preview_without_params_needs_stored_thresholds(client, admin_headers):
    response = client.get(f"{SETTINGS}/traffic/preview", headers=admin_headers)
    assert response.status_code == 404 and response.json()["code"] == "not_found"
    assert client.get(f"{SETTINGS}/traffic/preview", params={"low": 0.2, "high": 0.7}, headers=admin_headers).status_code == 200


def test_preview_from_counts_is_pure_arithmetic():
    result = preview_from_counts(DetectionModule.PHISHING, Thresholds(0.2, 0.6), scored=10, auto=3, critical=2)
    assert (result.auto, result.review, result.critical) == (3, 5, 2)
    assert result.automation_rate == 0.3 and result.manual_intervention_rate == 0.7
    empty = preview_from_counts(DetectionModule.TRAFFIC, Thresholds(0.2, 0.6), scored=0, auto=0, critical=0)
    assert empty.automation_rate is None and empty.review == 0


def test_openapi_documents_settings_endpoints(client):
    paths = client.get("/openapi.json").json()["paths"]
    assert "get" in paths["/api/v1/settings/thresholds"]
    assert "put" in paths["/api/v1/settings/thresholds/{module}"]
    assert "get" in paths["/api/v1/settings/thresholds/{module}/preview"]
    assert {"401", "403", "422"} <= set(paths["/api/v1/settings/thresholds/{module}"]["put"]["responses"])
