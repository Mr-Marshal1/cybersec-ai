"""Перевірка підозрюваних URL і листів на фішинг.

Доступно будь-якому авторизованому користувачу: працівник надсилає підозріле посилання й одразу бачить вердикт,
а сповіщення для підозрілих випадків потрапляють у спільну чергу аналітика (GET /alerts) разом із трафіком.
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user
from app.models import PhishingCheck, User
from app.models.enums import PhishingVerdict, UserRole
from app.schemas.errors import error_response
from app.schemas.phishing import PhishingCheckIn, PhishingCheckOut, PhishingCheckPage
from app.services.inference import LoadedModel, get_phishing_model
from app.services.phishing_checks import alert_ids_for, check_out, get_phishing_thresholds, run_check

router = APIRouter(prefix="/phishing", tags=["phishing"])

STAFF_ROLES = {UserRole.ANALYST.value, UserRole.ADMIN.value}

NOT_FOUND = {404: error_response("not_found", "Перевірку не знайдено", "Перевірку не знайдено")}
MODEL_UNAVAILABLE = {
    503: error_response(
        "service_unavailable",
        "Модель виявлення фішингу не зареєстровано. Адміністратор має виконати: python -m app.ml.register_phishing_model",
        "Модель не зареєстровано або її файл недоступний",
    )
}


@router.post("/checks", response_model=PhishingCheckOut, status_code=201, responses=MODEL_UNAVAILABLE)
def create_check(
    payload: PhishingCheckIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    model: LoadedModel = Depends(get_phishing_model),
) -> PhishingCheckOut:
    """Перевіряє посилання (`url`) або текст листа (`email_text`) і повертає вердикт із поясненням.

    Оцінка = модель + правила; за порогами Decision Engine вердикт такий: `legitimate` (автоматично, сповіщення немає),
    `suspicious` (сповіщення в черзі аналітика) або `phishing` (критичне сповіщення: блокування лише після підтвердження
    людиною). Сторінку за посиланням система не відкриває.
    """
    thresholds = get_phishing_thresholds(db, model.artifact)
    check, alert_id = run_check(
        db, user, model, thresholds, url=payload.url, email_text=payload.email_text
    )
    return check_out(check, alert_id)


@router.get("/checks", response_model=PhishingCheckPage)
def list_checks(
    verdict: PhishingVerdict | None = Query(None, description="Фільтр за вердиктом"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> PhishingCheckPage:
    """Історія перевірок: користувач бачить свої, аналітик і адміністратор — усі. Спершу найновіші."""
    conditions = []
    if verdict:
        conditions.append(PhishingCheck.verdict == verdict.value)
    if user.role not in STAFF_ROLES:
        conditions.append(PhishingCheck.created_by == user.id)

    total = db.scalar(select(func.count()).select_from(PhishingCheck).where(*conditions)) or 0
    checks = list(
        db.scalars(
            select(PhishingCheck).where(*conditions).order_by(PhishingCheck.id.desc()).limit(limit).offset(offset)
        )
    )
    alerts = alert_ids_for(db, [check.id for check in checks])
    return PhishingCheckPage(total=total, items=[check_out(check, alerts.get(check.id)) for check in checks])


@router.get("/checks/{check_id}", response_model=PhishingCheckOut, responses=NOT_FOUND)
def get_check(check_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> PhishingCheckOut:
    """Одна перевірка. Чужу перевірку звичайний користувач не бачить (відповідь 404, як і для неіснуючої)."""
    check = db.get(PhishingCheck, check_id)
    if check is None or (user.role not in STAFF_ROLES and check.created_by != user.id):
        raise HTTPException(status_code=404, detail="Перевірку не знайдено")
    return check_out(check, alert_ids_for(db, [check.id]).get(check.id))
