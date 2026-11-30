from __future__ import annotations

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.config import DEMO_ACCOUNTS, get_settings
from app.db.session import get_db
from app.models.entities import User, UserRole
from app.services.session_service import SessionService


def get_current_user(
    request: Request,
    db: Session = Depends(get_db),
) -> User:
    raw_token = request.cookies.get(SessionService(db).settings.cookie_name)
    user, _session = SessionService(db).authenticate(raw_token)
    if not user:
        raise AppError("Сессия истекла, отозвана или повреждена", 401)
    if get_settings().demo_mode and DEMO_ACCOUNTS.get(user.email.lower()) != user.role.value:
        raise AppError("Аккаунт недоступен в демо", 403)
    return user


def require_teacher(user: User = Depends(get_current_user)) -> User:
    if user.role not in {UserRole.TEACHER, UserRole.ADMIN}:
        raise AppError("Нужна роль преподавателя", 403)
    return user


def require_teacher_only(user: User = Depends(get_current_user)) -> User:
    if user.role != UserRole.TEACHER:
        raise AppError("Нужна роль преподавателя", 403)
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != UserRole.ADMIN:
        raise AppError("Нужна роль администратора", 403)
    return user
