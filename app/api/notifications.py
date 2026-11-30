from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.entities import User, UserRole
from app.services.dashboard_service import DashboardService
from app.services.teacher_service import TeacherService

router = APIRouter(prefix="/api/notifications", tags=["notifications"])


@router.get("")
def list_notifications(
    db: Session = Depends(get_db),
    actor: User = Depends(get_current_user),
):
    items: list[dict] = []
    now = datetime.now(timezone.utc)
    if actor.role == UserRole.STUDENT:
        data = DashboardService(db).dashboard(actor)
        for test in data.get("available_tests", [])[:4]:
            closes = test.get("closes_at")
            text = "Тест доступен для прохождения."
            if closes:
                text = f"Доступен до {closes}."
            items.append({
                "title": f"Доступен тест «{test['title']}»",
                "text": text,
                "href": f"/test?test_id={test['id']}",
                "time_label": "сейчас",
                "unread": True,
            })
        for row in data.get("recent", [])[:2]:
            items.append({
                "title": f"Результат: {row['title']}",
                "text": f"Начислено {row.get('score') or 0} балл(а).",
                "href": f"/results?attempt_id={row['attempt_id']}",
                "time_label": "недавно",
                "unread": False,
            })
    elif actor.role == UserRole.TEACHER:
        overview = TeacherService(db).overview(actor)
        for group in overview.get("groups", [])[:4]:
            items.append({
                "title": group["name"],
                "text": f"{group['students_count']} студентов · {group['published_tests_count']} опубликованных тестов",
                "href": f"/teacher?group_id={group['id']}",
                "time_label": "группа",
                "unread": False,
            })
    else:
        items.append({
            "title": "Администрирование",
            "text": "Система работает штатно.",
            "href": "/admin",
            "time_label": now.strftime("%H:%M"),
            "unread": False,
        })
    return items
