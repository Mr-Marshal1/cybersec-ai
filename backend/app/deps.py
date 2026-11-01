"""Залежності FastAPI: поточний користувач і перевірка ролей (авторизація)."""
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.models import User
from app.models.enums import UserRole
from app.security import decode_access_token

# auto_error=False: повідомлення про відсутній токен формуємо самі, у єдиному форматі помилок
oauth2_scheme = OAuth2PasswordBearer(tokenUrl=f"{settings.api_prefix}/auth/login", auto_error=False)


def get_current_user(token: str | None = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User:
    """Автентифікація: токен → користувач. Користувача перевіряємо в БД при кожному запиті,
    тому деактивація акаунта діє негайно, навіть якщо токен ще не прострочений."""
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Потрібна автентифікація: токен відсутній, недійсний або прострочений",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if not token:
        raise unauthorized
    user_id = decode_access_token(token)
    if user_id is None:
        raise unauthorized
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise unauthorized
    return user


def require_roles(*roles: UserRole):
    """Авторизація: пропускає лише користувачів із однією з указаних ролей."""
    allowed = {role.value for role in roles}

    def checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in allowed:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Недостатньо прав для цієї дії")
        return user

    return checker


require_admin = require_roles(UserRole.ADMIN)
require_analyst_or_admin = require_roles(UserRole.ANALYST, UserRole.ADMIN)
