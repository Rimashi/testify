from datetime import date, datetime, timedelta, timezone
from io import BytesIO
from zipfile import ZipFile

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine, select, func, event
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db.session import Base
from app.db.group_repository import GroupRepository
from app.models.entities import User, UserRole, StudyGroup, Test as StoredTest, Question, QuestionType, TestStatus as Status, ScoreEntry, ScoreKind
from app.services.test_library_service import TestLibraryService as Library
from app.services.test_service import TestService as Actions
from app.schemas.tests import TestAssignment as Assignment
from app.core.errors import AppError


@pytest.fixture()
def setup():
    engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
    @event.listens_for(engine, 'connect')
    def foreign_keys(conn, record): conn.execute('PRAGMA foreign_keys=ON')
    Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as db:
        teacher = User(email='teacher@example.com', first_name='Teacher', last_name='One', password_hash='unused', role=UserRole.TEACHER)
        other = User(email='other@example.com', first_name='Other', last_name='Two', password_hash='unused', role=UserRole.TEACHER)
        student = User(email='student@example.com', first_name='Student', last_name='Author', password_hash='unused', role=UserRole.STUDENT)
        db.add_all([teacher, other, student]); db.flush()
        groups = [StudyGroup(name=f'Assign-{i}') for i in range(3)]
        db.add_all(groups); db.flush()
        for g in groups[:2]: GroupRepository(db).assign_teacher(g.id, teacher.id)
        GroupRepository(db).assign_teacher(groups[2].id, other.id)
        source = StoredTest(group_id=groups[0].id, title='Original', lesson_number=1, lesson_date=date(2025,1,1), status=Status.PUBLISHED, created_by_id=student.id, uses_author_quota=True)
        db.add(source); db.flush()
        db.add_all([Question(test_id=source.id, author_id=student.id, type=QuestionType.RADIO, prompt='Active?', choices=['Yes','No'], correct_answer=0, is_active=True), Question(test_id=source.id, author_id=student.id, type=QuestionType.TEXT, prompt='Excluded', accepted_answers=['x'], is_active=False)])
        db.add(ScoreEntry(user_id=student.id, group_id=groups[0].id, test_id=source.id, kind=ScoreKind.AUTHOR, points=5))
        db.commit()
        yield db, teacher, other, student, groups, source


def schedule(group, days=1):
    opens = datetime.now(timezone.utc) + timedelta(days=days)
    return Assignment(group_id=group.id, lesson_date=opens.date(), opens_at=opens, closes_at=opens+timedelta(hours=1), duration_minutes=20)


def test_assignment_independent_and_library_not_cluttered(setup):
    db, teacher, _, student, groups, source = setup
    lib = Library(db)
    result = lib.assign(teacher, source.id, schedule(groups[1]))
    assigned = db.get(StoredTest, result['id'])
    assert assigned.source_test_id == source.id
    assert assigned.status == Status.PUBLISHED
    assert assigned.group_id == groups[1].id
    assert assigned.uses_author_quota is False and not assigned.authors
    assert len(assigned.questions) == 1
    assert assigned.questions[0].author_id == student.id
    assert assigned.questions[0].id != source.questions[0].id
    assert db.scalar(select(func.count(ScoreEntry.id))) == 1
    source.questions[0].prompt='Edited source'; db.commit()
    assert assigned.questions[0].prompt == 'Active?'
    assert [t['id'] for t in lib.list_tests(teacher)] == [source.id]
    assert [t['id'] for t in lib.list_tests(teacher, scope='assignments')] == [assigned.id]
    assert len(lib.list_tests(teacher, scope='all')) == 2
    _, count=lib.export_zip(teacher)
    assert count == 1
    _, count=lib.export_zip(teacher, scope='assignments')
    assert count == 1
    with pytest.raises(AppError): Actions(db).delete(teacher, source.id)
    assert db.scalar(select(func.count(ScoreEntry.id))) == 1


def test_permissions_duplicate_and_archive(setup):
    db, teacher, other, student, groups, source = setup
    lib=Library(db)
    for actor, group in [(other,groups[2]), (teacher,groups[2]), (student,groups[0])]:
        with pytest.raises(AppError): lib.assign(actor, source.id, schedule(group))
    groups[0].is_active=False; db.commit()
    # Archived source remains reusable for its assigned teacher.
    assert lib.detail(teacher, source.id)['id'] == source.id
    assigned=lib.assign(teacher, source.id, schedule(groups[1]))
    with pytest.raises(AppError): lib.assign(teacher, source.id, schedule(groups[1]))
    with pytest.raises(AppError): lib.assign(teacher, source.id, schedule(groups[0]))
    with pytest.raises(AppError): lib.assign(teacher, assigned['id'], schedule(groups[1],2))
    assert db.scalar(select(func.count(StoredTest.id))) == 2


def test_validation_no_partial_copies(setup):
    db, teacher, _, _, groups, source=setup
    lib=Library(db)
    source.status=Status.DRAFT;db.commit()
    with pytest.raises(AppError):lib.assign(teacher,source.id,schedule(groups[1]))
    source.status=Status.PUBLISHED
    for q in source.questions:q.is_active=False
    db.commit()
    with pytest.raises(AppError):lib.assign(teacher,source.id,schedule(groups[1]))
    assert db.scalar(select(func.count(StoredTest.id)))==1
    data=schedule(groups[1]).model_dump();data['closes_at']=data['opens_at']
    with pytest.raises(ValidationError):Assignment(**data)


def test_assignment_api(setup):
    from fastapi.testclient import TestClient
    from app.main import app
    from app.api.deps import get_current_user
    from app.db.session import get_db
    db, teacher, _, _, groups, source=setup
    app.dependency_overrides[get_db]=lambda:db
    app.dependency_overrides[get_current_user]=lambda:teacher
    try:
        client=TestClient(app)
        response=client.post(f'/api/library/tests/{source.id}/assign',json=schedule(groups[1]).model_dump(mode='json'))
        assert response.status_code==201,response.text
        assert len(client.get('/api/library/tests').json())==1
        assert len(client.get('/api/library/tests?scope=assignments').json())==1
        assert client.get('/api/library/tests?scope=unknown').status_code==422
    finally:app.dependency_overrides.clear()
