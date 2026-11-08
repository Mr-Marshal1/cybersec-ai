"""Дії людини над сповіщенням: рішення аналітика та закриття (Human-in-the-loop).

Принцип з лекції «Інтелектуальна автоматизація»: AI рекомендує, але критичну дію дозволяє людина.
Тому для критичних сповіщень (requires_approval) коментар із обґрунтуванням обов'язковий,
а кожне рішення потрапляє у журнал аудиту разом зі станом «до».

Фіксацію транзакції виконує цей модуль (рішення й запис в аудит зберігаються разом або не зберігаються взагалі).
"""
from __future__ import annotations

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Alert, AlertDecision, User
from app.models.enums import AlertStatus, DecisionType
from app.services.audit import log_event
from app.services.workflow import STATUS_FOR_DECISION, InvalidTransition, can_transition


class CommentRequired(Exception):
    """Для цього сповіщення потрібне письмове обґрунтування рішення."""


def decide_alert(db: Session, alert: Alert, analyst: User, decision: DecisionType, comment: str | None) -> Alert:
    """Рішення аналітика: підтвердити (confirmed) або відхилити як хибне спрацювання (false_positive).
    Можливе лише для сповіщення в стані needs_review, і лише один раз."""
    target = STATUS_FOR_DECISION[decision]
    if not can_transition(alert.status, target):
        raise InvalidTransition(f"Сповіщення не очікує рішення (поточний стан: {alert.status})")
    if alert.requires_approval and not comment:
        raise CommentRequired("Для критичного сповіщення потрібен коментар із обґрунтуванням рішення")

    previous = alert.status
    alert.status = target.value
    alert.decision = AlertDecision(analyst_id=analyst.id, decision=decision.value, comment=comment)
    try:
        db.flush()
        log_event(
            db,
            analyst.id,
            "alert.decision",
            "alert",
            alert.id,
            {
                "decision": decision.value,
                "previous_status": previous,
                "severity": alert.severity,
                "score": round(alert.score, 4),
                "requires_approval": alert.requires_approval,
                "has_comment": comment is not None,
            },
        )
        db.commit()
    except IntegrityError:
        # Інший аналітик устиг ухвалити рішення раніше (унікальність alert_decisions.alert_id)
        db.rollback()
        raise InvalidTransition("Щодо цього сповіщення вже ухвалено рішення")
    db.refresh(alert)
    return alert


def resolve_alert(db: Session, alert: Alert, actor: User, comment: str | None) -> Alert:
    """Закриття сповіщення після реагування (confirmed або false_positive → resolved)."""
    if not can_transition(alert.status, AlertStatus.RESOLVED):
        raise InvalidTransition(
            "Закрити можна лише сповіщення зі станом confirmed або false_positive "
            f"(поточний стан: {alert.status})"
        )
    previous = alert.status
    alert.status = AlertStatus.RESOLVED.value
    log_event(db, actor.id, "alert.resolve", "alert", alert.id, {"previous_status": previous, "comment": comment})
    db.commit()
    db.refresh(alert)
    return alert
