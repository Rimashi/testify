from __future__ import annotations

from sqlalchemy.orm import Session

from app.models.entities import User
from app.services.admin_service import AdminService


def users(db: Session, actor: User, query: str | None = None) -> list[dict]:
    return AdminService(db).users_list(actor, query)


def role(db: Session, actor: User, user_id: int, new_role: str) -> dict:
    return AdminService(db).change_role(actor, user_id, new_role)


def group(db: Session, actor: User, user_id: int, group_id: int | None) -> dict:
    return AdminService(db).set_group(actor, user_id, group_id)


def tests(db: Session, actor: User, query: str | None = None, group_id: int | None = None, status: str | None = None) -> list[dict]:
    return AdminService(db).tests_list(actor, query, group_id, status)


def test_detail(db: Session, actor: User, test_id: int) -> dict:
    return AdminService(db).test_detail(actor, test_id)


def activity(db: Session, actor: User) -> list[dict]:
    return AdminService(db).activity(actor)


def deactivate_user(db: Session, actor: User, user_id: int) -> dict:
    return AdminService(db).deactivate_user(actor, user_id)


def restore_user(db: Session, actor: User, user_id: int) -> dict:
    return AdminService(db).restore_user(actor, user_id)


def overview(db: Session, actor: User) -> dict:
    return AdminService(db).overview(actor)


def groups(db: Session, actor: User) -> list[dict]:
    return AdminService(db).groups_list(actor)


def teachers(db: Session, actor: User) -> list[dict]:
    return AdminService(db).teachers_list(actor)


def set_group_teacher(db: Session, actor: User, group_id: int, teacher_id: int | None) -> dict:
    return AdminService(db).set_group_teacher(actor, group_id, teacher_id)


def backup(db: Session, actor: User) -> dict:
    return AdminService(db).backup(actor)
