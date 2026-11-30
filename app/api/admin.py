from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
import json
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.controllers import admin_controller
from app.db.session import get_db
from app.models.entities import User
from app.schemas.admin import GroupTeacherUpdate, GroupUpdate, RoleUpdate

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/overview")
def overview(db: Session = Depends(get_db), actor: User = Depends(require_admin)):
    return admin_controller.overview(db, actor)


@router.get("/groups")
def groups(db: Session = Depends(get_db), actor: User = Depends(require_admin)):
    return admin_controller.groups(db, actor)


@router.get("/teachers")
def teachers(db: Session = Depends(get_db), actor: User = Depends(require_admin)):
    return admin_controller.teachers(db, actor)


@router.patch("/groups/{group_id}/teacher")
def set_group_teacher(
    group_id: int,
    data: GroupTeacherUpdate,
    db: Session = Depends(get_db),
    actor: User = Depends(require_admin),
):
    return admin_controller.set_group_teacher(db, actor, group_id, data.teacher_id)


@router.get("/backup")
def backup(db: Session = Depends(get_db), actor: User = Depends(require_admin)):
    payload = admin_controller.backup(db, actor)
    body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
    return Response(body, media_type="application/json; charset=utf-8", headers={"Content-Disposition": 'attachment; filename="ball-plus-backup.json"'})



@router.get("/users")
def users(
    q: str | None = Query(default=None),
    db: Session = Depends(get_db),
    actor: User = Depends(require_admin),
):
    return admin_controller.users(db, actor, q)


@router.patch("/users/{user_id}/role")
def role(
    user_id: int,
    data: RoleUpdate,
    db: Session = Depends(get_db),
    actor: User = Depends(require_admin),
):
    return admin_controller.role(db, actor, user_id, data.role)


@router.delete("/users/{user_id}")
def deactivate_user(
    user_id: int,
    db: Session = Depends(get_db),
    actor: User = Depends(require_admin),
):
    return admin_controller.deactivate_user(db, actor, user_id)


@router.post("/users/{user_id}/restore")
def restore_user(
    user_id: int,
    db: Session = Depends(get_db),
    actor: User = Depends(require_admin),
):
    return admin_controller.restore_user(db, actor, user_id)


@router.patch("/users/{user_id}/group")
def group(
    user_id: int,
    data: GroupUpdate,
    db: Session = Depends(get_db),
    actor: User = Depends(require_admin),
):
    return admin_controller.group(db, actor, user_id, data.group_id)


@router.get("/tests")
def tests(
    q: str | None = Query(default=None),
    group_id: int | None = Query(default=None),
    status: str | None = Query(default=None),
    db: Session = Depends(get_db),
    actor: User = Depends(require_admin),
):
    return admin_controller.tests(db, actor, q, group_id, status)


@router.get("/export/tests")
def export_tests(
    q: str | None = Query(default=None),
    group_id: int | None = Query(default=None),
    status: str | None = Query(default=None),
    db: Session = Depends(get_db),
    actor: User = Depends(require_admin),
):
    payload = admin_controller.tests(db, actor, q, group_id, status)
    body = json.dumps({"tests": payload}, ensure_ascii=False, indent=2).encode("utf-8")
    return Response(
        body,
        media_type="application/json; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="ball-plus-tests.json"'},
    )


@router.get("/tests/{test_id}")
def test_detail(
    test_id: int,
    db: Session = Depends(get_db),
    actor: User = Depends(require_admin),
):
    return admin_controller.test_detail(db, actor, test_id)


@router.get("/tests/{test_id}/export")
def export_test(
    test_id: int,
    db: Session = Depends(get_db),
    actor: User = Depends(require_admin),
):
    payload = admin_controller.test_detail(db, actor, test_id)
    body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
    return Response(
        body,
        media_type="application/json; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="test-{test_id}.json"'},
    )


@router.get("/activity")
def activity(
    db: Session = Depends(get_db),
    actor: User = Depends(require_admin),
):
    return admin_controller.activity(db, actor)
