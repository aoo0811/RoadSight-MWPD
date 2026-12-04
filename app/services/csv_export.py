from __future__ import annotations

import csv
from io import StringIO
from typing import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db_models import Inspection
from app.schemas import ReviewStatus, RiskLevel, WeatherCondition

CSV_FIELDS = [
    "inspection_id",
    "original_filename",
    "weather_condition",
    "image_width",
    "image_height",
    "pothole_count",
    "image_risk_level",
    "review_status",
    "review_note",
    "model_name",
    "model_version",
    "created_at",
    "detection_id",
    "class_name",
    "confidence",
    "x1",
    "y1",
    "x2",
    "y2",
    "area_ratio",
    "risk_score",
    "risk_level",
    "original_url",
    "annotated_url",
]


def get_export_inspections(
    db: Session,
    weather_condition: WeatherCondition | None = None,
    risk_level: RiskLevel | None = None,
    review_status: ReviewStatus | None = None,
) -> Iterable[Inspection]:
    statement = select(Inspection).options(
        selectinload(Inspection.detections)
    )

    if weather_condition is not None:
        statement = statement.where(
            Inspection.weather_condition == weather_condition.value
        )

    if risk_level is not None:
        statement = statement.where(
            Inspection.risk_level == risk_level.value
        )

    if review_status is not None:
        statement = statement.where(
            Inspection.review_status == review_status.value
        )

    statement = statement.order_by(Inspection.created_at.desc())
    return db.scalars(statement).all()


def build_csv_content(
    inspections: Iterable[Inspection],
) -> str:
    buffer = StringIO()
    writer = csv.DictWriter(
        buffer,
        fieldnames=CSV_FIELDS,
        extrasaction="ignore",
    )
    writer.writeheader()

    for inspection in inspections:
        for detection in inspection.detections:
            writer.writerow(
                {
                    "inspection_id": inspection.id,
                    "original_filename": inspection.original_filename,
                    "weather_condition": inspection.weather_condition,
                    "image_width": inspection.image_width,
                    "image_height": inspection.image_height,
                    "pothole_count": inspection.pothole_count,
                    "image_risk_level": inspection.risk_level,
                    "review_status": inspection.review_status,
                    "review_note": inspection.review_note or "",
                    "model_name": inspection.model_name,
                    "model_version": inspection.model_version,
                    "created_at": inspection.created_at,
                    "detection_id": detection.id,
                    "class_name": detection.class_name,
                    "confidence": detection.confidence,
                    "x1": detection.x1,
                    "y1": detection.y1,
                    "x2": detection.x2,
                    "y2": detection.y2,
                    "area_ratio": detection.area_ratio,
                    "risk_score": detection.risk_score,
                    "risk_level": detection.risk_level,
                    "original_url": (
                        f"/uploads/{inspection.stored_filename}"
                    ),
                    "annotated_url": (
                        f"/annotated/{inspection.annotated_filename}"
                    ),
                }
            )

    return buffer.getvalue()
