from dataclasses import replace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings
from app.core.security import hash_password
from app.db.session import Base, get_db
from app.main import app
from app.models.entities import User, UserRole
from app.services.session_service import SessionService


def test_demo_startup_validation():
    settings = Settings(demo_mode=True, app_env="development", database_url="sqlite:///testify_demo.db", yandex_client_id="", yandex_client_secret="", rate_limit_enabled=True, bootstrap_admin_email="admin@example.com")
    settings.validate_for_startup()
    for overrides, message in [
        ({"database_url": "sqlite:///ballplus.db"}, "dedicated"),
        ({"yandex_client_id": "client"}, "Yandex"),
        ({"bootstrap_admin_email": "teacher@example.com"}, "administrator"),
        ({"rate_limit_enabled": False}, "rate limiting"),
        ({"app_env": "production"}, "dedicated"),
    ]:
        with pytest.raises(RuntimeError, match=message):
            replace(settings, **overrides).validate_for_startup()


@pytest.fixture
def demo(monkeypatch):
    # Patch the cached settings getter result through the class default only
    # via the actual module globals which use it.
    settings = replace(get_settings(), demo_mode=True, cookie_secure=False)
    import app.api.deps as deps
    import app.api.pages as pages
    import app.core.http_security as security
    import app.services.auth_service as auth
    import app.controllers.auth_controller as controller
    import app.services.session_service as sessions
    for module in (deps, pages, security, auth, controller, sessions):
        monkeypatch.setattr(module, "get_settings", lambda: settings)
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as db:
        for email, role in [("student@example.com", UserRole.STUDENT), ("teacher@example.com", UserRole.TEACHER), ("admin@example.com", UserRole.ADMIN), ("other@example.com", UserRole.STUDENT)]:
            db.add(User(email=email, role=role, password_hash=hash_password("password123"), first_name="Demo", last_name="User"))
        db.commit()
        from sqlalchemy import select
        admin = db.scalar(select(User).where(User.email == "admin@example.com"))
        admin_token, _ = SessionService(db).create(admin)
    def override():
        with Session(engine, expire_on_commit=False) as db:
            yield db
    app.dependency_overrides[get_db] = override
    # Do not run lifespan: this test must never touch the configured database.
    client = TestClient(app)
    try:
        yield client, admin_token, settings
    finally:
        app.dependency_overrides.pop(get_db, None)
        client.close()
        engine.dispose()


def test_demo_login_and_backend_restrictions(demo):
    client, admin_token, settings = demo
    page = client.get("/login")
    assert page.status_code == 200 and 'data-demo-email="student@example.com"' in page.text
    assert 'id="register-form"' not in page.text
    assert client.post("/api/auth/register", json={}).status_code == 403
    for email in ("admin@example.com", "other@example.com"):
        assert client.post("/api/auth/login", json={"email": email, "password": "password123"}).status_code == 403
    client.cookies.set(settings.cookie_name, admin_token)
    assert client.get("/api/auth/me").status_code == 403
    client.cookies.clear()
    response = client.post("/api/auth/login", json={"email": "teacher@example.com", "password": "password123"})
    assert response.status_code == 200
    assert "Max-Age" not in response.headers["set-cookie"]
    assert client.get("/api/auth/me").json()["role"] == "teacher"
    for method, path in [("GET", "/api/admin/overview"), ("GET", "/api/yandex/connect-url"), ("GET", "/api/yandex/callback"), ("DELETE", "/api/groups/1"), ("POST", "/api/tests"), ("PATCH", "/api/tests/1"), ("DELETE", "/api/teacher/attempts/1"), ("POST", "/api/library/tests/1/assign")]:
        assert client.request(method, path).status_code == 403
    assert client.get("/api/yandex/status").json() == {"connected": False}
    assert client.get("/api/groups/managed").status_code == 200
    assert client.post("/api/auth/logout").status_code == 200
    assert client.post("/api/auth/login", json={"email": "student@example.com", "password": "password123"}).status_code == 200
    # A nonexistent test reaches the actual attempt handler (404, not demo denial).
    assert client.post("/api/tests/999/attempts/start").status_code == 404


def test_normal_mode_keeps_registration_and_login_form(monkeypatch):
    import app.api.pages as pages
    import app.core.http_security as security
    settings = replace(get_settings(), demo_mode=False)
    monkeypatch.setattr(pages, "get_settings", lambda: settings)
    monkeypatch.setattr(security, "get_settings", lambda: settings)
    client = TestClient(app)
    page = client.get("/login")
    assert 'id="register-form"' in page.text
    assert 'data-demo-email=' not in page.text
    # Validation, not a demo restriction, handles malformed registration.
    assert client.post("/api/auth/register", json={}).status_code == 422
