from datetime import date
from io import BytesIO
from zipfile import ZipFile

import pytest
from docx import Document
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.security import hash_password
from app.db.group_repository import GroupRepository
from app.db.session import Base
from app.models.entities import StudyGroup, User, UserRole
from app.schemas.tests import QuestionCreate, TestCreate as CreateTestSchema, TestScheduleUpdate as ScheduleSchema
from app.services.teacher_service import TeacherService
from app.services.test_library_service import TestLibraryService as LibraryService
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


def setup_teacher_group(db: Session):
    teacher = User(
        email="teacher25@example.test",
        password_hash=hash_password("password123"),
        first_name="Елена",
        last_name="Алексеева",
        role=UserRole.TEACHER,
    )
    db.add(teacher)
    db.flush()
    group = StudyGroup(
        name="V25-01",
        subject="Сети",
        semester="2026/2027 · осень",
        created_by_id=teacher.id,
    )
    db.add(group)
    db.flush()
    GroupRepository(db).assign_teacher(group.id, teacher.id)
    db.commit()
    return teacher, group


def radio(prompt: str):
    return QuestionCreate(
        type="radio",
        prompt=prompt,
        choices=["Нет", "Да"],
        correct_answer=1,
        explanation="Проверка",
    )


def test_teacher_can_create_edit_and_publish_without_author_quota(db):
    teacher, group = setup_teacher_group(db)
    service = BallTestService(db)
    test = service.create(
        teacher,
        CreateTestSchema(
            group_id=group.id,
            title="Тест преподавателя",
            lesson_number=1,
            lesson_date=date(2026, 9, 12),
        ),
    )
    assert test.authors == []

    service.add_question(teacher, test.id, radio("Первый вопрос"))
    service.add_question(teacher, test.id, radio("Второй вопрос"))
    service.submit_review(teacher, test.id)
    result = service.publish(teacher, test.id)

    assert result["teacher_created"] is True
    assert result["publication"]["active_questions"] == 2
    assert result["authors"] == []


def test_schedule_null_duration_is_normalized_to_zero_without_schema_change(db):
    teacher, group = setup_teacher_group(db)
    test = BallTestService(db).create(
        teacher,
        CreateTestSchema(
            group_id=group.id,
            title="Расписание",
            lesson_number=2,
            lesson_date=date(2026, 9, 13),
        ),
    )
    result = TeacherService(db).update_schedule(
        teacher,
        test.id,
        ScheduleSchema(duration_minutes=None),
    )
    assert result["duration_minutes"] == 0


def test_word_and_filtered_zip_exports_are_valid(db):
    teacher, group = setup_teacher_group(db)
    service = BallTestService(db)
    test = service.create(
        teacher,
        CreateTestSchema(
            group_id=group.id,
            title="Экспорт Word",
            lesson_number=3,
            lesson_date=date(2026, 9, 14),
        ),
    )
    service.add_question(teacher, test.id, radio("Какой ответ верный?"))

    library = LibraryService(db)
    body = library.export_docx(teacher, test.id)
    assert body.startswith(b"PK")
    document = Document(BytesIO(body))
    text = "\n".join(p.text for p in document.paragraphs)
    assert "Экспорт Word" in text
    assert "Какой ответ верный?" in text
    assert "Правильный ответ" in text

    archive_body, count = library.export_zip(
        teacher,
        query="Экспорт",
        date_from=date(2026, 9, 14),
        date_to=date(2026, 9, 14),
    )
    assert count == 1
    with ZipFile(BytesIO(archive_body)) as archive:
        names = archive.namelist()
        assert len(names) == 1
        assert names[0].endswith(".docx")
        assert archive.read(names[0]).startswith(b"PK")
