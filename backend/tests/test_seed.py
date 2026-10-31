"""Тести початкових даних (seed)."""
from sqlalchemy import select

from app.models import DetectionThreshold, User
from app.seed import seed


def test_seed_creates_admin_and_thresholds(db_session):
    created = seed(db_session, "Admin@Example.com", "Admin-pass-123")
    assert created == ["admin:admin@example.com", "threshold:traffic", "threshold:phishing"]

    admin = db_session.scalar(select(User).where(User.email == "admin@example.com"))
    assert admin.role == "admin"
    thresholds = {t.module: (t.low_threshold, t.high_threshold) for t in db_session.scalars(select(DetectionThreshold))}
    assert thresholds == {"traffic": (0.5, 0.8), "phishing": (0.4, 0.8)}


def test_seed_is_idempotent(db_session):
    seed(db_session, "admin@example.com", "Admin-pass-123")
    assert seed(db_session, "admin@example.com", "Admin-pass-123") == []
    assert len(list(db_session.scalars(select(User)))) == 1


def test_seeded_admin_can_login(client, db_session, login):
    seed(db_session, "admin@example.com", "Admin-pass-123")
    assert login("admin@example.com", "Admin-pass-123").status_code == 200
