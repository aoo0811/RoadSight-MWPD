from collections.abc import Generator
from io import BytesIO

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
    image = Image.new("RGB", (320, 180), color=(100, 100, 100))
    image.save(buffer, format="PNG")
    return buffer.getvalue()


@pytest.fixture
def api_client(tmp_path) -> Generator[tuple[TestClient, sessionmaker], None, None]:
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
            yield client, test_session
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_upload_image_returns_detection(
    api_client: tuple[TestClient, sessionmaker],
) -> None:
    client, _test_session = api_client

    response = client.post(
        "/api/v1/inspections",
        files={
            "image": (
                "night_road.png",
                make_png_bytes(),
                "image/png",
            )
        },
        data={"weather_condition": "night"},
    )

    assert response.status_code == 201
    body = response.json()

    assert body["original_filename"] == "night_road.png"
    assert body["weather_condition"] == "night"
    assert body["pothole_count"] == 1
    assert body["review_status"] == "pending"
    assert len(body["detections"]) == 1
    assert body["detections"][0]["class_name"] == "pothole"


def test_upload_rejects_non_image(
    api_client: tuple[TestClient, sessionmaker],
) -> None:
    client, _test_session = api_client

    response = client.post(
        "/api/v1/inspections",
        files={
            "image": (
                "broken.jpg",
                b"not-an-image",
                "image/jpeg",
            )
        },
    )

    assert response.status_code == 422
