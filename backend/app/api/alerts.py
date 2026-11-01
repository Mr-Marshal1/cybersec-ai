"""Перегляд сповіщень (лише читання; рішення аналітика додається на наступному кроці)."""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import require_analyst_or_admin
from app.models import Alert, TrafficFlow, User
from app.schemas.alerts import AlertDetail, AlertOut, AlertPage

router = APIRouter(prefix="/alerts", tags=["alerts"])


@router.get("", response_model=AlertPage)
def list_alerts(
    alert_status: str | None = Query(None, alias="status"),
    module: str | None = None,
    severity: str | None = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(require_analyst_or_admin),
) -> AlertPage:
    """Черга сповіщень: спершу найвища оцінка моделі."""
    conditions = []
    if alert_status:
        conditions.append(Alert.status == alert_status)
    if module:
        conditions.append(Alert.module == module)
    if severity:
        conditions.append(Alert.severity == severity)

    total = db.scalar(select(func.count()).select_from(Alert).where(*conditions)) or 0
    alerts = db.scalars(
        select(Alert).where(*conditions).order_by(Alert.score.desc(), Alert.id).limit(limit).offset(offset)
    )
    return AlertPage(total=total, items=[AlertOut.model_validate(alert) for alert in alerts])


@router.get("/{alert_id}", response_model=AlertDetail)
def get_alert(alert_id: int, db: Session = Depends(get_db), user: User = Depends(require_analyst_or_admin)) -> AlertDetail:
    alert = db.get(Alert, alert_id)
    if alert is None:
        raise HTTPException(status_code=404, detail="Сповіщення не знайдено")
    detail = AlertDetail.model_validate(alert)
    flow = db.get(TrafficFlow, alert.source_flow_id) if alert.source_flow_id else None
    if flow is not None:
        detail.features = flow.features
        detail.src_ip, detail.dst_ip, detail.protocol = flow.src_ip, flow.dst_ip, flow.protocol
    return detail
