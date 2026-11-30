from __future__ import annotations

from sqlalchemy.orm import Session

from app.models.entities import User
from app.services.attempt_service import AttemptService


def start(db: Session, user: User, test_id: int) -> dict:
    return AttemptService(db).start(user, test_id)


def save_answer(db: Session, user: User, attempt_id: int, question_id: int, answer) -> dict:
    return AttemptService(db).save_answer(user, attempt_id, question_id, answer)


def submit(db: Session, user: User, attempt_id: int) -> dict:
    return AttemptService(db).submit(user, attempt_id)


def result(db: Session, user: User, attempt_id: int) -> dict:
    return AttemptService(db).result(user, attempt_id)
