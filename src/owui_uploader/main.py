from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from owui_uploader.config import get_settings
from owui_uploader.db.session import engine, init_db
from owui_uploader.routers import admin, events, health


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    await init_db()
    yield
    await engine.dispose()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="OWUI RAG Uploader", lifespan=lifespan)
    app.state.settings = settings

    templates_dir = Path(__file__).resolve().parent / "templates"
    static_dir = Path(__file__).resolve().parent / "static"
    app.state.templates = Jinja2Templates(directory=str(templates_dir))
    if static_dir.is_dir():
        app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

    app.include_router(health.router)
    app.include_router(admin.router)
    app.include_router(events.router)
    return app


app = create_app()
