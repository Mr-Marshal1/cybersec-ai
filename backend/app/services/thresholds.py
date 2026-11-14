"""Пороги Decision Engine: перегляд, зміна адміністратором і оцінка наслідків зміни.

Нові пороги діють одразу: трафік читає їх з БД при створенні завдання, фішинг при кожній перевірці.
Сповіщення, що вже створені, не перераховуються: вони зберігають рішення, яке було ухвалене на момент оцінки.
"""
from __future__ import annotations

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.models import DetectionThreshold, PhishingCheck, TrafficFlow, User
from app.models.enums import DetectionModule
from app.schemas.settings import ThresholdOut, ZonePreview
from app.services.audit import log_event
from app.services.decision import Thresholds
from app.services.metrics import ratio


def get_row(db: Session, module: DetectionModule) -> DetectionThreshold | None:
    return db.scalar(select(DetectionThreshold).where(DetectionThreshold.module == module.value))


def to_out(row: DetectionThreshold) -> ThresholdOut:
    return ThresholdOut(module=row.module, low=row.low_threshold, high=row.high_threshold,
                        updated_by=row.updated_by, updated_at=row.updated_at)


def update_thresholds(
    db: Session, admin: User, module: DetectionModule, thresholds: Thresholds, comment: str | None
) -> tuple[DetectionThreshold, bool]:
    """Зберігає нові пороги й пише в аудит старі та нові значення. Повертає рядок і ознаку «щось змінилось».
    Якщо значення ті самі, нічого не змінюється й в аудит не пишеться."""
    row = get_row(db, module)
    previous = None if row is None else {"low": row.low_threshold, "high": row.high_threshold}
    new = {"low": thresholds.low, "high": thresholds.high}
    if row is not None and previous == new:
        return row, False

    if row is None:
        row = DetectionThreshold(module=module.value, low_threshold=thresholds.low, high_threshold=thresholds.high)
        db.add(row)
    else:
        row.low_threshold, row.high_threshold = thresholds.low, thresholds.high
    row.updated_by = admin.id
    db.flush()
    log_event(db, admin.id, "threshold.update", "detection_threshold", row.id,
              {"module": module.value, "previous": previous, "new": new, "comment": comment})
    db.commit()
    db.refresh(row)
    return row, True


def preview_from_counts(module: DetectionModule, thresholds: Thresholds, scored: int, auto: int, critical: int) -> ZonePreview:
    """Підсумок за зонами з трьох підрахованих чисел (чиста логіка)."""
    review = scored - auto - critical
    return ZonePreview(
        module=module.value, low=thresholds.low, high=thresholds.high, scored=scored,
        auto=auto, review=review, critical=critical,
        automation_rate=ratio(auto, scored), manual_intervention_rate=ratio(review + critical, scored),
    )


def preview_zones(db: Session, module: DetectionModule, thresholds: Thresholds) -> ZonePreview:
    """Розподіл усіх збережених оцінок модуля за зонами при заданих порогах.
    Зони ті самі, що в Decision Engine: < low — auto, від high — critical, між ними — review. Підрахунок робить СУБД."""
    column = TrafficFlow.anomaly_score if module == DetectionModule.TRAFFIC else PhishingCheck.phishing_score
    scored, auto, critical = db.execute(
        select(
            func.count(column),
            func.coalesce(func.sum(case((column < thresholds.low, 1), else_=0)), 0),
            func.coalesce(func.sum(case((column >= thresholds.high, 1), else_=0)), 0),
        )
    ).one()
    return preview_from_counts(module, thresholds, int(scored), int(auto), int(critical))
