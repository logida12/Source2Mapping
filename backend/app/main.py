from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.api.router import api_router
from app.config import settings


def create_app() -> FastAPI:
    app = FastAPI(title="RAINAI Data Mapping Studio API", version="0.1.0")
    app.include_router(api_router, prefix="/v1")
    if settings.ui_dir and settings.ui_dir.exists():
        app.mount("/", StaticFiles(directory=settings.ui_dir, html=True), name="ui")
    return app


app = create_app()
