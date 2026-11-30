from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models.entities import Attempt, AttemptAnswer, AttemptStatus, Question, Test, TestAuthor


class AttemptRepository:
    def __init__(self, db: Session):
        self.db = db

    def by_id(self, attempt_id: int, full: bool = False) -> Attempt | None:
        stmt = select(Attempt).where(Attempt.id == attempt_id)
        if full:
            stmt = stmt.options(
                joinedload(Attempt.test).joinedload(Test.group),
                joinedload(Attempt.user),
                selectinload(Attempt.answers).joinedload(AttemptAnswer.question),
            )
        return self.db.scalar(stmt)

    def by_test_user(self, test_id: int, user_id: int) -> Attempt | None:
        return self.db.scalar(
            select(Attempt).where(Attempt.test_id == test_id, Attempt.user_id == user_id)
        )

    def create(self, attempt: Attempt) -> Attempt:
        self.db.add(attempt)
        self.db.flush()
        return attempt


    def for_test(self, test_id: int) -> list[Attempt]:
        return list(
            self.db.scalars(
                select(Attempt)
                .options(joinedload(Attempt.user))
                .where(Attempt.test_id == test_id)
                .order_by(Attempt.started_at.desc())
            ).unique()
        )

    def delete_attempt(self, attempt: Attempt) -> None:
        self.db.delete(attempt)
        self.db.flush()

    def answer(self, attempt_id: int, question_id: int) -> AttemptAnswer | None:
        return self.db.scalar(
            select(AttemptAnswer).where(
                AttemptAnswer.attempt_id == attempt_id,
                AttemptAnswer.question_id == question_id,
            )
        )

    def upsert_answer(self, attempt_id: int, question_id: int, answer) -> AttemptAnswer:
        item = self.answer(attempt_id, question_id)
        if item is None:
            item = AttemptAnswer(attempt_id=attempt_id, question_id=question_id)
            self.db.add(item)
        item.answer = answer
        self.db.flush()
        return item

    def recent_submitted(self, limit: int = 200) -> list[Attempt]:
        return list(
            self.db.scalars(
                select(Attempt)
                .options(
                    joinedload(Attempt.user),
                    joinedload(Attempt.test).joinedload(Test.group),
                )
                .where(Attempt.status == AttemptStatus.SUBMITTED)
                .order_by(Attempt.submitted_at.desc(), Attempt.started_at.desc())
                .limit(limit)
            ).unique()
        )

    def user_attempts(self, user_id: int) -> list[Attempt]:
        return list(
            self.db.scalars(
                select(Attempt)
                .options(joinedload(Attempt.test).joinedload(Test.group))
                .where(Attempt.user_id == user_id)
                .order_by(Attempt.started_at.desc())
            ).unique()
        )
