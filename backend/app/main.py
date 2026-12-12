from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from app.api.router import api_router
from app.config import settings

DEMO_LINE = "window.STM_API = window.STM_API || null;"
LIVE_LINE = "window.STM_API = '/v1';"


def create_app() -> FastAPI:
    app = FastAPI(title="RAINAI Data Mapping Studio API", version="0.1.0")
    app.include_router(api_router, prefix="/v1")

    @app.get("/healthz", include_in_schema=False)
    def healthz() -> dict:
        return {"status": "ok"}

    ui = settings.ui_dir
    if ui and (ui / "index.html").exists():
        # Serve index.html with the API switched on (live mode instead of demo mode).
        index = (ui / "index.html").read_text().replace(DEMO_LINE, LIVE_LINE)

        @app.get("/", include_in_schema=False)
        @app.get("/index.html", include_in_schema=False)
        def ui_index() -> HTMLResponse:
            return HTMLResponse(index)

        app.mount("/", StaticFiles(directory=ui, html=True), name="ui")
    return app


app = create_app()
