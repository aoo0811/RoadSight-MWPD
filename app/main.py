from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.database import init_db


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="MWPD Pothole Detection System",
    version="0.1.0",
    lifespan=lifespan,
)


@app.get("/api/v1/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}
