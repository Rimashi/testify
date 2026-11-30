from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.entities import User, UserRole

router = APIRouter(prefix="/api/users", tags=["users"])


@router.get("/group")
def group_users(
    db: Session = Depends(get_db),
    actor: User = Depends(get_current_user),
):
    if actor.group_id is None:
        return []
    users = db.scalars(
        select(User)
        .where(
            User.group_id == actor.group_id,
            User.is_active.is_(True),
            User.role == UserRole.STUDENT,
        )
        .order_by(User.last_name, User.first_name)
    )
    return [
        {"id": user.id, "full_name": user.full_name, "email": user.email}
        for user in users
    ]
