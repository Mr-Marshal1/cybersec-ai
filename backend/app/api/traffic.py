"""Ендпоінти завантаження та обробки мережевого трафіку (шаблон «Run a Job»)."""
from fastapi import APIRouter, BackgroundTasks, Depends, File, Header, HTTPException, Query, Response, UploadFile
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db, get_session_factory
from app.deps import require_analyst_or_admin
from app.models import Alert, TrafficBatch, TrafficFlow, User
from app.models.enums import BatchStatus, DetectionModule
from app.schemas.traffic import BatchOut
from app.services.audit import log_event
from app.services.flows_csv import FlowFileError, parse_flows_csv
from app.services.inference import LoadedModel, get_traffic_model
from app.services.traffic_batches import get_thresholds, process_batch

router = APIRouter(prefix="/traffic", tags=["traffic"])


def _batch_out(db: Session, batch: TrafficBatch) -> BatchOut:
    out = BatchOut.model_validate(batch)
    if batch.status == BatchStatus.DONE.value and batch.total_records:
        out.automation_rate = round((batch.total_records - batch.anomalies_count) / batch.total_records, 4)
    rows = db.execute(
        select(Alert.severity, func.count())
        .select_from(Alert)
        .join(TrafficFlow, Alert.source_flow_id == TrafficFlow.id)
        .where(TrafficFlow.batch_id == batch.id)
        .group_by(Alert.severity)
    ).all()
    out.alerts_by_severity = {severity: count for severity, count in rows}
    return out


@router.post("/batches", response_model=BatchOut, status_code=202)
def create_batch(
    background_tasks: BackgroundTasks,
    response: Response,
    file: UploadFile = File(...),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
    user: User = Depends(require_analyst_or_admin),
    model: LoadedModel = Depends(get_traffic_model),
    session_factory=Depends(get_session_factory),
) -> BatchOut:
    """Приймає CSV з потоками й одразу повертає 202 та id завдання; обробка йде у фоні.
    Повторне надсилання з тим самим Idempotency-Key не створює дубль, а повертає наявне завдання (200)."""
    key = idempotency_key.strip() if idempotency_key else None
    if key and len(key) > 128:
        raise HTTPException(status_code=422, detail="Idempotency-Key довший за 128 символів")

    def find_existing() -> TrafficBatch | None:
        if not key:
            return None
        return db.scalar(
            select(TrafficBatch).where(TrafficBatch.created_by == user.id, TrafficBatch.idempotency_key == key)
        )

    existing = find_existing()
    if existing is not None:
        response.status_code = 200
        return _batch_out(db, existing)

    filename = (file.filename or "").strip()
    if not filename.lower().endswith(".csv"):
        raise HTTPException(status_code=422, detail="Підтримуються лише файли у форматі .csv")
    data = file.file.read(settings.upload_max_bytes + 1)
    if len(data) > settings.upload_max_bytes:
        raise HTTPException(
            status_code=413, detail=f"Файл завеликий (максимум {settings.upload_max_bytes // 1_048_576} МБ)"
        )
    try:
        frame = parse_flows_csv(data, model.artifact["feature_columns"], settings.traffic_batch_max_rows)
    except FlowFileError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    thresholds = get_thresholds(db, DetectionModule.TRAFFIC)
    batch = TrafficBatch(
        created_by=user.id,
        model_id=model.model_id,
        filename=filename[:255],
        idempotency_key=key,
        status=BatchStatus.QUEUED.value,
    )
    db.add(batch)
    try:
        db.flush()
        log_event(db, user.id, "traffic.batch_create", "traffic_batch", batch.id, {"filename": batch.filename})
        db.commit()
    except IntegrityError:  # одночасний запит із тим самим ключем
        db.rollback()
        existing = find_existing()
        if existing is None:
            raise
        response.status_code = 200
        return _batch_out(db, existing)

    db.refresh(batch)
    out = _batch_out(db, batch)  # знімок стану до початку фонової обробки
    background_tasks.add_task(process_batch, batch.id, frame, session_factory, model, thresholds, user.id)
    return out


@router.get("/batches", response_model=list[BatchOut])
def list_batches(
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(require_analyst_or_admin),
) -> list[BatchOut]:
    batches = db.scalars(select(TrafficBatch).order_by(TrafficBatch.id.desc()).limit(limit))
    return [_batch_out(db, batch) for batch in batches]


@router.get("/batches/{batch_id}", response_model=BatchOut)
def get_batch(
    batch_id: int, db: Session = Depends(get_db), user: User = Depends(require_analyst_or_admin)
) -> BatchOut:
    """Статус завдання: опитуйте, поки status не стане done або failed."""
    batch = db.get(TrafficBatch, batch_id)
    if batch is None:
        raise HTTPException(status_code=404, detail="Завдання не знайдено")
    return _batch_out(db, batch)
