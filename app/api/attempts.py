from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.controllers import attempt_controller
from app.db.session import get_db
from app.models.entities import User
from app.schemas.tests import AttemptAnswerIn

router = APIRouter(prefix="/api", tags=["attempts"])


@router.post("/tests/{test_id}/attempts/start")
def start(
    test_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return attempt_controller.start(db, user, test_id)


@router.put("/attempts/{attempt_id}/answers/{question_id}")
def answer(
    attempt_id: int,
    question_id: int,
    data: AttemptAnswerIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return attempt_controller.save_answer(db, user, attempt_id, question_id, data.answer)


@router.post("/attempts/{attempt_id}/submit")
def submit(
    attempt_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return attempt_controller.submit(db, user, attempt_id)


@router.get("/attempts/{attempt_id}/result")
def result(
    attempt_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return attempt_controller.result(db, user, attempt_id)
