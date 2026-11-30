from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import require_teacher_only
from app.controllers import teacher_controller
from app.db.session import get_db
from app.models.entities import User
from app.schemas.tests import AccessOverrideIn, TestScheduleUpdate
from app.schemas.groups import AssignStudentRequest

router = APIRouter(prefix="/api/teacher", tags=["teacher"])


@router.get("/overview")
def overview(db: Session = Depends(get_db), actor: User = Depends(require_teacher_only)):
    return teacher_controller.overview(db, actor)


@router.get("/groups/{group_id}/students")
def students(group_id: int, db: Session = Depends(get_db), actor: User = Depends(require_teacher_only)):
    return teacher_controller.students(db, actor, group_id)


@router.get("/groups/{group_id}/tests")
def tests(group_id: int, db: Session = Depends(get_db), actor: User = Depends(require_teacher_only)):
    return teacher_controller.tests(db, actor, group_id)


@router.get("/groups/{group_id}/students/{user_id}/scores")
def student_scores(
    group_id: int,
    user_id: int,
    db: Session = Depends(get_db),
    actor: User = Depends(require_teacher_only),
):
    return teacher_controller.student_scores(db, actor, group_id, user_id)


@router.get("/unassigned-students")
def unassigned_students(
    q: str | None = Query(default=None),
    db: Session = Depends(get_db),
    actor: User = Depends(require_teacher_only),
):
    return teacher_controller.unassigned_students(db, actor, q)


@router.post("/groups/{group_id}/students")
def assign_student(
    group_id: int,
    data: AssignStudentRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_teacher_only),
):
    return teacher_controller.assign_student(db, actor, group_id, data.user_id)


@router.get("/tests/{test_id}")
def test_detail(
    test_id: int,
    db: Session = Depends(get_db),
    actor: User = Depends(require_teacher_only),
):
    return teacher_controller.test_detail(db, actor, test_id)


@router.post("/tests/{test_id}/access")
def access(
    test_id: int,
    data: AccessOverrideIn,
    db: Session = Depends(get_db),
    actor: User = Depends(require_teacher_only),
):
    return teacher_controller.grant_access(db, actor, test_id, data)


@router.patch("/tests/{test_id}/schedule")
def update_schedule(
    test_id: int,
    data: TestScheduleUpdate,
    db: Session = Depends(get_db),
    actor: User = Depends(require_teacher_only),
):
    return teacher_controller.update_schedule(db, actor, test_id, data)


@router.delete("/attempts/{attempt_id}")
def reset_attempt(
    attempt_id: int,
    db: Session = Depends(get_db),
    actor: User = Depends(require_teacher_only),
):
    return teacher_controller.reset_attempt(db, actor, attempt_id)
