from __future__ import annotations

import base64
import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from cryptography.fernet import Fernet

from app.core.config import get_settings

_password_hasher = PasswordHasher()
ALGORITHM = "HS256"
COOKIE_NAME = get_settings().cookie_name


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _password_hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False


# ---------------------------------------------------------------------------
# Opaque server-side session tokens
# ---------------------------------------------------------------------------

def create_session_token() -> str:
    """Return a high-entropy token that is safe to store only in the cookie."""
    return secrets.token_urlsafe(48)


def hash_session_token(token: str) -> str:
    """Only this irreversible digest is persisted in the database."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Yandex OAuth state + browser nonce binding
# ---------------------------------------------------------------------------

def create_oauth_nonce() -> str:
    return secrets.token_urlsafe(32)


def _oauth_nonce_hash(nonce: str) -> str:
    return hashlib.sha256(nonce.encode("utf-8")).hexdigest()


def create_oauth_state(user_id: int, nonce: str) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "type": "yandex_oauth_state",
        "purpose": "link",
        "nonce": _oauth_nonce_hash(nonce),
        "iat": now,
        "exp": now + timedelta(minutes=settings.oauth_state_minutes),
    }
    return jwt.encode(payload, settings.secret_key, algorithm=ALGORITHM)


def decode_oauth_state(state: str) -> dict[str, Any]:
    settings = get_settings()
    payload = jwt.decode(state, settings.secret_key, algorithms=[ALGORITHM])
    if payload.get("type") != "yandex_oauth_state":
        raise ValueError("Invalid OAuth state")
    if payload.get("purpose") != "link":
        raise ValueError("Invalid OAuth purpose")
    if not payload.get("nonce"):
        raise ValueError("OAuth nonce is missing")
    return {
        "purpose": "link",
        "user_id": int(payload["sub"]),
        "nonce_hash": str(payload["nonce"]),
    }


def verify_oauth_nonce(nonce: str | None, expected_hash: str) -> bool:
    if not nonce:
        return False
    actual = _oauth_nonce_hash(nonce)
    return secrets.compare_digest(actual, expected_hash)


# ---------------------------------------------------------------------------
# Encryption at rest for Yandex OAuth credentials
# ---------------------------------------------------------------------------

def _fernet() -> Fernet:
    settings = get_settings()
    digest = hashlib.sha256(settings.secret_key.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_secret(value: str | None) -> str | None:
    if not value:
        return None
    return _fernet().encrypt(value.encode("utf-8")).decode("utf-8")


def decrypt_secret(value: str | None) -> str | None:
    if not value:
        return None
    return _fernet().decrypt(value.encode("utf-8")).decode("utf-8")
