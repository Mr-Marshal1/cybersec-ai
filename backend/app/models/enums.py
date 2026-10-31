"""Перелічення (допустимі значення полів). У БД зберігаються як рядки з CHECK-обмеженням."""
from enum import StrEnum


class UserRole(StrEnum):
    ADMIN = "admin"
    ANALYST = "analyst"
    USER = "user"


class DetectionModule(StrEnum):
    """Який AI-модуль виконав оцінку."""

    TRAFFIC = "traffic"
    PHISHING = "phishing"


class BatchStatus(StrEnum):
    """Життєвий цикл завдання обробки трафіку (шаблон «Run a Job»)."""

    QUEUED = "queued"
    PROCESSING = "processing"
    DONE = "done"
    FAILED = "failed"


class PhishingInputType(StrEnum):
    URL = "url"
    EMAIL_TEXT = "email_text"


class PhishingVerdict(StrEnum):
    LEGITIMATE = "legitimate"
    SUSPICIOUS = "suspicious"
    PHISHING = "phishing"


class Severity(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class AlertStatus(StrEnum):
    """Стани сповіщення (process instance) за схемою з Кроку 1:
    NEW → SCORED → AUTO_LOGGED | NEEDS_REVIEW → CONFIRMED | FALSE_POSITIVE → RESOLVED
    """

    NEW = "new"
    SCORED = "scored"
    AUTO_LOGGED = "auto_logged"
    NEEDS_REVIEW = "needs_review"
    CONFIRMED = "confirmed"
    FALSE_POSITIVE = "false_positive"
    RESOLVED = "resolved"


class DecisionType(StrEnum):
    CONFIRMED = "confirmed"
    FALSE_POSITIVE = "false_positive"
