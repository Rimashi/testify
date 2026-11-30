from __future__ import annotations

import re
from typing import Any

from app.models.entities import Question, QuestionType


def normalize_text_answer(value: Any) -> str:
    text = "" if value is None else str(value)
    text = text.strip().lower().replace("ё", "е")
    text = re.sub(r"\s+", " ", text)
    return text


def is_answer_correct(question: Question, answer: Any) -> bool:
    if question.type == QuestionType.RADIO:
        try:
            return int(answer) == int(question.correct_answer)
        except (TypeError, ValueError):
            return False

    if question.type == QuestionType.CHECKBOX:
        if not isinstance(answer, list):
            return False
        try:
            actual = {int(x) for x in answer}
            expected = {int(x) for x in (question.correct_answer or [])}
        except (TypeError, ValueError):
            return False
        return actual == expected

    if question.type == QuestionType.TEXT:
        actual = normalize_text_answer(answer)
        expected = {normalize_text_answer(x) for x in (question.accepted_answers or [])}
        return bool(actual) and actual in expected

    return False


def points_for_percentage(percentage: float) -> int:
    # Точное воплощение правила проекта: <51 -> 0, 51..74.999 -> 1, 75..89.999 -> 2, >=90 -> 3.
    if percentage < 51:
        return 0
    if percentage < 75:
        return 1
    if percentage < 90:
        return 2
    return 3
