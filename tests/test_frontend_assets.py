from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_vendored_jquery_is_full_build_with_ajax():
    jquery = ROOT / "app/static/js/vendor/jquery-3.6.1.min.js"
    assert jquery.exists()
    header = jquery.read_text(encoding="utf-8", errors="ignore")[:500]
    assert "jQuery v3.6.1" in header
    assert "-ajax" not in header


def test_all_pages_load_global_and_page_scripts():
    pages = {
        "index.html": "dashboard.js",
        "login.html": "login.js",
        "tests.html": "tests.js",
        "history.html": "history.js",
        "create-test.html": "create-test.js",
        "test.html": "test.js",
        "results.html": "results.js",
        "teacher.html": "teacher.js",
        "admin.html": "admin.js",
        "test-library.html": "test-library.js",
        "test-view.html": "test-view.js",
    }
    for page, script in pages.items():
        text = (ROOT / "app/templates" / page).read_text(encoding="utf-8")
        assert "/static/js/vendor/jquery-3.6.1.min.js" in text
        assert "/static/js/main.js" in text
        assert f"/static/js/{script}" in text
        assert (ROOT / "app/static/js" / script).exists()


def test_login_page_has_no_yandex_login_button():
    page = (ROOT / "app/templates/login.html").read_text(encoding="utf-8")
    script = (ROOT / "app/static/js/login.js").read_text(encoding="utf-8")
    assert "Войти через Яндекс" not in page
    assert "/api/yandex/connect-url" not in script


def test_main_navigation_separates_teacher_and_admin():
    main_js = (ROOT / "app/static/js/main.js").read_text(encoding="utf-8")
    assert 'role === "teacher"' in main_js
    assert 'role === "admin"' in main_js
    assert 'navLink("/teacher", "Кабинет"' in main_js
    assert 'navLink("/admin", "Админка"' in main_js


def test_no_static_demo_links_left_in_templates():
    for page in (ROOT / "app/templates").glob("*.html"):
        text = page.read_text(encoding="utf-8")
        assert "assets/js/" not in text
        assert "assets/css/" not in text
        assert '.html"' not in text


def test_teacher_ui_has_student_score_breakdown_and_compact_access_rules():
    page = (ROOT / "app/templates/teacher.html").read_text(encoding="utf-8")
    script = (ROOT / "app/static/js/teacher.js").read_text(encoding="utf-8")
    assert 'id="student-scores-modal"' in page
    assert "/scores`" in script
    assert "Соавтор без квоты — доступ автоматически" in script


def test_admin_does_not_duplicate_panel_titles_or_library_button():
    page = (ROOT / "app/templates/admin.html").read_text(encoding="utf-8")
    assert '<h2>Пользователи</h2>' not in page
    assert '<h2>Группы</h2>' not in page
    assert '>База тестов</a>' not in page
    assert 'id="admin-backup"' in page
