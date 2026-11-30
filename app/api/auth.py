from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.controllers import auth_controller
from app.core.config import get_settings
from app.db.session import get_db
from app.models.entities import User
from app.schemas.auth import LoginRequest, RegisterRequest

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register")
def register(data: RegisterRequest, db: Session = Depends(get_db)):
    return auth_controller.register(db, data)


@router.post("/login")
def login(data: LoginRequest, db: Session = Depends(get_db)):
    return auth_controller.login(db, data)


@router.post("/logout")
def logout(request: Request, db: Session = Depends(get_db)):
    return auth_controller.logout(db, request.cookies.get(get_settings().cookie_name))


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return auth_controller.me(user)
