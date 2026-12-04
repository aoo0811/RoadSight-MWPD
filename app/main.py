from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.database import init_db
from app.schemas import HealthResponse


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="MWPD Pothole Detection System",
    version="0.1.0",
    lifespan=lifespan,
)


@app.get(
    "/api/v1/health",
    response_model=HealthResponse,
)
def health_check() -> HealthResponse:
    return HealthResponse(status="ok")
