"""Службовий ендпоінт перевірки стану системи (cloud-native практика health check)."""
from fastapi import APIRouter, Response, status

from app.db import check_database

router = APIRouter(tags=["system"])


@router.get("/health")
def health(response: Response) -> dict:
    db_ok = check_database()
    if not db_ok:
        # 503 — тимчасова недоступність залежності (див. політику помилок у Кроці 2)
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {"status": "ok" if db_ok else "degraded", "database": "ok" if db_ok else "unavailable"}
