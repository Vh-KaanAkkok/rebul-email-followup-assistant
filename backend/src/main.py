"""FastAPI ana uygulama giriş noktası."""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from src.api.routers import api_router
from src.core.config import settings
from src.core.exceptions import register_exception_handlers
from src.core.logging import configure_logging, new_request_id, request_id_var
from src.repositories import Repository
from src.services.demo_seed import seed_demo_data


@asynccontextmanager
async def lifespan(_app: FastAPI):
    configure_logging(
        settings.LOG_LEVEL,
        json_format=(settings.LOG_FORMAT == "json"),
        redact_pii=settings.LOG_REDACT_PII,
    )
    settings.ensure_dirs()
    if settings.SEED_DEMO_DATA:
        await seed_demo_data(Repository())
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0-poc",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def add_correlation_id(request: Request, call_next):
    token = request_id_var.set(new_request_id())
    try:
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id_var.get()
        return response
    finally:
        request_id_var.reset(token)


register_exception_handlers(app)
app.include_router(api_router)

# Statik Mobil Uyumlu Web Arayüzü
_FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"
if not _FRONTEND_DIR.exists():
    _FRONTEND_DIR = Path("/app/static")

if _FRONTEND_DIR.exists():
    app.mount("/ui", StaticFiles(directory=str(_FRONTEND_DIR), html=True), name="ui")

    @app.get("/", include_in_schema=False)
    def root_redirect():
        return RedirectResponse(url="/ui/")
else:
    @app.get("/", include_in_schema=False)
    def root_info():
        return {"app": settings.APP_NAME, "docs": "/docs"}
