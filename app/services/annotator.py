from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from app.schemas import DetectionItem, RiskLevel


BOX_COLORS = {
    RiskLevel.NONE: (128, 128, 128),
    RiskLevel.LOW: (0, 180, 0),
    RiskLevel.MEDIUM: (255, 165, 0),
    RiskLevel.HIGH: (255, 0, 0),
}


def draw_detections(
    image_path: str | Path,
    output_path: str | Path,
    detections: list[DetectionItem],
) -> None:
    input_path = Path(image_path)
    target_path = Path(output_path)

    if not input_path.exists():
        raise FileNotFoundError(f"Image not found: {input_path}")

    try:
        with Image.open(input_path) as source:
            image = source.convert("RGB")
    except OSError as exc:
        raise ValueError(f"Unable to read image: {input_path}") from exc

    draw = ImageDraw.Draw(image)
    width, height = image.size
    line_width = max(2, round(min(width, height) / 300))
    font_size = max(14, round(min(width, height) / 35))

    try:
        font = ImageFont.truetype("arial.ttf", font_size)
    except OSError:
        font = ImageFont.load_default()

    for detection in detections:
        x1 = round(detection.bbox.x1 * width)
        y1 = round(detection.bbox.y1 * height)
        x2 = round(detection.bbox.x2 * width)
        y2 = round(detection.bbox.y2 * height)

        color = BOX_COLORS[detection.risk_level]

        draw.rectangle(
            (x1, y1, x2, y2),
            outline=color,
            width=line_width,
        )

        if detection.source == "manual":
            label = (
                f"pothole MANUAL "
                f"{detection.risk_level.value.upper()} "
                f"{detection.risk_score}"
            )
        else:
            label = (
                f"pothole {detection.confidence:.2f} "
                f"{detection.risk_level.value.upper()} "
                f"{detection.risk_score}"
            )

        text_box = draw.textbbox(
            (0, 0),
            label,
            font=font,
        )
        text_width = text_box[2] - text_box[0]
        text_height = text_box[3] - text_box[1]

        text_x = x1
        text_y = max(0, y1 - text_height - 8)

        draw.rectangle(
            (
                text_x,
                text_y,
                text_x + text_width + 8,
                text_y + text_height + 8,
            ),
            fill=color,
        )
        draw.text(
            (text_x + 4, text_y + 4),
            label,
            fill=(255, 255, 255),
            font=font,
        )

    target_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        image.save(
            target_path,
            format="JPEG",
            quality=95,
            optimize=True,
        )
    except OSError as exc:
        raise IOError(
            f"Unable to save annotated image: {target_path}"
        ) from exc
