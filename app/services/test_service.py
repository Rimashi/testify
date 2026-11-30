from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db.attempt_repository import AttemptRepository
from app.db.group_repository import GroupRepository
from app.db.score_repository import ScoreRepository
from app.db.test_repository import TestRepository
from app.db.user_repository import UserRepository
from app.models.entities import (
    Question,
    QuestionType,
    ScoreEntry,
    ScoreKind,
    Test,
    TestStatus,
    User,
    UserRole,
)
from app.schemas.tests import AuthorAdd, QuestionCreate, TestCreate, TestUpdate
from app.services.group_service import GroupService


class TestService:
    MIN_QUESTIONS_PER_AUTHOR = 10
    AUTHOR_POINTS = 5

    def __init__(self, db: Session):
        self.db = db
        self.tests = TestRepository(db)
        self.attempts = AttemptRepository(db)
        self.users = UserRepository(db)
        self.groups = GroupRepository(db)
        self.scores = ScoreRepository(db)
        self.group_service = GroupService(db)

    def create(self, actor: User, data: TestCreate) -> Test:
        if actor.role not in {UserRole.STUDENT, UserRole.TEACHER}:
            raise AppError("Создавать тесты может студент или преподаватель", 403)
        group = self.groups.by_id(data.group_id)
        if not group:
            raise AppError("Группа не найдена", 404)
        if actor.role == UserRole.STUDENT and actor.group_id != data.group_id:
            raise AppError("Студент может создавать тест только для своей группы", 403)
        if actor.role == UserRole.TEACHER and not self.group_service.can_manage(actor, data.group_id):
            raise AppError("Преподаватель может создавать тест только для своей группы", 403)
        if data.lesson_date and self.tests.by_group_date(data.group_id, data.lesson_date):
            raise AppError("На эту дату для группы уже создан тест", 409)

        lesson_number = data.lesson_number or self.tests.next_lesson_number(data.group_id)
        test = Test(
            group_id=data.group_id,
            title=data.title.strip(),
            lesson_number=lesson_number,
            lesson_date=data.lesson_date,
            opens_at=None,
            closes_at=None,
            duration_minutes=0,
            created_by_id=actor.id,
            uses_author_quota=actor.role == UserRole.STUDENT,
        )
        try:
            self.tests.create(test)
            # Студент-создатель участвует в авторской квоте. Преподавательский
            # тест не имеет авторской квоты и не начисляет преподавателю баллы.
            if actor.role == UserRole.STUDENT:
                self.tests.add_author(test.id, actor.id)
            self.db.commit()
        except Exception as exc:
            self.db.rollback()
            if "uq_test_group_lesson" in str(exc).lower() or "unique" in str(exc).lower():
                raise AppError("Для этого занятия тест уже создан", 409) from exc
            raise
        return self.tests.by_id(test.id, full=True) or test

    def update(self, actor: User, test_id: int, data: TestUpdate) -> Test:
        test = self._editable_test(actor, test_id)
        changes = data.model_dump(exclude_unset=True)
        target_group_id = changes.pop("group_id", None)
        if target_group_id is not None and target_group_id != test.group_id:
            group = self.groups.by_id(target_group_id)
            if not group:
                raise AppError("Группа не найдена", 404)
            if actor.role == UserRole.STUDENT:
                raise AppError("Студент не может перенести тест в другую группу", 403)
            if actor.role == UserRole.TEACHER and not self.group_service.can_manage(actor, target_group_id):
                raise AppError("Нет доступа к выбранной группе", 403)
            test.group_id = target_group_id
            if self.tests.by_id(test.id):
                # Lesson number is technical; keep it unique inside the new group.
                test.lesson_number = self.tests.next_lesson_number(target_group_id)

        new_date = changes.get("lesson_date", test.lesson_date)
        if new_date and self.tests.by_group_date(test.group_id, new_date, exclude_test_id=test.id):
            raise AppError("На эту дату для группы уже создан другой тест", 409)
        for field, value in changes.items():
            setattr(test, field, value)
        try:
            self.db.commit()
        except Exception as exc:
            self.db.rollback()
            if "uq_test_group_lesson" in str(exc).lower() or "unique" in str(exc).lower():
                raise AppError("Для этого занятия тест уже создан", 409) from exc
            raise
        return self.tests.by_id(test_id, full=True) or test

    def add_author(self, actor: User, test_id: int, data: AuthorAdd) -> dict:
        test = self._editable_test(actor, test_id)
        if not test.uses_author_quota:
            raise AppError("Соавторы используются только в студенческих тестах", 403)
        if not self.tests.author_link(test_id, actor.id):
            raise AppError("Добавлять соавторов могут только авторы студенческого теста", 403)
        user = self.users.by_id(data.user_id)
        if not user:
            raise AppError("Пользователь не найден", 404)
        if user.group_id != test.group_id:
            raise AppError("Соавтор должен состоять в той же учебной группе", 400)
        self.tests.add_author(test_id, user.id)
        self.db.commit()
        return self.serialize(self.tests.by_id(test_id, full=True))

    def remove_author(self, actor: User, test_id: int, user_id: int) -> dict:
        test = self._editable_test(actor, test_id)
        if not test.uses_author_quota:
            raise AppError("Соавторы используются только в студенческих тестах", 403)
        if not self.tests.author_link(test_id, actor.id):
            raise AppError("Удалять соавторов могут только авторы студенческого теста", 403)
        if user_id == test.created_by_id:
            raise AppError("Нельзя удалить основного автора", 400)
        if self.tests.question_count_by_author(test_id, user_id):
            raise AppError("Сначала удалите вопросы этого соавтора", 400)
        self.tests.remove_author(test_id, user_id)
        self.db.commit()
        return self.serialize(self.tests.by_id(test_id, full=True))

    def add_question(self, actor: User, test_id: int, data: QuestionCreate) -> Question:
        test = self._editable_test(actor, test_id)
        if test.uses_author_quota:
            if not self.tests.author_link(test_id, actor.id):
                raise AppError("Добавлять вопросы могут только авторы студенческого теста", 403)
        else:
            if actor.role != UserRole.TEACHER or test.created_by_id != actor.id:
                raise AppError("Преподаватель может редактировать только созданный им тест", 403)
        author_id = actor.id
        current_count = len(test.questions)
        question = Question(
            test_id=test_id,
            author_id=author_id,
            type=QuestionType(data.type),
            prompt=data.prompt.strip(),
            choices=data.choices,
            correct_answer=data.correct_answer,
            accepted_answers=data.accepted_answers,
            explanation=data.explanation,
            sort_order=current_count + 1,
        )
        self.tests.add_question(question)
        self.db.commit()
        return question

    def update_question(self, actor: User, question_id: int, data: QuestionCreate) -> Question:
        question = self.tests.question_by_id(question_id)
        if not question:
            raise AppError("Вопрос не найден", 404)
        self._editable_test(actor, question.test_id)
        if question.author_id != actor.id:
            raise AppError("Редактировать можно только свои вопросы", 403)
        question.type = QuestionType(data.type)
        question.prompt = data.prompt.strip()
        question.choices = data.choices
        question.correct_answer = data.correct_answer
        question.accepted_answers = data.accepted_answers
        question.explanation = data.explanation
        self.db.commit()
        return question

    def delete_question(self, actor: User, question_id: int) -> None:
        question = self.tests.question_by_id(question_id)
        if not question:
            raise AppError("Вопрос не найден", 404)
        self._editable_test(actor, question.test_id)
        if question.author_id != actor.id:
            raise AppError("Удалить можно только свой вопрос", 403)
        self.tests.delete_question(question)
        self.db.commit()

    def submit_review(self, actor: User, test_id: int) -> dict:
        test = self._editable_test(actor, test_id)
        if not test.questions:
            raise AppError("В тесте пока нет вопросов", 400)

        # Для студенческого теста достаточно, чтобы квоту выполнил хотя бы один
        # автор. Соавторы, у которых меньше 10 вопросов, не блокируют отправку:
        # при публикации они получают 0 баллов, их вопросы исключаются из
        # итогового теста, а преподаватель может открыть им тест индивидуально.
        if test.uses_author_quota:
            qualified = [
                author
                for author in test.authors
                if self.tests.question_count_by_author(test.id, author.user_id)
                >= self.MIN_QUESTIONS_PER_AUTHOR
            ]
            if not qualified:
                raise AppError(
                    f"Чтобы отправить тест на проверку, хотя бы один автор должен подготовить минимум {self.MIN_QUESTIONS_PER_AUTHOR} вопросов",
                    400,
                )

        test.status = TestStatus.REVIEW
        self.db.commit()
        return self.serialize(self.tests.by_id(test_id, full=True))

    def reopen_draft(self, actor: User, test_id: int) -> dict:
        test = self.tests.by_id(test_id, full=True)
        if not test:
            raise AppError("Тест не найден", 404)
        if actor.role != UserRole.TEACHER:
            raise AppError("Вернуть тест на доработку может преподаватель", 403)
        if not self.group_service.can_manage(actor, test.group_id):
            raise AppError("Нет доступа к группе", 403)
        if test.status == TestStatus.PUBLISHED:
            raise AppError("Опубликованный тест нельзя вернуть в черновик", 400)
        test.status = TestStatus.DRAFT
        self.db.commit()
        return self.serialize(test)

    def publish(self, actor: User, test_id: int) -> dict:
        test = self.tests.by_id(test_id, full=True)
        if not test:
            raise AppError("Тест не найден", 404)
        if actor.role != UserRole.TEACHER:
            raise AppError("Публиковать тест может преподаватель", 403)
        if not self.group_service.can_manage(actor, test.group_id):
            raise AppError("Нет доступа к группе", 403)
        if test.status == TestStatus.PUBLISHED:
            return self.serialize(test)
        if test.status != TestStatus.REVIEW:
            raise AppError("Сначала автор должен отправить тест преподавателю на проверку", 409)
        if not test.lesson_date:
            raise AppError("Перед публикацией укажите дату теста", 400)
        duplicate = self.tests.by_group_date(test.group_id, test.lesson_date, exclude_test_id=test.id)
        if duplicate:
            raise AppError("На эту дату для группы уже существует другой тест", 409)

        qualified_ids: set[int] = set()
        author_summary: list[dict] = []

        if test.uses_author_quota:
            if not test.authors:
                raise AppError("У студенческого теста не указан ни один автор", 409)
            for author in test.authors:
                count = self.tests.question_count_by_author(test.id, author.user_id)
                author.question_count_at_publish = count
                author.qualified = count >= self.MIN_QUESTIONS_PER_AUTHOR
                if author.qualified:
                    qualified_ids.add(author.user_id)
                author_summary.append(
                    {
                        "user_id": author.user_id,
                        "name": author.user.full_name,
                        "questions": count,
                        "qualified": author.qualified,
                    }
                )

            if not qualified_ids:
                raise AppError(
                    f"Ни один автор не набрал минимум {self.MIN_QUESTIONS_PER_AUTHOR} вопросов",
                    400,
                )

            # В студенческом тесте участвуют все вопросы каждого автора, выполнившего квоту.
            active_count = 0
            for question in test.questions:
                question.is_active = question.author_id in qualified_ids
                if question.is_active:
                    active_count += 1
        else:
            # Преподавательский тест не участвует в авторской системе баллов:
            # в публикацию входят все его вопросы.
            active_count = len(test.questions)
            for question in test.questions:
                question.is_active = True

        if active_count == 0:
            raise AppError("В тесте нет вопросов для публикации", 400)

        test.status = TestStatus.PUBLISHED
        test.published_at = datetime.now(timezone.utc)

        for author in (test.authors if test.uses_author_quota else []):
            points = self.AUTHOR_POINTS if author.qualified else 0
            existing = self.scores.get(author.user_id, test.id, ScoreKind.AUTHOR)
            description = (
                f"Автор теста «{test.title}»"
                if author.qualified
                else f"Участие в подготовке теста «{test.title}» — квота не выполнена"
            )
            if existing is None:
                self.scores.add(
                    ScoreEntry(
                        user_id=author.user_id,
                        group_id=test.group_id,
                        test_id=test.id,
                        kind=ScoreKind.AUTHOR,
                        points=points,
                        description=description,
                    )
                )
            else:
                existing.points = points
                existing.description = description
            author.awarded = author.qualified

        self.db.commit()
        payload = self.serialize(self.tests.by_id(test_id, full=True))
        payload["publication"] = {
            "active_questions": active_count,
            "authors": author_summary,
            "rule": (
                f"Автор с {self.MIN_QUESTIONS_PER_AUTHOR}+ вопросами получает 5 баллов; в тест входят все его вопросы"
                if test.uses_author_quota
                else "Преподавательский тест: в публикацию входят все вопросы, авторские баллы не начисляются"
            ),
        }
        return payload

    def delete(self, actor: User, test_id: int) -> None:
        test = self.tests.by_id(test_id, full=True)
        if not test:
            raise AppError("Тест не найден", 404)

        # Сначала проверяем права, и только потом удаляем связанные данные.
        if actor.role == UserRole.STUDENT:
            if test.created_by_id != actor.id:
                raise AppError("Удалить тест может только его основной автор", 403)
            if test.status not in {TestStatus.DRAFT, TestStatus.REVIEW}:
                raise AppError("Опубликованный тест удаляет преподаватель или администратор", 403)
            if self.tests.attempt_count(test.id):
                raise AppError("У теста уже есть попытки; обратитесь к преподавателю", 409)
        elif actor.role == UserRole.TEACHER:
            if not self.group_service.can_manage(actor, test.group_id):
                raise AppError("Нет доступа к тесту", 403)
        elif actor.role != UserRole.ADMIN:
            raise AppError("Нет доступа к удалению теста", 403)

        from sqlalchemy import select
        if self.db.scalar(select(Test.id).where(Test.source_test_id == test.id).limit(1)):
            raise AppError("У материала есть назначения группам. Удаление исходного теста недоступно", 409)

        # Преподаватель/администратор могут удалить любой доступный им тест,
        # включая опубликованный. История попыток и начисления этого теста
        # удаляются вместе с ним, чтобы не оставлять сиротские записи.
        self.scores.delete_for_test(test.id)
        self.tests.delete_attempts_for_test(test.id)
        self.tests.delete_test(test)
        self.db.commit()

    def mine(self, actor: User) -> list[dict]:
        if actor.role == UserRole.STUDENT:
            items = self.tests.authored_by(actor.id)
        elif actor.role == UserRole.TEACHER:
            items = self.tests.created_by(actor.id)
        else:
            raise AppError("Раздел «Мои тесты» доступен студентам и преподавателям", 403)
        return [self.serialize(item) for item in items]

    def get_for_editor(self, actor: User, test_id: int) -> dict:
        test = self.tests.by_id(test_id, full=True)
        if not test:
            raise AppError("Тест не найден", 404)
        allowed = False
        if test.uses_author_quota:
            allowed = bool(self.tests.author_link(test_id, actor.id))
        elif actor.role == UserRole.TEACHER:
            allowed = test.created_by_id == actor.id and self.group_service.can_manage(actor, test.group_id)
        if not allowed:
            raise AppError("У вас нет доступа к редактору этого теста", 403)
        return self.serialize(test, include_answers=True)

    def _editable_test(self, actor: User, test_id: int) -> Test:
        test = self.tests.by_id(test_id, full=True)
        if not test:
            raise AppError("Тест не найден", 404)
        if test.status not in {TestStatus.DRAFT, TestStatus.REVIEW}:
            raise AppError("После публикации содержание теста редактировать нельзя", 409)
        if test.uses_author_quota:
            # Test type is fixed at creation time. If an author later receives a
            # different account role, the old student test does not magically
            # become a teacher test and lose its quota semantics.
            if not self.tests.author_link(test_id, actor.id):
                raise AppError("Редактировать студенческий тест могут только его авторы", 403)
        else:
            if actor.role != UserRole.TEACHER:
                raise AppError("Преподавательский тест редактирует преподаватель-создатель", 403)
            if test.created_by_id != actor.id or not self.group_service.can_manage(actor, test.group_id):
                raise AppError("Преподаватель может редактировать только созданный им тест", 403)
        return test

    def serialize(self, test: Test | None, include_answers: bool = False) -> dict:
        if test is None:
            raise AppError("Тест не найден", 404)
        creator = self.users.by_id(test.created_by_id)
        authors = []
        if test.uses_author_quota:
            for link in test.authors:
                count = self.tests.question_count_by_author(test.id, link.user_id)
                authors.append(
                    {
                        "user_id": link.user_id,
                        "name": link.user.full_name,
                        "qualified": count >= self.MIN_QUESTIONS_PER_AUTHOR,
                        "questions_count": count,
                        "quota": self.MIN_QUESTIONS_PER_AUTHOR,
                    }
                )
        questions = []
        for q in test.questions:
            item = {
                "id": q.id,
                "type": q.type.value,
                "prompt": q.prompt,
                "choices": q.choices or [],
                "accepted_answers": q.accepted_answers if include_answers else None,
                "correct_answer": q.correct_answer if include_answers else None,
                "explanation": q.explanation,
                "author_id": q.author_id,
                "author_name": q.author.full_name,
                "sort_order": q.sort_order,
                "is_active": q.is_active,
            }
            questions.append(item)
        return {
            "id": test.id,
            "source_test_id": test.source_test_id,
            "is_assignment": test.source_test_id is not None,
            "group_id": test.group_id,
            "group_name": test.group.name if test.group else "",
            "subject": test.group.subject if test.group else "",
            "title": test.title,
            "lesson_number": test.lesson_number,
            "lesson_date": test.lesson_date.isoformat() if test.lesson_date else None,
            "opens_at": test.opens_at.isoformat() if test.opens_at else None,
            "closes_at": test.closes_at.isoformat() if test.closes_at else None,
            "duration_minutes": test.duration_minutes,
            "status": test.status.value,
            "authors": authors,
            "created_by_id": test.created_by_id,
            "created_by_name": creator.full_name if creator else "",
            "teacher_created": not test.uses_author_quota,
            "uses_author_quota": test.uses_author_quota,
            "questions_count": sum(1 for q in test.questions if q.is_active),
            "attempts_count": self.tests.attempt_count(test.id),
            "questions": questions,
        }
