from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator


QuestionKind = Literal["radio", "checkbox", "text"]


class TestCreate(BaseModel):
    group_id: int
    title: str = Field(min_length=3, max_length=255)
    lesson_number: int | None = Field(default=None, ge=1, le=1000)
    lesson_date: date | None = None


class TestUpdate(BaseModel):
    group_id: int | None = None
    title: str | None = Field(default=None, min_length=1, max_length=255)
    lesson_number: int | None = Field(default=None, ge=1, le=1000)
    lesson_date: date | None = None


class TestScheduleUpdate(BaseModel):
    opens_at: datetime | None = None
    closes_at: datetime | None = None
    duration_minutes: int | None = Field(default=None, ge=0, le=240)



class AuthorAdd(BaseModel):
    user_id: int


class QuestionCreate(BaseModel):
    type: QuestionKind
    prompt: str = Field(min_length=1)
    choices: list[str] | None = None
    correct_answer: Any | None = None
    accepted_answers: list[str] | None = None
    explanation: str | None = None

    @field_validator("choices")
    @classmethod
    def clean_choices(cls, value):
        if value is None:
            return None
        return [str(item).strip() for item in value if str(item).strip()]

    @model_validator(mode="after")
    def validate_question(self):
        if self.type in {"radio", "checkbox"}:
            if not self.choices or len(self.choices) < 2:
                raise ValueError("Для radio/checkbox нужно минимум два варианта")
            if self.correct_answer is None:
                raise ValueError("Нужно указать правильный ответ")
        if self.type == "radio":
            if not isinstance(self.correct_answer, int):
                raise ValueError("Для radio correct_answer — индекс правильного варианта")
            if not 0 <= self.correct_answer < len(self.choices):
                raise ValueError("Индекс правильного ответа выходит за список вариантов")
        if self.type == "checkbox":
            if not isinstance(self.correct_answer, list) or not self.correct_answer:
                raise ValueError("Для checkbox correct_answer — список индексов")
            if any(
                not isinstance(index, int) or index < 0 or index >= len(self.choices)
                for index in self.correct_answer
            ):
                raise ValueError("Индекс правильного ответа выходит за список вариантов")
            if len(set(self.correct_answer)) != len(self.correct_answer):
                raise ValueError("Индексы правильных ответов не должны повторяться")
        if self.type == "text" and not self.accepted_answers:
            raise ValueError("Для текстового вопроса укажите accepted_answers")
        return self


class QuestionUpdate(QuestionCreate):
    pass


class AttemptAnswerIn(BaseModel):
    answer: Any


class AccessOverrideIn(BaseModel):
    user_id: int
    opens_at: datetime | None = None
    closes_at: datetime | None = None


class TestOut(BaseModel):
    id: int
    group_id: int
    group_name: str
    title: str
    lesson_number: int
    lesson_date: date | None
    opens_at: datetime | None
    closes_at: datetime | None
    duration_minutes: int
    status: str
    authors: list[dict]
    uses_author_quota: bool
    questions_count: int


class TestAssignment(BaseModel):
    group_id: int = Field(gt=0)
    lesson_date: date
    opens_at: datetime
    closes_at: datetime
    duration_minutes: int = Field(default=20, ge=0, le=240)

    @model_validator(mode="after")
    def validate_window(self):
        if self.opens_at.tzinfo is None or self.closes_at.tzinfo is None:
            raise ValueError("Укажите часовой пояс времени доступа")
        if self.closes_at <= self.opens_at:
            raise ValueError("Закрытие должно быть позже открытия")
        return self
