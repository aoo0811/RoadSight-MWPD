from io import BytesIO

import pytest
from PIL import Image

from app.config import load_config
from app.schemas import WeatherCondition
from app.services.detector import MockDetector
from app.services.inspection_service import process_inspection


def make_png_bytes() -> bytes:
    buffer = BytesIO()
    Image.new("RGB", (320, 180), color=(90, 90, 90)).save(
        buffer,
        format="PNG",
    )
    return buffer.getvalue()


class FailingSession:
    def __init__(self) -> None:
        self.rolled_back = False

    def add(self, _value) -> None:
        pass

    def commit(self) -> None:
        raise RuntimeError("simulated database failure")

    def rollback(self) -> None:
        self.rolled_back = True

    def refresh(self, _value) -> None:
        raise AssertionError("refresh should not run after failed commit")


def test_failed_database_commit_removes_generated_files(tmp_path) -> None:
    config = load_config().model_copy(deep=True)
    config.detector.mode = "mock"
    config.storage.upload_dir = tmp_path / "uploads"
    config.storage.annotated_dir = tmp_path / "annotated"
    session = FailingSession()

    with pytest.raises(RuntimeError, match="simulated database failure"):
        process_inspection(
            source=BytesIO(make_png_bytes()),
            original_filename="road.png",
            weather_condition=WeatherCondition.DAY,
            db=session,
            config=config,
            detector=MockDetector(),
        )

    assert session.rolled_back is True
    assert list((tmp_path / "uploads").glob("*")) == []
    assert list((tmp_path / "annotated").glob("*")) == []
