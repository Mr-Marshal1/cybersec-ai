"""Завантаження активних моделей: виявлення аномалій у трафіку та виявлення фішингу.

Увага: файли моделей — це pickle/joblib, їх можна завантажувати лише з довірених джерел.
Шлях до моделі береться з таблиці ml_models, яку заповнює адміністратор командою реєстрації.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from fastapi import Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.ml import phishing, traffic
from app.models import MLModel
from app.models.enums import DetectionModule


@dataclass(frozen=True)
class LoadedModel:
    model_id: int
    artifact: dict


_CACHE: dict[str, tuple[float, dict]] = {}  # шлях → (час зміни файлу, модель)


def _load_cached(path: str, loader=traffic.load_artifact) -> dict:
    modified = Path(path).stat().st_mtime
    cached = _CACHE.get(path)
    if cached and cached[0] == modified:
        return cached[1]
    artifact = loader(path)
    _CACHE[path] = (modified, artifact)
    return artifact


def get_traffic_model(db: Session = Depends(get_db)) -> LoadedModel:
    """Залежність FastAPI: активна модель трафіку або 503, якщо її не зареєстровано."""
    row = db.scalar(
        select(MLModel)
        .where(MLModel.module == DetectionModule.TRAFFIC.value, MLModel.is_active.is_(True))
        .order_by(MLModel.id.desc())
    )
    if row is None or not row.artifact_path:
        raise HTTPException(
            status_code=503,
            detail="Модель виявлення аномалій не зареєстровано. Адміністратор має виконати: python -m app.ml.register_traffic_model",
        )
    try:
        return LoadedModel(row.id, _load_cached(row.artifact_path))
    except OSError:
        raise HTTPException(status_code=503, detail="Файл моделі недоступний. Повторіть навчання або реєстрацію моделі.")


def get_phishing_model(db: Session = Depends(get_db)) -> LoadedModel:
    """Залежність FastAPI: активна модель виявлення фішингу або 503, якщо її не зареєстровано."""
    row = db.scalar(
        select(MLModel)
        .where(MLModel.module == DetectionModule.PHISHING.value, MLModel.is_active.is_(True))
        .order_by(MLModel.id.desc())
    )
    if row is None or not row.artifact_path:
        raise HTTPException(
            status_code=503,
            detail="Модель виявлення фішингу не зареєстровано. Адміністратор має виконати: python -m app.ml.register_phishing_model",
        )
    try:
        return LoadedModel(row.id, _load_cached(row.artifact_path, phishing.load_artifact))
    except OSError:
        raise HTTPException(status_code=503, detail="Файл моделі недоступний. Повторіть навчання або реєстрацію моделі.")
    except ValueError:
        raise HTTPException(status_code=503, detail="Модель несумісна з поточною версією коду. Повторіть навчання та реєстрацію.")
