"""Усі моделі імпортуються тут, щоб вони потрапили в Base.metadata (потрібно для Alembic і тестів)."""
from app.models.alert import Alert, AlertDecision
from app.models.audit import AuditLog
from app.models.base import Base
from app.models.ml import DetectionThreshold, MLModel
from app.models.phishing import PhishingCheck
from app.models.traffic import TrafficBatch, TrafficFlow
from app.models.user import User

__all__ = [
    "Alert",
    "AlertDecision",
    "AuditLog",
    "Base",
    "DetectionThreshold",
    "MLModel",
    "PhishingCheck",
    "TrafficBatch",
    "TrafficFlow",
    "User",
]
