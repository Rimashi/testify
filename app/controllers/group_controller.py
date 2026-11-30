from __future__ import annotations

from sqlalchemy.orm import Session

from app.models.entities import User
from app.schemas.groups import GroupCreate, GroupSpreadsheetUpdate
from app.services.group_service import GroupService


def public_groups(db: Session) -> list[dict]:
    return GroupService(db).public_groups()


def create_group(db: Session, actor: User, data: GroupCreate) -> dict:
    service = GroupService(db)
    return service.serialize(service.create(actor, data))


def teacher_groups(db: Session, actor: User) -> list[dict]:
    service = GroupService(db)
    return [service.serialize(group) for group in service.teacher_groups(actor)]


def update_spreadsheet(db: Session, actor: User, group_id: int, data: GroupSpreadsheetUpdate) -> dict:
    service = GroupService(db)
    return service.serialize(service.update_spreadsheet(actor, group_id, data))


def assign_teacher(db: Session, actor: User, group_id: int, teacher_id: int) -> dict:
    GroupService(db).assign_teacher(actor, group_id, teacher_id)
    return {"message": "Преподаватель назначен"}


def unassigned(db, actor, query):
    return GroupService(db).unassigned_students(actor, query)


def members(db, actor, group_id):
    return GroupService(db).members(actor, group_id)


def rename(db, actor, group_id, name):
    return GroupService(db).rename(actor, group_id, name)


def remove(db, actor, group_id):
    return GroupService(db).remove(actor, group_id)


def move(db, actor, data):
    return GroupService(db).move_student(actor, data.user_id, data.source_group_id, data.target_group_id)
