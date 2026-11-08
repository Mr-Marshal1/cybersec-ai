"""Метрики ефективності автоматизації та роботи аналітиків."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import require_analyst_or_admin
from app.models import User
from app.schemas.metrics import MetricsSummary
from app.services.metrics_db import collect_summary

router = APIRouter(prefix="/metrics", tags=["metrics"])


@router.get("/summary", response_model=MetricsSummary)
def metrics_summary(db: Session = Depends(get_db), user: User = Depends(require_analyst_or_admin)) -> MetricsSummary:
    """Зведені показники за весь час:

    - `flows.automation_rate`: частка потоків, завершених без участі людини;
    - `flows.manual_intervention_rate`: частка потоків, що потрапили до аналітика;
    - `review.override_rate`: частка сповіщень, відхилених аналітиком як хибні (`false_positive`)
      серед тих, щодо яких ухвалено рішення; `null`, поки рішень немає.
    """
    return collect_summary(db)
