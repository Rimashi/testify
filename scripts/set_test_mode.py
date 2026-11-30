"""Repair the persisted mode of an unpublished test.

Usage:
    python scripts/set_test_mode.py 12 teacher
    python scripts/set_test_mode.py 12 student

This is intentionally limited to draft/review tests. Published tests may already
have scores and attempts whose historical meaning must not be rewritten.
"""

from __future__ import annotations

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import delete

from app.db.session import SessionLocal
from app.models.entities import ScoreEntry, ScoreKind, TestAuthor, TestStatus
from app.db.test_repository import TestRepository


def main() -> int:
    if len(sys.argv) != 3 or sys.argv[2] not in {"teacher", "student"}:
        print("Usage: python scripts/set_test_mode.py TEST_ID teacher|student")
        return 2

    try:
        test_id = int(sys.argv[1])
    except ValueError:
        print("TEST_ID must be an integer")
        return 2

    mode = sys.argv[2]
    with SessionLocal() as db:
        repo = TestRepository(db)
        test = repo.by_id(test_id, full=True)
        if not test:
            print(f"Test #{test_id} not found")
            return 1
        if test.status not in {TestStatus.DRAFT, TestStatus.REVIEW}:
            print("Only draft/review tests can be converted safely")
            return 1

        if mode == "teacher":
            test.uses_author_quota = False
            db.execute(delete(TestAuthor).where(TestAuthor.test_id == test.id))
            db.execute(
                delete(ScoreEntry).where(
                    ScoreEntry.test_id == test.id,
                    ScoreEntry.kind == ScoreKind.AUTHOR,
                )
            )
            for question in test.questions:
                question.is_active = True
        else:
            test.uses_author_quota = True
            if not repo.author_link(test.id, test.created_by_id):
                repo.add_author(test.id, test.created_by_id)

        db.commit()
        print(
            f"Test #{test.id} mode set to {mode}; "
            f"uses_author_quota={test.uses_author_quota}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
