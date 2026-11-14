"""Оцінка підозрюваного URL або листа: модель + правила → вердикт (без доступу до БД).

Послідовність для одного URL:
    1. модель повертає ймовірність фішингу за лексичними ознаками рядка URL;
    2. правила (app/ml/phishing_rules.py) додають підозру за відомими прийомами (@ у посиланні, IP замість домену тощо);
    3. оцінка = noisy-OR цих двох значень (правила лише підвищують оцінку);
    4. Decision Engine за порогами визначає зону, а зона — вердикт (legitimate / suspicious / phishing).

Лист: оцінюється кожне посилання з тексту (до 20), береться найпідозріліше, а ознаки соціальної інженерії
в тексті (терміновість, прохання пароля тощо) підвищують оцінку так само за noisy-OR.
Сторінку за посиланням ніколи не завантажуємо: перевірка безпечна й не потребує мережі.
"""
from __future__ import annotations

from dataclasses import dataclass

from app.ml import phishing, phishing_rules as rules
from app.services.decision import VERDICT_FOR_ZONE, Thresholds, Zone, zone_for

EXCERPT_CHARS = 200
SCORE_DIGITS = 4  # оцінку округлюємо до зони: так збережене значення завжди відповідає зоні

ADVICE = {
    "legitimate": "Ознак фішингу не виявлено. Це не гарантія безпеки: не вводьте паролі, якщо щось здається дивним.",
    "suspicious": "Є підозрілі ознаки. Не переходьте за посиланням і не вводьте дані, доки аналітик не перевірить: сповіщення створено.",
    "phishing": "Високий ризик фішингу. Не переходьте за посиланням і не вводьте дані. Аналітика сповіщено.",
}


@dataclass(frozen=True)
class Signal:
    """Одна причина підвищення оцінки (для пояснення рішення)."""

    name: str
    weight: float
    description: str


@dataclass(frozen=True)
class UrlResult:
    url: str
    ml_score: float  # оцінка моделі
    rule_score: float  # оцінка правил
    score: float  # підсумкова оцінка URL
    signals: tuple[Signal, ...]


@dataclass(frozen=True)
class Assessment:
    input_type: str  # "url" або "email_text"
    score: float
    zone: Zone
    verdict: str
    ml_score: float | None  # для листа: оцінка моделі для найпідозрілішого посилання
    rule_score: float | None
    text_score: float | None  # лише для листа
    urls: tuple[UrlResult, ...]
    text_signals: tuple[Signal, ...]
    thresholds: Thresholds

    @property
    def top_url(self) -> UrlResult | None:
        return max(self.urls, key=lambda item: item.score) if self.urls else None

    def to_details(self) -> dict:
        """Пояснення у форматі JSON, що зберігається разом з перевіркою."""
        return {
            "zone": self.zone.value,
            "ml_score": self.ml_score,
            "rule_score": self.rule_score,
            "text_score": self.text_score,
            "thresholds": {"low": self.thresholds.low, "high": self.thresholds.high},
            "urls": [
                {
                    "url": item.url,
                    "ml_score": item.ml_score,
                    "rule_score": item.rule_score,
                    "score": item.score,
                    "signals": [_signal_dict(signal) for signal in item.signals],
                }
                for item in self.urls
            ],
            "text_signals": [_signal_dict(signal) for signal in self.text_signals],
        }


def _signal_dict(signal: Signal) -> dict:
    return {"name": signal.name, "weight": signal.weight, "description": signal.description}


def _round(value: float) -> float:
    return round(float(value), SCORE_DIGITS)


def excerpt(text: str | None, limit: int = EXCERPT_CHARS) -> str | None:
    """Початок тексту для відповіді API (листи повертати повністю не потрібно)."""
    if text is None:
        return None
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit].rstrip() + "…"


def score_urls(artifact: dict, urls: list[str]) -> list[UrlResult]:
    """Модель і правила для списку URL (модель викликається один раз для всього списку)."""
    if not urls:
        return []
    ml_scores = phishing.score_urls(artifact, urls)
    results = []
    for url, ml_score in zip(urls, ml_scores):
        hits = rules.url_rule_hits(phishing.extract_features(url))
        rule_score = float(rules.noisy_or(*(hit.weight for hit in hits)))
        results.append(
            UrlResult(
                url=url,
                ml_score=_round(ml_score),
                rule_score=_round(rule_score),
                score=_round(rules.noisy_or(float(ml_score), rule_score)),
                signals=tuple(Signal(hit.name, hit.weight, hit.description) for hit in hits),
            )
        )
    return results


def _finish(input_type: str, score: float, urls, text_signals, text_score, thresholds: Thresholds) -> Assessment:
    score = _round(score)
    zone = zone_for(score, thresholds)
    top = max(urls, key=lambda item: item.score) if urls else None
    return Assessment(
        input_type=input_type,
        score=score,
        zone=zone,
        verdict=VERDICT_FOR_ZONE[zone],
        ml_score=top.ml_score if top else None,
        rule_score=top.rule_score if top else None,
        text_score=text_score,
        urls=tuple(urls),
        text_signals=tuple(text_signals),
        thresholds=thresholds,
    )


def assess_url(artifact: dict, url: str, thresholds: Thresholds) -> Assessment:
    results = score_urls(artifact, [url])
    return _finish("url", results[0].score, results, (), None, thresholds)


def assess_email(artifact: dict, text: str, thresholds: Thresholds) -> Assessment:
    urls = score_urls(artifact, rules.extract_urls(text))
    hits = rules.text_rule_hits(text)
    text_score = _round(rules.noisy_or(*(hit.weight for hit in hits)))
    url_score = max((item.score for item in urls), default=0.0)
    return _finish(
        "email_text",
        float(rules.noisy_or(url_score, text_score)),
        urls,
        [Signal(hit.name, hit.weight, hit.description) for hit in hits],
        text_score,
        thresholds,
    )
