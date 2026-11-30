from __future__ import annotations

from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.entities import User
from app.schemas.auth import LoginRequest, RegisterRequest
from app.services.auth_service import AuthService, user_to_dict
from app.services.session_service import SessionService


def _cookie_max_age(remember: bool) -> int | None:
    if not remember:
        return None
    return get_settings().remember_session_days * 24 * 3600


def _set_session_cookie(response: JSONResponse, token: str, remember: bool) -> None:
    settings = get_settings()
    response.set_cookie(
        settings.cookie_name,
        token,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        max_age=_cookie_max_age(remember),
        path="/",
    )


def register(db: Session, data: RegisterRequest) -> JSONResponse:
    user = AuthService(db).register(data)
    token, _ = SessionService(db).create(user, remember=False)
    response = JSONResponse({"user": user_to_dict(user)})
    _set_session_cookie(response, token, remember=False)
    return response


def login(db: Session, data: LoginRequest) -> JSONResponse:
    user = AuthService(db).authenticate(data)
    remember = bool(data.remember) and not get_settings().demo_mode
    token, _ = SessionService(db).create(user, remember=remember)
    response = JSONResponse({"user": user_to_dict(user)})
    _set_session_cookie(response, token, remember=remember)
    return response


def logout(db: Session, raw_token: str | None) -> JSONResponse:
    settings = get_settings()
    SessionService(db).revoke(raw_token)
    response = JSONResponse({"message": "Вы вышли из аккаунта"})
    response.delete_cookie(settings.cookie_name, path="/")
    return response


def me(user: User) -> dict:
    return user_to_dict(user)
