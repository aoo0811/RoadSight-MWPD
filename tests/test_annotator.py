import cv2
import numpy as np

from app.schemas import (
    BBox,
    DetectionItem,
    RiskLevel,
)
from app.services.annotator import draw_detections


def test_draw_detections_keeps_image_size(tmp_path) -> None:
    image_path = tmp_path / "input.jpg"
    output_path = tmp_path / "annotated.jpg"

    original = np.zeros((100, 200, 3), dtype=np.uint8)
    assert cv2.imwrite(str(image_path), original)

    detection = DetectionItem(
        id="det_001",
        class_name="pothole",
        confidence=0.87,
        bbox=BBox(x1=0.2, y1=0.3, x2=0.6, y2=0.8),
        area_ratio=0.20,
        risk_score=82,
        risk_level=RiskLevel.HIGH,
    )

    draw_detections(
        image_path=image_path,
        output_path=output_path,
        detections=[detection],
    )

    annotated = cv2.imread(str(output_path))

    assert annotated is not None
    assert annotated.shape == original.shape
