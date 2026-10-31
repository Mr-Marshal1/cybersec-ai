"""Керування користувачами. Усі операції доступні лише адміністратору."""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import require_admin
from app.models import User
from app.models.enums import UserRole
from app.schemas.auth import UserCreate, UserOut, UserUpdate
from app.security import hash_password
from app.services.audit import log_event

router = APIRouter(prefix="/users", tags=["users"])


@router.get("", response_model=list[UserOut])
def list_users(db: Session = Depends(get_db), admin: User = Depends(require_admin)) -> list[User]:
    return list(db.scalars(select(User).order_by(User.id)))


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(payload: UserCreate, db: Session = Depends(get_db), admin: User = Depends(require_admin)) -> User:
    """Створення користувача адміністратором. Публічної реєстрації немає навмисно."""
    email = payload.email.lower()
    if db.scalar(select(User.id).where(User.email == email)) is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Користувач з таким email уже існує")

    user = User(
        email=email,
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
        role=payload.role.value,
    )
    db.add(user)
    try:
        db.flush()
        log_event(db, admin.id, "user.create", "user", user.id, {"email": email, "role": user.role})
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Користувач з таким email уже існує")
    db.refresh(user)
    return user


@router.patch("/{user_id}", response_model=UserOut)
def update_user(
    user_id: int,
    payload: UserUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> User:
    """Зміна ролі або активності акаунта (деактивація замість видалення)."""
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Користувача не знайдено")

    if user.id == admin.id and (
        payload.is_active is False or (payload.role is not None and payload.role != UserRole.ADMIN)
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Адміністратор не може деактивувати себе або знизити собі роль",
        )

    changes: dict = {}
    if payload.role is not None and payload.role.value != user.role:
        user.role = payload.role.value
        changes["role"] = user.role
    if payload.is_active is not None and payload.is_active != user.is_active:
        user.is_active = payload.is_active
        changes["is_active"] = user.is_active

    if changes:
        log_event(db, admin.id, "user.update", "user", user.id, changes)
    db.commit()
    db.refresh(user)
    return user
