from __future__ import annotations

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import require_teacher, require_teacher_only
from app.schemas.tests import TestAssignment
from app.db.session import get_db
from app.models.entities import User
from app.services.test_library_service import TestLibraryService

router = APIRouter(prefix="/api/library", tags=["test-library"])


@router.get("/tests")
def tests(
    q: str | None = Query(default=None),
    group_id: int | None = Query(default=None),
    status: str | None = Query(default=None),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    scope: Literal["materials", "assignments", "all"] = Query(default="materials"),
    db: Session = Depends(get_db),
    actor: User = Depends(require_teacher),
):
    return TestLibraryService(db).list_tests(actor, q, group_id, status, date_from, date_to, scope)


@router.get("/tests/{test_id}")
def test_detail(
    test_id: int,
    db: Session = Depends(get_db),
    actor: User = Depends(require_teacher),
):
    return TestLibraryService(db).detail(actor, test_id)


@router.get("/tests/{test_id}/docx")
def export_test_docx(
    test_id: int,
    db: Session = Depends(get_db),
    actor: User = Depends(require_teacher),
):
    body = TestLibraryService(db).export_docx(actor, test_id)
    return Response(
        body,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="test-{test_id}.docx"'},
    )


@router.get("/export/docx-zip")
def export_tests_zip(
    q: str | None = Query(default=None),
    group_id: int | None = Query(default=None),
    status: str | None = Query(default=None),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    scope: Literal["materials", "assignments", "all"] = Query(default="materials"),
    db: Session = Depends(get_db),
    actor: User = Depends(require_teacher),
):
    body, count = TestLibraryService(db).export_zip(
        actor, q, group_id, status, date_from, date_to, scope
    )
    return Response(
        body,
        media_type="application/zip",
        headers={
            "Content-Disposition": 'attachment; filename="ball-plus-tests.zip"',
            "X-Ball-Plus-Tests": str(count),
        },
    )


@router.post("/tests/{test_id}/assign", status_code=201)
def assign_test(test_id: int, data: TestAssignment,
                db: Session = Depends(get_db), actor: User = Depends(require_teacher_only)):
    return TestLibraryService(db).assign(actor, test_id, data)
