from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.controllers import dashboard_controller
from app.db.session import get_db
from app.models.entities import User

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("")
def dashboard(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return dashboard_controller.dashboard(db, user)


@router.get("/history")
def history(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return dashboard_controller.history(db, user)
