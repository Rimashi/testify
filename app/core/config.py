from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache

from dotenv import load_dotenv
from sqlalchemy.engine import make_url
from pathlib import Path

load_dotenv()

DEMO_ACCOUNTS = {
    "student@example.com": "student",
    "author@example.com": "student",
    "teacher@example.com": "teacher",
    "teacher2@example.com": "teacher",
}

_DEV_SECRET = "dev-secret-change-me-please-at-least-32-bytes"
_DEV_ADMIN_PASSWORD = "admin12345"
_UNSAFE_SECRET_VALUES = {_DEV_SECRET, "replace-with-a-long-random-secret-at-least-32-bytes", "PASTE_64_BYTE_RANDOM_SECRET_HERE"}
_UNSAFE_ADMIN_PASSWORDS = {_DEV_ADMIN_PASSWORD, "change-this-password", "replace-with-a-strong-admin-password", "PASTE_STRONG_ADMIN_PASSWORD_HERE"}


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    app_name: str = os.getenv("APP_NAME", "Testify")
    app_env: str = os.getenv("APP_ENV", "development").strip().lower()
    secret_key: str = os.getenv("SECRET_KEY", _DEV_SECRET)
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./ballplus.db")

    demo_mode: bool = _env_bool("DEMO_MODE", False)

    # Server-side sessions. The browser only stores an opaque random token;
    # only its SHA-256 hash is stored in the database.
    session_hours: int = int(os.getenv("SESSION_HOURS", "12"))
    remember_session_days: int = int(os.getenv("REMEMBER_SESSION_DAYS", "7"))
    cookie_secure: bool = _env_bool("COOKIE_SECURE", False)
    cookie_name: str = os.getenv("SESSION_COOKIE_NAME", "testify_session")

    auto_create_tables: bool = _env_bool("AUTO_CREATE_TABLES", True)
    bootstrap_admin_email: str = os.getenv("BOOTSTRAP_ADMIN_EMAIL", "admin@ballplus.ru")
    bootstrap_admin_password: str = os.getenv("BOOTSTRAP_ADMIN_PASSWORD", _DEV_ADMIN_PASSWORD)
    bootstrap_admin_name: str = os.getenv("BOOTSTRAP_ADMIN_NAME", "Администратор")

    # Lightweight in-process throttling. This deployment runs one Uvicorn process
    # by default. If the project is later scaled horizontally, move this limiter
    # to Redis/reverse-proxy rate limiting so counters are shared.
    rate_limit_enabled: bool = _env_bool("RATE_LIMIT_ENABLED", True)
    login_rate_limit: int = int(os.getenv("LOGIN_RATE_LIMIT", "30"))
    login_rate_window_seconds: int = int(os.getenv("LOGIN_RATE_WINDOW_SECONDS", "60"))
    register_rate_limit: int = int(os.getenv("REGISTER_RATE_LIMIT", "30"))
    register_rate_window_seconds: int = int(os.getenv("REGISTER_RATE_WINDOW_SECONDS", "3600"))
    yandex_sync_rate_limit: int = int(os.getenv("YANDEX_SYNC_RATE_LIMIT", "12"))
    yandex_sync_rate_window_seconds: int = int(os.getenv("YANDEX_SYNC_RATE_WINDOW_SECONDS", "60"))

    # Security headers. HSTS is only emitted in production because browsers cache it.
    security_headers_enabled: bool = _env_bool("SECURITY_HEADERS_ENABLED", True)
    csp_report_only: bool = _env_bool("CSP_REPORT_ONLY", False)

    yandex_client_id: str = os.getenv("YANDEX_CLIENT_ID", "")
    yandex_client_secret: str = os.getenv("YANDEX_CLIENT_SECRET", "")
    yandex_redirect_uri: str = os.getenv(
        "YANDEX_REDIRECT_URI", "http://localhost:8000/api/yandex/callback"
    )
    yandex_scope: str = os.getenv(
        "YANDEX_SCOPE", "cloud_api:disk.read cloud_api:disk.write"
    )
    oauth_state_minutes: int = int(os.getenv("OAUTH_STATE_MINUTES", "10"))
    oauth_nonce_cookie_name: str = os.getenv("OAUTH_NONCE_COOKIE_NAME", "testify_oauth_nonce")

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    def validate_for_startup(self) -> None:
        """Fail closed when a production deployment is obviously unsafe."""
        if self.session_hours <= 0 or self.remember_session_days <= 0:
            raise RuntimeError("SESSION_HOURS and REMEMBER_SESSION_DAYS must be positive")

        if self.demo_mode:
            url = make_url(self.database_url)
            valid_db = (
                url.get_backend_name() == "postgresql" and url.database == "testify_demo"
            ) or (
                not self.is_production and url.get_backend_name() == "sqlite"
                and Path(url.database or "").name == "testify_demo.db"
            )
            if not valid_db:
                raise RuntimeError("DEMO_MODE requires a dedicated testify_demo database")
            if self.yandex_client_id or self.yandex_client_secret:
                raise RuntimeError("DEMO_MODE requires empty Yandex credentials")
            if self.bootstrap_admin_email.strip().lower() in DEMO_ACCOUNTS:
                raise RuntimeError("Demo account cannot be the bootstrap administrator")
            if not self.rate_limit_enabled:
                raise RuntimeError("DEMO_MODE requires rate limiting")

        if self.is_production:
            if not self.cookie_secure:
                raise RuntimeError("COOKIE_SECURE must be true in production")
            if self.secret_key in _UNSAFE_SECRET_VALUES or len(self.secret_key.encode("utf-8")) < 32:
                raise RuntimeError(
                    "SECRET_KEY must be changed and be at least 32 bytes in production"
                )
            if self.bootstrap_admin_password in _UNSAFE_ADMIN_PASSWORDS or len(self.bootstrap_admin_password) < 12:
                raise RuntimeError(
                    "BOOTSTRAP_ADMIN_PASSWORD must be changed and be at least 12 characters in production"
                )
            if not self.bootstrap_admin_email.strip():
                raise RuntimeError("BOOTSTRAP_ADMIN_EMAIL is required in production")


@lru_cache
def get_settings() -> Settings:
    return Settings()
