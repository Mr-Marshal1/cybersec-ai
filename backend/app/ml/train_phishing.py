"""Навчання та оцінювання моделей виявлення фішингових URL.

Датасет: PhiUSIIL Phishing URL Dataset (UCI, CC BY 4.0). Береться лише колонка URL і мітка;
ознаки обчислюються з рядка URL (app/ml/phishing.py). У файлі 1 = легітимний, 0 = фішинг.

Запуск (у Docker):
    docker compose run --rm backend python -m app.ml.train_phishing

Швидка перевірка на меншій вибірці:
    docker compose run --rm backend python -m app.ml.train_phishing --sample 20000 --trees 50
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

from app.ml import phishing, reports, traffic
from app.services.decision import Thresholds, routing_metrics

MODEL_TITLES = {
    "forest": "Random Forest (усі ознаки)",
    "forest_host": "Random Forest (лише хост)",
    "logreg": "Логістична регресія",
    "baseline": "Baseline (порогове правило)",
}
THRESHOLDS = {"forest": phishing.FOREST_THRESHOLD, "forest_host": phishing.FOREST_THRESHOLD,
              "logreg": phishing.LOGREG_THRESHOLD, "baseline": phishing.BASELINE_THRESHOLD}
SERVED_KEY = {"full": "forest", "host": "forest_host"}  # яку модель зберігаємо для сервісу
PROTOCOL_TITLES = {"domain": "Домени не перетинаються", "random": "Випадкове розділення"}
PRIMARY_PROTOCOL = "domain"  # основні результати та пороги; «random» наводиться для порівняння


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data", default="/data/raw/PhiUSIIL_Phishing_URL_Dataset.csv", help="CSV із URL і мітками")
    parser.add_argument("--url-column", default=None, help="назва колонки з URL (за замовчуванням url)")
    parser.add_argument("--label-column", default=None, help="назва колонки з міткою (за замовчуванням label)")
    parser.add_argument("--phishing-label", type=int, default=0,
                        help="яке значення мітки у ФАЙЛІ означає фішинг (PhiUSIIL: 0)")
    parser.add_argument("--models-dir", default="/ml/artifacts", help="куди зберегти модель (не комітиться)")
    parser.add_argument("--reports-dir", default="/docs/ml", help="куди зберегти метрики та графіки")
    parser.add_argument("--sample", type=int, default=None, help="обмежити вибірку N рядками (стратифіковано)")
    parser.add_argument("--trees", type=int, default=100, help="кількість дерев у Random Forest")
    parser.add_argument("--served-model", choices=sorted(SERVED_KEY), default="full",
                        help="яку модель зберегти для сервісу: full (усі ознаки) або host (лише ознаки хоста)")
    parser.add_argument("--test-size", type=float, default=0.2)
    parser.add_argument("--seed", type=int, default=phishing.RANDOM_STATE)
    return parser.parse_args(argv)


def run_protocol(protocol: str, df: pd.DataFrame, X: pd.DataFrame, args: argparse.Namespace) -> dict:
    """Розділяє дані, навчає три моделі та оцінює їх на тестовій частині."""
    train_idx, test_idx = phishing.split_indices(df, protocol, args.test_size, args.seed)
    y_train = df[phishing.LABEL_COLUMN].to_numpy()[train_idx]
    y_test = df[phishing.LABEL_COLUMN].to_numpy()[test_idx]
    models = phishing.train_models(X.iloc[train_idx], y_train, n_estimators=args.trees, seed=args.seed)
    scores = {key: phishing.score_model(models, key, X.iloc[test_idx]) for key in MODEL_TITLES}
    results = {key: traffic.evaluate(y_test, scores[key], THRESHOLDS[key]) for key in MODEL_TITLES}
    return {
        "models": models,
        "X_test": X.iloc[test_idx],
        "y_train": y_train,
        "y_test": y_test,
        "scores": scores,
        "results": results,
        "train": phishing.describe_dataset(df.iloc[train_idx]),
        "test": phishing.describe_dataset(df.iloc[test_idx]),
    }


def evaluate_without_path(run: dict) -> dict | None:
    """Якість на тестових URL без шляху й параметрів. У PhiUSIIL лише там є обидва класи, тож це найчесніше порівняння.
    None, якщо в підмножині немає обох класів."""
    mask = phishing.without_path_mask(run["X_test"])
    y = run["y_test"][mask]
    if len(y) == 0 or y.min() == y.max():
        return None
    return {
        "rows": int(mask.sum()),
        "legitimate": int((y == 0).sum()),
        "phishing": int((y == 1).sum()),
        "results": {key: traffic.evaluate(y, run["scores"][key][mask], THRESHOLDS[key]) for key in MODEL_TITLES},
    }


def print_table(title: str, results: dict) -> None:
    print(f"\n{title}")
    print(f"{'Модель':<30}{'Precision':>10}{'Recall':>9}{'F1':>8}{'FPR':>8}{'ROC-AUC':>9}")
    for key, result in results.items():
        print(
            f"{MODEL_TITLES[key]:<30}{result['precision']:>10.3f}{result['recall']:>9.3f}"
            f"{result['f1']:>8.3f}{result['fpr']:>8.3f}{result['roc_auc']:>9.3f}"
        )


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    started = time.time()

    df, cleaning = phishing.load_url_dataset(args.data, args.url_column, args.label_column, args.phishing_label)
    if args.sample and args.sample < len(df):
        df, _ = train_test_split(df, train_size=args.sample, stratify=df[phishing.LABEL_COLUMN], random_state=args.seed)
        df = df.reset_index(drop=True)
    df = phishing.add_domain_column(df)
    print(f"Датасет після очищення: {cleaning}")
    print(f"У навчанні: {phishing.describe_dataset(df)}")

    print("Обчислення ознак URL...")
    X = phishing.features_frame(df[phishing.URL_COLUMN])

    runs = {}
    for protocol in (PRIMARY_PROTOCOL, "random"):
        print(f"Навчання моделей ({PROTOCOL_TITLES[protocol]})...")
        runs[protocol] = run_protocol(protocol, df, X, args)
    primary = runs[PRIMARY_PROTOCOL]

    models = primary["models"]
    recommended = traffic.recommend_thresholds(*phishing.oob_scores(models, primary["y_train"], args.served_model))
    routing = routing_metrics(
        primary["y_test"], primary["scores"][SERVED_KEY[args.served_model]],
        Thresholds(recommended["low"], recommended["high"]),
    )
    importance = phishing.feature_importance(models, variant=args.served_model)
    no_path = evaluate_without_path(primary)

    summary = {
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "dataset": {
            "source": "PhiUSIIL Phishing URL Dataset (Prasad & Chandra, 2024), CC BY 4.0",
            "file": Path(args.data).name,
            "cleaning": cleaning,
            "used": phishing.describe_dataset(df),
            "path_presence": phishing.path_presence(X, df[phishing.LABEL_COLUMN]),
            "host_features": list(phishing.HOST_FEATURES),
            "sampled": bool(args.sample),
            "features_version": phishing.FEATURES_VERSION,
            "features": list(phishing.FEATURE_NAMES),
        },
        "models": MODEL_TITLES,
        "primary_protocol": PRIMARY_PROTOCOL,
        "protocols": {
            name: {
                "title": PROTOCOL_TITLES[name],
                "train": run["train"],
                "test": run["test"],
                "baseline_rule": phishing.baseline_rule(run["models"]),
                "results": run["results"],
            }
            for name, run in runs.items()
        },
        "results": primary["results"],
        "results_without_path": no_path,
        "served_model": args.served_model,
        "baseline_rule": phishing.baseline_rule(models),
        "recommended_thresholds": recommended,
        "routing_on_test": routing,
        "feature_importance": importance,
        "environment": {
            "python": platform.python_version(),
            "scikit_learn": sklearn.__version__,
            "pandas": pd.__version__,
            "numpy": np.__version__,
            "seed": args.seed,
            "trees": args.trees,
            "test_size": args.test_size,
        },
        "training_seconds": round(time.time() - started, 1),
    }

    reports_dir = Path(args.reports_dir)
    reports_dir.mkdir(parents=True, exist_ok=True)
    (reports_dir / "metrics_phishing.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    reports.plot_roc(primary["y_test"], primary["scores"], MODEL_TITLES, reports_dir / "phishing_roc.png")
    reports.plot_confusion(primary["results"], MODEL_TITLES, reports_dir / "phishing_confusion.png",
                           class_names=("Легітимний", "Фішинг"))
    reports.plot_metrics(primary["results"], MODEL_TITLES, reports_dir / "phishing_metrics.png")
    reports.plot_importance(importance, reports_dir / "phishing_importance.png",
                            f"Найважливіші ознаки URL (Random Forest, {args.served_model})")
    reports.plot_protocols(
        {PROTOCOL_TITLES[name]: run["results"]["forest"] for name, run in runs.items()},
        reports_dir / "phishing_protocols.png",
    )

    path = phishing.save_artifact(models, recommended, args.models_dir, variant=args.served_model)

    for name, run in runs.items():
        print_table(f"Результати: {PROTOCOL_TITLES[name]} (тест: {run['test']['rows']} URL)", run["results"])
    presence = summary["dataset"]["path_presence"]
    print(f"\nЧастка URL зі шляхом або параметрами: легітимні {presence['legitimate']:.1%}, фішинг {presence['phishing']:.1%}")
    if no_path:
        print_table(
            f"Лише URL без шляху (тест: {no_path['rows']}; легітимних {no_path['legitimate']}, фішингових {no_path['phishing']})",
            no_path["results"],
        )
    else:
        print("\nУ тесті немає URL без шляху з обома класами: порівняння на підмножині неможливе.")
    print(f"\nПравило baseline: {summary['baseline_rule']}")
    print(f"Рекомендовані пороги (low/high): {recommended['low']} / {recommended['high']} ({recommended['source']})")
    print(
        f"Маршрутизація на тесті: автоматично {routing['automation_rate']:.1%}, людині {routing['manual_intervention_rate']:.1%}, "
        f"пропущено фішингу в автоматичній зоні {routing['missed_attack_rate']:.1%}"
    )
    print(f"Збережено модель «{args.served_model}»: {path} ({path.stat().st_size / 1_048_576:.1f} МБ)")
    print(f"Звіти: {reports_dir}  |  час: {summary['training_seconds']} с")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
