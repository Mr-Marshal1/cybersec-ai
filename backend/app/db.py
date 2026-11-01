"""Підключення до бази даних (SQLAlchemy) і сесії."""
from collections.abc import Iterator

from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings

engine = create_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """Залежність FastAPI: одна сесія БД на запит, яка гарантовано закривається."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_session_factory():
    """Залежність FastAPI: фабрика сесій для фонових завдань (у них своя сесія, не сесія запиту).
    У тестах підміняється, щоб фонове завдання працювало з тестовою БД."""
    return SessionLocal


def check_database() -> bool:
    """Повертає True, якщо БД відповідає на простий запит."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except SQLAlchemyError:
        return False
