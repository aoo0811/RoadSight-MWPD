from fastapi.testclient import TestClient

import app.api.model as model_api
from app.api.model import get_model_config
from app.config import load_config
from app.main import app


def test_model_status_in_mock_mode() -> None:
    test_config = load_config().model_copy(deep=True)
    test_config.detector.mode = "mock"
    original = app.dependency_overrides.get(get_model_config)
    app.dependency_overrides[get_model_config] = lambda: test_config

    try:
        with TestClient(app) as client:
            response = client.get("/api/v1/model/status")
    finally:
        if original is None:
            app.dependency_overrides.pop(get_model_config, None)
        else:
            app.dependency_overrides[get_model_config] = original

    assert response.status_code == 200
    body = response.json()

    assert body["available"] is True
    assert body["model_path"] == "mock"
    assert body["class_names"] == ["pothole"]
    assert body["input_size"] == 640
    assert body["model_hash"] is None


def test_model_status_uses_loaded_class_names(tmp_path, monkeypatch) -> None:
    weights = tmp_path / "best.pt"
    weights.write_bytes(b"fake-model")
    test_config = load_config().model_copy(deep=True)
    test_config.detector.mode = "yolo"
    test_config.detector.weights = weights

    class FakeDetector:
        class_names = {0: "pothole"}

    monkeypatch.setattr(
        model_api,
        "create_detector",
        lambda _config: FakeDetector(),
    )

    original = app.dependency_overrides.get(get_model_config)
    app.dependency_overrides[get_model_config] = lambda: test_config
    try:
        with TestClient(app) as client:
            response = client.get("/api/v1/model/status")
    finally:
        if original is None:
            app.dependency_overrides.pop(get_model_config, None)
        else:
            app.dependency_overrides[get_model_config] = original

    assert response.status_code == 200
    assert response.json()["available"] is True
    assert response.json()["class_names"] == ["pothole"]
    assert response.json()["model_hash"].startswith("sha256:")


def test_model_status_reports_load_failure(tmp_path, monkeypatch) -> None:
    weights = tmp_path / "broken.pt"
    weights.write_bytes(b"broken-model")
    test_config = load_config().model_copy(deep=True)
    test_config.detector.mode = "yolo"
    test_config.detector.weights = weights

    def fail_to_load(_config):
        raise ValueError("模型加载失败")

    monkeypatch.setattr(model_api, "create_detector", fail_to_load)

    original = app.dependency_overrides.get(get_model_config)
    app.dependency_overrides[get_model_config] = lambda: test_config
    try:
        with TestClient(app) as client:
            response = client.get("/api/v1/model/status")
    finally:
        if original is None:
            app.dependency_overrides.pop(get_model_config, None)
        else:
            app.dependency_overrides[get_model_config] = original

    assert response.status_code == 200
    assert response.json()["available"] is False
