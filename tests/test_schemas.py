import pytest
from pydantic import ValidationError

from app.schemas import (
    BBox,
    DetectionItem,
    RiskLevel,
    ReviewRequest,
    ReviewStatus,
    WeatherCondition,
)


def test_bbox_area_ratio() -> None:
    bbox = BBox(x1=0.2, y1=0.5, x2=0.4, y2=0.8)

    assert bbox.area_ratio == pytest.approx(0.06)


def test_bbox_rejects_reversed_coordinates() -> None:
    with pytest.raises(ValidationError):
        BBox(x1=0.6, y1=0.5, x2=0.4, y2=0.8)


def test_detection_item() -> None:
    detection = DetectionItem(
        id="det_001",
        class_name="pothole",
        confidence=0.87,
        bbox=BBox(x1=0.2, y1=0.5, x2=0.4, y2=0.8),
        area_ratio=0.06,
        risk_score=69,
        risk_level=RiskLevel.MEDIUM,
    )

    assert detection.class_name == "pothole"
    assert detection.risk_level == RiskLevel.MEDIUM


def test_review_accepts_confirmed() -> None:
    request = ReviewRequest(
        review_status=ReviewStatus.CONFIRMED,
        review_note="现场确认存在坑洞",
    )

    assert request.review_status == ReviewStatus.CONFIRMED


def test_review_rejects_pending_action() -> None:
    with pytest.raises(ValidationError):
        ReviewRequest(review_status=ReviewStatus.PENDING)


def test_review_rejects_corrected_action() -> None:
    with pytest.raises(ValidationError):
        ReviewRequest(review_status=ReviewStatus.CORRECTED)


def test_weather_enum() -> None:
    assert WeatherCondition.NIGHT.value == "night"
