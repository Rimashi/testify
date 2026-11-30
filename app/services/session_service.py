from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import create_session_token, hash_session_token
from app.db.auth_session_repository import AuthSessionRepository
from app.db.user_repository import UserRepository
from app.models.entities import AuthSession, User


class SessionService:
    def __init__(self, db: Session):
        self.db = db
        self.sessions = AuthSessionRepository(db)
        self.users = UserRepository(db)
        self.settings = get_settings()

    def create(self, user: User, remember: bool = False) -> tuple[str, AuthSession]:
        raw_token = create_session_token()
        now = datetime.now(timezone.utc)
        lifetime = (
            timedelta(days=self.settings.remember_session_days)
            if remember
            else timedelta(hours=self.settings.session_hours)
        )
        # Opportunistic cleanup keeps the table bounded without a background job.
        self.sessions.delete_expired(now - timedelta(days=1))
        item = AuthSession(
            user_id=user.id,
            token_hash=hash_session_token(raw_token),
            created_at=now,
            expires_at=now + lifetime,
            last_seen_at=now,
        )
        self.sessions.create(item)
        self.db.commit()
        return raw_token, item

    def authenticate(self, raw_token: str | None) -> tuple[User | None, AuthSession | None]:
        if not raw_token:
            return None, None
        item = self.sessions.by_token_hash(hash_session_token(raw_token))
        if not item:
            return None, None
        now = datetime.now(timezone.utc)
        expires_at = item.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if item.revoked_at is not None or expires_at <= now:
            return None, item
        user = self.users.by_id(item.user_id)
        if not user or not user.is_active:
            return None, item
        # This write is intentionally coarse to avoid one UPDATE per request.
        if item.last_seen_at is None or (now - self._aware(item.last_seen_at)) >= timedelta(minutes=15):
            item.last_seen_at = now
            self.db.commit()
        return user, item

    def revoke(self, raw_token: str | None) -> bool:
        if not raw_token:
            return False
        item = self.sessions.by_token_hash(hash_session_token(raw_token))
        if not item or item.revoked_at is not None:
            return False
        self.sessions.revoke(item, datetime.now(timezone.utc))
        self.db.commit()
        return True

    @staticmethod
    def _aware(value: datetime) -> datetime:
        return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)
