from __future__ import annotations

from datetime import date
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings
import app.core.http_security as http_security
from app.core.http_security import RateLimitMiddleware, SecurityHeadersMiddleware
from app.core.security import (
    create_oauth_nonce,
    create_oauth_state,
    decode_oauth_state,
    hash_password,
    hash_session_token,
    verify_oauth_nonce,
)
from app.db.session import Base
from app.models.entities import AuthSession, StudyGroup, User, UserRole
from app.services.group_service import GroupService
from app.services.session_service import SessionService


@pytest.fixture()
def db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as session:
        yield session


def test_public_groups_expose_only_registration_fields(db):
    group = StudyGroup(
        name="SEC-01",
        subject="Сети",
        semester="2026/2027 · осень",
        yandex_public_url="https://disk.yandex.ru/i/secret",
        yandex_disk_path="disk:/secret.xlsx",
        yandex_sheet_name="Баллы",
    )
    db.add(group)
    db.commit()

    payload = GroupService(db).public_groups()
    assert payload == [
        {
            "id": group.id,
            "name": "SEC-01",
            "subject": "Сети",
            "semester": "2026/2027 · осень",
        }
    ]
    assert "yandex_public_url" not in payload[0]
    assert "teachers" not in payload[0]
    assert "students_count" not in payload[0]


def test_server_side_session_is_revocable_and_database_stores_only_hash(db):
    user = User(
        email="session@test.local",
        password_hash=hash_password("password123"),
        first_name="Иван",
        last_name="Иванов",
        role=UserRole.STUDENT,
    )
    db.add(user)
    db.commit()

    raw, item = SessionService(db).create(user, remember=False)
    stored = db.scalar(select(AuthSession).where(AuthSession.id == item.id))
    assert stored is not None
    assert stored.token_hash == hash_session_token(raw)
    assert raw != stored.token_hash

    authenticated, _ = SessionService(db).authenticate(raw)
    assert authenticated is not None and authenticated.id == user.id

    assert SessionService(db).revoke(raw) is True
    authenticated, _ = SessionService(db).authenticate(raw)
    assert authenticated is None


def test_oauth_state_is_bound_to_browser_nonce():
    nonce = create_oauth_nonce()
    state = create_oauth_state(42, nonce)
    payload = decode_oauth_state(state)
    assert payload["user_id"] == 42
    assert verify_oauth_nonce(nonce, payload["nonce_hash"]) is True
    assert verify_oauth_nonce("another-browser", payload["nonce_hash"]) is False
    assert verify_oauth_nonce(None, payload["nonce_hash"]) is False


def test_production_refuses_insecure_cookie_or_default_secrets():
    with pytest.raises(RuntimeError, match="COOKIE_SECURE"):
        Settings(
            app_env="production",
            cookie_secure=False,
            secret_key="x" * 64,
            bootstrap_admin_password="a-strong-admin-password",
        ).validate_for_startup()

    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        Settings(
            app_env="production",
            cookie_secure=True,
            secret_key="short",
            bootstrap_admin_password="a-strong-admin-password",
        ).validate_for_startup()

    Settings(
        app_env="production",
        cookie_secure=True,
        secret_key="x" * 64,
        bootstrap_admin_password="a-strong-admin-password",
        bootstrap_admin_email="admin@example.test",
    ).validate_for_startup()


def test_rate_limit_and_security_headers(monkeypatch):
    fake_settings = SimpleNamespace(
        rate_limit_enabled=True,
        login_rate_limit=2,
        login_rate_window_seconds=60,
        register_rate_limit=4,
        register_rate_window_seconds=3600,
        yandex_sync_rate_limit=12,
        yandex_sync_rate_window_seconds=60,
        security_headers_enabled=True,
        csp_report_only=False,
        is_production=False,
    )
    monkeypatch.setattr(http_security, "get_settings", lambda: fake_settings)

    app = FastAPI()
    app.add_middleware(RateLimitMiddleware)
    app.add_middleware(SecurityHeadersMiddleware)

    @app.post("/api/auth/login")
    def fake_login():
        return {"ok": True}

    client = TestClient(app)
    assert client.post("/api/auth/login").status_code == 200
    assert client.post("/api/auth/login").status_code == 200
    blocked = client.post("/api/auth/login")
    assert blocked.status_code == 429
    assert blocked.headers["retry-after"]
    assert blocked.headers["x-content-type-options"] == "nosniff"
    assert blocked.headers["x-frame-options"] == "DENY"
    assert "frame-ancestors 'none'" in blocked.headers["content-security-policy"]

