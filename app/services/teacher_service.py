from __future__ import annotations

from datetime import timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db.attempt_repository import AttemptRepository
from app.db.group_repository import GroupRepository
from app.db.score_repository import ScoreRepository
from app.db.test_repository import TestRepository
from app.db.user_repository import UserRepository
from app.models.entities import Attempt, AttemptStatus, ScoreKind, TestAuthor, User, UserRole
from app.schemas.tests import AccessOverrideIn, TestScheduleUpdate
from app.services.group_service import GroupService
from app.services.test_service import TestService


def _aware(value):
    if value is None or value.tzinfo is not None:
        return value
    return value.replace(tzinfo=timezone.utc)


class TeacherService:
    def __init__(self, db: Session):
        self.db = db
        self.groups = GroupRepository(db)
        self.tests = TestRepository(db)
        self.attempts = AttemptRepository(db)
        self.scores = ScoreRepository(db)
        self.group_service = GroupService(db)
        self.users = UserRepository(db)
        self.test_service = TestService(db)

    def overview(self, actor: User) -> dict:
        groups = self.group_service.teacher_groups(actor)
        return {"groups": [self.group_summary(group) for group in groups]}

    def group_summary(self, group) -> dict:
        students = self.groups.students(group.id)
        tests = self.tests.list_for_group(group.id)
        published = [t for t in tests if t.status.value == "published"]
        avg_score = 0.0
        if students:
            avg_score = sum(self.scores.total_for_user(s.id, group.id) for s in students) / len(students)
        return {
            "id": group.id,
            "name": group.name,
            "subject": group.subject,
            "semester": group.semester,
            "students_count": len(students),
            "tests_count": len(tests),
            "published_tests_count": len(published),
            "average_points": round(avg_score, 1),
            "yandex_connected": bool(group.yandex_public_url),
            "yandex_public_url": group.yandex_public_url,
            "yandex_disk_path": group.yandex_disk_path,
            "yandex_sheet_name": group.yandex_sheet_name,
        }

    def students(self, actor: User, group_id: int) -> list[dict]:
        if not self.group_service.can_manage(actor, group_id):
            raise AppError("Нет доступа к этой группе", 403)
        tests = self.tests.list_for_group(group_id)
        published_count = len([t for t in tests if t.status.value == "published"])
        rows = []
        for user in self.groups.students(group_id):
            submitted_count = int(
                self.db.scalar(
                    select(func.count(Attempt.id)).where(
                        Attempt.user_id == user.id,
                        Attempt.status == AttemptStatus.SUBMITTED,
                        Attempt.test_id.in_([t.id for t in tests] or [-1]),
                    )
                )
                or 0
            )
            authored = self.scores.kind_count_for_user(user.id, ScoreKind.AUTHOR)
            rows.append(
                {
                    "id": user.id,
                    "full_name": user.full_name,
                    "email": user.email,
                    "passed": submitted_count,
                    "published_tests": published_count,
                    "authored": authored,
                    "points": self.scores.total_for_user(user.id, group_id),
                }
            )
        return rows

    def student_scores(self, actor: User, group_id: int, user_id: int) -> dict:
        if not self.group_service.can_manage(actor, group_id):
            raise AppError("Нет доступа к этой группе", 403)

        student = self.users.by_id(user_id)
        if student is None or student.group_id != group_id or student.role != UserRole.STUDENT:
            raise AppError("Студент не найден в выбранной группе", 404)

        entries = self.scores.entries_for_user_group(user_id, group_id)
        attempts_by_test = {item.test_id: item for item in self.attempts.user_attempts(user_id)}
        per_test: dict[int, dict] = {}

        for entry in entries:
            # Баллы преподавателю нужны именно в разрезе тестов. Manual-записи
            # без test_id в этот экран не включаем: они не относятся к тесту.
            if entry.test_id is None or entry.test is None:
                continue
            test = entry.test
            item = per_test.setdefault(
                test.id,
                {
                    "test_id": test.id,
                    "title": test.title,
                    "lesson_date": test.lesson_date.isoformat() if test.lesson_date else None,
                    "author_points": 0,
                    "attempt_points": 0,
                    "percentage": None,
                    "total": 0,
                },
            )
            if entry.kind == ScoreKind.AUTHOR:
                item["author_points"] += int(entry.points or 0)
            elif entry.kind == ScoreKind.ATTEMPT:
                item["attempt_points"] += int(entry.points or 0)
                attempt = attempts_by_test.get(test.id)
                if attempt and attempt.status == AttemptStatus.SUBMITTED:
                    item["percentage"] = attempt.percentage
            item["total"] += int(entry.points or 0)

        items = sorted(
            per_test.values(),
            key=lambda item: (item["lesson_date"] or "", item["test_id"]),
            reverse=True,
        )
        return {
            "student": {
                "id": student.id,
                "full_name": student.full_name,
                "email": student.email,
            },
            "total": sum(item["total"] for item in items),
            "items": items,
        }

    def update_schedule(self, actor: User, test_id: int, data: TestScheduleUpdate) -> dict:
        test = self.tests.by_id(test_id, full=True)
        if not test:
            raise AppError("Тест не найден", 404)
        if not self.group_service.can_manage(actor, test.group_id):
            raise AppError("Нет доступа к тесту", 403)

        changes = data.model_dump(exclude_unset=True)
        # ``duration_minutes=0`` means «до конца срока». Старый SQLite schema
        # хранит колонку как NOT NULL, поэтому даже если клиент прислал JSON null
        # (например, старый закэшированный JS), не пытаемся записать NULL.
        if "duration_minutes" in changes and changes["duration_minutes"] is None:
            changes["duration_minutes"] = 0
        for field, value in changes.items():
            setattr(test, field, value)
        if test.duration_minutes is None:
            test.duration_minutes = 0
        if test.opens_at and test.closes_at and _aware(test.opens_at) >= _aware(test.closes_at):
            raise AppError("Время закрытия должно быть позже времени открытия", 400)
        if int(test.duration_minutes or 0) == 0 and test.opens_at and not test.closes_at:
            raise AppError("Для режима «до конца срока» укажите время закрытия теста", 400)
        self.db.commit()
        return self.test_service.serialize(self.tests.by_id(test_id, full=True))

    def grant_access(self, actor: User, test_id: int, data: AccessOverrideIn) -> dict:
        test = self.tests.by_id(test_id, full=True)
        if not test:
            raise AppError("Тест не найден", 404)
        if not self.group_service.can_manage(actor, test.group_id):
            raise AppError("Нет доступа к тесту", 403)

        student = next((item for item in self.groups.students(test.group_id) if item.id == data.user_id), None)
        if student is None:
            raise AppError("Студент не состоит в этой группе", 400)

        active_override = data.opens_at is not None or data.closes_at is not None
        author = next((item for item in test.authors if item.user_id == data.user_id), None)
        if active_override and test.uses_author_quota and author and author.qualified:
            raise AppError("Автор, выполнивший квоту и получивший 5 баллов, не проходит собственный тест", 409)

        attempt_reset = False
        if active_override:
            old_attempt = self.attempts.by_test_user(test.id, data.user_id)
            # Индивидуальное повторное открытие опубликованного теста означает
            # новую попытку. Уже завершённую попытку и её баллы аннулируем.
            # Незавершённую попытку сохраняем, чтобы изменение срока не стирало
            # ответы студента прямо во время прохождения.
            if old_attempt and old_attempt.status == AttemptStatus.SUBMITTED:
                from sqlalchemy import delete
                from app.models.entities import ScoreEntry

                self.db.execute(
                    delete(ScoreEntry).where(
                        ScoreEntry.user_id == old_attempt.user_id,
                        ScoreEntry.test_id == old_attempt.test_id,
                        ScoreEntry.kind == ScoreKind.ATTEMPT,
                    )
                )
                self.attempts.delete_attempt(old_attempt)
                attempt_reset = True

        self.tests.upsert_access_override(
            test_id=test.id,
            user_id=data.user_id,
            granted_by_id=actor.id,
            opens_at=data.opens_at,
            closes_at=data.closes_at,
        )
        self.db.commit()
        return {
            "message": "Индивидуальный доступ сохранён",
            "attempt_reset": attempt_reset,
        }

    def test_detail(self, actor: User, test_id: int) -> dict:
        test = self.tests.by_id(test_id, full=True)
        if not test:
            raise AppError("Тест не найден", 404)
        if not self.group_service.can_manage(actor, test.group_id):
            raise AppError("Нет доступа к этому тесту", 403)
        payload = self.test_service.serialize(test, include_answers=True)
        payload["access_overrides"] = [
            {
                "user_id": item.user_id,
                "opens_at": item.opens_at.isoformat() if item.opens_at else None,
                "closes_at": item.closes_at.isoformat() if item.closes_at else None,
            }
            for item in self.tests.access_overrides_for_test(test.id)
            if item.opens_at is not None or item.closes_at is not None
        ]
        payload["attempts"] = [
            {
                "id": attempt.id,
                "user_id": attempt.user_id,
                "user_name": attempt.user.full_name,
                "status": attempt.status.value,
                "score": attempt.score,
                "percentage": attempt.percentage,
                "started_at": attempt.started_at.isoformat(),
                "submitted_at": attempt.submitted_at.isoformat() if attempt.submitted_at else None,
            }
            for attempt in self.attempts.for_test(test.id)
        ]
        return payload

    def reset_attempt(self, actor: User, attempt_id: int) -> dict:
        attempt = self.attempts.by_id(attempt_id, full=True)
        if not attempt:
            raise AppError("Попытка не найдена", 404)
        if not self.group_service.can_manage(actor, attempt.test.group_id):
            raise AppError("Нет доступа к попытке", 403)
        from sqlalchemy import delete
        from app.models.entities import ScoreEntry
        self.db.execute(
            delete(ScoreEntry).where(
                ScoreEntry.user_id == attempt.user_id,
                ScoreEntry.test_id == attempt.test_id,
                ScoreEntry.kind == ScoreKind.ATTEMPT,
            )
        )
        self.attempts.delete_attempt(attempt)
        self.db.commit()
        return {"message": "Попытка аннулирована. Студент может пройти тест заново."}

    def group_tests(self, actor: User, group_id: int) -> list[dict]:
        if not self.group_service.can_manage(actor, group_id):
            raise AppError("Нет доступа к этой группе", 403)
        return [self.test_service.serialize(test) for test in self.tests.list_for_group(group_id)]
