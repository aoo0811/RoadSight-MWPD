from collections.abc import Generator
from io import BytesIO
from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.api.inspections import get_app_config
from app.config import load_config
from app.database import get_db
from app.db_models import Base, Inspection
from app.main import app


def make_png_bytes() -> bytes:
    buffer = BytesIO()
    image = Image.new("RGB", (320, 180), color=(100, 100, 100))
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def make_mp4_bytes(path) -> bytes:
    writer = cv2.VideoWriter(
        str(path),
        cv2.VideoWriter_fourcc(*"mp4v"),
        3.0,
        (320, 180),
    )
    for shade in (70, 90, 110, 90):
        writer.write(
            np.full((180, 320, 3), shade, dtype=np.uint8)
        )
    writer.release()
    return path.read_bytes()


@pytest.fixture
def api_client(tmp_path) -> Generator[tuple[TestClient, sessionmaker, object], None, None]:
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


def test_upload_image_returns_detection(
    api_client: tuple[TestClient, sessionmaker, object],
) -> None:
    client, _test_session, _test_config = api_client

    response = client.post(
        "/api/v1/inspections",
        files={
            "image": (
                "night_road.png",
                make_png_bytes(),
                "image/png",
            )
        },
        data={
            "weather_condition": "night",
            "road_name": "学府路 A 路段",
        },
    )

    assert response.status_code == 201
    body = response.json()

    assert body["original_filename"] == "night_road.png"
    assert body["weather_condition"] == "night"
    assert body["road_name"] == "学府路 A 路段"
    assert body["pothole_count"] == 1
    assert body["review_status"] == "pending"
    assert body["media_type"] == "image"
    assert body["sampled_frames"] == 1
    assert body["positive_frames"] == 1
    assert "suspected pothole(s)" in body["conclusion"]
    assert len(body["detections"]) == 1
    assert body["detections"][0]["class_name"] == "pothole"


def test_upload_rejects_non_image(
    api_client: tuple[TestClient, sessionmaker, object],
) -> None:
    client, _test_session, _test_config = api_client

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


def test_upload_video_samples_frames(
    api_client: tuple[TestClient, sessionmaker, object],
    tmp_path,
) -> None:
    client, test_session, test_config = api_client
    video_bytes = make_mp4_bytes(tmp_path / "road.mp4")

    response = client.post(
        "/api/v1/inspections/video",
        files={
            "video": (
                "road.mp4",
                video_bytes,
                "video/mp4",
            )
        },
        data={
            "weather_condition": "night",
            "road_name": "学府路 A 路段",
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert body["original_filename"] == "road.mp4"
    assert body["media_type"] == "video"
    assert body["road_name"] == "学府路 A 路段"
    assert body["sampled_frames"] == 2
    assert body["positive_frames"] == 2
    assert body["pothole_count"] == 1
    assert body["representative_timestamp_sec"] == pytest.approx(0.0)
    assert "学府路 A 路段" in body["conclusion"]
    assert "Video analysis sampled 2 frames" in body["conclusion"]
    assert len(body["frames"]) == 2
    assert sum(item["is_representative"] for item in body["frames"]) == 1
    assert [item["pothole_count"] for item in body["frames"]] == [1, 1]
    assert body["frames"][0]["original_url"] != body["frames"][1]["original_url"]
    for frame in body["frames"]:
        upload_name = Path(frame["original_url"]).name
        annotated_name = Path(frame["annotated_url"]).name
        if frame["is_representative"]:
            assert (test_config.storage.upload_dir / upload_name).exists()
            assert (test_config.storage.annotated_dir / annotated_name).exists()
        else:
            assert (
                test_config.storage.upload_dir
                / "frames"
                / body["id"]
                / upload_name
            ).exists()
            assert (
                test_config.storage.annotated_dir
                / "frames"
                / body["id"]
                / annotated_name
            ).exists()

    with test_session() as session:
        inspection = session.get(Inspection, body["id"])
        inspection.frames_json = None
        session.commit()

    legacy_detail = client.get(f"/api/v1/inspections/{body['id']}")
    assert legacy_detail.status_code == 200
    assert len(legacy_detail.json()["frames"]) == 1
    assert legacy_detail.json()["frames"][0]["is_representative"] is True

    deleted = client.delete(f"/api/v1/inspections/{body['id']}")
    assert deleted.status_code == 204
    assert not (
        test_config.storage.upload_dir / "frames" / body["id"]
    ).exists()
    assert not (
        test_config.storage.annotated_dir / "frames" / body["id"]
    ).exists()
