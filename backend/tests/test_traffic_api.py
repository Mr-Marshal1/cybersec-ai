"""Тести завантаження трафіку, фонової обробки, сповіщень і реєстрації моделі."""
import json
from contextlib import nullcontext

import pytest
from sqlalchemy import select

from app.config import settings
from app.db import get_session_factory
from app.main import app
from app.ml import traffic
from app.models import Alert, AuditLog, DetectionThreshold, MLModel, TrafficBatch, TrafficFlow
from app.models.enums import UserRole
from app.services.inference import LoadedModel, get_traffic_model
from tests.synthetic import make_synthetic

BATCHES = "/api/v1/traffic/batches"
ALERTS = "/api/v1/alerts"


@pytest.fixture(scope="module")
def trained_models():
    X, y, _ = traffic.split_features(make_synthetic(500, 500, seed=1))
    return traffic.train_models(X, y, n_estimators=30)


@pytest.fixture(scope="module")
def artifact(trained_models):
    return {
        "kind": "traffic_random_forest",
        "pipeline": trained_models["forest"],
        "feature_columns": trained_models["feature_columns"],
        "alert_threshold": 0.5,
        "recommended_thresholds": {"low": 0.25, "high": 0.65, "source": "test"},
    }


@pytest.fixture()
def setup(client, db_session, artifact):
    """Активна модель у БД, пороги 0.3/0.7 і підміна залежностей на тестові."""
    model = MLModel(module="traffic", name="test_rf", version="1", algorithm="RandomForest",
                    artifact_path="memory", is_active=True)
    db_session.add_all([model, DetectionThreshold(module="traffic", low_threshold=0.3, high_threshold=0.7)])
    db_session.commit()

    app.dependency_overrides[get_traffic_model] = lambda: LoadedModel(model.id, artifact)
    app.dependency_overrides[get_session_factory] = lambda: (lambda: nullcontext(db_session))
    return model


@pytest.fixture()
def analyst_headers(make_user, auth_header):
    return auth_header(make_user("analyst@example.com", UserRole.ANALYST))


@pytest.fixture()
def flows():
    return make_synthetic(150, 150, seed=7)


def upload(client, headers, frame, key=None, name="flows.csv"):
    headers = dict(headers)
    if key:
        headers["Idempotency-Key"] = key
    files = {"file": (name, frame.to_csv(index=False), "text/csv")}
    return client.post(BATCHES, files=files, headers=headers)


# ------------------------------------------------------------ доступ


def test_upload_requires_authentication(client, setup, flows):
    assert upload(client, {}, flows).status_code == 401


def test_regular_user_cannot_upload(client, setup, flows, make_user, auth_header):
    headers = auth_header(make_user("user@example.com", UserRole.USER))
    assert upload(client, headers, flows).status_code == 403


def test_alerts_and_batches_are_closed_for_regular_users(client, setup, make_user, auth_header):
    headers = auth_header(make_user("user@example.com", UserRole.USER))
    assert client.get(ALERTS, headers=headers).status_code == 403
    assert client.get(BATCHES, headers=headers).status_code == 403


def test_alerts_require_authentication(client, setup):
    assert client.get(ALERTS).status_code == 401


# ------------------------------------------------------------ успішна обробка


def test_upload_returns_202_and_job_finishes(client, setup, flows, analyst_headers):
    response = upload(client, analyst_headers, flows)
    assert response.status_code == 202
    assert response.json()["status"] == "queued"

    batch = client.get(f"{BATCHES}/{response.json()['id']}", headers=analyst_headers).json()
    assert batch["status"] == "done"
    assert batch["total_records"] == 300
    assert 0 < batch["anomalies_count"] < 300  # частину потоків завершено автоматично
    assert batch["automation_rate"] == pytest.approx(1 - batch["anomalies_count"] / 300, abs=1e-3)
    assert sum(batch["alerts_by_severity"].values()) == batch["anomalies_count"]


def test_flows_are_stored_with_scores_and_labels(client, setup, flows, analyst_headers, db_session):
    batch_id = upload(client, analyst_headers, flows).json()["id"]
    stored = list(db_session.scalars(select(TrafficFlow).where(TrafficFlow.batch_id == batch_id)))
    assert len(stored) == 300
    assert all(0 <= flow.anomaly_score <= 1 for flow in stored)
    assert {flow.true_label for flow in stored} == {"Normal", "DoS", "Exploits"}
    assert all(flow.features.get("sbytes") is not None for flow in stored)


def test_alerts_follow_decision_engine_rules(client, setup, flows, analyst_headers):
    batch = client.get(f"{BATCHES}/{upload(client, analyst_headers, flows).json()['id']}", headers=analyst_headers).json()
    page = client.get(ALERTS, params={"limit": 200}, headers=analyst_headers).json()
    assert page["total"] == batch["anomalies_count"]
    for alert in page["items"]:
        assert alert["module"] == "traffic" and alert["status"] == "needs_review"
        if alert["score"] >= 0.7:
            assert alert["severity"] == "critical" and alert["requires_approval"] is True
        else:
            assert alert["severity"] in {"medium", "high"} and alert["requires_approval"] is False
        assert alert["score"] >= 0.3  # нижче low сповіщень немає
    scores = [alert["score"] for alert in page["items"]]
    assert scores == sorted(scores, reverse=True)


def test_thresholds_from_database_drive_routing(client, setup, flows, analyst_headers, db_session):
    default_run = upload(client, analyst_headers, flows, key="a").json()["id"]
    row = db_session.scalar(select(DetectionThreshold))
    row.low_threshold, row.high_threshold = 0.0, 0.01  # усе потрапляє в сповіщення
    db_session.commit()
    strict_run = upload(client, analyst_headers, flows, key="b").json()["id"]

    first = client.get(f"{BATCHES}/{default_run}", headers=analyst_headers).json()
    second = client.get(f"{BATCHES}/{strict_run}", headers=analyst_headers).json()
    assert first["anomalies_count"] < first["total_records"]
    assert second["anomalies_count"] == second["total_records"] and second["automation_rate"] == 0


def test_alert_filters_and_pagination(client, setup, flows, analyst_headers, db_session):
    row = db_session.scalar(select(DetectionThreshold))
    row.low_threshold, row.high_threshold = 0.0, 0.5  # гарантовано обидві зони: перегляд (нормальні) і критична (атаки)
    db_session.commit()
    upload(client, analyst_headers, flows)
    everything = client.get(ALERTS, params={"limit": 200}, headers=analyst_headers).json()
    critical = client.get(ALERTS, params={"severity": "critical", "limit": 200}, headers=analyst_headers).json()
    assert 0 < critical["total"] < everything["total"]
    assert all(item["severity"] == "critical" for item in critical["items"])

    page = client.get(ALERTS, params={"limit": 5, "offset": 5}, headers=analyst_headers).json()
    assert len(page["items"]) == 5 and page["total"] == everything["total"]
    assert page["items"][0]["id"] == everything["items"][5]["id"]


def test_alert_detail_contains_flow_features(client, setup, flows, analyst_headers):
    upload(client, analyst_headers, flows)
    alert_id = client.get(ALERTS, headers=analyst_headers).json()["items"][0]["id"]
    detail = client.get(f"{ALERTS}/{alert_id}", headers=analyst_headers).json()
    assert "sbytes" in detail["features"] and "proto" in detail["features"]
    assert client.get(f"{ALERTS}/999999", headers=analyst_headers).status_code == 404


def test_audit_log_records_batch_events(client, setup, flows, analyst_headers, db_session):
    upload(client, analyst_headers, flows)
    actions = {row.action for row in db_session.scalars(select(AuditLog))}
    assert {"traffic.batch_create", "traffic.batch_done"} <= actions


# ------------------------------------------------------------ ідемпотентність і помилки


def test_same_idempotency_key_does_not_create_duplicate(client, setup, flows, analyst_headers, db_session):
    first = upload(client, analyst_headers, flows, key="same-key")
    second = upload(client, analyst_headers, flows, key="same-key")
    assert first.status_code == 202 and second.status_code == 200
    assert first.json()["id"] == second.json()["id"]
    assert len(list(db_session.scalars(select(TrafficBatch)))) == 1


def test_missing_columns_are_rejected(client, setup, flows, analyst_headers):
    response = upload(client, analyst_headers, flows[["dur", "proto"]])
    assert response.status_code == 422
    assert "sbytes" in response.json()["message"]


def test_non_csv_name_garbage_and_empty_files_are_rejected(client, setup, flows, analyst_headers):
    assert upload(client, analyst_headers, flows, name="flows.txt").status_code == 422
    garbage = client.post(BATCHES, files={"file": ("x.csv", bytes(range(256)) * 8)}, headers=analyst_headers)
    assert garbage.status_code == 422
    empty = client.post(BATCHES, files={"file": ("x.csv", b"")}, headers=analyst_headers)
    assert empty.status_code == 422


def test_too_many_rows_and_too_large_file_are_rejected(client, setup, flows, analyst_headers, monkeypatch):
    monkeypatch.setattr(settings, "traffic_batch_max_rows", 10)
    assert upload(client, analyst_headers, flows).status_code == 422
    monkeypatch.setattr(settings, "traffic_batch_max_rows", 100_000)
    monkeypatch.setattr(settings, "upload_max_bytes", 200)
    response = upload(client, analyst_headers, flows)
    assert response.status_code == 413 and response.json()["code"] == "payload_too_large"


def test_upload_without_registered_model_returns_503(client, flows, analyst_headers):
    response = upload(client, analyst_headers, flows)  # у БД немає активної моделі
    assert response.status_code == 503
    assert response.json()["code"] == "service_unavailable"


def test_processing_failure_marks_job_failed_and_stores_nothing(client, setup, flows, analyst_headers, artifact, db_session):
    broken = {**artifact, "kind": "unknown_kind"}
    app.dependency_overrides[get_traffic_model] = lambda: LoadedModel(setup.id, broken)

    response = upload(client, analyst_headers, flows)
    assert response.status_code == 202
    batch = client.get(f"{BATCHES}/{response.json()['id']}", headers=analyst_headers).json()
    assert batch["status"] == "failed" and "unknown_kind" in batch["error_message"]
    assert db_session.scalar(select(TrafficFlow)) is None and db_session.scalar(select(Alert)) is None
    assert "traffic.batch_failed" in {row.action for row in db_session.scalars(select(AuditLog))}


def test_unknown_batch_returns_404(client, setup, analyst_headers):
    response = client.get(f"{BATCHES}/9999", headers=analyst_headers)
    assert response.status_code == 404 and response.json()["code"] == "not_found"


# ------------------------------------------------------------ реєстрація моделі


def test_register_model_sets_active_model_and_thresholds(trained_models, tmp_path, db_session):
    from app.ml.register_traffic_model import register

    paths = traffic.save_artifacts(trained_models, {"low": 0.2, "high": 0.5, "source": "test"}, tmp_path / "models")
    metrics_path = tmp_path / "metrics.json"

    def write_metrics(created_at):
        metrics_path.write_text(json.dumps({"created_at": created_at, "dataset": {"train": {"rows": 1}},
                                            "results": {"random_forest": {"f1": 0.9}}}), encoding="utf-8")

    write_metrics("2026-11-01T14:00:22+00:00")
    first = register(db_session, paths["random_forest"], metrics_path)
    assert first["version"] == "20261101140022" and (first["low"], first["high"]) == (0.2, 0.5)
    assert register(db_session, paths["random_forest"], metrics_path)["model_id"] == first["model_id"]  # ідемпотентно

    write_metrics("2026-11-02T10:00:00+00:00")
    second = register(db_session, paths["random_forest"], metrics_path)
    assert second["model_id"] != first["model_id"]
    active = list(db_session.scalars(select(MLModel).where(MLModel.is_active.is_(True))))
    assert [model.id for model in active] == [second["model_id"]]
    assert active[0].metrics["results"]["f1"] == 0.9

    row = db_session.scalar(select(DetectionThreshold).where(DetectionThreshold.module == "traffic"))
    assert (row.low_threshold, row.high_threshold) == (0.2, 0.5)


def test_register_rejects_wrong_model_kind(trained_models, tmp_path, db_session):
    from app.ml.register_traffic_model import register

    paths = traffic.save_artifacts(trained_models, {"low": 0.2, "high": 0.5}, tmp_path / "models")
    with pytest.raises(ValueError):
        register(db_session, paths["isolation_forest"])
