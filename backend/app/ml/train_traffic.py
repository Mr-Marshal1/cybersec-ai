"""Навчання та оцінювання моделей виявлення аномалій у трафіку.

Запуск (у Docker):
    docker compose run --rm backend python -m app.ml.train_traffic

Швидка перевірка на меншій вибірці:
    docker compose run --rm backend python -m app.ml.train_traffic --sample 20000 --trees 50
"""
from __future__ import annotations

import argparse
import json
import platform
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import sklearn
from sklearn.model_selection import train_test_split

from app.ml import reports, traffic

MODEL_TITLES = {
    "random_forest": "Random Forest (з учителем)",
    "isolation_forest": "Isolation Forest (без учителя)",
    "baseline_rule": "Baseline (порогове правило)",
}


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--train", default="/data/raw/UNSW_NB15_training-set.csv", help="навчальний CSV")
    parser.add_argument("--test", default="/data/raw/UNSW_NB15_testing-set.csv", help="тестовий CSV")
    parser.add_argument("--models-dir", default="/ml/artifacts", help="куди зберегти моделі (не комітяться)")
    parser.add_argument("--reports-dir", default="/docs/ml", help="куди зберегти метрики та графіки")
    parser.add_argument("--sample", type=int, default=None, help="обмежити навчальну вибірку N рядками")
    parser.add_argument("--trees", type=int, default=150, help="кількість дерев у Random Forest")
    parser.add_argument("--seed", type=int, default=traffic.RANDOM_STATE)
    return parser.parse_args(argv)


def subsample(df: pd.DataFrame, n: int | None, seed: int) -> pd.DataFrame:
    """Стратифікована підвибірка (зберігає частку атак)."""
    if n is None or n >= len(df):
        return df
    sample, _ = train_test_split(df, train_size=n, stratify=df[traffic.LABEL_COLUMN], random_state=seed)
    return sample


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    started = time.time()

    train_df = traffic.load_dataset(args.train)
    test_df = traffic.load_dataset(args.test)
    if args.sample:
        train_df = subsample(train_df, args.sample, args.seed)
        test_df = subsample(test_df, max(args.sample // 2, 1000), args.seed)

    X_train, y_train, _ = traffic.split_features(train_df)
    X_test, y_test, test_categories = traffic.split_features(test_df)
    missing = set(X_train.columns) - set(X_test.columns)
    if missing:
        raise SystemExit(f"У тестовому файлі немає колонок: {sorted(missing)}")

    print(f"Навчальна вибірка: {traffic.describe_dataset(train_df)}")
    print(f"Тестова вибірка:   {traffic.describe_dataset(test_df)}")
    print("Навчання моделей...")
    models = traffic.train_models(X_train, y_train, n_estimators=args.trees, seed=args.seed)

    scores = {
        "random_forest": traffic.score_forest(models, X_test),
        "isolation_forest": traffic.score_iforest(models, X_test),
        "baseline_rule": traffic.score_baseline(models, X_test),
    }
    thresholds = {
        "random_forest": traffic.FOREST_THRESHOLD,
        "isolation_forest": traffic.IFOREST_ALERT_THRESHOLD,
        "baseline_rule": traffic.BASELINE_THRESHOLD,
    }
    results = {name: traffic.evaluate(y_test, scores[name], thresholds[name]) for name in scores}

    recommended = traffic.recommend_thresholds(*traffic.oob_scores(models, y_train))
    importance = traffic.feature_importance(models)

    summary = {
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "dataset": {
            "train": traffic.describe_dataset(train_df),
            "test": traffic.describe_dataset(test_df),
            "features": models["feature_columns"],
            "sampled": bool(args.sample),
        },
        "models": {key: MODEL_TITLES[key] for key in MODEL_TITLES},
        "baseline_rule": traffic.baseline_rule(models),
        "results": results,
        "recommended_thresholds": recommended,
        "feature_importance": importance,
        "environment": {
            "python": platform.python_version(),
            "scikit_learn": sklearn.__version__,
            "pandas": pd.__version__,
            "numpy": np.__version__,
            "seed": args.seed,
            "trees": args.trees,
        },
        "training_seconds": round(time.time() - started, 1),
    }
    if test_categories is not None:
        summary["recall_by_attack_category"] = {
            key: traffic.per_category_recall(test_categories, y_test, scores[key], thresholds[key])
            for key in ("random_forest", "isolation_forest")
        }

    reports_dir = Path(args.reports_dir)
    reports_dir.mkdir(parents=True, exist_ok=True)
    (reports_dir / "metrics_traffic.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    reports.plot_roc(y_test, scores, MODEL_TITLES, reports_dir / "traffic_roc.png")
    reports.plot_confusion(results, MODEL_TITLES, reports_dir / "traffic_confusion.png")
    reports.plot_metrics(results, MODEL_TITLES, reports_dir / "traffic_metrics.png")
    reports.plot_importance(importance, reports_dir / "traffic_importance.png")

    paths = traffic.save_artifacts(models, recommended, args.models_dir)

    print()
    print(f"{'Модель':<34}{'Precision':>10}{'Recall':>9}{'F1':>8}{'FPR':>8}{'ROC-AUC':>9}")
    for key, result in results.items():
        print(
            f"{MODEL_TITLES[key]:<34}{result['precision']:>10.3f}{result['recall']:>9.3f}"
            f"{result['f1']:>8.3f}{result['fpr']:>8.3f}{result['roc_auc']:>9.3f}"
        )
    print(f"\nПравило baseline: {summary['baseline_rule']}")
    print(f"Рекомендовані пороги (low/high): {recommended['low']} / {recommended['high']} ({recommended['source']})")
    for name, path in paths.items():
        print(f"Модель збережено: {path} ({path.stat().st_size / 1_048_576:.1f} МБ)")
    print(f"Звіти: {reports_dir}  |  час: {summary['training_seconds']} с")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
