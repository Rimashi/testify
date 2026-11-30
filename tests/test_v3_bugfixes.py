from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.errors import AppError
from app.core.security import hash_password
from app.db.attempt_repository import AttemptRepository
from app.db.group_repository import GroupRepository
from app.db.score_repository import ScoreRepository
from app.db.session import Base
from app.models.entities import ScoreKind, StudyGroup, User, UserRole
from app.schemas.tests import AccessOverrideIn, QuestionCreate, TestCreate as CreateTestSchema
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


def make_user(db, email, first, last, role=UserRole.STUDENT, group_id=None):
    obj = User(
        email=email,
        password_hash=hash_password("password123"),
        first_name=first,
        last_name=last,
        role=role,
        group_id=group_id,
    )
    db.add(obj)
    db.flush()
    return obj


def setup_group(db):
    teacher = make_user(db, "teacher@bug.test", "Анна", "Смирнова", UserRole.TEACHER)
    group = StudyGroup(
        name="BUG-01",
        subject="Компьютерные сети",
        semester="2026/2027 · осень",
        created_by_id=teacher.id,
    )
    db.add(group)
    db.flush()
    GroupRepository(db).assign_teacher(group.id, teacher.id)
    author = make_user(db, "author@bug.test", "Евгений", "Иванов", group_id=group.id)
    student = make_user(db, "student@bug.test", "Максим", "Петров", group_id=group.id)
    db.commit()
    return teacher, group, author, student


def radio(prompt):
    return QuestionCreate(
        type="radio",
        prompt=prompt,
        choices=["Нет", "Да"],
        correct_answer=1,
    )


def test_student_cannot_submit_review_until_some_author_has_ten_questions(db):
    _, group, author, _ = setup_group(db)
    service = BallTestService(db)
    test = service.create(
        author,
        CreateTestSchema(group_id=group.id, title="Квота", lesson_date=date(2026, 9, 30)),
    )
    for i in range(9):
        service.add_question(author, test.id, radio(f"Q{i}"))

    with pytest.raises(AppError) as exc:
        service.submit_review(author, test.id)
    assert exc.value.status_code == 400
    assert "минимум 10" in exc.value.message
    assert service.tests.by_id(test.id).status.value == "draft"

    service.add_question(author, test.id, radio("Q9"))
    payload = service.submit_review(author, test.id)
    assert payload["status"] == "review"


def make_published_teacher_test(db, teacher, group, title="Повторное прохождение"):
    service = BallTestService(db)
    test = service.create(
        teacher,
        CreateTestSchema(group_id=group.id, title=title, lesson_date=date(2026, 10, 1)),
    )
    service.add_question(teacher, test.id, radio("Правильный ответ — Да"))
    service.submit_review(teacher, test.id)
    service.publish(teacher, test.id)
    test = service.tests.by_id(test.id, full=True)
    test.opens_at = datetime.now(timezone.utc) - timedelta(minutes=5)
    test.closes_at = datetime.now(timezone.utc) + timedelta(hours=2)
    test.duration_minutes = 20
    db.commit()
    return test


def complete_attempt(db, student, test_id):
    attempts = AttemptService(db)
    started = attempts.start(student, test_id)
    question_id = started["questions"][0]["id"]
    attempts.save_answer(student, started["attempt_id"], question_id, 1)
    result = attempts.submit(student, started["attempt_id"])
    return result


def test_individual_access_reopens_completed_test_and_replaces_old_attempt(db):
    teacher, group, _, student = setup_group(db)
    test = make_published_teacher_test(db, teacher, group)
    first = complete_attempt(db, student, test.id)
    old_attempt_id = first["attempt_id"]
    assert ScoreRepository(db).get(student.id, test.id, ScoreKind.ATTEMPT) is not None

    result = TeacherService(db).grant_access(
        teacher,
        test.id,
        AccessOverrideIn(
            user_id=student.id,
            opens_at=datetime.now(timezone.utc) - timedelta(minutes=1),
            closes_at=datetime.now(timezone.utc) + timedelta(hours=1),
        ),
    )
    assert result["attempt_reset"] is True
    assert AttemptRepository(db).by_id(old_attempt_id) is None
    assert AttemptRepository(db).by_test_user(test.id, student.id) is None
    assert ScoreRepository(db).get(student.id, test.id, ScoreKind.ATTEMPT) is None

    dashboard = DashboardService(db).dashboard(student)
    assert test.id in {item["id"] for item in dashboard["available_tests"]}

    second = AttemptService(db).start(student, test.id)
    assert second["attempt_id"]
    assert second["answers"] == {}


def test_teacher_can_delete_published_test_even_when_attempts_exist(db):
    teacher, group, _, student = setup_group(db)
    test = make_published_teacher_test(db, teacher, group, title="Удаляемый")
    result = complete_attempt(db, student, test.id)
    attempt_id = result["attempt_id"]

    service = BallTestService(db)
    assert service.tests.attempt_count(test.id) == 1
    service.delete(teacher, test.id)

    assert service.tests.by_id(test.id) is None
    assert AttemptRepository(db).by_id(attempt_id) is None
    assert ScoreRepository(db).get(student.id, test.id, ScoreKind.ATTEMPT) is None
