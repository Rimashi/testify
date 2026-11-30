from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from app.core.config import get_settings

router = APIRouter(tags=["pages"])
templates = Jinja2Templates(directory="app/templates")


def render(request: Request, template: str, **context):
    return templates.TemplateResponse(request=request, name=template, context=context)


@router.get("/", response_class=HTMLResponse)
def home(request: Request):
    return render(request, "index.html")


@router.get("/login", response_class=HTMLResponse)
def login(request: Request):
    return render(request, "login.html", demo_mode=get_settings().demo_mode)


@router.get("/history", response_class=HTMLResponse)
def history(request: Request):
    return render(request, "history.html")


@router.get("/create-test", response_class=HTMLResponse)
def create_test(request: Request):
    return render(request, "create-test.html")


@router.get("/test", response_class=HTMLResponse)
def test(request: Request):
    return render(request, "test.html")


@router.get("/results", response_class=HTMLResponse)
def results(request: Request):
    return render(request, "results.html")


@router.get("/teacher", response_class=HTMLResponse)
def teacher(request: Request):
    return render(request, "teacher.html")


@router.get("/admin", response_class=HTMLResponse)
def admin(request: Request):
    return render(request, "admin.html")


@router.get("/test-library", response_class=HTMLResponse)
def test_library(request: Request):
    return render(request, "test-library.html")


@router.get("/tests", response_class=HTMLResponse)
def tests_page(request: Request):
    return render(request, "tests.html")


@router.get("/test-view", response_class=HTMLResponse)
def test_view(request: Request):
    return render(request, "test-view.html")


@router.get("/groups", response_class=HTMLResponse)
def groups_page(request: Request):
    return render(request, "groups.html")
