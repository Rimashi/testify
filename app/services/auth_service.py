from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.config import DEMO_ACCOUNTS, get_settings
from app.core.security import hash_password, verify_password
from app.db.group_repository import GroupRepository
from app.db.user_repository import UserRepository
from app.models.entities import User, UserRole
from app.schemas.auth import LoginRequest, RegisterRequest


class AuthService:
    def __init__(self, db: Session):
        self.db = db
        self.users = UserRepository(db)
        self.groups = GroupRepository(db)

    def register(self, data: RegisterRequest) -> User:
        if get_settings().demo_mode:
            raise AppError("Регистрация отключена в публичном демо", 403)
        if self.users.by_email(str(data.email)):
            raise AppError("Пользователь с такой почтой уже зарегистрирован", 409)
        if data.group_id is not None and (
            not (group := self.groups.by_id(data.group_id)) or not group.is_active
        ):
            raise AppError("Учебная группа не найдена", 404)

        user = User(
            email=str(data.email).lower(),
            password_hash=hash_password(data.password),
            first_name=data.first_name.strip(),
            last_name=data.last_name.strip(),
            middle_name=data.middle_name.strip() if data.middle_name else None,
            group_id=data.group_id,
            role=UserRole.STUDENT,
        )
        self.users.create(user)
        self.db.commit()
        self.db.refresh(user)
        return self.users.by_id(user.id) or user

    def authenticate(self, data: LoginRequest) -> User:
        demo = get_settings().demo_mode
        email = str(data.email).lower()
        if demo and email not in DEMO_ACCOUNTS:
            raise AppError("В демо доступны только демонстрационные аккаунты", 403)
        user = self.users.by_email(email)
        if demo and user and user.role.value != DEMO_ACCOUNTS[email]:
            raise AppError("Демонстрационная роль недоступна", 403)
        if not user or not verify_password(data.password, user.password_hash):
            raise AppError("Неверная почта или пароль", 401)
        if not user.is_active:
            raise AppError("Аккаунт отключён администратором", 403)
        return user


def user_to_dict(user: User) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "middle_name": user.middle_name,
        "full_name": user.full_name,
        "role": user.role.value,
        "group_id": user.group_id,
        "group_name": user.group.name if user.group else None,
    }
