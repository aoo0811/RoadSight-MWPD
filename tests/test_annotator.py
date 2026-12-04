from PIL import Image

from app.schemas import (
    BBox,
    DetectionItem,
    RiskLevel,
)
from app.services.annotator import draw_detections


def test_draw_detections_keeps_image_size(tmp_path) -> None:
    image_path = tmp_path / "input.jpg"
    output_path = tmp_path / "annotated.jpg"

    original = Image.new(
        "RGB",
        (200, 100),
        color=(0, 0, 0),
    )
    original.save(image_path, format="JPEG")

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

    with Image.open(output_path) as annotated:
        assert annotated.size == original.size
        assert annotated.format == "JPEG"
