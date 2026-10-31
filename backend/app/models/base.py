"""Базовий клас моделей, угода про імена обмежень та допоміжні типи."""
from enum import StrEnum

from sqlalchemy import JSON, CheckConstraint, MetaData
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase

# Передбачувані імена індексів і обмежень потрібні, щоб міграції Alembic були стабільними
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


# JSONB у PostgreSQL (з індексацією), звичайний JSON в інших СУБД (наприклад, SQLite у тестах)
JsonType = JSON().with_variant(JSONB(), "postgresql")


def enum_check(column: str, enum_cls: type[StrEnum], name: str) -> CheckConstraint:
    """CHECK-обмеження: значення стовпця має належати переліченню."""
    values = ", ".join(f"'{member.value}'" for member in enum_cls)
    return CheckConstraint(f"{column} IN ({values})", name=name)


def score_check(column: str, name: str) -> CheckConstraint:
    """CHECK-обмеження: оцінка моделі лежить у проміжку [0, 1] (або NULL)."""
    return CheckConstraint(f"{column} IS NULL OR ({column} >= 0 AND {column} <= 1)", name=name)
