from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.api.deps import require_teacher_only
from app.controllers import yandex_controller
from app.core.config import get_settings
from app.db.session import get_db
from app.models.entities import User

router = APIRouter(prefix="/api/yandex", tags=["yandex"])


@router.get("/connect-url")
def connect_url(
    db: Session = Depends(get_db), actor: User = Depends(require_teacher_only)
):
    return yandex_controller.connect_url(db, actor)


@router.get("/callback")
def callback(
    request: Request,
    code: str = Query(...),
    state: str = Query(...),
    db: Session = Depends(get_db),
    actor: User = Depends(require_teacher_only),
):
    nonce = request.cookies.get(get_settings().oauth_nonce_cookie_name)
    return yandex_controller.callback(db, actor, code, state, nonce)


@router.get("/status")
def status(db: Session = Depends(get_db), actor: User = Depends(require_teacher_only)):
    return yandex_controller.status(db, actor)


@router.post("/groups/{group_id}/sync")
def sync(
    group_id: int,
    db: Session = Depends(get_db),
    actor: User = Depends(require_teacher_only),
):
    return yandex_controller.sync(db, actor, group_id)


@router.delete("/disconnect")
def disconnect(
    db: Session = Depends(get_db),
    actor: User = Depends(require_teacher_only),
):
    return yandex_controller.disconnect(db, actor)
