from __future__ import annotations

from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.entities import AuthSession


class AuthSessionRepository:
    def __init__(self, db: Session):
        self.db = db

    def by_token_hash(self, token_hash: str) -> AuthSession | None:
        return self.db.scalar(
            select(AuthSession).where(AuthSession.token_hash == token_hash)
        )

    def create(self, item: AuthSession) -> AuthSession:
        self.db.add(item)
        self.db.flush()
        return item

    def revoke(self, item: AuthSession, when: datetime) -> None:
        item.revoked_at = when

    def revoke_all_for_user(self, user_id: int, when: datetime) -> int:
        rows = self.db.scalars(
            select(AuthSession).where(
                AuthSession.user_id == user_id,
                AuthSession.revoked_at.is_(None),
            )
        ).all()
        for item in rows:
            item.revoked_at = when
        return len(rows)

    def delete_expired(self, before: datetime) -> int:
        result = self.db.execute(
            delete(AuthSession).where(AuthSession.expires_at < before)
        )
        return int(result.rowcount or 0)
