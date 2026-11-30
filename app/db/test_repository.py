from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models.entities import (
    Attempt,
    AttemptAnswer,
    Question,
    Test,
    TestAccessOverride,
    TestAuthor,
    TestStatus,
)


class TestRepository:
    def __init__(self, db: Session):
        self.db = db

    def by_id(self, test_id: int, full: bool = False) -> Test | None:
        stmt = select(Test).where(Test.id == test_id)
        if full:
            stmt = stmt.options(
                joinedload(Test.group),
                selectinload(Test.authors).joinedload(TestAuthor.user),
                selectinload(Test.questions).joinedload(Question.author),
            )
        if full:
            stmt = stmt.execution_options(populate_existing=True)
        return self.db.scalar(stmt)


    def next_lesson_number(self, group_id: int) -> int:
        value = self.db.scalar(select(func.max(Test.lesson_number)).where(Test.group_id == group_id))
        return int(value or 0) + 1

    def create(self, test: Test) -> Test:
        self.db.add(test)
        self.db.flush()
        return test


    def by_group_date(self, group_id: int, lesson_date: date, exclude_test_id: int | None = None) -> Test | None:
        stmt = select(Test).where(Test.group_id == group_id, Test.lesson_date == lesson_date)
        if exclude_test_id is not None:
            stmt = stmt.where(Test.id != exclude_test_id)
        return self.db.scalar(stmt)

    def attempt_count(self, test_id: int) -> int:
        return int(self.db.scalar(select(func.count(Attempt.id)).where(Attempt.test_id == test_id)) or 0)


    def delete_attempts_for_test(self, test_id: int) -> None:
        attempt_ids = select(Attempt.id).where(Attempt.test_id == test_id)
        # Explicit cleanup keeps SQLite (even without FK cascades) and
        # PostgreSQL behavior identical.
        self.db.execute(
            delete(AttemptAnswer).where(AttemptAnswer.attempt_id.in_(attempt_ids))
        )
        self.db.execute(delete(Attempt).where(Attempt.test_id == test_id))
        self.db.flush()

    def delete_test(self, test: Test) -> None:
        from app.core.errors import AppError
        if self.db.scalar(select(Test.id).where(Test.source_test_id == test.id).limit(1)):
            raise AppError("У материала есть назначения группам. Удаление исходного теста недоступно", 409)
        # Do not rely only on database ON DELETE CASCADE: local SQLite may be
        # running without foreign_keys pragma. Remove per-user access rules
        # explicitly so test deletion behaves the same in dev and PostgreSQL.
        self.db.execute(
            delete(TestAccessOverride).where(TestAccessOverride.test_id == test.id)
        )
        self.db.delete(test)
        self.db.flush()

    def add_author(self, test_id: int, user_id: int) -> TestAuthor:
        existing = self.db.scalar(
            select(TestAuthor).where(TestAuthor.test_id == test_id, TestAuthor.user_id == user_id)
        )
        if existing:
            return existing
        author = TestAuthor(test_id=test_id, user_id=user_id)
        self.db.add(author)
        self.db.flush()
        return author

    def remove_author(self, test_id: int, user_id: int) -> None:
        author = self.db.scalar(
            select(TestAuthor).where(TestAuthor.test_id == test_id, TestAuthor.user_id == user_id)
        )
        if author:
            self.db.delete(author)
            self.db.flush()

    def author_link(self, test_id: int, user_id: int) -> TestAuthor | None:
        return self.db.scalar(
            select(TestAuthor).where(TestAuthor.test_id == test_id, TestAuthor.user_id == user_id)
        )

    def add_question(self, question: Question) -> Question:
        self.db.add(question)
        self.db.flush()
        return question

    def question_by_id(self, question_id: int) -> Question | None:
        return self.db.scalar(select(Question).where(Question.id == question_id))

    def delete_question(self, question: Question) -> None:
        self.db.delete(question)
        self.db.flush()

    def question_count_by_author(self, test_id: int, user_id: int) -> int:
        return int(
            self.db.scalar(
                select(func.count(Question.id)).where(
                    Question.test_id == test_id,
                    Question.author_id == user_id,
                )
            )
            or 0
        )

    def list_for_group(self, group_id: int) -> list[Test]:
        return list(
            self.db.scalars(
                select(Test)
                .options(selectinload(Test.authors).joinedload(TestAuthor.user))
                .where(Test.group_id == group_id)
                .order_by(Test.lesson_number.desc())
            ).unique()
        )

    def list_all(
        self,
        query: str | None = None,
        group_id: int | None = None,
        status: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        group_ids: list[int] | None = None,
        limit: int = 500,
        scope: str = "all",
        owner_id: int | None = None,
    ) -> list[Test]:
        stmt = select(Test).options(
            joinedload(Test.group),
            selectinload(Test.authors).joinedload(TestAuthor.user),
            selectinload(Test.questions).joinedload(Question.author),
        )
        if query:
            pattern = f"%{query.strip()}%"
            stmt = stmt.where(Test.title.ilike(pattern))
        if group_ids is not None:
            allowed = Test.group_id.in_(group_ids)
            if owner_id is not None:
                allowed = or_(allowed, Test.created_by_id == owner_id)
            stmt = stmt.where(allowed)
        if scope == "materials":
            stmt = stmt.where(Test.source_test_id.is_(None))
        elif scope == "assignments":
            stmt = stmt.where(Test.source_test_id.is_not(None))
        if group_id is not None:
            stmt = stmt.where(Test.group_id == group_id)
        if status:
            try:
                stmt = stmt.where(Test.status == TestStatus(status))
            except ValueError:
                return []
        if date_from is not None:
            stmt = stmt.where(Test.lesson_date >= date_from)
        if date_to is not None:
            stmt = stmt.where(Test.lesson_date <= date_to)
        stmt = stmt.order_by(Test.lesson_date.desc().nullslast(), Test.created_at.desc()).limit(limit)
        return list(self.db.scalars(stmt).unique())

    def created_by(self, user_id: int) -> list[Test]:
        return list(
            self.db.scalars(
                select(Test)
                .options(
                    joinedload(Test.group),
                    selectinload(Test.authors).joinedload(TestAuthor.user),
                    selectinload(Test.questions).joinedload(Question.author),
                )
                .where(Test.created_by_id == user_id)
                .order_by(Test.created_at.desc())
            ).unique()
        )

    def authored_by(self, user_id: int) -> list[Test]:
        return list(
            self.db.scalars(
                select(Test)
                .join(TestAuthor, TestAuthor.test_id == Test.id)
                .options(
                    joinedload(Test.group),
                    selectinload(Test.authors).joinedload(TestAuthor.user),
                    selectinload(Test.questions),
                )
                .where(TestAuthor.user_id == user_id)
                .order_by(Test.created_at.desc())
            ).unique()
        )

    def available_for_student(self, group_id: int, user_id: int, now: datetime) -> list[Test]:
        # Broad candidate query; final availability (including per-user override) is checked in service.
        return list(
            self.db.scalars(
                select(Test)
                .options(
                    joinedload(Test.group),
                    selectinload(Test.authors).joinedload(TestAuthor.user),
                    selectinload(Test.questions),
                )
                .where(Test.group_id == group_id, Test.status == TestStatus.PUBLISHED)
                .order_by(Test.lesson_number.desc())
            ).unique()
        )


    def access_overrides_for_test(self, test_id: int) -> list[TestAccessOverride]:
        return list(self.db.scalars(select(TestAccessOverride).where(TestAccessOverride.test_id == test_id)))

    def access_override(self, test_id: int, user_id: int) -> TestAccessOverride | None:
        return self.db.scalar(
            select(TestAccessOverride).where(
                TestAccessOverride.test_id == test_id,
                TestAccessOverride.user_id == user_id,
            )
        )

    def upsert_access_override(
        self,
        test_id: int,
        user_id: int,
        granted_by_id: int,
        opens_at,
        closes_at,
    ) -> TestAccessOverride:
        item = self.access_override(test_id, user_id)
        if item is None:
            item = TestAccessOverride(
                test_id=test_id,
                user_id=user_id,
                granted_by_id=granted_by_id,
            )
            self.db.add(item)
        item.opens_at = opens_at
        item.closes_at = closes_at
        item.granted_by_id = granted_by_id
        self.db.flush()
        return item
