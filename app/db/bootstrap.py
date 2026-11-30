from __future__ import annotations

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.session import SessionLocal
from app.db.user_repository import UserRepository
from app.models.entities import User, UserRole


def bootstrap_admin() -> None:
    settings = get_settings()
    if not settings.bootstrap_admin_email or not settings.bootstrap_admin_password:
        return
    with SessionLocal() as db:
        users = UserRepository(db)
        existing = users.by_email(settings.bootstrap_admin_email)
        if existing:
            return
        parts = settings.bootstrap_admin_name.strip().split()
        first = parts[0] if parts else "Администратор"
        last = " ".join(parts[1:]) if len(parts) > 1 else "Сервиса"
        user = User(
            email=settings.bootstrap_admin_email.lower(),
            password_hash=hash_password(settings.bootstrap_admin_password),
            first_name=first,
            last_name=last,
            role=UserRole.ADMIN,
        )
        db.add(user)
        db.commit()
