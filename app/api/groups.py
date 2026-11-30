from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import require_admin, require_teacher
from app.controllers import group_controller
from app.db.session import get_db
from app.models.entities import User
from app.schemas.groups import AssignTeacherRequest, GroupCreate, GroupSpreadsheetUpdate, GroupRename, StudentMove

router = APIRouter(prefix="/api/groups", tags=["groups"])


@router.get("")
def list_public(db: Session = Depends(get_db)):
    return group_controller.public_groups(db)


@router.post("")
def create(
    data: GroupCreate,
    db: Session = Depends(get_db),
    actor: User = Depends(require_teacher),
):
    return group_controller.create_group(db, actor, data)


@router.get("/managed")
def managed(
    db: Session = Depends(get_db),
    actor: User = Depends(require_teacher),
):
    return group_controller.teacher_groups(db, actor)


@router.patch("/{group_id}/spreadsheet")
def spreadsheet(
    group_id: int,
    data: GroupSpreadsheetUpdate,
    db: Session = Depends(get_db),
    actor: User = Depends(require_teacher),
):
    return group_controller.update_spreadsheet(db, actor, group_id, data)


@router.post("/{group_id}/teachers")
def assign_teacher(
    group_id: int,
    data: AssignTeacherRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_admin),
):
    return group_controller.assign_teacher(db, actor, group_id, data.teacher_id)


@router.get("/students/unassigned")
def unassigned(q: str | None = None, db: Session = Depends(get_db), actor: User = Depends(require_teacher)):
    return group_controller.unassigned(db, actor, q)


@router.post("/students/move")
def move(data: StudentMove, db: Session = Depends(get_db), actor: User = Depends(require_teacher)):
    return group_controller.move(db, actor, data)


@router.get("/{group_id}/students")
def members(group_id: int, db: Session = Depends(get_db), actor: User = Depends(require_teacher)):
    return group_controller.members(db, actor, group_id)


@router.patch("/{group_id}")
def rename(group_id: int, data: GroupRename, db: Session = Depends(get_db), actor: User = Depends(require_teacher)):
    return group_controller.rename(db, actor, group_id, data.name)


@router.delete("/{group_id}")
def remove(group_id: int, db: Session = Depends(get_db), actor: User = Depends(require_teacher)):
    return group_controller.remove(db, actor, group_id)
