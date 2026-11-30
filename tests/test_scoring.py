from app.services.scoring_service import normalize_text_answer, points_for_percentage


def test_score_boundaries():
    assert points_for_percentage(0) == 0
    assert points_for_percentage(50) == 0
    assert points_for_percentage(50.99) == 0
    assert points_for_percentage(51) == 1
    assert points_for_percentage(74.99) == 1
    assert points_for_percentage(75) == 2
    assert points_for_percentage(89.99) == 2
    assert points_for_percentage(90) == 3
    assert points_for_percentage(100) == 3


def test_text_normalization():
    assert normalize_text_answer("  Ёлка   СЕТЬ  ") == "елка сеть"
