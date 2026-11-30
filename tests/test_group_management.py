import importlib.util
from pathlib import Path

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from app.db.session import Base
from app.db.group_repository import GroupRepository
from app.db.user_repository import UserRepository
from app.models.entities import User, UserRole, StudyGroup, Test as StoredTest
from app.services.group_service import GroupService
from app.core.errors import AppError


@pytest.fixture()
def setup():
    engine = create_engine('sqlite://')
    Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as db:
        users = [User(email=f'{i}@example.com', password_hash='unused', first_name='Иван', last_name='Иванов', role=role) for i, role in enumerate([UserRole.TEACHER, UserRole.TEACHER, UserRole.ADMIN, UserRole.STUDENT])]
        db.add_all(users); db.flush()
        groups = [StudyGroup(name=f'G-{i}') for i in range(3)]
        db.add_all(groups); db.flush()
        for g in groups[:2]: GroupRepository(db).assign_teacher(g.id, users[0].id)
        GroupRepository(db).assign_teacher(groups[2].id, users[1].id)
        users[3].group_id = groups[0].id
        db.commit()
        yield db, users, groups


def test_move_permissions_and_stale_source(setup):
    db, (teacher, other, admin, student), (a, b, c) = setup
    service = GroupService(db)
    with pytest.raises(AppError): service.move_student(other, student.id, a.id, c.id)
    with pytest.raises(AppError): service.move_student(teacher, student.id, a.id, c.id)
    with pytest.raises(AppError): service.move_student(student, student.id, a.id, b.id)
    service.move_student(teacher, student.id, a.id, b.id)
    assert student.group_id == b.id
    with pytest.raises(AppError): service.move_student(teacher, student.id, a.id, b.id)
    service.move_student(admin, student.id, b.id, c.id)
    assert student.group_id == c.id


def test_rename_delete_and_history(setup):
    db, (teacher, other, admin, student), (a, b, c) = setup
    service = GroupService(db)
    with pytest.raises(AppError): service.rename(other, a.id, 'New name')
    with pytest.raises(AppError): service.rename(teacher, a.id, '  ')
    with pytest.raises(AppError): service.rename(teacher, a.id, b.name)
    service.rename(teacher, a.id, '  Новая группа  ')
    assert a.name == 'Новая группа'
    test = StoredTest(group_id=a.id, title='History', lesson_number=1, created_by_id=teacher.id)
    db.add(test); db.commit()
    with pytest.raises(AppError): service.remove(teacher, a.id)
    service.move_student(teacher, student.id, a.id, b.id)
    service.remove(teacher, a.id)
    assert not a.is_active
    assert db.get(StoredTest, test.id).group_id == a.id
    assert a.id not in [g.id for g in service.teacher_groups(teacher)]
    assert a.id not in [g['id'] for g in service.public_groups()]
    with pytest.raises(AppError): service.move_student(teacher, student.id, b.id, a.id)
    with pytest.raises(AppError): service.assign_student(admin, a.id, student.id)


def test_unassigned_search_no_truncation(setup):
    db, users, groups = setup
    for i in range(125): db.add(User(email=f'new{i}@example.com', password_hash='unused', first_name='Иван', last_name='Петров', role=UserRole.STUDENT))
    db.commit()
    repo = UserRepository(db)
    assert len(repo.unassigned_students()) == 125
    assert len(repo.unassigned_students('Петров Иван')) == 125
    assert len(repo.unassigned_students('new124@')) == 1
    assert not repo.unassigned_students('%')


def test_migration_backfill(setup):
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    db, users, groups = setup
    test = StoredTest(group_id=groups[0].id, title='Teacher', lesson_number=1, created_by_id=users[0].id, uses_author_quota=True)
    db.add(test); db.commit()
    path = Path('alembic/versions/0003_test_author_quota_mode.py')
    spec = importlib.util.spec_from_file_location('quota_migration', path)
    migration = importlib.util.module_from_spec(spec); spec.loader.exec_module(migration)
    with Operations.context(MigrationContext.configure(db.connection())):
        migration.upgrade()
    db.expire_all()
    assert db.get(StoredTest, test.id).uses_author_quota is False
