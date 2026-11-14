"""Налаштування Decision Engine: пороги автоматизації для кожного AI-модуля.

Перегляд і попередню оцінку наслідків бачать аналітик і адміністратор, змінювати пороги може лише адміністратор.
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import require_admin, require_analyst_or_admin
from app.models import DetectionThreshold, User
from app.models.enums import DetectionModule
from app.schemas.errors import error_response
from app.schemas.settings import ThresholdIn, ThresholdOut, ZonePreview
from app.services import thresholds as service
from app.services.decision import Thresholds

router = APIRouter(prefix="/settings", tags=["settings"])

NOT_FOUND = {404: error_response("not_found", "Пороги для модуля не задано", "Пороги для модуля не задано")}


@router.get("/thresholds", response_model=list[ThresholdOut])
def list_thresholds(
    db: Session = Depends(get_db), user: User = Depends(require_analyst_or_admin)
) -> list[ThresholdOut]:
    """Поточні пороги Decision Engine для всіх модулів."""
    rows = db.scalars(select(DetectionThreshold).order_by(DetectionThreshold.module))
    return [service.to_out(row) for row in rows]


@router.get("/thresholds/{module}/preview", response_model=ZonePreview, responses=NOT_FOUND)
def preview_thresholds(
    module: DetectionModule,
    low: float | None = Query(None, ge=0, le=1, description="Нижній поріг. Без low і high береться поточний"),
    high: float | None = Query(None, ge=0, le=1, description="Верхній поріг. Без low і high береться поточний"),
    db: Session = Depends(get_db),
    user: User = Depends(require_analyst_or_admin),
) -> ZonePreview:
    """Як збережені оцінки модуля розподілилися б за зонами при цих порогах: скільки було б автоматично,
    скільки пішло б до аналітика. Нічого не змінює. Допомагає обрати пороги до того, як їх зберегти."""
    if (low is None) != (high is None):
        raise HTTPException(status_code=422, detail="Вкажіть обидва пороги (low і high) або жодного")
    if low is None:
        row = service.get_row(db, module)
        if row is None:
            raise HTTPException(status_code=404, detail="Пороги для модуля не задано")
        low, high = row.low_threshold, row.high_threshold
    try:
        thresholds = Thresholds(low, high)
    except ValueError:
        raise HTTPException(status_code=422, detail="Нижній поріг (low) має бути меншим за верхній (high)")
    return service.preview_zones(db, module, thresholds)


@router.put("/thresholds/{module}", response_model=ThresholdOut)
def update_thresholds(
    module: DetectionModule,
    payload: ThresholdIn,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> ThresholdOut:
    """Змінює пороги модуля (лише admin). Діє одразу, без перезапуску: трафік читає пороги при створенні завдання,
    фішинг при кожній перевірці. Уже створені сповіщення не змінюються. Старі й нові значення та причина
    потрапляють у журнал аудиту (`threshold.update`). Якщо значення не змінилися, запис в аудит не створюється."""
    row, _changed = service.update_thresholds(db, admin, module, Thresholds(payload.low, payload.high), payload.comment)
    return service.to_out(row)
