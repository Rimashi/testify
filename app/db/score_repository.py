from __future__ import annotations

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, joinedload

from app.models.entities import ScoreEntry, ScoreKind, Test


class ScoreRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, user_id: int, test_id: int | None, kind: ScoreKind) -> ScoreEntry | None:
        stmt = select(ScoreEntry).where(ScoreEntry.user_id == user_id, ScoreEntry.kind == kind)
        if test_id is None:
            stmt = stmt.where(ScoreEntry.test_id.is_(None))
        else:
            stmt = stmt.where(ScoreEntry.test_id == test_id)
        return self.db.scalar(stmt)

    def add(self, entry: ScoreEntry) -> ScoreEntry:
        self.db.add(entry)
        self.db.flush()
        return entry


    def delete_for_test(self, test_id: int, kind: ScoreKind | None = None) -> None:
        stmt = delete(ScoreEntry).where(ScoreEntry.test_id == test_id)
        if kind is not None:
            stmt = stmt.where(ScoreEntry.kind == kind)
        self.db.execute(stmt)
        self.db.flush()

    def total_for_user(self, user_id: int, group_id: int | None = None) -> int:
        stmt = select(func.coalesce(func.sum(ScoreEntry.points), 0)).where(ScoreEntry.user_id == user_id)
        if group_id is not None:
            stmt = stmt.where(ScoreEntry.group_id == group_id)
        return int(self.db.scalar(stmt) or 0)


    def points_for_user_test(self, user_id: int, test_id: int) -> int | None:
        value = self.db.scalar(
            select(func.sum(ScoreEntry.points)).where(
                ScoreEntry.user_id == user_id,
                ScoreEntry.test_id == test_id,
            )
        )
        return int(value) if value is not None else None

    def kind_count_for_user(self, user_id: int, kind: ScoreKind) -> int:
        return int(
            self.db.scalar(
                select(func.count(ScoreEntry.id)).where(
                    ScoreEntry.user_id == user_id,
                    ScoreEntry.kind == kind,
                )
            )
            or 0
        )

    def entries_for_user(self, user_id: int) -> list[ScoreEntry]:
        return list(
            self.db.scalars(
                select(ScoreEntry)
                .options(joinedload(ScoreEntry.test))
                .where(ScoreEntry.user_id == user_id)
                .order_by(ScoreEntry.created_at.desc())
            ).unique()
        )

    def entries_for_user_group(self, user_id: int, group_id: int) -> list[ScoreEntry]:
        return list(
            self.db.scalars(
                select(ScoreEntry)
                .options(joinedload(ScoreEntry.test))
                .where(
                    ScoreEntry.user_id == user_id,
                    ScoreEntry.group_id == group_id,
                )
                .order_by(ScoreEntry.created_at.desc())
            ).unique()
        )
