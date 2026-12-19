from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.api.export import router as export_router
from app.api.inspections import router as inspections_router
from app.api.model import router as model_router
from app.config import (
    ensure_project_directories,
    load_config,
    resolve_project_path,
)
from app.database import init_db
from app.schemas import HealthResponse

config = load_config()
ensure_project_directories(config)

upload_dir = resolve_project_path(config.storage.upload_dir)
annotated_dir = resolve_project_path(config.storage.annotated_dir)
web_dir = resolve_project_path(Path("web"))


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="MWPD Pothole Detection System",
    version="0.1.0",
    lifespan=lifespan,
)

app.mount(
    "/uploads",
    StaticFiles(directory=upload_dir),
    name="uploads",
)
app.mount(
    "/annotated",
    StaticFiles(directory=annotated_dir),
    name="annotated",
)
app.mount(
    "/web",
    StaticFiles(directory=web_dir, html=True),
    name="web",
)

app.include_router(inspections_router)
app.include_router(export_router)
app.include_router(model_router)


@app.get(
    "/api/v1/health",
    response_model=HealthResponse,
)
def health_check() -> HealthResponse:
    return HealthResponse(status="ok")


@app.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    return RedirectResponse(url="/web/")
