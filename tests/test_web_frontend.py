from fastapi.testclient import TestClient

from app.main import app


def test_root_redirects_to_web_frontend() -> None:
    with TestClient(app) as client:
        response = client.get("/", follow_redirects=False)

    assert response.status_code == 307
    assert response.headers["location"] == "/web/"


def test_web_frontend_assets_are_served() -> None:
    with TestClient(app) as client:
        page = client.get("/web/")
        script = client.get("/web/app.js")
        styles = client.get("/web/styles.css")

    assert page.status_code == 200
    assert "RoadSight" in page.text
    assert script.status_code == 200
    assert "/api/v1" in script.text
    assert styles.status_code == 200
