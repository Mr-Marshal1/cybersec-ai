"""Реєстрація навченої моделі фішингу в БД і встановлення рекомендованих порогів.

Запуск (у Docker), після навчання моделі (python -m app.ml.train_phishing ...):
    docker compose run --rm backend python -m app.ml.register_phishing_model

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
from app.ml import phishing
from app.models import DetectionThreshold, MLModel
from app.models.enums import DetectionModule
from app.services.audit import log_event
from app.services.decision import Thresholds

MODEL_NAME = "phishing_random_forest"
SERVED_KEY = {"full": "forest", "host": "forest_host"}  # той самий відбір, що й у train_phishing


def register(db: Session, artifact_path: Path, metrics_path: Path | None = None) -> dict:
    """Реєструє модель як активну для модуля phishing і оновлює пороги Decision Engine."""
    artifact = phishing.load_artifact(artifact_path)
    variant = artifact.get("variant", "full")

    metrics = None
    version = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    if metrics_path is not None and Path(metrics_path).exists():
        summary = json.loads(Path(metrics_path).read_text(encoding="utf-8"))
        key = SERVED_KEY.get(variant, "forest")
        dataset = summary.get("dataset", {})
        no_path = summary.get("results_without_path") or {}
        metrics = {
            "variant": variant,
            "protocol": summary.get("primary_protocol"),
            "results": summary.get("results", {}).get(key),
            "results_without_path": (no_path.get("results") or {}).get(key),
            "hybrid": summary.get("hybrid"),
            "dataset": {name: dataset.get(name) for name in ("source", "cleaning", "used", "path_presence")},
        }
        if summary.get("created_at"):
            version = re.sub(r"\D", "", summary["created_at"])[:14]

    model = db.scalar(select(MLModel).where(MLModel.name == MODEL_NAME, MLModel.version == version))
    if model is None:
        model = MLModel(module=DetectionModule.PHISHING.value, name=MODEL_NAME, version=version,
                        algorithm=f"RandomForestClassifier ({variant}) + правила")
        db.add(model)
    model.metrics = metrics
    model.artifact_path = str(artifact_path)
    db.flush()

    for other in db.scalars(
        select(MLModel).where(MLModel.module == DetectionModule.PHISHING.value, MLModel.id != model.id)
    ):
        other.is_active = False
    model.is_active = True

    recommended = artifact.get("recommended_thresholds") or {}
    thresholds = Thresholds(recommended.get("low", 0.3), recommended.get("high", 0.7))
    row = db.scalar(select(DetectionThreshold).where(DetectionThreshold.module == DetectionModule.PHISHING.value))
    if row is None:
        row = DetectionThreshold(module=DetectionModule.PHISHING.value, low_threshold=thresholds.low,
                                 high_threshold=thresholds.high)
        db.add(row)
    else:
        row.low_threshold, row.high_threshold = thresholds.low, thresholds.high

    log_event(db, None, "model.register", "ml_model", model.id,
              {"module": "phishing", "variant": variant, "version": version,
               "low": thresholds.low, "high": thresholds.high})
    db.commit()
    return {"model_id": model.id, "version": version, "variant": variant,
            "low": thresholds.low, "high": thresholds.high}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--artifact", default="/ml/artifacts/phishing_random_forest.joblib")
    parser.add_argument("--metrics", default="/docs/ml/metrics_phishing.json")
    args = parser.parse_args(argv)
    with SessionLocal() as db:
        result = register(db, Path(args.artifact), Path(args.metrics))
    print(f"Модель зареєстровано: id={result['model_id']}, версія {result['version']}, варіант «{result['variant']}»; "
          f"пороги phishing: low={result['low']}, high={result['high']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
