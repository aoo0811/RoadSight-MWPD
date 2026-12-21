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
    Image.new("RGB", (320, 180), color=(90, 90, 90)).save(
        buffer,
        format="PNG",
    )
    return buffer.getvalue()


@pytest.fixture
def api_client(
    tmp_path,
) -> Generator[tuple[TestClient, sessionmaker, object], None, None]:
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
            yield client, test_session, test_config
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def create_record(client: TestClient) -> dict:
    response = client.post(
        "/api/v1/inspections",
        files={
            "image": (
                "night.png",
                make_png_bytes(),
                "image/png",
            )
        },
        data={"weather_condition": "night"},
    )
    assert response.status_code == 201
    return response.json()


def test_list_and_get_inspection(api_client) -> None:
    client, _session, _config = api_client
    created = create_record(client)

    list_response = client.get("/api/v1/inspections")
    assert list_response.status_code == 200
    assert len(list_response.json()) == 1
    assert list_response.headers["X-Total-Count"] == "1"

    detail_response = client.get(
        f"/api/v1/inspections/{created['id']}"
    )
    assert detail_response.status_code == 200
    assert detail_response.json()["id"] == created["id"]


def test_filter_by_weather(api_client) -> None:
    client, _session, _config = api_client
    create_record(client)

    response = client.get(
        "/api/v1/inspections",
        params={"weather_condition": "night"},
    )
    assert response.status_code == 200
    assert len(response.json()) == 1

    missing = client.get(
        "/api/v1/inspections",
        params={"weather_condition": "rain"},
    )
    assert missing.status_code == 200
    assert missing.json() == []
    assert missing.headers["X-Total-Count"] == "0"


def test_inspection_stats(api_client) -> None:
    client, _session, _config = api_client
    create_record(client)

    response = client.get("/api/v1/inspections/stats")

    assert response.status_code == 200
    assert response.json() == {
        "total": 1,
        "high_risk": 1,
        "pending_review": 1,
        "pothole_total": 1,
        "risk_distribution": {
            "none": 0,
            "low": 0,
            "medium": 0,
            "high": 1,
        },
        "weather_distribution": {
            "unknown": 0,
            "day": 0,
            "twilight": 0,
            "night": 1,
            "rain": 0,
        },
        "review_distribution": {
            "pending": 1,
            "confirmed": 0,
            "corrected": 0,
            "rejected": 0,
        },
    }


def test_review_inspection(api_client) -> None:
    client, _session, _config = api_client
    created = create_record(client)

    response = client.patch(
        f"/api/v1/inspections/{created['id']}/review",
        json={
            "review_status": "confirmed",
            "review_note": "人工确认存在坑洞",
        },
    )

    assert response.status_code == 200
    assert response.json()["review_status"] == "confirmed"
    assert response.json()["review_note"] == "人工确认存在坑洞"


def test_review_rejects_pending(api_client) -> None:
    client, _session, _config = api_client
    created = create_record(client)

    response = client.patch(
        f"/api/v1/inspections/{created['id']}/review",
        json={"review_status": "pending"},
    )

    assert response.status_code == 422


def test_delete_inspection_and_files(api_client) -> None:
    client, _session, config = api_client
    created = create_record(client)

    upload_name = created["original_url"].rsplit("/", 1)[-1]
    annotated_name = created["annotated_url"].rsplit("/", 1)[-1]

    response = client.delete(
        f"/api/v1/inspections/{created['id']}"
    )

    assert response.status_code == 204
    assert not (config.storage.upload_dir / upload_name).exists()
    assert not (config.storage.annotated_dir / annotated_name).exists()

    detail = client.get(
        f"/api/v1/inspections/{created['id']}"
    )
    assert detail.status_code == 404
