import csv
from collections.abc import Generator
from io import BytesIO, StringIO

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.api.inspections import get_app_config
from app.config import load_config
from app.database import get_db
from app.db_models import Base
from app.main import app


def make_png_bytes() -> bytes:
    buffer = BytesIO()
    Image.new("RGB", (320, 180), color=(80, 80, 80)).save(
        buffer,
        format="PNG",
    )
    return buffer.getvalue()


@pytest.fixture
def api_client(
    tmp_path,
) -> Generator[TestClient, None, None]:
    test_config = load_config().model_copy(deep=True)
    test_config.detector.mode = "mock"
    test_config.storage.upload_dir = tmp_path / "uploads"
    test_config.storage.annotated_dir = tmp_path / "annotated"

    engine = create_engine(
        f"sqlite+pysqlite:///{tmp_path / 'test.db'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    test_session = sessionmaker(bind=engine, expire_on_commit=False)

    def override_db() -> Generator[Session, None, None]:
        with test_session() as session:
            yield session

    def override_config():
        return test_config

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_app_config] = override_config

    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def create_record(client: TestClient, weather: str) -> dict:
    response = client.post(
        "/api/v1/inspections",
        files={
            "image": (
                f"{weather}.png",
                make_png_bytes(),
                "image/png",
            )
        },
        data={"weather_condition": weather},
    )
    assert response.status_code == 201
    return response.json()


def test_export_csv_contains_detection(api_client) -> None:
    client = api_client
    created = create_record(client, "night")

    response = client.get("/api/v1/export.csv")

    assert response.status_code == 200
    assert "text/csv" in response.headers["content-type"]
    assert "attachment" in response.headers["content-disposition"]

    text = response.content.decode("utf-8-sig")
    rows = list(csv.DictReader(StringIO(text)))

    assert len(rows) == 1
    assert rows[0]["inspection_id"] == created["id"]
    assert rows[0]["class_name"] == "pothole"
    assert rows[0]["weather_condition"] == "night"


def test_export_respects_weather_filter(api_client) -> None:
    client = api_client
    create_record(client, "night")

    response = client.get(
        "/api/v1/export.csv",
        params={"weather_condition": "rain"},
    )

    assert response.status_code == 200
    text = response.content.decode("utf-8-sig")
    rows = list(csv.DictReader(StringIO(text)))
    assert rows == []
