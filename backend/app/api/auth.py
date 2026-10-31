"""Ендпоінти автентифікації: вхід і інформація про поточного користувача."""
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user
from app.models import User
from app.schemas.auth import Token, UserOut
from app.security import create_access_token, verify_against_dummy, verify_password
from app.services.audit import log_event

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=Token)
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)) -> Token:
    """Вхід за email (поле username) і паролем. Повертає JWT-токен доступу."""
    email = form.username.strip().lower()
    user = db.scalar(select(User).where(User.email == email))

    if user is None:
        verify_against_dummy(form.password)  # вирівнюємо час відповіді
        authenticated = False
    else:
        authenticated = verify_password(form.password, user.password_hash) and user.is_active

    if not authenticated:
        # Однакове повідомлення для всіх причин відмови: не розкриваємо, чи існує такий email
        log_event(db, None, "auth.login_failed", "user", user.id if user else None, {"email": email})
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Невірний email або пароль",
            headers={"WWW-Authenticate": "Bearer"},
        )

    log_event(db, user.id, "auth.login", "user", user.id)
    db.commit()
    return Token(access_token=create_access_token(user.id))


@router.get("/me", response_model=UserOut)
def read_current_user(user: User = Depends(get_current_user)) -> User:
    """Дані користувача, якому належить токен."""
    return user
