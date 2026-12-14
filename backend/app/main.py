from collections.abc import Awaitable, Callable
from urllib.parse import urlsplit

from fastapi import FastAPI, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.router import api_router
from app.config import settings

DEMO_LINE = "window.STM_API = window.STM_API || null;"
LIVE_LINE = "window.STM_API = '/v1';"


def create_app() -> FastAPI:
    app = FastAPI(title="RAINAI Data Mapping Studio API", version="0.1.0")
    app.include_router(api_router, prefix="/v1")

    @app.middleware("http")
    async def protect(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        """Refuse changes sent by other websites, and keep the app out of frames and caches."""
        origin = request.headers.get("origin")
        if (request.method not in {"GET", "HEAD", "OPTIONS"} and origin
                and urlsplit(origin).netloc != request.headers.get("host")):
            return JSONResponse({"detail": "Requests from other sites are not allowed."}, 403)
        response = await call_next(request)
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        if request.url.path.startswith("/v1"):
            response.headers["Cache-Control"] = "no-store"
        return response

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
