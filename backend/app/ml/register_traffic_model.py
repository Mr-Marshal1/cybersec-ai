"""Реєстрація навченої моделі трафіку в БД і встановлення рекомендованих порогів.

Запуск (у Docker), після навчання моделі:
    docker compose run --rm backend python -m app.ml.register_traffic_model

Команда ідемпотентна: повторний запуск з тими самими файлами нічого не дублює.
"""
from __future__ import annotations

import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.ml import traffic
from app.models import DetectionThreshold, MLModel
from app.models.enums import DetectionModule
from app.services.audit import log_event
from app.services.decision import Thresholds

MODEL_NAME = "traffic_random_forest"


def register(db: Session, artifact_path: Path, metrics_path: Path | None = None) -> dict:
    """Реєструє модель як активну для модуля traffic і оновлює пороги Decision Engine."""
    artifact = traffic.load_artifact(artifact_path)
    if artifact.get("kind") != "traffic_random_forest":
        raise ValueError(f"Очікувалась модель traffic_random_forest, отримано: {artifact.get('kind')}")

    metrics = None
    version = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    if metrics_path is not None and Path(metrics_path).exists():
        summary = json.loads(Path(metrics_path).read_text(encoding="utf-8"))
        metrics = {"results": summary.get("results", {}).get("random_forest"), "dataset": summary.get("dataset", {})}
        if summary.get("created_at"):
            version = re.sub(r"\D", "", summary["created_at"])[:14]

    model = db.scalar(select(MLModel).where(MLModel.name == MODEL_NAME, MLModel.version == version))
    if model is None:
        model = MLModel(module=DetectionModule.TRAFFIC.value, name=MODEL_NAME, version=version,
                        algorithm="RandomForestClassifier")
        db.add(model)
    model.metrics = metrics
    model.artifact_path = str(artifact_path)
    db.flush()

    for other in db.scalars(select(MLModel).where(MLModel.module == DetectionModule.TRAFFIC.value, MLModel.id != model.id)):
        other.is_active = False
    model.is_active = True

    recommended = artifact.get("recommended_thresholds") or {}
    thresholds = Thresholds(recommended.get("low", traffic.DEFAULT_LOW), recommended.get("high", traffic.DEFAULT_HIGH))
    row = db.scalar(select(DetectionThreshold).where(DetectionThreshold.module == DetectionModule.TRAFFIC.value))
    if row is None:
        row = DetectionThreshold(module=DetectionModule.TRAFFIC.value, low_threshold=thresholds.low,
                                 high_threshold=thresholds.high)
        db.add(row)
    else:
        row.low_threshold, row.high_threshold = thresholds.low, thresholds.high

    log_event(db, None, "model.register", "ml_model", model.id,
              {"version": version, "low": thresholds.low, "high": thresholds.high})
    db.commit()
    return {"model_id": model.id, "version": version, "low": thresholds.low, "high": thresholds.high}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--artifact", default="/ml/artifacts/traffic_random_forest.joblib")
    parser.add_argument("--metrics", default="/docs/ml/metrics_traffic.json")
    args = parser.parse_args(argv)
    with SessionLocal() as db:
        result = register(db, Path(args.artifact), Path(args.metrics))
    print(f"Модель зареєстровано: id={result['model_id']}, версія {result['version']}; "
          f"пороги traffic: low={result['low']}, high={result['high']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
