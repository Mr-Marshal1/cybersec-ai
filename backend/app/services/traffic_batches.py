"""Фонова обробка завантаженого файлу з трафіком: оцінка моделлю → маршрутизація → сповіщення."""
from __future__ import annotations

from datetime import datetime, timezone

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ml import traffic
from app.models import Alert, DetectionThreshold, TrafficBatch, TrafficFlow
from app.models.enums import AlertStatus, BatchStatus, DetectionModule
from app.services.audit import log_event
from app.services.decision import Thresholds, Zone, alert_fields, zone_for
from app.services.flows_csv import clean_record
from app.services.inference import LoadedModel

CHUNK_SIZE = 2000  # потоки зберігаються порціями, щоб не тримати все в пам'яті сесії


def get_thresholds(db: Session, module: DetectionModule) -> Thresholds:
    """Поточні пороги модуля з БД (адміністратор може змінювати їх без перезапуску системи)."""
    row = db.scalar(select(DetectionThreshold).where(DetectionThreshold.module == module.value))
    if row is None:
        return Thresholds(traffic.DEFAULT_LOW, traffic.DEFAULT_HIGH)
    return Thresholds(row.low_threshold, row.high_threshold)


def _column(frame: pd.DataFrame, name: str) -> list | None:
    return frame[name].tolist() if name in frame.columns else None


def _text(values: list | None, index: int, limit: int) -> str | None:
    if values is None:
        return None
    value = values[index]
    if value is None or (isinstance(value, float) and value != value):
        return None
    return str(value)[:limit]


def _port(values: list | None, index: int) -> int | None:
    if values is None:
        return None
    value = values[index]
    try:
        if isinstance(value, float):
            return None if value != value else int(value)
        return int(str(value), 0)  # підтримує "80" і "0x000b"
    except (TypeError, ValueError):
        return None


def process_batch(
    batch_id: int,
    frame: pd.DataFrame,
    session_factory,
    model: LoadedModel,
    thresholds: Thresholds,
    actor_id: int,
) -> None:
    """Виконується у фоні після відповіді 202. Усе або нічого: у разі помилки потоки й сповіщення
    цього завдання не зберігаються, а завдання отримує статус failed із причиною."""
    with session_factory() as db:
        batch = db.get(TrafficBatch, batch_id)
        try:
            batch.status = BatchStatus.PROCESSING.value
            db.commit()

            scores = traffic.score_with_artifact(model.artifact, frame)
            records = frame[model.artifact["feature_columns"]].to_dict(orient="records")
            src_ips, dst_ips = _column(frame, "srcip"), _column(frame, "dstip")
            ports, protocols = _column(frame, "dsport"), _column(frame, "proto")
            services = _column(frame, "service")
            categories = _column(frame, "attack_cat")
            labels = _column(frame, "label")

            anomalies = 0
            for start in range(0, len(frame), CHUNK_SIZE):
                stop = min(start + CHUNK_SIZE, len(frame))
                flows, zones = [], []
                for i in range(start, stop):
                    score = float(scores[i])
                    zone = zone_for(score, thresholds)
                    true_label = _text(categories, i, 64) or _text(labels, i, 64)
                    flows.append(
                        TrafficFlow(
                            batch_id=batch_id,
                            src_ip=_text(src_ips, i, 45),
                            dst_ip=_text(dst_ips, i, 45),
                            dst_port=_port(ports, i),
                            protocol=_text(protocols, i, 16),
                            features=clean_record(records[i]),
                            anomaly_score=score,
                            is_anomaly=zone != Zone.AUTO,
                            true_label=true_label,
                        )
                    )
                    zones.append(zone)
                db.add_all(flows)
                db.flush()  # отримуємо id потоків для сповіщень

                alerts = []
                for offset, (flow, zone) in enumerate(zip(flows, zones)):
                    if zone == Zone.AUTO:
                        continue
                    index = start + offset
                    fields = alert_fields(zone, flow.anomaly_score, thresholds, src_ip=flow.src_ip)
                    context = "/".join(part for part in (_text(protocols, index, 16), _text(services, index, 32)) if part)
                    summary = f"Аномальний мережевий потік, оцінка {flow.anomaly_score:.2f}" + (f" ({context})" if context else "")
                    alerts.append(
                        Alert(
                            module=DetectionModule.TRAFFIC.value,
                            score=flow.anomaly_score,
                            source_flow_id=flow.id,
                            model_id=model.model_id,
                            summary=summary,
                            **fields,
                        )
                    )
                db.add_all(alerts)
                db.flush()
                anomalies += len(alerts)
                for obj in (*flows, *alerts):  # звільняємо пам'ять: об'єкти вже в транзакції
                    db.expunge(obj)

            batch.status = BatchStatus.DONE.value
            batch.total_records = len(frame)
            batch.anomalies_count = anomalies
            batch.finished_at = datetime.now(timezone.utc)
            log_event(
                db, actor_id, "traffic.batch_done", "traffic_batch", batch_id,
                {"total": len(frame), "alerts": anomalies,
                 "thresholds": {"low": thresholds.low, "high": thresholds.high}},
            )
            db.commit()
        except Exception as exc:  # noqa: BLE001 — будь-яка помилка має перевести завдання у failed
            db.rollback()
            batch = db.get(TrafficBatch, batch_id)
            batch.status = BatchStatus.FAILED.value
            batch.error_message = f"{type(exc).__name__}: {exc}"[:500]
            batch.finished_at = datetime.now(timezone.utc)
            log_event(db, actor_id, "traffic.batch_failed", "traffic_batch", batch_id, {"error": batch.error_message})
            db.commit()
