"""Перегляд журналу аудиту. Лише для адміністратора: у деталях можуть бути email і технічні подробиці."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import require_admin
from app.models import AuditLog, User
from app.schemas.audit import AuditEntry, AuditPage

router = APIRouter(prefix="/audit-log", tags=["audit"])


@router.get("", response_model=AuditPage)
def list_audit_log(
    action: str | None = Query(None, description="Точна назва дії, наприклад alert.decision"),
    entity_type: str | None = Query(None, description="Тип сутності: alert, user, traffic_batch"),
    entity_id: int | None = None,
    actor_id: int | None = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> AuditPage:
    """Хто, що і коли зробив. Спершу найновіші записи."""
    conditions = []
    if action:
        conditions.append(AuditLog.action == action)
    if entity_type:
        conditions.append(AuditLog.entity_type == entity_type)
    if entity_id is not None:
        conditions.append(AuditLog.entity_id == entity_id)
    if actor_id is not None:
        conditions.append(AuditLog.actor_id == actor_id)

    total = db.scalar(select(func.count()).select_from(AuditLog).where(*conditions)) or 0
    rows = db.execute(
        select(AuditLog, User.email)
        .outerjoin(User, User.id == AuditLog.actor_id)
        .where(*conditions)
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .limit(limit)
        .offset(offset)
    )
    items = [
        AuditEntry(
            id=log.id,
            actor_id=log.actor_id,
            actor_email=email,
            action=log.action,
            entity_type=log.entity_type,
            entity_id=log.entity_id,
            details=log.details,
            created_at=log.created_at,
        )
        for log, email in rows
    ]
    return AuditPage(total=total, items=items)
