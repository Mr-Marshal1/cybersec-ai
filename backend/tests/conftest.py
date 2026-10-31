"""Спільні фікстури тестів. Усі тести працюють на SQLite у пам'яті, без PostgreSQL."""
import os

# Налаштування задаємо ДО імпорту застосунку, щоб тести не залежали від .env і Docker
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["JWT_SECRET"] = "test-secret-key-for-unit-tests-only-0123456789"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.db import get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base, User  # noqa: E402
from app.models.enums import UserRole  # noqa: E402
from app.security import create_access_token, hash_password  # noqa: E402

PASSWORD = "S3cure-pass-123"


@pytest.fixture()
def db_session():
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)()
    yield session
    session.close()
    engine.dispose()


@pytest.fixture()
def client(db_session):
    """HTTP-клієнт, у якого запити використовують ту саму тестову БД, що й фікстури."""

    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture()
def make_user(db_session):
    def _make(email="user@example.com", role=UserRole.USER, password=PASSWORD, is_active=True) -> User:
        user = User(
            email=email,
            full_name="Test User",
            password_hash=hash_password(password),
            role=role.value,
            is_active=is_active,
        )
        db_session.add(user)
        db_session.commit()
        return user

    return _make


@pytest.fixture()
def auth_header():
    def _header(user: User) -> dict:
        return {"Authorization": f"Bearer {create_access_token(user.id)}"}

    return _header


@pytest.fixture()
def login(client):
    def _login(email: str, password: str = PASSWORD):
        return client.post("/api/v1/auth/login", data={"username": email, "password": password})

    return _login
