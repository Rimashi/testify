from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db.attempt_repository import AttemptRepository
from app.db.score_repository import ScoreRepository
from app.db.test_repository import TestRepository
from app.db.user_repository import UserRepository
from app.models.entities import Attempt, AttemptStatus, ScoreEntry, ScoreKind, TestStatus, User
from app.services.scoring_service import is_answer_correct, points_for_percentage


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


class AttemptService:
    def __init__(self, db: Session):
        self.db = db
        self.tests = TestRepository(db)
        self.attempts = AttemptRepository(db)
        self.scores = ScoreRepository(db)
        self.users = UserRepository(db)

    def is_available(self, test, user: User, now: datetime | None = None) -> bool:
        now = now or datetime.now(timezone.utc)
        override = self.tests.access_override(test.id, user.id)
        override_has_window = bool(override and (override.opens_at is not None or override.closes_at is not None))
        if override_has_window:
            opens_at = _aware(override.opens_at)
            closes_at = _aware(override.closes_at)
        else:
            opens_at = _aware(test.opens_at)
            closes_at = _aware(test.closes_at)

        # Published does not mean globally open. The teacher must set a window,
        # click “open now”, or grant an individual override.
        if opens_at is None and closes_at is None:
            return False
        if opens_at and now < opens_at:
            return False
        if closes_at and now > closes_at:
            return False
        return True

    def _deadline(self, attempt: Attempt, test, user_id: int) -> datetime:
        override = self.tests.access_override(test.id, user_id)
        closes_at = _aware(override.closes_at if override and override.closes_at else test.closes_at)
        if int(test.duration_minutes or 0) == 0:
            if not closes_at:
                raise AppError("Для режима «до конца срока» преподаватель должен указать время закрытия", 409)
            return closes_at
        deadline = _aware(attempt.started_at) + timedelta(minutes=test.duration_minutes)
        if closes_at and closes_at < deadline:
            deadline = closes_at
        return deadline

    def _author_attempt_allowed(self, test, user: User) -> bool:
        if not test.uses_author_quota:
            return True
        author = next((item for item in test.authors if item.user_id == user.id), None)
        if author is None:
            return True
        # Автор, выполнивший квоту, получает +5 и собственный тест не проходит.
        # Соавтор, не набравший 10 вопросов, получает 0 за авторство и после
        # публикации проходит итоговый тест на тех же условиях, что и группа.
        return not author.qualified

    def start(self, user: User, test_id: int) -> dict:
        test = self.tests.by_id(test_id, full=True)
        if not test:
            raise AppError("Тест не найден", 404)
        if test.status != TestStatus.PUBLISHED:
            raise AppError("Тест ещё не опубликован", 409)
        if user.group_id != test.group_id:
            raise AppError("Тест предназначен для другой группы", 403)
        if not self._author_attempt_allowed(test, user):
            author = (
                next((item for item in test.authors if item.user_id == user.id), None)
                if test.uses_author_quota
                else None
            )
            if author and author.qualified:
                raise AppError("Автор, выполнивший квоту и получивший 5 баллов, не проходит свой тест", 403)
            raise AppError("Автор, выполнивший квоту и получивший 5 баллов, не проходит свой тест", 403)
        if not self.is_available(test, user):
            raise AppError("Сейчас тест недоступен", 403)

        existing = self.attempts.by_test_user(test_id, user.id)
        if existing:
            if existing.status == AttemptStatus.SUBMITTED:
                raise AppError("Для этого теста уже использована попытка", 409)
            return self.serialize_attempt(existing, test)

        attempt = Attempt(test_id=test.id, user_id=user.id)
        self.attempts.create(attempt)
        self.db.commit()
        return self.serialize_attempt(attempt, test)

    def save_answer(self, user: User, attempt_id: int, question_id: int, answer) -> dict:
        attempt = self.attempts.by_id(attempt_id, full=True)
        if not attempt:
            raise AppError("Попытка не найдена", 404)
        if attempt.user_id != user.id:
            raise AppError("Нет доступа к попытке", 403)
        if attempt.status != AttemptStatus.IN_PROGRESS:
            raise AppError("Попытка уже завершена", 409)

        test = self.tests.by_id(attempt.test_id, full=True)
        if datetime.now(timezone.utc) > self._deadline(attempt, test, user.id):
            raise AppError("Время теста истекло. Отправьте сохранённые ответы.", 409)

        question = self.tests.question_by_id(question_id)
        if not question or question.test_id != attempt.test_id or not question.is_active:
            raise AppError("Вопрос не относится к этой попытке", 400)

        item = self.attempts.upsert_answer(attempt_id, question_id, answer)
        self.db.commit()
        return {"saved": True, "answer_id": item.id}

    def submit(self, user: User, attempt_id: int) -> dict:
        attempt = self.attempts.by_id(attempt_id, full=True)
        if not attempt:
            raise AppError("Попытка не найдена", 404)
        if attempt.user_id != user.id:
            raise AppError("Нет доступа к попытке", 403)
        if attempt.status == AttemptStatus.SUBMITTED:
            return self.result(user, attempt_id)

        test = self.tests.by_id(attempt.test_id, full=True)
        active_questions = [q for q in test.questions if q.is_active]
        if not active_questions:
            raise AppError("В тесте нет активных вопросов", 409)

        answers_by_question = {item.question_id: item for item in attempt.answers}
        correct = 0
        for question in active_questions:
            answer_item = answers_by_question.get(question.id)
            value = answer_item.answer if answer_item else None
            ok = is_answer_correct(question, value)
            if answer_item:
                answer_item.is_correct = ok
            else:
                answer_item = self.attempts.upsert_answer(attempt.id, question.id, None)
                answer_item.is_correct = False
            correct += int(ok)

        total = len(active_questions)
        percentage = correct / total * 100
        points = points_for_percentage(percentage)

        attempt.status = AttemptStatus.SUBMITTED
        attempt.submitted_at = datetime.now(timezone.utc)
        attempt.correct_count = correct
        attempt.total_questions = total
        attempt.percentage = round(percentage, 2)
        attempt.score = points

        existing_score = self.scores.get(user.id, test.id, ScoreKind.ATTEMPT)
        if existing_score is None:
            self.scores.add(
                ScoreEntry(
                    user_id=user.id,
                    group_id=test.group_id,
                    test_id=test.id,
                    kind=ScoreKind.ATTEMPT,
                    points=points,
                    description=f"Прохождение теста «{test.title}»",
                )
            )
        else:
            existing_score.points = points

        self.db.commit()
        return self.result(user, attempt_id)

    def result(self, user: User, attempt_id: int) -> dict:
        attempt = self.attempts.by_id(attempt_id, full=True)
        if not attempt:
            raise AppError("Попытка не найдена", 404)
        if attempt.user_id != user.id:
            raise AppError("Нет доступа к результату", 403)
        if attempt.status != AttemptStatus.SUBMITTED:
            raise AppError("Попытка ещё не завершена", 409)

        answer_map = {a.question_id: a for a in attempt.answers}
        test = self.tests.by_id(attempt.test_id, full=True)
        review = []
        for question in [q for q in test.questions if q.is_active]:
            item = answer_map.get(question.id)
            review.append(
                {
                    "question_id": question.id,
                    "prompt": question.prompt,
                    "type": question.type.value,
                    "answer": item.answer if item else None,
                    "is_correct": bool(item and item.is_correct),
                    "correct_answer": question.correct_answer,
                    "accepted_answers": question.accepted_answers,
                    "choices": question.choices or [],
                    "explanation": question.explanation,
                }
            )

        elapsed = None
        if attempt.submitted_at:
            elapsed = int((_aware(attempt.submitted_at) - _aware(attempt.started_at)).total_seconds())
        return {
            "attempt_id": attempt.id,
            "test_id": test.id,
            "test_title": test.title,
            "correct_count": attempt.correct_count,
            "total_questions": attempt.total_questions,
            "percentage": attempt.percentage,
            "score": attempt.score,
            "submitted_at": _aware(attempt.submitted_at).isoformat() if attempt.submitted_at else None,
            "elapsed_seconds": elapsed,
            "review": review,
        }

    def serialize_attempt(self, attempt: Attempt, test=None) -> dict:
        test = test or self.tests.by_id(attempt.test_id, full=True)
        questions = [q for q in test.questions if q.is_active]
        answers = {item.question_id: item.answer for item in getattr(attempt, "answers", [])}
        deadline = self._deadline(attempt, test, attempt.user_id)
        creator = self.users.by_id(test.created_by_id)
        author_names = (
            [a.user.full_name for a in test.authors]
            if test.uses_author_quota
            else ([creator.full_name] if creator else [])
        )
        return {
            "attempt_id": attempt.id,
            "test": {
                "id": test.id,
                "title": test.title,
                "subject": test.group.subject,
                "duration_minutes": test.duration_minutes,
                "authors": author_names,
                "teacher_created": not test.uses_author_quota,
                "created_by_name": creator.full_name if creator else "",
            },
            "started_at": _aware(attempt.started_at).isoformat(),
            "deadline": deadline.isoformat(),
            "questions": [
                {
                    "id": q.id,
                    "type": q.type.value,
                    "prompt": q.prompt,
                    "choices": q.choices or [],
                }
                for q in questions
            ],
            "answers": answers,
        }
