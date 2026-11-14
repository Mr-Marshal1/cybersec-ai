"""Сповіщення: черга, деталі, рішення аналітика (Human-in-the-loop) і закриття."""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import require_analyst_or_admin
from app.models import Alert, PhishingCheck, TrafficFlow, User
from app.schemas.alerts import AlertDetail, AlertOut, AlertPage, DecisionIn, ResolveIn
from app.schemas.errors import error_response
from app.services import review
from app.services.phishing_scoring import excerpt
from app.services.workflow import InvalidTransition

router = APIRouter(prefix="/alerts", tags=["alerts"])

NOT_FOUND = {404: error_response("not_found", "Сповіщення не знайдено", "Сповіщення не знайдено")}
CONFLICT = {
    409: error_response(
        "conflict",
        "Сповіщення не очікує рішення (поточний стан: confirmed)",
        "Сповіщення в стані, з якого такий перехід неможливий",
    )
}


def _get_or_404(db: Session, alert_id: int) -> Alert:
    alert = db.get(Alert, alert_id)
    if alert is None:
        raise HTTPException(status_code=404, detail="Сповіщення не знайдено")
    return alert


def _detail(db: Session, alert: Alert) -> AlertDetail:
    detail = AlertDetail.model_validate(alert)
    flow = db.get(TrafficFlow, alert.source_flow_id) if alert.source_flow_id else None
    if flow is not None:
        detail.features = flow.features
        detail.src_ip, detail.dst_ip, detail.protocol = flow.src_ip, flow.dst_ip, flow.protocol
    check = db.get(PhishingCheck, alert.source_check_id) if alert.source_check_id else None
    if check is not None:
        detail.url, detail.email_excerpt, detail.check_details = check.url, excerpt(check.email_text), check.details
    return detail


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


@router.get("/{alert_id}", response_model=AlertDetail, responses=NOT_FOUND)
def get_alert(alert_id: int, db: Session = Depends(get_db), user: User = Depends(require_analyst_or_admin)) -> AlertDetail:
    return _detail(db, _get_or_404(db, alert_id))


@router.post("/{alert_id}/decision", response_model=AlertDetail, responses={**NOT_FOUND, **CONFLICT})
def decide_alert(
    alert_id: int,
    payload: DecisionIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_analyst_or_admin),
) -> AlertDetail:
    """Рішення аналітика: `confirmed` (атаку підтверджено) або `false_positive` (хибне спрацювання).

    Сповіщення має бути в стані `needs_review`; рішення ухвалюється один раз.
    Для критичних сповіщень (`requires_approval`) коментар обов'язковий: AI лише рекомендує дію,
    а дозвіл на неї дає людина. Рішення записується в журнал аудиту.
    """
    alert = _get_or_404(db, alert_id)
    try:
        review.decide_alert(db, alert, user, payload.decision, payload.comment)
    except review.CommentRequired as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except InvalidTransition as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return _detail(db, alert)


@router.post("/{alert_id}/resolve", response_model=AlertDetail, responses={**NOT_FOUND, **CONFLICT})
def resolve_alert(
    alert_id: int,
    payload: ResolveIn | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_analyst_or_admin),
) -> AlertDetail:
    """Закриття сповіщення після реагування: `confirmed` або `false_positive` → `resolved`."""
    alert = _get_or_404(db, alert_id)
    try:
        review.resolve_alert(db, alert, user, payload.comment if payload else None)
    except InvalidTransition as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return _detail(db, alert)
