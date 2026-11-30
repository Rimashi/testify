from __future__ import annotations

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models.entities import GroupTeacher, StudyGroup, User, UserRole


class GroupRepository:
    def __init__(self, db: Session):
        self.db = db

    def list_active(self) -> list[StudyGroup]:
        return list(self.db.scalars(select(StudyGroup).options(selectinload(StudyGroup.teachers)).where(StudyGroup.is_active.is_(True)).order_by(StudyGroup.name)).unique())

    def by_id(self, group_id: int) -> StudyGroup | None:
        return self.db.scalar(
            select(StudyGroup)
            .options(selectinload(StudyGroup.teachers))
            .where(StudyGroup.id == group_id)
        )

    def by_name(self, name: str) -> StudyGroup | None:
        return self.db.scalar(select(StudyGroup).where(func.lower(StudyGroup.name) == name.lower()))

    def create(self, group: StudyGroup) -> StudyGroup:
        self.db.add(group)
        self.db.flush()
        return group


    def clear_teachers(self, group_id: int) -> None:
        self.db.execute(delete(GroupTeacher).where(GroupTeacher.group_id == group_id))
        self.db.flush()

    def clear_teacher_assignments(self, teacher_id: int) -> None:
        self.db.execute(delete(GroupTeacher).where(GroupTeacher.teacher_id == teacher_id, StudyGroup.is_active.is_(True)))
        self.db.flush()

    def assign_teacher(self, group_id: int, teacher_id: int) -> GroupTeacher:
        existing = self.db.scalar(
            select(GroupTeacher).where(
                GroupTeacher.group_id == group_id,
                GroupTeacher.teacher_id == teacher_id,
            )
        )
        if existing:
            return existing
        link = GroupTeacher(group_id=group_id, teacher_id=teacher_id)
        self.db.add(link)
        self.db.flush()
        return link

    def teacher_groups(self, teacher_id: int) -> list[StudyGroup]:
        stmt = (
            select(StudyGroup)
            .join(GroupTeacher, GroupTeacher.group_id == StudyGroup.id)
            .where(GroupTeacher.teacher_id == teacher_id, StudyGroup.is_active.is_(True))
            .order_by(StudyGroup.name)
        )
        return list(self.db.scalars(stmt))

    def students(self, group_id: int) -> list[User]:
        return list(
            self.db.scalars(
                select(User)
                .where(User.group_id == group_id, User.role == UserRole.STUDENT, User.is_active.is_(True))
                .order_by(User.last_name, User.first_name)
            )
        )

    def student_count(self, group_id: int) -> int:
        return int(
            self.db.scalar(
                select(func.count(User.id)).where(
                    User.group_id == group_id,
                    User.role == UserRole.STUDENT,
                    User.is_active.is_(True),
                )
            )
            or 0
        )
