from __future__ import annotations

from datetime import date, datetime
from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from pydantic import ValidationError

from app.core.errors import AppError
from app.db.test_repository import TestRepository
from app.db.user_repository import UserRepository
from app.models.entities import Test, User, UserRole, GroupTeacher, StudyGroup, Question, TestStatus
from app.schemas.tests import TestAssignment, QuestionCreate
from app.services.group_service import GroupService
from app.services.test_service import TestService


STATUS_LABELS = {
    "draft": "Черновик",
    "review": "На проверке",
    "published": "Опубликован",
    "closed": "Закрыт",
}

QUESTION_TYPE_LABELS = {
    "radio": "Один вариант ответа",
    "checkbox": "Несколько вариантов ответа",
    "text": "Короткий текст",
}


class TestLibraryService:
    """Общая read-only библиотека тестов для преподавателя и администратора."""

    def __init__(self, db: Session):
        self.db = db
        self.tests = TestRepository(db)
        self.groups = GroupService(db)
        self.users = UserRepository(db)
        self.test_service = TestService(db)

    def _allowed_group_ids(self, actor: User) -> list[int] | None:
        if actor.role == UserRole.ADMIN:
            return None
        if actor.role == UserRole.TEACHER:
            return list(self.db.scalars(select(GroupTeacher.group_id).where(GroupTeacher.teacher_id == actor.id)))
        raise AppError("База тестов доступна преподавателю или администратору", 403)

    def list_tests(
        self,
        actor: User,
        query: str | None = None,
        group_id: int | None = None,
        status: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        scope: str = "materials",
    ) -> list[dict]:
        group_ids = self._allowed_group_ids(actor)
        items = self.tests.list_all(
            query=query,
            group_id=group_id,
            status=status,
            date_from=date_from,
            date_to=date_to,
            group_ids=group_ids,
            scope=scope,
            owner_id=actor.id if actor.role == UserRole.TEACHER else None,
        )
        return [self.test_service.serialize(test) for test in items]

    def detail(self, actor: User, test_id: int) -> dict:
        test = self.tests.by_id(test_id, full=True)
        if not test:
            raise AppError("Тест не найден", 404)
        group_ids = self._allowed_group_ids(actor)
        if group_ids is not None and test.group_id not in group_ids and test.created_by_id != actor.id:
            raise AppError("Нет доступа к этому тесту", 403)
        return self.test_service.serialize(test, include_answers=True)

    def assign(self, actor: User, test_id: int, data: TestAssignment) -> dict:
        from copy import deepcopy
        from datetime import timezone
        if actor.role != UserRole.TEACHER:
            raise AppError("Назначать тесты может преподаватель", 403)
        self.detail(actor, test_id)  # same access rules as the library
        source = self.tests.by_id(test_id, full=True)
        if source.source_test_id is not None:
            raise AppError("Для повторного назначения выберите исходный материал", 409)
        if source.status not in {TestStatus.REVIEW, TestStatus.PUBLISHED, TestStatus.CLOSED}:
            raise AppError("Сначала завершите подготовку теста и отправьте его на проверку", 409)
        self.groups.managed_group(actor, data.group_id)
        if data.closes_at <= datetime.now(timezone.utc):
            raise AppError("Время закрытия теста должно быть в будущем", 422)
        questions = [q for q in source.questions if q.is_active] if source.status in {TestStatus.PUBLISHED, TestStatus.CLOSED} else list(source.questions)
        if not questions:
            raise AppError("В тесте нет вопросов для назначения", 422)
        try:
            for q in questions:
                QuestionCreate(type=q.type.value, prompt=q.prompt, choices=q.choices,
                               correct_answer=q.correct_answer, accepted_answers=q.accepted_answers,
                               explanation=q.explanation)
        except ValidationError as exc:
            raise AppError("В исходном тесте есть некорректные вопросы. Исправьте их перед назначением", 422) from exc
        try:
            # Serialize concurrent assignments to this group on PostgreSQL.
            self.db.execute(select(StudyGroup.id).where(StudyGroup.id == data.group_id).with_for_update())
            if self.tests.by_group_date(data.group_id, data.lesson_date):
                raise AppError("На эту дату у группы уже есть тест. Выберите другую дату", 409)
            assigned = Test(
                group_id=data.group_id, source_test_id=source.id, title=source.title,
                lesson_number=self.tests.next_lesson_number(data.group_id),
                lesson_date=data.lesson_date, opens_at=data.opens_at, closes_at=data.closes_at,
                duration_minutes=data.duration_minutes, created_by_id=actor.id,
                uses_author_quota=False, status=TestStatus.PUBLISHED,
                published_at=datetime.now(timezone.utc),
            )
            self.tests.create(assigned)
            for index, q in enumerate(questions):
                self.db.add(Question(
                    test_id=assigned.id, author_id=q.author_id, type=q.type,
                    prompt=q.prompt, choices=deepcopy(q.choices), correct_answer=deepcopy(q.correct_answer),
                    accepted_answers=deepcopy(q.accepted_answers), explanation=q.explanation,
                    sort_order=index, is_active=True,
                ))
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            raise AppError("Группа уже получила тест для этого занятия. Обновите список", 409) from exc
        except Exception:
            self.db.rollback()
            raise
        return self.test_service.serialize(self.tests.by_id(assigned.id, full=True))

    def export_docx(self, actor: User, test_id: int) -> bytes:
        payload = self.detail(actor, test_id)
        return self._build_docx(payload)

    def export_zip(
        self,
        actor: User,
        query: str | None = None,
        group_id: int | None = None,
        status: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        scope: str = "materials",
    ) -> tuple[bytes, int]:
        group_ids = self._allowed_group_ids(actor)
        tests = self.tests.list_all(
            query=query,
            group_id=group_id,
            status=status,
            date_from=date_from,
            date_to=date_to,
            group_ids=group_ids,
            scope=scope,
            owner_id=actor.id if actor.role == UserRole.TEACHER else None,
        )
        if not tests:
            raise AppError("По выбранным фильтрам нет тестов для выгрузки", 404)

        output = BytesIO()
        used_names: set[str] = set()
        with ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
            for test in tests:
                payload = self.test_service.serialize(test, include_answers=True)
                base = self._docx_filename(payload)
                name = base
                suffix = 2
                while name in used_names:
                    name = base.removesuffix(".docx") + f"-{suffix}.docx"
                    suffix += 1
                used_names.add(name)
                archive.writestr(name, self._build_docx(payload))
        return output.getvalue(), len(tests)

    @staticmethod
    def _docx_filename(payload: dict) -> str:
        date_part = payload.get("lesson_date") or "no-date"
        return f"{date_part}_test-{payload['id']}.docx"

    @staticmethod
    def _pretty_date(value: str | None) -> str:
        if not value:
            return "Не указана"
        try:
            return date.fromisoformat(value).strftime("%d.%m.%Y")
        except ValueError:
            return value

    @staticmethod
    def _correct_answer_text(question: dict) -> str:
        qtype = question.get("type")
        choices = question.get("choices") or []
        correct = question.get("correct_answer")
        if qtype == "radio":
            try:
                index = int(correct)
                if 0 <= index < len(choices):
                    return f"{index + 1}. {choices[index]}"
            except (TypeError, ValueError):
                pass
            return "Не указан"
        if qtype == "checkbox":
            result = []
            for raw in correct or []:
                try:
                    index = int(raw)
                except (TypeError, ValueError):
                    continue
                if 0 <= index < len(choices):
                    result.append(f"{index + 1}. {choices[index]}")
            return "; ".join(result) or "Не указан"
        if qtype == "text":
            return "; ".join(question.get("accepted_answers") or []) or "Не указан"
        return "Не указан"

    def _build_docx(self, payload: dict) -> bytes:
        document = Document()
        section = document.sections[0]
        section.top_margin = Cm(1.8)
        section.bottom_margin = Cm(1.8)
        section.left_margin = Cm(2)
        section.right_margin = Cm(2)

        normal = document.styles["Normal"]
        normal.font.name = "Arial"
        normal.font.size = Pt(10.5)
        for style_name in ("Title", "Heading 1", "Heading 2"):
            style = document.styles[style_name]
            style.font.name = "Arial"

        title = document.add_paragraph()
        title.style = document.styles["Title"]
        title.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = title.add_run(payload.get("title") or "Тест")
        run.bold = True

        meta = document.add_table(rows=0, cols=2)
        meta.style = "Table Grid"

        creator = payload.get("created_by_name") or "—"
        authors = ", ".join(a.get("name", "") for a in payload.get("authors") or [] if a.get("name"))
        rows = [
            ("Группа", payload.get("group_name") or "—"),
            ("Дисциплина", payload.get("subject") or "—"),
            ("Дата теста", self._pretty_date(payload.get("lesson_date"))),
            ("Статус", STATUS_LABELS.get(payload.get("status"), payload.get("status") or "—")),
            ("Создал", creator),
            ("Авторы", authors or ("Преподавательский тест" if payload.get("teacher_created") else "—")),
            ("Количество вопросов", str(len(payload.get("questions") or []))),
        ]
        for label, value in rows:
            cells = meta.add_row().cells
            cells[0].text = label
            cells[1].text = str(value)
            cells[0].paragraphs[0].runs[0].bold = True

        document.add_paragraph()
        heading = document.add_heading("Вопросы", level=1)
        heading.paragraph_format.space_after = Pt(8)

        questions = payload.get("questions") or []
        if not questions:
            document.add_paragraph("Вопросов нет.")

        for index, question in enumerate(questions, start=1):
            q_heading = document.add_heading(level=2)
            q_heading.add_run(f"{index}. {question.get('prompt') or 'Без текста'}")

            info = document.add_paragraph()
            info.add_run("Тип: ").bold = True
            info.add_run(QUESTION_TYPE_LABELS.get(question.get("type"), question.get("type") or "—"))
            if question.get("author_name"):
                info.add_run("   |   Автор: ").bold = True
                info.add_run(str(question["author_name"]))

            choices = question.get("choices") or []
            if choices:
                document.add_paragraph("Варианты ответа:").runs[0].bold = True
                for choice_index, choice in enumerate(choices, start=1):
                    document.add_paragraph(f"{choice_index}. {choice}")

            correct = document.add_paragraph()
            correct.add_run("Правильный ответ: ").bold = True
            correct.add_run(self._correct_answer_text(question))

            if question.get("explanation"):
                explanation = document.add_paragraph()
                explanation.add_run("Пояснение: ").bold = True
                explanation.add_run(str(question["explanation"]))

            if not question.get("is_active", True):
                note = document.add_paragraph()
                note.add_run("Примечание: ").bold = True
                note.add_run("вопрос не входит в опубликованную версию теста.")

        document.add_paragraph()
        footer = document.add_paragraph()
        footer.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        footer_run = footer.add_run(
            "Выгружено из Testify " + datetime.now().strftime("%d.%m.%Y %H:%M")
        )
        footer_run.italic = True
        footer_run.font.size = Pt(8)

        stream = BytesIO()
        document.save(stream)
        return stream.getvalue()
