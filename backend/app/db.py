"""Підключення до бази даних (SQLAlchemy)."""
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from app.config import settings

engine = create_engine(settings.database_url, pool_pre_ping=True)


def check_database() -> bool:
    """Повертає True, якщо БД відповідає на простий запит."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except SQLAlchemyError:
        return False
