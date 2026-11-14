"""Швидка перевірка URL з командного рядка тією ж логікою, що й API (модель + правила + пороги), для демонстрації.

Запуск (у Docker), після навчання:
    docker compose run --rm backend python -m app.ml.check_url "http://paypal.secure-login.example-verify.xyz/account?id=1"
"""
from __future__ import annotations

import argparse

from app.ml import phishing
from app.services.decision import Thresholds
from app.services.phishing_scoring import assess_url

SHOWN_FEATURES = ("url_length", "subdomain_count", "host_is_ip", "has_userinfo", "keyword_count", "brand_mismatch")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("urls", nargs="+", help="один або кілька URL")
    parser.add_argument("--model", default="/ml/artifacts/phishing_random_forest.joblib")
    args = parser.parse_args(argv)

    artifact = phishing.load_artifact(args.model)
    recommended = artifact["recommended_thresholds"]
    thresholds = Thresholds(recommended["low"], recommended["high"])

    print(f"Модель: {artifact.get('variant', 'full')} + правила. Пороги: low {thresholds.low}, high {thresholds.high} "
          f"(джерело: {recommended['source']})\n")
    for url in args.urls:
        result = assess_url(artifact, url, thresholds)
        item = result.urls[0]
        features = phishing.extract_features(url)
        shown = ", ".join(f"{name}={features[name]:g}" for name in SHOWN_FEATURES)
        rules = ", ".join(f"{signal.name} (+{signal.weight:.2f})" for signal in item.signals) or "жодне не спрацювало"
        print(f"{url}\n  оцінка {result.score:.3f} → {result.verdict} (зона: {result.zone.value}); "
              f"модель {item.ml_score:.3f}, правила {item.rule_score:.3f}\n  правила: {rules}\n  ознаки: {shown}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
