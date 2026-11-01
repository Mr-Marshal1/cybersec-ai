"""Оцінка роботи Decision Engine на тестовій вибірці: automation rate, manual intervention rate,
частка пропущених атак та сітка порогів.

Запуск (у Docker):
    docker compose run --rm backend python -m app.ml.evaluate_routing
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from app.ml import reports, traffic
from app.services.decision import Thresholds, routing_metrics, sweep

INITIAL_SEED_THRESHOLDS = Thresholds(0.5, 0.8)  # стартові значення з Кроку 5 (до навчання моделі)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model", default="/ml/artifacts/traffic_random_forest.joblib")
    parser.add_argument("--test", default="/data/raw/UNSW_NB15_testing-set.csv")
    parser.add_argument("--reports-dir", default="/docs/ml")
    parser.add_argument("--low", type=float, default=None, help="нижній поріг (за замовчуванням — рекомендований)")
    parser.add_argument("--high", type=float, default=None, help="верхній поріг (за замовчуванням — рекомендований)")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    artifact = traffic.load_artifact(args.model)
    recommended = artifact.get("recommended_thresholds", {})
    chosen = Thresholds(
        args.low if args.low is not None else recommended.get("low", traffic.DEFAULT_LOW),
        args.high if args.high is not None else recommended.get("high", traffic.DEFAULT_HIGH),
    )

    frame = traffic.load_dataset(args.test)
    X, y, _ = traffic.split_features(frame)
    scores = traffic.score_with_artifact(artifact, X)

    lows = sorted({0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, chosen.low})
    highs = sorted({0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, chosen.high})
    result = {
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "chosen": routing_metrics(y, scores, chosen),
        "initial_seed_thresholds": routing_metrics(y, scores, INITIAL_SEED_THRESHOLDS),
        "without_ai": {"automation_rate": 0.0, "manual_intervention_rate": 1.0,
                       "comment": "Без автоматизації кожен потік переглядає людина"},
        "grid": sweep(y, scores, lows, highs),
        "note": "Пороги підібрані за out-of-bag оцінками навчальних даних; тут вони перевіряються на незалежній тестовій вибірці.",
    }

    reports_dir = Path(args.reports_dir)
    reports_dir.mkdir(parents=True, exist_ok=True)
    (reports_dir / "routing_traffic.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    reports.plot_tradeoff(result["grid"], result["chosen"], reports_dir / "traffic_routing.png")

    print(f"{'Пороги (low/high)':<24}{'Автоматично':>13}{'Людина':>9}{'Пропущені атаки':>18}{'Хибні в сповіщеннях':>22}")
    for title, metrics in (("обрані", result["chosen"]), ("стартові з Кроку 5", result["initial_seed_thresholds"])):
        t = metrics["thresholds"]
        label = f"{title} {t['low']}/{t['high']}"
        false_alerts = metrics["false_alert_share"]
        false_text = "—" if false_alerts is None else f"{false_alerts:.1%}"
        print(
            f"{label:<24}{metrics['automation_rate']:>13.1%}"
            f"{metrics['manual_intervention_rate']:>9.1%}{metrics['missed_attack_rate']:>18.1%}{false_text:>22}"
        )
    print(f"Без AI: усі 100% потоків переглядає людина. Звіт: {reports_dir / 'routing_traffic.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
