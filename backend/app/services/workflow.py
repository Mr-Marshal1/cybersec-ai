"""Скінченний автомат сповіщення (process instance зі станом), схема з Кроку 1 і лекції про Workflow.

    new → scored → auto_logged                          (автоматичне завершення, людина не потрібна)
                 → needs_review → confirmed      → resolved
                                → false_positive → resolved

Допустимі переходи описані в одному місці (TRANSITIONS), тому правило «вже оброблене сповіщення
не можна обробити вдруге» діє однаково для всіх ендпоінтів і легко перевіряється тестами.
Модуль не залежить від БД.
"""
from __future__ import annotations

from app.models.enums import AlertStatus, DecisionType

TRANSITIONS: dict[AlertStatus, frozenset[AlertStatus]] = {
    AlertStatus.NEW: frozenset({AlertStatus.SCORED}),
    AlertStatus.SCORED: frozenset({AlertStatus.AUTO_LOGGED, AlertStatus.NEEDS_REVIEW}),
    AlertStatus.AUTO_LOGGED: frozenset(),  # кінцевий стан
    AlertStatus.NEEDS_REVIEW: frozenset({AlertStatus.CONFIRMED, AlertStatus.FALSE_POSITIVE}),
    AlertStatus.CONFIRMED: frozenset({AlertStatus.RESOLVED}),
    AlertStatus.FALSE_POSITIVE: frozenset({AlertStatus.RESOLVED}),
    AlertStatus.RESOLVED: frozenset(),  # кінцевий стан
}

# Рішення аналітика однозначно визначає наступний стан
STATUS_FOR_DECISION: dict[DecisionType, AlertStatus] = {
    DecisionType.CONFIRMED: AlertStatus.CONFIRMED,
    DecisionType.FALSE_POSITIVE: AlertStatus.FALSE_POSITIVE,
}


class InvalidTransition(Exception):
    """Перехід між станами сповіщення неможливий за схемою."""


def _as_status(value: str | AlertStatus) -> AlertStatus:
    try:
        return AlertStatus(value)
    except ValueError as exc:
        raise InvalidTransition(f"Невідомий стан сповіщення: {value}") from exc


def can_transition(current: str | AlertStatus, target: str | AlertStatus) -> bool:
    try:
        return _as_status(target) in TRANSITIONS[_as_status(current)]
    except InvalidTransition:
        return False


def _name(value: str | AlertStatus) -> str:
    return value.value if isinstance(value, AlertStatus) else str(value)


def ensure_transition(current: str | AlertStatus, target: str | AlertStatus) -> None:
    if not can_transition(current, target):
        raise InvalidTransition(f"Перехід зі стану «{_name(current)}» у «{_name(target)}» неможливий")


def is_terminal(status: str | AlertStatus) -> bool:
    return not TRANSITIONS[_as_status(status)]
