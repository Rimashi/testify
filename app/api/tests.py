from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_teacher_only
from app.controllers import test_controller
from app.db.session import get_db
from app.models.entities import User
from app.schemas.tests import AuthorAdd, QuestionCreate, TestCreate, TestUpdate

router = APIRouter(prefix="/api/tests", tags=["tests"])


@router.get("/mine")
def mine(db: Session = Depends(get_db), actor: User = Depends(get_current_user)):
    return test_controller.mine(db, actor)


@router.post("")
def create(
    data: TestCreate,
    db: Session = Depends(get_db),
    actor: User = Depends(get_current_user),
):
    return test_controller.create_test(db, actor, data)


@router.get("/{test_id}")
def get_editor(
    test_id: int,
    db: Session = Depends(get_db),
    actor: User = Depends(get_current_user),
):
    return test_controller.get_editor(db, actor, test_id)


@router.patch("/{test_id}")
def update(
    test_id: int,
    data: TestUpdate,
    db: Session = Depends(get_db),
    actor: User = Depends(get_current_user),
):
    return test_controller.update_test(db, actor, test_id, data)


@router.post("/{test_id}/authors")
def add_author(
    test_id: int,
    data: AuthorAdd,
    db: Session = Depends(get_db),
    actor: User = Depends(get_current_user),
):
    return test_controller.add_author(db, actor, test_id, data)


@router.delete("/{test_id}/authors/{user_id}")
def remove_author(
    test_id: int,
    user_id: int,
    db: Session = Depends(get_db),
    actor: User = Depends(get_current_user),
):
    return test_controller.remove_author(db, actor, test_id, user_id)


@router.post("/{test_id}/questions")
def add_question(
    test_id: int,
    data: QuestionCreate,
    db: Session = Depends(get_db),
    actor: User = Depends(get_current_user),
):
    return test_controller.add_question(db, actor, test_id, data)


@router.put("/questions/{question_id}")
def update_question(
    question_id: int,
    data: QuestionCreate,
    db: Session = Depends(get_db),
    actor: User = Depends(get_current_user),
):
    return test_controller.update_question(db, actor, question_id, data)


@router.delete("/questions/{question_id}")
def delete_question(
    question_id: int,
    db: Session = Depends(get_db),
    actor: User = Depends(get_current_user),
):
    return test_controller.delete_question(db, actor, question_id)


@router.post("/{test_id}/submit-review")
def submit_review(
    test_id: int,
    db: Session = Depends(get_db),
    actor: User = Depends(get_current_user),
):
    return test_controller.submit_review(db, actor, test_id)


@router.post("/{test_id}/publish")
def publish(
    test_id: int,
    db: Session = Depends(get_db),
    actor: User = Depends(require_teacher_only),
):
    return test_controller.publish(db, actor, test_id)


@router.post("/{test_id}/reopen")
def reopen(
    test_id: int,
    db: Session = Depends(get_db),
    actor: User = Depends(require_teacher_only),
):
    return test_controller.reopen(db, actor, test_id)


@router.delete("/{test_id}")
def delete_test(
    test_id: int,
    db: Session = Depends(get_db),
    actor: User = Depends(get_current_user),
):
    return test_controller.delete_test(db, actor, test_id)
