"""Початкові дані: адміністратор і пороги Decision Engine за замовчуванням.

Запуск:  python -m app.seed
Скрипт ідемпотентний: повторний запуск нічого не дублює.
"""
import sys

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import SessionLocal
from app.models import DetectionThreshold, User
from app.models.enums import DetectionModule, UserRole
from app.security import hash_password

# Початкові значення (low, high). Будуть уточнені після навчання та оцінювання моделей.
DEFAULT_THRESHOLDS = {
    DetectionModule.TRAFFIC: (0.5, 0.8),
    DetectionModule.PHISHING: (0.4, 0.8),
}


def seed(db: Session, admin_email: str, admin_password: str) -> list[str]:
    """Створює відсутні початкові записи. Повертає список того, що створено."""
    created: list[str] = []
    admin_email = admin_email.strip().lower()

    if db.scalar(select(User.id).where(User.email == admin_email)) is None:
        db.add(
            User(
                email=admin_email,
                full_name="Адміністратор",
                password_hash=hash_password(admin_password),
                role=UserRole.ADMIN.value,
            )
        )
        created.append(f"admin:{admin_email}")

    for module, (low, high) in DEFAULT_THRESHOLDS.items():
        if db.scalar(select(DetectionThreshold.id).where(DetectionThreshold.module == module.value)) is None:
            db.add(DetectionThreshold(module=module.value, low_threshold=low, high_threshold=high))
            created.append(f"threshold:{module.value}")

    db.commit()
    return created


def main() -> None:
    if len(settings.admin_password) < 8:
        sys.exit("Задайте ADMIN_PASSWORD (щонайменше 8 символів) у файлі .env і повторіть запуск.")
    with SessionLocal() as db:
        created = seed(db, settings.admin_email, settings.admin_password)
    print("Створено:", ", ".join(created) if created else "нічого (початкові дані вже є)")


if __name__ == "__main__":
    main()
