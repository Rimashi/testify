from __future__ import annotations

from sqlalchemy.orm import Session

from app.models.entities import User
from app.schemas.tests import AuthorAdd, QuestionCreate, TestCreate, TestUpdate
from app.services.test_service import TestService


def create_test(db: Session, actor: User, data: TestCreate) -> dict:
    service = TestService(db)
    return service.serialize(service.create(actor, data), include_answers=True)


def update_test(db: Session, actor: User, test_id: int, data: TestUpdate) -> dict:
    service = TestService(db)
    return service.serialize(service.update(actor, test_id, data), include_answers=True)


def get_editor(db: Session, actor: User, test_id: int) -> dict:
    return TestService(db).get_for_editor(actor, test_id)


def mine(db: Session, actor: User) -> list[dict]:
    return TestService(db).mine(actor)


def add_author(db: Session, actor: User, test_id: int, data: AuthorAdd) -> dict:
    return TestService(db).add_author(actor, test_id, data)


def remove_author(db: Session, actor: User, test_id: int, user_id: int) -> dict:
    return TestService(db).remove_author(actor, test_id, user_id)


def add_question(db: Session, actor: User, test_id: int, data: QuestionCreate) -> dict:
    question = TestService(db).add_question(actor, test_id, data)
    return {"id": question.id, "message": "Вопрос добавлен"}


def update_question(db: Session, actor: User, question_id: int, data: QuestionCreate) -> dict:
    question = TestService(db).update_question(actor, question_id, data)
    return {"id": question.id, "message": "Вопрос обновлён"}


def delete_question(db: Session, actor: User, question_id: int) -> dict:
    TestService(db).delete_question(actor, question_id)
    return {"message": "Вопрос удалён"}


def submit_review(db: Session, actor: User, test_id: int) -> dict:
    return TestService(db).submit_review(actor, test_id)


def publish(db: Session, actor: User, test_id: int) -> dict:
    return TestService(db).publish(actor, test_id)


def reopen(db: Session, actor: User, test_id: int) -> dict:
    return TestService(db).reopen_draft(actor, test_id)


def delete_test(db: Session, actor: User, test_id: int) -> dict:
    TestService(db).delete(actor, test_id)
    return {"message": "Тест удалён"}
