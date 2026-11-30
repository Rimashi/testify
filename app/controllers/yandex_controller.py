from __future__ import annotations

from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.entities import User
from app.services.yandex_service import YandexService


def connect_url(db: Session, actor: User) -> JSONResponse:
    url, nonce = YandexService(db).connect_url(actor)
    settings = get_settings()
    response = JSONResponse({"url": url})
    response.set_cookie(
        settings.oauth_nonce_cookie_name,
        nonce,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=settings.oauth_state_minutes * 60,
        path="/api/yandex",
    )
    return response


def callback(
    db: Session,
    actor: User,
    code: str,
    state: str,
    browser_nonce: str | None,
) -> RedirectResponse:
    YandexService(db).handle_callback(actor, code, state, browser_nonce)
    response = RedirectResponse(url="/teacher?yandex=connected", status_code=303)
    response.delete_cookie(get_settings().oauth_nonce_cookie_name, path="/api/yandex")
    return response


def status(db: Session, actor: User) -> dict:
    return YandexService(db).connection_status(actor)


def sync(db: Session, actor: User, group_id: int) -> dict:
    return YandexService(db).sync_group(actor, group_id)


def disconnect(db: Session, actor: User) -> dict:
    return YandexService(db).disconnect(actor)
