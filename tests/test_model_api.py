from fastapi.testclient import TestClient

from app.main import app


def test_model_status_in_mock_mode() -> None:
    with TestClient(app) as client:
        response = client.get("/api/v1/model/status")

    assert response.status_code == 200
    body = response.json()

    assert body["available"] is True
    assert body["model_path"] == "mock"
    assert body["class_names"] == ["pothole"]
    assert body["input_size"] == 640
    assert body["model_hash"] is None
