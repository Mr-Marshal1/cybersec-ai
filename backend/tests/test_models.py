"""Перевірка моделі даних: таблиці створюються, а обмеження цілісності працюють.

Тести виконуються на SQLite у пам'яті, тому не потребують PostgreSQL.
"""
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.models import (
    Alert,
    AlertDecision,
    Base,
    DetectionThreshold,
    PhishingCheck,
    TrafficBatch,
    TrafficFlow,
    User,
)

EXPECTED_TABLES = {
    "users",
    "ml_models",
    "detection_thresholds",
    "traffic_batches",
    "traffic_flows",
    "phishing_checks",
    "alerts",
    "alert_decisions",
    "audit_log",
}


@pytest.fixture()
def session():
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(dbapi_connection, _record):
        dbapi_connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    with Session(engine) as db:
        yield db
    engine.dispose()


def make_user(db: Session, email: str = "analyst@example.com", role: str = "analyst") -> User:
    user = User(email=email, full_name="Test User", password_hash="hash", role=role)
    db.add(user)
    db.commit()
    return user


def make_flow(db: Session, user: User) -> TrafficFlow:
    batch = TrafficBatch(created_by=user.id, filename="flows.csv")
    db.add(batch)
    db.commit()
    flow = TrafficFlow(batch_id=batch.id, features={"duration": 12.5}, anomaly_score=0.93)
    db.add(flow)
    db.commit()
    return flow


def test_all_tables_are_defined():
    assert set(Base.metadata.tables) == EXPECTED_TABLES


def test_full_chain_user_batch_flow_alert_decision(session):
    user = make_user(session)
    flow = make_flow(session, user)

    alert = Alert(module="traffic", severity="high", score=0.93, source_flow_id=flow.id, summary="Аномальний потік")
    session.add(alert)
    session.commit()
    assert alert.status == "new"

    session.add(AlertDecision(alert_id=alert.id, analyst_id=user.id, decision="confirmed", comment="Підтверджено"))
    session.commit()
    session.refresh(alert)
    assert alert.decision.decision == "confirmed"


def test_email_must_be_unique(session):
    make_user(session, "same@example.com")
    with pytest.raises(IntegrityError):
        make_user(session, "same@example.com")


def test_invalid_role_is_rejected(session):
    with pytest.raises(IntegrityError):
        make_user(session, "x@example.com", role="hacker")


def test_alert_requires_exactly_one_source(session):
    user = make_user(session)
    flow = make_flow(session, user)
    check = PhishingCheck(created_by=user.id, input_type="url", url="http://bad.example", phishing_score=0.9)
    session.add(check)
    session.commit()

    # Без джерела
    session.add(Alert(module="traffic", severity="low", score=0.1, summary="без джерела"))
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()

    # З двома джерелами одночасно
    session.add(
        Alert(
            module="traffic",
            severity="low",
            score=0.1,
            source_flow_id=flow.id,
            source_check_id=check.id,
            summary="два джерела",
        )
    )
    with pytest.raises(IntegrityError):
        session.commit()


def test_score_must_be_between_zero_and_one(session):
    user = make_user(session)
    flow = make_flow(session, user)
    session.add(Alert(module="traffic", severity="low", score=1.5, source_flow_id=flow.id, summary="поза діапазоном"))
    with pytest.raises(IntegrityError):
        session.commit()


def test_invalid_alert_status_is_rejected(session):
    user = make_user(session)
    flow = make_flow(session, user)
    session.add(
        Alert(module="traffic", severity="low", score=0.5, status="hacked", source_flow_id=flow.id, summary="статус")
    )
    with pytest.raises(IntegrityError):
        session.commit()


def test_only_one_decision_per_alert(session):
    user = make_user(session)
    flow = make_flow(session, user)
    alert = Alert(module="traffic", severity="medium", score=0.6, source_flow_id=flow.id, summary="одне рішення")
    session.add(alert)
    session.commit()

    session.add(AlertDecision(alert_id=alert.id, analyst_id=user.id, decision="confirmed"))
    session.commit()
    session.add(AlertDecision(alert_id=alert.id, analyst_id=user.id, decision="false_positive"))
    with pytest.raises(IntegrityError):
        session.commit()


def test_idempotency_key_is_unique_per_user(session):
    user = make_user(session)
    session.add(TrafficBatch(created_by=user.id, filename="a.csv", idempotency_key="key-1"))
    session.commit()
    session.add(TrafficBatch(created_by=user.id, filename="a.csv", idempotency_key="key-1"))
    with pytest.raises(IntegrityError):
        session.commit()


def test_phishing_input_must_match_type(session):
    user = make_user(session)
    session.add(PhishingCheck(created_by=user.id, input_type="url", url=None, email_text="лист"))
    with pytest.raises(IntegrityError):
        session.commit()


def test_threshold_low_must_be_less_than_high(session):
    session.add(DetectionThreshold(module="traffic", low_threshold=0.8, high_threshold=0.5))
    with pytest.raises(IntegrityError):
        session.commit()
