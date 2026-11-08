"""Швидка перевірка URL навченою моделлю з командного рядка (для демонстрації та налагодження).

Запуск (у Docker), після навчання:
    docker compose run --rm backend python -m app.ml.check_url "http://paypal.secure-login.example-verify.xyz/account?id=1"
"""
from __future__ import annotations

import argparse

from app.ml import phishing
from app.services.decision import Thresholds, Zone, zone_for

# Відповідність зони Decision Engine і вердикту перевірки (значення PhishingVerdict)
VERDICTS = {Zone.AUTO: "legitimate", Zone.REVIEW: "suspicious", Zone.CRITICAL: "phishing"}
SHOWN_FEATURES = ("url_length", "subdomain_count", "host_is_ip", "has_userinfo", "keyword_count", "brand_mismatch")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("urls", nargs="+", help="один або кілька URL")
    parser.add_argument("--model", default="/ml/artifacts/phishing_random_forest.joblib")
    args = parser.parse_args(argv)

    artifact = phishing.load_artifact(args.model)
    recommended = artifact["recommended_thresholds"]
    thresholds = Thresholds(recommended["low"], recommended["high"])
    scores = phishing.score_urls(artifact, args.urls)

    print(f"Модель: {artifact.get('variant', 'full')}. Пороги: low {thresholds.low}, high {thresholds.high} (джерело: {recommended['source']})\n")
    for url, score in zip(args.urls, scores):
        zone = zone_for(float(score), thresholds)
        features = phishing.extract_features(url)
        shown = ", ".join(f"{name}={features[name]:g}" for name in SHOWN_FEATURES)
        print(f"{url}\n  оцінка {score:.3f} → {VERDICTS[zone]} (зона: {zone.value})\n  ознаки: {shown}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
