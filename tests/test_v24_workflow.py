from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.errors import AppError
from app.core.security import hash_password
from app.db.group_repository import GroupRepository
from app.db.score_repository import ScoreRepository
from app.db.session import Base
from app.models.entities import ScoreKind, StudyGroup, User, UserRole
from app.schemas.tests import AuthorAdd, QuestionCreate, TestCreate as CreateTestSchema
from app.services.attempt_service import AttemptService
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


def _user(db, email, first, last, role=UserRole.STUDENT, group_id=None):
    user = User(
        email=email,
        password_hash=hash_password("password123"),
        first_name=first,
        last_name=last,
        role=role,
        group_id=group_id,
    )
    db.add(user)
    db.flush()
    return user


def _setup_group(db):
    teacher = _user(db, "teacher@example.test", "Елена", "Алексеева", UserRole.TEACHER)
    group = StudyGroup(
        name="TEST-01",
        subject="Компьютерные сети",
        semester="2026/2027 · осень",
        created_by_id=teacher.id,
    )
    db.add(group)
    db.flush()
    GroupRepository(db).assign_teacher(group.id, teacher.id)
    author1 = _user(db, "a1@example.test", "Анна", "Белова", group_id=group.id)
    author2 = _user(db, "a2@example.test", "Иван", "Волков", group_id=group.id)
    student = _user(db, "st@example.test", "Пётр", "Смирнов", group_id=group.id)
    db.commit()
    return teacher, group, author1, author2, student


def _radio(prompt):
    return QuestionCreate(
        type="radio",
        prompt=prompt,
        choices=["Нет", "Да"],
        correct_answer=1,
    )


def test_one_test_per_group_date(db):
    _, group, author1, _, _ = _setup_group(db)
    service = BallTestService(db)
    service.create(
        author1,
        CreateTestSchema(group_id=group.id, title="Первый тест", lesson_number=1, lesson_date=date(2026, 9, 9)),
    )
    with pytest.raises(AppError) as exc:
        service.create(
            author1,
            CreateTestSchema(group_id=group.id, title="Второй тест", lesson_number=2, lesson_date=date(2026, 9, 9)),
        )
    assert exc.value.status_code == 409


def test_publication_keeps_all_qualified_questions_and_records_zero_for_unqualified_author(db):
    teacher, group, author1, author2, _ = _setup_group(db)
    service = BallTestService(db)
    test = service.create(
        author1,
        CreateTestSchema(group_id=group.id, title="Квоты авторов", lesson_number=1, lesson_date=date(2026, 9, 9)),
    )
    service.add_author(author1, test.id, AuthorAdd(user_id=author2.id))

    # Main author writes more than the minimum: all 12 must stay in the final test.
    for i in range(12):
        service.add_question(author1, test.id, _radio(f"A{i}"))
    for i in range(7):
        service.add_question(author2, test.id, _radio(f"B{i}"))

    service.submit_review(author1, test.id)
    result = service.publish(teacher, test.id)
    assert result["publication"]["active_questions"] == 12

    scores = ScoreRepository(db)
    assert scores.get(author1.id, test.id, ScoreKind.AUTHOR).points == 5
    assert scores.get(author2.id, test.id, ScoreKind.AUTHOR).points == 0

    refreshed = service.tests.by_id(test.id, full=True)
    active_by_author = {}
    for question in refreshed.questions:
        if question.is_active:
            active_by_author[question.author_id] = active_by_author.get(question.author_id, 0) + 1
    assert active_by_author == {author1.id: 12}


def test_unqualified_author_can_take_published_test_automatically(db):
    teacher, group, author1, author2, _ = _setup_group(db)
    service = BallTestService(db)
    test = service.create(
        author1,
        CreateTestSchema(group_id=group.id, title="Доступ автору", lesson_number=1, lesson_date=date(2026, 9, 9)),
    )
    service.add_author(author1, test.id, AuthorAdd(user_id=author2.id))
    for i in range(10):
        service.add_question(author1, test.id, _radio(f"A{i}"))
    for i in range(2):
        service.add_question(author2, test.id, _radio(f"B{i}"))
    service.submit_review(author1, test.id)
    service.publish(teacher, test.id)

    published = service.tests.by_id(test.id, full=True)
    published.duration_minutes = 20
    published.opens_at = datetime.now(timezone.utc) - timedelta(minutes=5)
    published.closes_at = datetime.now(timezone.utc) + timedelta(hours=1)
    db.commit()

    attempts = AttemptService(db)
    started = attempts.start(author2, test.id)
    assert started["attempt_id"]

    # Qualified author still cannot pass the test even with an override.
    service.tests.upsert_access_override(
        test.id,
        author1.id,
        teacher.id,
        datetime.now(timezone.utc) - timedelta(minutes=1),
        datetime.now(timezone.utc) + timedelta(hours=1),
    )
    db.commit()
    with pytest.raises(AppError):
        attempts.start(author1, test.id)
