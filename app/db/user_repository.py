from __future__ import annotations

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.models.entities import User, UserRole


class UserRepository:
    def __init__(self, db: Session):
        self.db = db

    def by_id(self, user_id: int) -> User | None:
        return self.db.scalar(
            select(User).options(joinedload(User.group)).where(User.id == user_id)
        )

    def by_email(self, email: str) -> User | None:
        return self.db.scalar(
            select(User).options(joinedload(User.group)).where(func.lower(User.email) == email.lower())
        )

    def create(self, user: User) -> User:
        self.db.add(user)
        self.db.flush()
        return user

    def search(self, query: str | None = None, limit: int = 100) -> list[User]:
        stmt = select(User).options(joinedload(User.group)).order_by(User.last_name, User.first_name)
        if query:
            pattern = f"%{query.strip()}%"
            stmt = stmt.where(
                or_(
                    User.email.ilike(pattern),
                    User.first_name.ilike(pattern),
                    User.last_name.ilike(pattern),
                    User.middle_name.ilike(pattern),
                )
            )
        return list(self.db.scalars(stmt.limit(limit)).unique())

    def unassigned_students(self, query: str | None = None, limit: int = 100) -> list[User]:
        stmt = (
            select(User)
            .options(joinedload(User.group))
            .where(
                User.role == UserRole.STUDENT,
                User.group_id.is_(None),
                User.is_active.is_(True),
            )
            .order_by(User.last_name, User.first_name)
        )
        for word in (query or "").split():
            pattern = "%" + word.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            stmt = stmt.where(or_(
                User.email.ilike(pattern, escape="\\"),
                User.first_name.ilike(pattern, escape="\\"),
                User.last_name.ilike(pattern, escape="\\"),
                User.middle_name.ilike(pattern, escape="\\"),
            ))
        return list(self.db.scalars(stmt).unique())

    def set_role(self, user: User, role: UserRole) -> User:
        user.role = role
        self.db.flush()
        return user
