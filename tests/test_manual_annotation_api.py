from collections.abc import Generator
from io import BytesIO
from pathlib import Path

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
    config = load_config().model_copy(deep=True)
    config.detector.mode = "mock"
    config.storage.upload_dir = tmp_path / "uploads"
    config.storage.annotated_dir = tmp_path / "annotated"

    engine = create_engine(
        f"sqlite+pysqlite:///{tmp_path / 'test.db'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(
        bind=engine,
        expire_on_commit=False,
    )

    def override_db():
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_app_config] = lambda: config
    try:
        with TestClient(app) as client:
            yield client, session_factory, config
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def create_record(
    client: TestClient,
    road_name: str,
) -> dict:
    response = client.post(
        "/api/v1/inspections",
        files={
            "image": (
                "road.png",
                make_png_bytes(),
                "image/png",
            )
        },
        data={
            "weather_condition": "day",
            "road_name": road_name,
        },
    )
    assert response.status_code == 201
    return response.json()


def test_add_and_delete_manual_detection(api_client) -> None:
    client, _session, config = api_client
    created = create_record(client, "学府路 A 路段")
    original_detection_id = created["detections"][0]["id"]

    add_response = client.post(
        f"/api/v1/inspections/{created['id']}/detections",
        json={
            "bbox": {
                "x1": 0.55,
                "y1": 0.2,
                "x2": 0.8,
                "y2": 0.5,
            }
        },
    )
    assert add_response.status_code == 201
    added = add_response.json()
    assert added["pothole_count"] == 2
    assert added["model_pothole_count"] == 1
    assert added["manual_added_count"] == 1
    assert added["false_positive_removed_count"] == 0
    assert added["review_status"] == "corrected"
    assert any(
        item["source"] == "manual"
        for item in added["detections"]
    )
    assert "1 manually added" in added["conclusion"]

    delete_response = client.delete(
        f"/api/v1/inspections/{created['id']}/detections/"
        f"{original_detection_id}"
    )
    assert delete_response.status_code == 200
    edited = delete_response.json()
    assert edited["pothole_count"] == 1
    assert edited["model_pothole_count"] == 1
    assert edited["manual_added_count"] == 1
    assert edited["false_positive_removed_count"] == 1
    assert "1 false positive(s) removed" in edited["conclusion"]

    annotated_path = (
        config.storage.annotated_dir / Path(
            added["annotated_url"]
        ).name
    )
    assert annotated_path.exists()


def test_road_summary_and_export(api_client) -> None:
    client, _session, _config = api_client
    created = create_record(client, "学府路 A 路段")

    reviewed = client.patch(
        f"/api/v1/inspections/{created['id']}/review",
        json={
            "review_status": "confirmed",
            "review_note": "现场确认",
        },
    )
    assert reviewed.status_code == 200

    response = client.get("/api/v1/inspections/road-summary")
    assert response.status_code == 200
    body = response.json()
    assert len(body) == 1
    assert body[0]["road_name"] == "学府路 A 路段"
    assert body[0]["repair_candidate_records"] == 1
    assert body[0]["final_pothole_total"] == 1
    assert (
        body[0]["recommendation"]
        == "Recommended for repair candidate list"
    )

    exported = client.get("/api/v1/export/road-summary.csv")
    assert exported.status_code == 200
    assert "学府路 A 路段" in exported.content.decode("utf-8-sig")


def test_road_summary_ignores_rejected_corrections(api_client) -> None:
    client, _session, _config = api_client
    created = create_record(client, "学府路 B 路段")

    added = client.post(
        f"/api/v1/inspections/{created['id']}/detections",
        json={
            "bbox": {
                "x1": 0.1,
                "y1": 0.1,
                "x2": 0.3,
                "y2": 0.3,
            }
        },
    )
    assert added.status_code == 201

    rejected = client.patch(
        f"/api/v1/inspections/{created['id']}/review",
        json={"review_status": "rejected"},
    )
    assert rejected.status_code == 200

    summary = client.get("/api/v1/inspections/road-summary")
    assert summary.status_code == 200
    item = summary.json()[0]
    assert item["final_pothole_total"] == 0
    assert item["manual_added_total"] == 0
    assert item["repair_candidate_records"] == 0

    stats = client.get("/api/v1/inspections/stats").json()
    assert stats["pothole_total"] == 0
    assert stats["high_risk"] == 0
