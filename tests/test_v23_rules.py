from datetime import datetime, timezone
from types import SimpleNamespace

from app.schemas.tests import QuestionCreate
from app.services.attempt_service import AttemptService
from app.services.group_service import GroupService


def test_text_question_can_be_short_for_draft_smoke_checks():
    q = QuestionCreate(type="text", prompt="a", accepted_answers=["a"])
    assert q.prompt == "a"


def test_semester_is_derived_from_current_date():
    assert GroupService.current_semester(datetime(2026, 9, 1, tzinfo=timezone.utc)) == "2026/2027 · осень"
    assert GroupService.current_semester(datetime(2027, 2, 1, tzinfo=timezone.utc)) == "2026/2027 · весна"


def test_published_test_without_teacher_window_is_not_globally_open():
    service = AttemptService(None)
    service.tests = SimpleNamespace(access_override=lambda test_id, user_id: None)
    test = SimpleNamespace(id=1, opens_at=None, closes_at=None)
    user = SimpleNamespace(id=2)
    assert service.is_available(test, user, datetime(2026, 9, 1, tzinfo=timezone.utc)) is False


def test_open_now_window_makes_test_available():
    service = AttemptService(None)
    service.tests = SimpleNamespace(access_override=lambda test_id, user_id: None)
    test = SimpleNamespace(
        id=1,
        opens_at=datetime(2026, 9, 1, 10, 0, tzinfo=timezone.utc),
        closes_at=None,
    )
    user = SimpleNamespace(id=2)
    assert service.is_available(test, user, datetime(2026, 9, 1, 10, 1, tzinfo=timezone.utc)) is True
