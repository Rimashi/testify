from datetime import date

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.security import hash_password
from app.db.group_repository import GroupRepository
from app.db.session import Base
from app.models.entities import StudyGroup, User, UserRole
from app.schemas.admin import GroupTeacherUpdate
from app.schemas.groups import GroupCreate
from app.schemas.tests import QuestionCreate, TestCreate as CreateTestSchema
from app.services.admin_service import AdminService
from app.services.group_service import GroupService
from app.services.teacher_service import TeacherService
from app.services.test_service import TestService as BallTestService


@pytest.fixture()
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as session:
        yield session


def user(db, email, first, last, role=UserRole.STUDENT, group_id=None):
    obj = User(email=email, password_hash=hash_password("password123"), first_name=first, last_name=last, role=role, group_id=group_id)
    db.add(obj); db.flush(); return obj


def test_teacher_test_auto_lesson_number_and_detail_contains_access_overrides(db):
    teacher = user(db, "t@x.test", "Анна", "Смирнова", UserRole.TEACHER)
    student = user(db, "s@x.test", "Евгений", "Иванов")
    group = StudyGroup(name="INT-01", subject="Сети", semester="2026/2027 · осень", created_by_id=teacher.id)
    db.add(group); db.flush(); GroupRepository(db).assign_teacher(group.id, teacher.id); student.group_id = group.id; db.commit()
    service = BallTestService(db)
    first = service.create(teacher, CreateTestSchema(group_id=group.id, title="Первый", lesson_date=date(2026, 9, 1)))
    second = service.create(teacher, CreateTestSchema(group_id=group.id, title="Второй", lesson_date=date(2026, 9, 2)))
    assert first.lesson_number == 1
    assert second.lesson_number == 2
    service.add_question(teacher, first.id, QuestionCreate(type="radio", prompt="Q", choices=["A", "B"], correct_answer=1))
    detail = TeacherService(db).test_detail(teacher, first.id)
    assert detail["access_overrides"] == []
    assert detail["teacher_created"] is True


def test_admin_can_create_group_and_replace_primary_teacher(db):
    admin = user(db, "admin@x.test", "Админ", "Системный", UserRole.ADMIN)
    t1 = user(db, "t1@x.test", "Анна", "Смирнова", UserRole.TEACHER)
    t2 = user(db, "t2@x.test", "Максим", "Ковалёв", UserRole.TEACHER)
    db.commit()
    gs = GroupService(db)
    group = gs.create(admin, GroupCreate(name="ADM-01", subject="Криптография"))
    payload = gs.set_primary_teacher(admin, group.id, t1.id)
    assert [x["id"] for x in payload["teachers"]] == [t1.id]
    payload = gs.set_primary_teacher(admin, group.id, t2.id)
    assert [x["id"] for x in payload["teachers"]] == [t2.id]
    overview = AdminService(db).overview(admin)
    assert overview["teachers"] == 2
    assert overview["groups"] == 1
