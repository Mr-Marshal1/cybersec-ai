from datetime import datetime

from sqlalchemy import DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, enum_check
from app.models.enums import UserRole


class User(Base):
    """Користувач системи. Ролі: адміністратор, аналітик безпеки, звичайний користувач."""

    __tablename__ = "users"
    __table_args__ = (enum_check("role", UserRole, "role"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True)
    full_name: Mapped[str] = mapped_column(String(255))
    password_hash: Mapped[str] = mapped_column(String(255))  # лише хеш, ніколи пароль
    role: Mapped[str] = mapped_column(String(16), default=UserRole.USER.value)
    is_active: Mapped[bool] = mapped_column(default=True)  # деактивація замість видалення
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
