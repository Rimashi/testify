from __future__ import annotations

from sqlalchemy.orm import Session

from app.models.entities import User
from app.services.dashboard_service import DashboardService


def dashboard(db: Session, user: User) -> dict:
    return DashboardService(db).dashboard(user)


def history(db: Session, user: User) -> list[dict]:
    return DashboardService(db).history(user)
