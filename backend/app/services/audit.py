"""Запис подій у журнал аудиту. Фіксацію транзакції (commit) виконує викликач."""
from sqlalchemy.orm import Session

from app.models import AuditLog


def log_event(
    db: Session,
    actor_id: int | None,
    action: str,
    entity_type: str,
    entity_id: int | None = None,
    details: dict | None = None,
) -> None:
    """actor_id = None означає дію системи або невідомого користувача (наприклад, невдалий вхід)."""
    db.add(
        AuditLog(
            actor_id=actor_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            details=details,
        )
    )
