from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api import admin, attempts, auth, dashboard, groups, library, notifications, pages, teacher, tests, users, yandex
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.http_security import DemoModeMiddleware, RateLimitMiddleware, SecurityHeadersMiddleware
from app.db.bootstrap import bootstrap_admin
from app.db.session import Base, engine
import app.models  # noqa: F401  # register SQLAlchemy models

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.validate_for_startup()
    if settings.auto_create_tables:
        Base.metadata.create_all(bind=engine)
    bootstrap_admin()
    yield


app = FastAPI(
    title=settings.app_name,
    version="0.6.0",
    description="Mobile-first сервис студенческих тестов и дополнительных баллов.",
    lifespan=lifespan,
)
# Add the limiter first and headers second so security headers are also applied
# to middleware-generated 429 responses.
app.add_middleware(DemoModeMiddleware)
app.add_middleware(RateLimitMiddleware)
app.add_middleware(SecurityHeadersMiddleware)
app.mount("/static", StaticFiles(directory="app/static"), name="static")


@app.exception_handler(AppError)
def app_error_handler(_: Request, exc: AppError):
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})


@app.get("/api/health", tags=["system"])
def health():
    return {"status": "ok", "service": settings.app_name}


for router in [
    auth.router,
    groups.router,
    tests.router,
    attempts.router,
    dashboard.router,
    teacher.router,
    admin.router,
    library.router,
    yandex.router,
    users.router,
    notifications.router,
    pages.router,
]:
    app.include_router(router)
