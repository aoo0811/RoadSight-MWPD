from pathlib import Path

import cv2

from app.schemas import DetectionItem, RiskLevel


BOX_COLORS = {
    RiskLevel.NONE: (128, 128, 128),
    RiskLevel.LOW: (0, 180, 0),
    RiskLevel.MEDIUM: (0, 165, 255),
    RiskLevel.HIGH: (0, 0, 255),
}


def draw_detections(
    image_path: str | Path,
    output_path: str | Path,
    detections: list[DetectionItem],
) -> None:
    input_path = Path(image_path)
    target_path = Path(output_path)

    image = cv2.imread(str(input_path))
    if image is None:
        raise ValueError(f"无法读取图片：{input_path}")

    height, width = image.shape[:2]
    thickness = max(2, round(min(width, height) / 300))
    font_scale = max(0.45, min(width, height) / 1000)

    for detection in detections:
        x1 = round(detection.bbox.x1 * width)
        y1 = round(detection.bbox.y1 * height)
        x2 = round(detection.bbox.x2 * width)
        y2 = round(detection.bbox.y2 * height)

        color = BOX_COLORS[detection.risk_level]

        cv2.rectangle(
            image,
            (x1, y1),
            (x2, y2),
            color,
            thickness,
        )

        label = (
            f"pothole {detection.confidence:.2f} "
            f"{detection.risk_level.value.upper()} "
            f"{detection.risk_score}"
        )

        text_y = max(y1 - 8, 18)
        cv2.putText(
            image,
            label,
            (x1, text_y),
            cv2.FONT_HERSHEY_SIMPLEX,
            font_scale,
            color,
            thickness,
            cv2.LINE_AA,
        )

    target_path.parent.mkdir(parents=True, exist_ok=True)

    if not cv2.imwrite(str(target_path), image):
        raise IOError(f"无法保存标注图片：{target_path}")
