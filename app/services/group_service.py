from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db.group_repository import GroupRepository
from app.db.user_repository import UserRepository
from app.models.entities import StudyGroup, User, UserRole
from app.schemas.groups import GroupCreate, GroupSpreadsheetUpdate


class GroupService:
    def __init__(self, db: Session):
        self.db = db
        self.groups = GroupRepository(db)
        self.users = UserRepository(db)

    def public_groups(self) -> list[dict]:
        # Public registration data must stay deliberately minimal.
        # Spreadsheet/Yandex details, teachers and aggregate counts are private.
        return [self.serialize_public(g) for g in self.groups.list_active()]

    @staticmethod
    def current_semester(now: datetime | None = None) -> str:
        now = now or datetime.now(timezone.utc)
        if now.month >= 8:
            return f"{now.year}/{now.year + 1} · осень"
        return f"{now.year - 1}/{now.year} · весна"

    def create(self, actor: User, data: GroupCreate) -> StudyGroup:
        if actor.role not in {UserRole.TEACHER, UserRole.ADMIN}:
            raise AppError("Создавать группы может преподаватель или администратор", 403)
        if len(data.name.strip()) < 2:
            raise AppError("Название должно содержать минимум 2 символа", 422)
        if self.groups.by_name(data.name.strip()):
            raise AppError("Группа с таким названием уже существует", 409)
        group = StudyGroup(
            name=data.name.strip(),
            subject=data.subject.strip(),
            semester=data.semester.strip() if data.semester else self.current_semester(),
            created_by_id=actor.id,
        )
        self.groups.create(group)
        if actor.role == UserRole.TEACHER:
            self.groups.assign_teacher(group.id, actor.id)
        self.db.commit()
        return group

    def set_primary_teacher(self, actor: User, group_id: int, teacher_id: int | None) -> dict:
        if actor.role != UserRole.ADMIN:
            raise AppError("Назначать преподавателя может только администратор", 403)
        group = self.groups.by_id(group_id)
        if not group:
            raise AppError("Группа не найдена", 404)
        teacher = None
        if teacher_id is not None:
            teacher = self.users.by_id(teacher_id)
            if not teacher:
                raise AppError("Пользователь не найден", 404)
            if teacher.role not in {UserRole.TEACHER, UserRole.ADMIN}:
                raise AppError("Выбранный пользователь не является преподавателем", 400)
        self.groups.clear_teachers(group_id)
        if teacher is not None:
            self.groups.assign_teacher(group_id, teacher.id)
        self.db.commit()
        self.db.expire_all()
        return self.serialize(self.groups.by_id(group_id))

    def assign_teacher(self, actor: User, group_id: int, teacher_id: int) -> None:
        if actor.role != UserRole.ADMIN:
            raise AppError("Назначать преподавателей может только администратор", 403)
        group = self.groups.by_id(group_id)
        teacher = self.users.by_id(teacher_id)
        if not group or not teacher:
            raise AppError("Группа или пользователь не найдены", 404)
        if teacher.role not in {UserRole.TEACHER, UserRole.ADMIN}:
            raise AppError("Сначала назначьте пользователю роль преподавателя", 400)
        self.groups.assign_teacher(group_id, teacher_id)
        self.db.commit()

    def unassigned_students(self, actor: User, query: str | None = None) -> list[dict]:
        if actor.role not in {UserRole.TEACHER, UserRole.ADMIN}:
            raise AppError("Доступ только для преподавателя", 403)
        return [
            {"id": user.id, "full_name": user.full_name, "email": user.email}
            for user in self.users.unassigned_students(query)
        ]

    def assign_student(self, actor: User, group_id: int, user_id: int) -> dict:
        group = self.groups.by_id(group_id)
        student = self.users.by_id(user_id)
        if not group or not group.is_active or not student:
            raise AppError("Группа или студент не найдены", 404)
        if student.role != UserRole.STUDENT:
            raise AppError("В учебную группу можно назначить только студента", 400)

        if actor.role == UserRole.TEACHER:
            if not self.can_manage(actor, group_id):
                raise AppError("Нет доступа к этой группе", 403)
            if student.group_id is not None and student.group_id != group_id:
                raise AppError("Студент уже состоит в другой группе. Перевести его может администратор.", 409)
        elif actor.role != UserRole.ADMIN:
            raise AppError("Недостаточно прав", 403)

        student.group_id = group_id
        self.db.commit()
        return {
            "id": student.id,
            "full_name": student.full_name,
            "email": student.email,
            "group_id": group.id,
            "group_name": group.name,
        }

    def set_student_group(self, actor: User, user_id: int, group_id: int | None) -> dict:
        if actor.role != UserRole.ADMIN:
            raise AppError("Назначать группу вручную может только администратор", 403)
        student = self.users.by_id(user_id)
        if not student:
            raise AppError("Пользователь не найден", 404)
        if student.role != UserRole.STUDENT:
            raise AppError("Группа назначается только пользователям с ролью student", 400)
        group = None
        if group_id is not None:
            group = self.groups.by_id(group_id)
            if not group or not group.is_active:
                raise AppError("Группа не найдена", 404)
        student.group_id = group_id
        self.db.commit()
        return {
            "id": student.id,
            "full_name": student.full_name,
            "group_id": group_id,
            "group_name": group.name if group else None,
        }

    def managed_group(self, actor: User, group_id: int) -> StudyGroup:
        group = self.groups.by_id(group_id)
        if not group or not group.is_active:
            raise AppError("Группа не найдена", 404)
        if not self.can_manage(actor, group_id):
            raise AppError("Нет доступа к этой группе", 403)
        return group

    def rename(self, actor: User, group_id: int, name: str) -> dict:
        group = self.managed_group(actor, group_id)
        name = name.strip()
        if len(name) < 2:
            raise AppError("Название должно содержать минимум 2 символа", 422)
        existing = self.groups.by_name(name)
        if existing and existing.id != group_id:
            raise AppError("Группа с таким названием уже существует", 409)
        group.name = name
        self.db.commit()
        return self.serialize(group)

    def remove(self, actor: User, group_id: int) -> dict:
        from sqlalchemy import select
        group = self.managed_group(actor, group_id)
        if self.db.scalar(select(User.id).where(User.group_id == group_id).limit(1)):
            raise AppError("Сначала переведите всех студентов в другую группу", 409)
        # Archive the record: tests, attempts and scores must retain their group.
        group.is_active = False
        self.db.commit()
        return {"message": "Группа удалена из активных списков. История сохранена."}

    def members(self, actor: User, group_id: int) -> list[dict]:
        from sqlalchemy import select
        self.managed_group(actor, group_id)
        return [{"id": u.id, "full_name": u.full_name, "email": u.email,
                 "group_id": u.group_id, "is_active": u.is_active}
                for u in self.db.scalars(select(User).where(
                    User.group_id == group_id, User.role == UserRole.STUDENT
                ).order_by(User.last_name, User.first_name, User.id))]

    def move_student(self, actor: User, user_id: int, source_group_id: int | None,
                     target_group_id: int | None) -> dict:
        from sqlalchemy import update
        if actor.role not in {UserRole.TEACHER, UserRole.ADMIN}:
            raise AppError("Недостаточно прав", 403)
        student = self.users.by_id(user_id)
        if not student or student.role != UserRole.STUDENT:
            raise AppError("Студент не найден", 404)
        if student.group_id != source_group_id:
            raise AppError("Группа студента уже изменилась. Обновите страницу", 409)
        if source_group_id is not None:
            self.managed_group(actor, source_group_id)
        if target_group_id is not None:
            self.managed_group(actor, target_group_id)
        result = self.db.execute(update(User).where(
            User.id == user_id, User.group_id == source_group_id
        ).values(group_id=target_group_id))
        if result.rowcount != 1:
            self.db.rollback()
            raise AppError("Группа студента уже изменилась. Обновите страницу", 409)
        self.db.commit()
        return {"id": user_id, "group_id": target_group_id}

    def can_manage(self, actor: User, group_id: int) -> bool:
        if actor.role == UserRole.ADMIN:
            return True
        if actor.role != UserRole.TEACHER:
            return False
        return any(group.id == group_id for group in self.groups.teacher_groups(actor.id))

    def teacher_groups(self, actor: User) -> list[StudyGroup]:
        if actor.role == UserRole.ADMIN:
            return self.groups.list_active()
        if actor.role != UserRole.TEACHER:
            raise AppError("Доступ только для преподавателя", 403)
        return self.groups.teacher_groups(actor.id)

    def update_spreadsheet(self, actor: User, group_id: int, data: GroupSpreadsheetUpdate) -> StudyGroup:
        if not self.can_manage(actor, group_id):
            raise AppError("Нет доступа к этой группе", 403)
        group = self.groups.by_id(group_id)
        if not group:
            raise AppError("Группа не найдена", 404)
        new_url = data.public_url.strip() if data.public_url else None
        if group.yandex_public_url != new_url:
            # The writable Disk path is resolved automatically from the linked Yandex account.
            group.yandex_disk_path = None
        group.yandex_public_url = new_url
        group.yandex_sheet_name = data.sheet_name.strip() if data.sheet_name else None
        self.db.commit()
        return group


    @staticmethod
    def serialize_public(group: StudyGroup) -> dict:
        return {
            "id": group.id,
            "name": group.name,
            "subject": group.subject,
            "semester": group.semester,
        }

    def serialize(self, group: StudyGroup) -> dict:
        return {
            "id": group.id,
            "name": group.name,
            "subject": group.subject,
            "semester": group.semester,
            "is_active": group.is_active,
            "students_count": self.groups.student_count(group.id),
            "teachers": [{"id": t.id, "full_name": t.full_name, "email": t.email} for t in group.teachers],
            "yandex_public_url": group.yandex_public_url,
            "yandex_disk_path": group.yandex_disk_path,
            "yandex_sheet_name": group.yandex_sheet_name,
            "yandex_match_column": group.yandex_match_column,
            "yandex_score_column": group.yandex_score_column,
        }
