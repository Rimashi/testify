from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.security import hash_password
from app.db.group_repository import GroupRepository
from app.db.session import Base
from app.models.entities import StudyGroup, User, UserRole
from app.schemas.tests import AuthorAdd, QuestionCreate, TestCreate as CreateTestSchema
from app.services.attempt_service import AttemptService
from app.services.dashboard_service import DashboardService
from app.services.teacher_service import TeacherService
from app.services.test_service import TestService as BallTestService


@pytest.fixture()
def db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as session:
        yield session


def user(db, email, first, last, role=UserRole.STUDENT, group_id=None):
    item = User(
        email=email,
        password_hash=hash_password("password123"),
        first_name=first,
        last_name=last,
        role=role,
        group_id=group_id,
    )
    db.add(item)
    db.flush()
    return item


def radio(prompt):
    return QuestionCreate(
        type="radio",
        prompt=prompt,
        choices=["Нет", "Да"],
        correct_answer=1,
    )


def build_two_author_test(db):
    teacher = user(db, "teacher32@test.local", "Анна", "Смирнова", UserRole.TEACHER)
    group = StudyGroup(
        name="V32-01",
        subject="Компьютерные сети",
        semester="2026/2027 · осень",
        created_by_id=teacher.id,
    )
    db.add(group)
    db.flush()
    GroupRepository(db).assign_teacher(group.id, teacher.id)
    qualified = user(db, "qualified@test.local", "Иван", "Иванов", group_id=group.id)
    unqualified = user(db, "unqualified@test.local", "Пётр", "Петров", group_id=group.id)
    db.commit()

    tests = BallTestService(db)
    test = tests.create(
        qualified,
        CreateTestSchema(
            group_id=group.id,
            title="Квотный тест",
            lesson_date=date(2026, 10, 5),
        ),
    )
    tests.add_author(qualified, test.id, AuthorAdd(user_id=unqualified.id))
    for i in range(10):
        tests.add_question(qualified, test.id, radio(f"Q-qualified-{i}"))
    for i in range(7):
        tests.add_question(unqualified, test.id, radio(f"Q-unqualified-{i}"))
    tests.submit_review(qualified, test.id)
    tests.publish(teacher, test.id)

    published = tests.tests.by_id(test.id, full=True)
    published.opens_at = datetime.now(timezone.utc) - timedelta(minutes=5)
    published.closes_at = datetime.now(timezone.utc) + timedelta(hours=2)
    published.duration_minutes = 0
    db.commit()
    return teacher, group, qualified, unqualified, published


def test_unqualified_coauthor_automatically_can_take_published_test(db):
    _, _, qualified, unqualified, test = build_two_author_test(db)

    dashboard = DashboardService(db).dashboard(unqualified)
    assert test.id in {item["id"] for item in dashboard["available_tests"]}

    started = AttemptService(db).start(unqualified, test.id)
    assert started["attempt_id"]
    # Only the qualified author's questions are included in the published test.
    assert len(started["questions"]) == 10

    qualified_dashboard = DashboardService(db).dashboard(qualified)
    assert test.id not in {item["id"] for item in qualified_dashboard["available_tests"]}


def test_teacher_student_score_breakdown_groups_points_by_test(db):
    teacher, group, _, unqualified, test = build_two_author_test(db)
    attempts = AttemptService(db)
    started = attempts.start(unqualified, test.id)
    for question in started["questions"]:
        attempts.save_answer(unqualified, started["attempt_id"], question["id"], 1)
    result = attempts.submit(unqualified, started["attempt_id"])
    assert result["score"] == 3

    payload = TeacherService(db).student_scores(teacher, group.id, unqualified.id)
    assert payload["student"]["id"] == unqualified.id
    assert payload["total"] == 3
    assert len(payload["items"]) == 1
    item = payload["items"][0]
    assert item["test_id"] == test.id
    assert item["author_points"] == 0
    assert item["attempt_points"] == 3
    assert item["total"] == 3
    assert item["percentage"] == 100.0
