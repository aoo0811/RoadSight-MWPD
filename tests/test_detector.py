import pytest

from app.config import load_config
from app.schemas import BBox
from app.services.detector import (
    DetectorOutput,
    MockDetector,
    create_detector,
)


def test_mock_detector_returns_pothole(tmp_path) -> None:
    image_path = tmp_path / "test.jpg"
    image_path.write_bytes(b"fake-image")

    detector = MockDetector()
    results = detector.predict(image_path)

    assert len(results) == 1
    assert results[0].class_name == "pothole"
    assert results[0].confidence == 0.87


def test_mock_detector_rejects_missing_image(tmp_path) -> None:
    detector = MockDetector()

    with pytest.raises(FileNotFoundError):
        detector.predict(tmp_path / "missing.jpg")


def test_detector_output_rejects_wrong_class() -> None:
    with pytest.raises(ValueError):
        DetectorOutput(
            class_name="crack",
            confidence=0.8,
            bbox=BBox(x1=0.1, y1=0.1, x2=0.2, y2=0.2),
        )


def test_factory_uses_mock_mode() -> None:
    config = load_config().model_copy(deep=True)
    config.detector.mode = "mock"
    detector = create_detector(config)
    assert isinstance(detector, MockDetector)


def test_yolo_detector_rejects_missing_weights(tmp_path) -> None:
    from app.config import load_config
    from app.services.detector import YoloDetector

    config = load_config().model_copy(deep=True)
    config.detector.mode = "yolo"
    config.detector.weights = tmp_path / "missing.pt"

    with pytest.raises(FileNotFoundError):
        YoloDetector(config)
