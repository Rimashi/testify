import io
from datetime import date
from types import SimpleNamespace

from openpyxl import Workbook, load_workbook

from app.services.yandex_service import YandexService


class _Groups:
    def students(self, group_id):
        assert group_id == 7
        # Repository contract: already sorted by surname.
        return [
            SimpleNamespace(id=2, full_name="Белова Анна Сергеевна"),
            SimpleNamespace(id=1, full_name="Смирнов Иван Петрович"),
            SimpleNamespace(id=3, full_name="Яковлев Пётр Иванович"),
        ]


class _Scores:
    def points_for_user_test(self, user_id, test_id):
        values = {
            (1, 10): 3,
            (2, 10): 5,
            (3, 10): None,
            (1, 11): 2,
            (2, 11): 3,
            (3, 11): 0,
        }
        return values[(user_id, test_id)]


class _Tests:
    def list_for_group(self, group_id):
        assert group_id == 7
        published = SimpleNamespace(value="published")
        return [
            SimpleNamespace(id=11, status=published, lesson_date=date(2026, 9, 8), opens_at=None, lesson_number=2),
            SimpleNamespace(id=10, status=published, lesson_date=date(2026, 9, 1), opens_at=None, lesson_number=1),
        ]


def test_xlsx_sync_uses_fio_date_columns_and_total():
    wb = Workbook()
    ws = wb.active
    ws.append(["ФИО", "Итого"])
    ws.append(["Белова Анна Сергеевна", 0])
    ws.append(["Смирнов Иван Петрович", 0])
    stream = io.BytesIO()
    wb.save(stream)

    service = YandexService(None)
    service.groups = _Groups()
    service.scores = _Scores()
    service.tests = _Tests()
    group = SimpleNamespace(id=7, yandex_sheet_name=None)

    result, students_updated, tests_updated = service._update_workbook(group, stream.getvalue())
    assert students_updated == 3
    assert tests_updated == 2

    out = load_workbook(io.BytesIO(result)).active
    assert out["A1"].value == "ФИО"
    assert out["A2"].value == "Белова Анна Сергеевна"
    assert out["A3"].value == "Смирнов Иван Петрович"
    assert out["A4"].value == "Яковлев Пётр Иванович"

    assert out["B1"].value.date() == date(2026, 9, 1)
    assert out["C1"].value.date() == date(2026, 9, 8)
    assert out["D1"].value == "Итого"

    assert out["B2"].value == 5  # author points
    assert out["B3"].value == 3
    assert out["B4"].value is None  # did not take the test
    assert out["C2"].value == 3
    assert out["C3"].value == 2
    assert out["C4"].value == 0
    assert out["D2"].value == "=SUM(B2:C2)"
    assert out["D4"].value == "=SUM(B4:C4)"


class _OneTestScores:
    def points_for_user_test(self, user_id, test_id):
        return {1: 3, 2: 5, 3: None}[user_id]


class _OneMutableTestRepo:
    def __init__(self):
        self.lesson_date = date(2026, 9, 9)

    def list_for_group(self, group_id):
        assert group_id == 7
        published = SimpleNamespace(value="published")
        return [
            SimpleNamespace(
                id=77,
                status=published,
                lesson_date=self.lesson_date,
                opens_at=None,
                lesson_number=3,
            )
        ]


def test_xlsx_managed_column_follows_test_date_change_without_duplication():
    wb = Workbook()
    ws = wb.active
    ws.append(["ФИО", "Итого"])
    stream = io.BytesIO()
    wb.save(stream)

    repo = _OneMutableTestRepo()
    service = YandexService(None)
    service.groups = _Groups()
    service.scores = _OneTestScores()
    service.tests = repo
    group = SimpleNamespace(id=7, yandex_sheet_name=None)

    first_bytes, _, _ = service._update_workbook(group, stream.getvalue())
    first = load_workbook(io.BytesIO(first_bytes)).active
    assert first.max_column == 3
    assert first["B1"].value.date() == date(2026, 9, 9)
    assert first["B1"].comment.text == "ballplus:test_id=77"

    # Editing the pedagogical test date must update the same Ball+ column,
    # not create a second column and not depend on when students submitted attempts.
    repo.lesson_date = date(2026, 9, 10)
    second_bytes, _, _ = service._update_workbook(group, first_bytes)
    second = load_workbook(io.BytesIO(second_bytes)).active
    assert second.max_column == 3
    assert second["B1"].value.date() == date(2026, 9, 10)
    assert second["B1"].comment.text == "ballplus:test_id=77"
    assert second["C1"].value == "Итого"


class _FormulaGroups:
    def students(self, group_id):
        assert group_id == 7
        return [SimpleNamespace(id=1, full_name="=HYPERLINK(\"https://evil.example\",\"Иван\")")]


class _FormulaScores:
    def points_for_user_test(self, user_id, test_id):
        return 3


def test_xlsx_sync_escapes_formula_like_student_names():
    wb = Workbook()
    ws = wb.active
    ws.append(["ФИО", "Итого"])
    stream = io.BytesIO()
    wb.save(stream)

    service = YandexService(None)
    service.groups = _FormulaGroups()
    service.scores = _FormulaScores()
    service.tests = _OneMutableTestRepo()
    group = SimpleNamespace(id=7, yandex_sheet_name=None)

    result, _, _ = service._update_workbook(group, stream.getvalue())
    out = load_workbook(io.BytesIO(result), data_only=False).active
    assert out["A2"].data_type == "s"
    assert out["A2"].value.startswith("'=")
