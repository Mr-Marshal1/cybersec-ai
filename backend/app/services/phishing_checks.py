"""Перевірки фішингу: збереження результату, створення сповіщення, журнал аудиту.

Логіка оцінювання (модель + правила + Decision Engine) живе в services/phishing_scoring.py і не залежить від БД.
Цей модуль лише зберігає її результат: перевірку, сповіщення в спільній черзі аналітика та запис в аудит.
"""
from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ml import phishing
from app.models import Alert, DetectionThreshold, PhishingCheck, User
from app.models.enums import DetectionModule, PhishingInputType
from app.schemas.phishing import PhishingCheckOut, SignalOut, UrlResultOut
from app.services.audit import log_event
from app.services.decision import Thresholds, Zone, phishing_alert_fields
from app.services.inference import LoadedModel
from app.services.phishing_scoring import ADVICE, Assessment, assess_email, assess_url, excerpt

FALLBACK_THRESHOLDS = Thresholds(0.3, 0.7)  # якщо немає ні рядка в БД, ні порогів у файлі моделі


def get_phishing_thresholds(db: Session, artifact: dict) -> Thresholds:
    """Поточні пороги модуля phishing: з БД (адміністратор змінює їх без перезапуску), інакше з файлу моделі."""
    row = db.scalar(select(DetectionThreshold).where(DetectionThreshold.module == DetectionModule.PHISHING.value))
    if row is not None:
        return Thresholds(row.low_threshold, row.high_threshold)
    recommended = artifact.get("recommended_thresholds") or {}
    try:
        return Thresholds(recommended["low"], recommended["high"])
    except (KeyError, ValueError):
        return FALLBACK_THRESHOLDS


def _host(url: str) -> str:
    return phishing.split_url(phishing.normalize_url(url))["host"][:120]


def _alert_summary(assessment: Assessment) -> str:
    top = assessment.top_url
    if assessment.input_type == PhishingInputType.URL.value:
        text = f"Підозріле посилання ({_host(top.url)}), оцінка {assessment.score:.2f}"
    else:
        text = f"Підозрілий лист: посилань {len(assessment.urls)}, оцінка {assessment.score:.2f}"
        if top is not None:
            text += f"; найризикованіше — {_host(top.url)}"
    return text[:500]


def run_check(
    db: Session,
    user: User,
    model: LoadedModel,
    thresholds: Thresholds,
    *,
    url: str | None = None,
    email_text: str | None = None,
) -> tuple[PhishingCheck, int | None]:
    """Оцінює URL або лист, зберігає перевірку й (для вердиктів suspicious і phishing) створює сповіщення.
    Усе виконується в одній транзакції. Повертає перевірку та id сповіщення (або None)."""
    if (url is None) == (email_text is None):
        raise ValueError("Потрібне рівно одне з: url, email_text")
    if url is not None:
        assessment = assess_url(model.artifact, url, thresholds)
    else:
        assessment = assess_email(model.artifact, email_text, thresholds)

    check = PhishingCheck(
        created_by=user.id,
        model_id=model.model_id,
        input_type=assessment.input_type,
        url=url,
        email_text=email_text,
        phishing_score=assessment.score,
        verdict=assessment.verdict,
        details=assessment.to_details(),
    )
    db.add(check)
    db.flush()  # потрібен id перевірки для сповіщення й аудиту

    alert_id = None
    if assessment.zone != Zone.AUTO:
        top = assessment.top_url
        domain = phishing.registered_domain(top.url) if top is not None else None
        alert = Alert(
            module=DetectionModule.PHISHING.value,
            score=assessment.score,
            source_check_id=check.id,
            model_id=model.model_id,
            summary=_alert_summary(assessment),
            **phishing_alert_fields(assessment.zone, assessment.score, thresholds, domain=domain),
        )
        db.add(alert)
        db.flush()
        alert_id = alert.id

    log_event(
        db, user.id, "phishing.check", "phishing_check", check.id,
        {"input_type": assessment.input_type, "verdict": assessment.verdict, "score": assessment.score,
         "alert_id": alert_id},
    )
    db.commit()
    db.refresh(check)
    return check, alert_id


def alert_ids_for(db: Session, check_ids: Iterable[int]) -> dict[int, int]:
    """Відповідність «id перевірки → id сповіщення» для списку перевірок."""
    ids = list(check_ids)
    if not ids:
        return {}
    rows = db.execute(select(Alert.source_check_id, Alert.id).where(Alert.source_check_id.in_(ids)))
    return {check_id: alert_id for check_id, alert_id in rows}


def check_out(check: PhishingCheck, alert_id: int | None) -> PhishingCheckOut:
    """Відповідь API: поля перевірки та пояснення з details."""
    details = check.details or {}
    return PhishingCheckOut(
        id=check.id,
        input_type=check.input_type,
        url=check.url,
        email_excerpt=excerpt(check.email_text),
        phishing_score=check.phishing_score,
        verdict=check.verdict,
        advice=ADVICE.get(check.verdict or "", ""),
        ml_score=details.get("ml_score"),
        rule_score=details.get("rule_score"),
        text_score=details.get("text_score"),
        thresholds=details.get("thresholds"),
        urls=[UrlResultOut(**item) for item in details.get("urls", [])],
        text_signals=[SignalOut(**item) for item in details.get("text_signals", [])],
        alert_id=alert_id,
        model_id=check.model_id,
        created_by=check.created_by,
        created_at=check.created_at,
    )
