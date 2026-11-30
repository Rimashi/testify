from __future__ import annotations

from sqlalchemy.orm import Session

from app.models.entities import User
from app.schemas.tests import AccessOverrideIn, TestScheduleUpdate
from app.services.teacher_service import TeacherService
from app.services.test_service import TestService


def overview(db: Session, actor: User) -> dict:
    return TeacherService(db).overview(actor)


def students(db: Session, actor: User, group_id: int) -> list[dict]:
    return TeacherService(db).students(actor, group_id)


def tests(db: Session, actor: User, group_id: int) -> list[dict]:
    return TeacherService(db).group_tests(actor, group_id)


def student_scores(db: Session, actor: User, group_id: int, user_id: int) -> dict:
    return TeacherService(db).student_scores(actor, group_id, user_id)


def grant_access(db: Session, actor: User, test_id: int, data: AccessOverrideIn) -> dict:
    return TeacherService(db).grant_access(actor, test_id, data)


def unassigned_students(db: Session, actor: User, query: str | None = None) -> list[dict]:
    from app.services.group_service import GroupService
    return GroupService(db).unassigned_students(actor, query)


def assign_student(db: Session, actor: User, group_id: int, user_id: int) -> dict:
    from app.services.group_service import GroupService
    return GroupService(db).assign_student(actor, group_id, user_id)


def test_detail(db: Session, actor: User, test_id: int) -> dict:
    return TeacherService(db).test_detail(actor, test_id)


def update_schedule(db: Session, actor: User, test_id: int, data: TestScheduleUpdate) -> dict:
    return TeacherService(db).update_schedule(actor, test_id, data)


def reset_attempt(db: Session, actor: User, attempt_id: int) -> dict:
    return TeacherService(db).reset_attempt(actor, attempt_id)
