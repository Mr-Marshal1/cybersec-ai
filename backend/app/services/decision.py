"""Decision Engine: правила маршрутизації за оцінкою моделі.

Реалізує принцип з лекції «Інтелектуальна автоматизація» (Пара 2):
результат AI є вхідними даними для правила, але не автоматичним дозволом на критичну дію.

    оцінка < low           → AUTO     автоматичне завершення (потік зберігається в журналі, сповіщення немає)
    low <= оцінка < high   → REVIEW   черга аналітика
    оцінка >= high         → CRITICAL критичне сповіщення, дія лише після підтвердження людиною

Модуль не залежить від БД, тому його легко тестувати й використовувати в оцінюванні моделей.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

import numpy as np


class Zone(StrEnum):
    AUTO = "auto"
    REVIEW = "review"
    CRITICAL = "critical"


@dataclass(frozen=True)
class Thresholds:
    low: float
    high: float

    def __post_init__(self) -> None:
        if not (0 <= self.low < self.high <= 1):
            raise ValueError("Пороги мають задовольняти умові 0 <= low < high <= 1")


def zone_for(score: float, thresholds: Thresholds) -> Zone:
    if score >= thresholds.high:
        return Zone.CRITICAL
    if score >= thresholds.low:
        return Zone.REVIEW
    return Zone.AUTO


def classify(scores, thresholds: Thresholds) -> np.ndarray:
    """Векторна версія zone_for: масив рядків 'auto' / 'review' / 'critical'."""
    scores = np.asarray(scores, dtype=float)
    zones = np.full(scores.shape, Zone.AUTO.value, dtype=object)
    zones[scores >= thresholds.low] = Zone.REVIEW.value
    zones[scores >= thresholds.high] = Zone.CRITICAL.value
    return zones


def alert_fields(zone: Zone, score: float, thresholds: Thresholds, src_ip: str | None = None) -> dict:
    """Поля сповіщення для зон REVIEW і CRITICAL (значення відповідають перелічення Severity і AlertStatus)."""
    if zone == Zone.AUTO:
        raise ValueError("Для зони AUTO сповіщення не створюється")
    if zone == Zone.CRITICAL:
        action = (
            f"Рекомендація: розглянути блокування джерела {src_ip} після підтвердження аналітиком"
            if src_ip
            else "Рекомендація: розглянути ізоляцію джерела трафіку після підтвердження аналітиком"
        )
        return {"severity": "critical", "status": "needs_review", "requires_approval": True,
                "recommended_action": action}
    midpoint = (thresholds.low + thresholds.high) / 2
    return {
        "severity": "high" if score >= midpoint else "medium",
        "status": "needs_review",
        "requires_approval": False,
        "recommended_action": "Рекомендація: перевірити потік і за потреби ескалювати",
    }


# Відповідність зони Decision Engine і вердикту перевірки фішингу (значення PhishingVerdict)
VERDICT_FOR_ZONE = {Zone.AUTO: "legitimate", Zone.REVIEW: "suspicious", Zone.CRITICAL: "phishing"}


def phishing_alert_fields(zone: Zone, score: float, thresholds: Thresholds, domain: str | None = None) -> dict:
    """Поля сповіщення про підозрілий URL чи лист (зони REVIEW і CRITICAL). Критична дія лише після підтвердження людиною."""
    if zone == Zone.AUTO:
        raise ValueError("Для зони AUTO сповіщення не створюється")
    if zone == Zone.CRITICAL:
        action = (
            f"Рекомендація: заблокувати домен {domain} і попередити отримувачів після підтвердження аналітиком"
            if domain
            else "Рекомендація: попередити отримувачів листа й заблокувати відправника після підтвердження аналітиком"
        )
        return {"severity": "critical", "status": "needs_review", "requires_approval": True,
                "recommended_action": action}
    midpoint = (thresholds.low + thresholds.high) / 2
    return {
        "severity": "high" if score >= midpoint else "medium",
        "status": "needs_review",
        "requires_approval": False,
        "recommended_action": "Рекомендація: перевірити посилання або лист уручну й ухвалити рішення",
    }


# ---------------------------------------------------------------- метрики маршрутизації


def _r(value: float | None) -> float | None:
    return None if value is None else round(float(value), 4)


def routing_metrics(y_true, scores, thresholds: Thresholds) -> dict:
    """Показники ефективності автоматизації за лекцією Пари 2:
    automation rate = автоматично завершені / усі; manual intervention rate = за участі людини / усі.
    Додатково: частка атак, пропущених в автоматичній зоні, та «чистота» кожної зони."""
    y = np.asarray(y_true).astype(int)
    zones = classify(scores, thresholds)
    n = len(y)
    attacks = y == 1
    auto = zones == Zone.AUTO.value
    review = zones == Zone.REVIEW.value
    critical = zones == Zone.CRITICAL.value
    alerts = review | critical

    def share(mask) -> float:
        return float(mask.sum() / n) if n else 0.0

    def attack_share(mask) -> float | None:
        return float(attacks[mask].mean()) if mask.any() else None

    total_attacks = int(attacks.sum())
    return {
        "thresholds": {"low": thresholds.low, "high": thresholds.high},
        "flows": int(n),
        "zone_counts": {"auto": int(auto.sum()), "review": int(review.sum()), "critical": int(critical.sum())},
        "zone_share": {"auto": _r(share(auto)), "review": _r(share(review)), "critical": _r(share(critical))},
        "automation_rate": _r(share(auto)),
        "manual_intervention_rate": _r(share(alerts)),
        "missed_attack_rate": _r((attacks & auto).sum() / total_attacks if total_attacks else 0.0),
        "auto_zone_normal_share": _r(None if not auto.any() else 1 - attacks[auto].mean()),
        "review_zone_attack_share": _r(attack_share(review)),
        "critical_zone_attack_share": _r(attack_share(critical)),
        "false_alert_share": _r(None if not alerts.any() else 1 - attacks[alerts].mean()),
    }


def sweep(y_true, scores, lows, highs) -> list[dict]:
    """Метрики маршрутизації для сітки порогів (показує компроміс «навантаження на людину ↔ пропущені атаки»)."""
    return [
        routing_metrics(y_true, scores, Thresholds(low, high))
        for low in lows
        for high in highs
        if 0 <= low < high <= 1
    ]
