from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.db.attempt_repository import AttemptRepository
from app.db.score_repository import ScoreRepository
from app.db.test_repository import TestRepository
from app.db.user_repository import UserRepository
from app.models.entities import AttemptStatus, ScoreKind, User
from app.services.attempt_service import AttemptService


class DashboardService:
    def __init__(self, db: Session):
        self.db = db
        self.tests = TestRepository(db)
        self.users = UserRepository(db)
        self.attempts = AttemptRepository(db)
        self.scores = ScoreRepository(db)
        self.attempt_service = AttemptService(db)

    def dashboard(self, user: User) -> dict:
        group_id = user.group_id
        total = self.scores.total_for_user(user.id, group_id)
        attempts = self.attempts.user_attempts(user.id)
        submitted = [x for x in attempts if x.status == AttemptStatus.SUBMITTED]
        authored_count = self.scores.kind_count_for_user(user.id, ScoreKind.AUTHOR)

        available = []
        if group_id:
            now = datetime.now(timezone.utc)
            for test in self.tests.available_for_student(group_id, user.id, now):
                author = (
                    next((a for a in test.authors if a.user_id == user.id), None)
                    if test.uses_author_quota
                    else None
                )
                if author and author.qualified:
                    # Квалифицированный автор уже получил +5 за создание теста.
                    continue
                if self.attempts.by_test_user(test.id, user.id) and self.attempts.by_test_user(test.id, user.id).status == AttemptStatus.SUBMITTED:
                    continue
                if not self.attempt_service.is_available(test, user, now):
                    continue
                override = self.tests.access_override(test.id, user.id)
                has_override_window = bool(
                    override and (override.opens_at is not None or override.closes_at is not None)
                )
                effective_open = override.opens_at if has_override_window else test.opens_at
                effective_close = override.closes_at if has_override_window else test.closes_at
                creator = self.users.by_id(test.created_by_id)
                author_names = (
                    [a.user.full_name for a in test.authors]
                    if test.uses_author_quota
                    else ([creator.full_name] if creator else [])
                )
                available.append(
                    {
                        "id": test.id,
                        "title": test.title,
                        "subject": test.group.subject,
                        "lesson_number": test.lesson_number,
                        "lesson_date": test.lesson_date.isoformat() if test.lesson_date else None,
                        "questions_count": sum(1 for q in test.questions if q.is_active),
                        "opens_at": effective_open.isoformat() if effective_open else None,
                        "closes_at": effective_close.isoformat() if effective_close else None,
                        "duration_minutes": test.duration_minutes,
                        "authors": author_names,
                        "teacher_created": not test.uses_author_quota,
                        "created_by_name": creator.full_name if creator else "",
                    }
                )

        recent = []
        for attempt in submitted[:5]:
            recent.append(
                {
                    "attempt_id": attempt.id,
                    "test_id": attempt.test_id,
                    "title": attempt.test.title,
                    "percentage": attempt.percentage,
                    "correct_count": attempt.correct_count,
                    "total_questions": attempt.total_questions,
                    "score": attempt.score,
                    "submitted_at": attempt.submitted_at.isoformat() if attempt.submitted_at else None,
                }
            )

        return {
            "user": {
                "id": user.id,
                "first_name": user.first_name,
                "full_name": user.full_name,
                "role": user.role.value,
                "group": user.group.name if user.group else None,
                "subject": user.group.subject if user.group else None,
                "semester": user.group.semester if user.group else None,
            },
            "stats": {
                "points": total,
                "tests_passed": len(submitted),
                "tests_authored": authored_count,
            },
            "available_tests": available,
            "recent": recent,
        }

    def history(self, user: User) -> list[dict]:
        entries = self.scores.entries_for_user(user.id)
        attempts_by_test = {a.test_id: a for a in self.attempts.user_attempts(user.id)}
        result = []
        for entry in entries:
            attempt = attempts_by_test.get(entry.test_id) if entry.test_id else None
            result.append(
                {
                    "id": entry.id,
                    "kind": entry.kind.value,
                    "points": entry.points,
                    "description": entry.description,
                    "created_at": entry.created_at.isoformat(),
                    "test_id": entry.test_id,
                    "attempt_id": attempt.id if attempt and entry.kind == ScoreKind.ATTEMPT else None,
                    "test_title": entry.test.title if entry.test else None,
                    "percentage": attempt.percentage if attempt and entry.kind == ScoreKind.ATTEMPT else None,
                    "correct_count": attempt.correct_count if attempt and entry.kind == ScoreKind.ATTEMPT else None,
                    "total_questions": attempt.total_questions if attempt and entry.kind == ScoreKind.ATTEMPT else None,
                }
            )
        return result
