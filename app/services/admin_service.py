from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db.user_repository import UserRepository
from app.db.group_repository import GroupRepository
from app.db.test_repository import TestRepository
from app.db.attempt_repository import AttemptRepository
from app.services.group_service import GroupService
from app.models.entities import StudyGroup, Test, User, UserRole


class AdminService:
    def __init__(self, db: Session):
        self.db = db
        self.users = UserRepository(db)
        self.groups = GroupService(db)
        self.group_repo = GroupRepository(db)
        self.tests = TestRepository(db)
        self.attempts = AttemptRepository(db)


    def overview(self, actor: User) -> dict:
        self._require_admin(actor)
        return {
            "users": int(self.db.scalar(select(func.count(User.id))) or 0),
            "teachers": int(self.db.scalar(select(func.count(User.id)).where(User.role == UserRole.TEACHER)) or 0),
            "groups": int(self.db.scalar(select(func.count(StudyGroup.id)).where(StudyGroup.is_active.is_(True))) or 0),
            "tests": int(self.db.scalar(select(func.count(Test.id))) or 0),
        }

    def groups_list(self, actor: User) -> list[dict]:
        self._require_admin(actor)
        return [self.groups.serialize(g) for g in self.groups.teacher_groups(actor)]

    def teachers_list(self, actor: User) -> list[dict]:
        self._require_admin(actor)
        return [
            {"id": u.id, "full_name": u.full_name, "email": u.email}
            for u in self.users.search(None, limit=500)
            if u.is_active and u.role == UserRole.TEACHER
        ]

    def set_group_teacher(self, actor: User, group_id: int, teacher_id: int | None) -> dict:
        self._require_admin(actor)
        return self.groups.set_primary_teacher(actor, group_id, teacher_id)

    def backup(self, actor: User) -> dict:
        self._require_admin(actor)
        from app.services.test_service import TestService
        return {
            "version": 1,
            "users": [self.serialize_user(u) for u in self.users.search(None, limit=10000)],
            "groups": self.groups_list(actor),
            "tests": [TestService(self.db).serialize(t, include_answers=True) for t in self.tests.list_all(limit=10000)],
        }

    def users_list(self, actor: User, query: str | None = None) -> list[dict]:
        self._require_admin(actor)
        return [self.serialize_user(user) for user in self.users.search(query)]

    def change_role(self, actor: User, user_id: int, role: str) -> dict:
        self._require_admin(actor)
        target = self.users.by_id(user_id)
        if not target:
            raise AppError("Пользователь не найден", 404)
        try:
            new_role = UserRole(role)
        except ValueError as exc:
            raise AppError("Неизвестная роль", 400) from exc
        if actor.id == target.id and new_role != UserRole.ADMIN:
            raise AppError("Нельзя снять роль администратора с самого себя", 400)
        old_role = target.role
        self.users.set_role(target, new_role)
        if new_role != UserRole.STUDENT:
            target.group_id = None
        if old_role in {UserRole.TEACHER, UserRole.ADMIN} and new_role == UserRole.STUDENT:
            self.group_repo.clear_teacher_assignments(target.id)
        self.db.commit()
        return self.serialize_user(target)

    def deactivate_user(self, actor: User, user_id: int) -> dict:
        self._require_admin(actor)
        target = self.users.by_id(user_id)
        if not target:
            raise AppError("Пользователь не найден", 404)
        if target.id == actor.id:
            raise AppError("Нельзя удалить собственный аккаунт администратора", 400)
        target.is_active = False
        if target.role in {UserRole.TEACHER, UserRole.ADMIN}:
            self.group_repo.clear_teacher_assignments(target.id)
        self.db.commit()
        return self.serialize_user(target)

    def restore_user(self, actor: User, user_id: int) -> dict:
        self._require_admin(actor)
        target = self.users.by_id(user_id)
        if not target:
            raise AppError("Пользователь не найден", 404)
        target.is_active = True
        self.db.commit()
        return self.serialize_user(target)

    def tests_list(
        self,
        actor: User,
        query: str | None = None,
        group_id: int | None = None,
        status: str | None = None,
    ) -> list[dict]:
        self._require_admin(actor)
        from app.services.test_service import TestService
        service = TestService(self.db)
        return [service.serialize(test) for test in self.tests.list_all(query, group_id, status)]

    def test_detail(self, actor: User, test_id: int) -> dict:
        self._require_admin(actor)
        test = self.tests.by_id(test_id, full=True)
        if not test:
            raise AppError("Тест не найден", 404)
        from app.services.test_service import TestService
        return TestService(self.db).serialize(test, include_answers=True)

    def activity(self, actor: User) -> list[dict]:
        self._require_admin(actor)
        result = []
        for attempt in self.attempts.recent_submitted():
            result.append({
                "id": attempt.id,
                "user_id": attempt.user_id,
                "user_name": attempt.user.full_name,
                "user_email": attempt.user.email,
                "test_id": attempt.test_id,
                "test_title": attempt.test.title,
                "group_name": attempt.test.group.name if attempt.test.group else None,
                "correct_count": attempt.correct_count,
                "total_questions": attempt.total_questions,
                "percentage": attempt.percentage,
                "score": attempt.score,
                "submitted_at": attempt.submitted_at.isoformat() if attempt.submitted_at else None,
            })
        return result

    def set_group(self, actor: User, user_id: int, group_id: int | None) -> dict:
        self._require_admin(actor)
        return self.groups.set_student_group(actor, user_id, group_id)

    @staticmethod
    def _require_admin(actor: User) -> None:
        if actor.role != UserRole.ADMIN:
            raise AppError("Доступ только для администратора", 403)

    @staticmethod
    def serialize_user(user: User) -> dict:
        return {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role.value,
            "group_id": user.group_id,
            "group_name": user.group.name if user.group else None,
            "is_active": user.is_active,
            "created_at": user.created_at.isoformat(),
        }
