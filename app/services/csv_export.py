from __future__ import annotations

import csv
from io import StringIO
from typing import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db_models import Inspection
from app.schemas import ReviewStatus, RiskLevel, WeatherCondition
from app.services.conclusion import build_conclusion, get_correction_counts

CSV_FIELDS = [
    "inspection_id",
    "original_filename",
    "road_name",
    "weather_condition",
    "media_type",
    "sampled_frames",
    "positive_frames",
    "representative_timestamp_sec",
    "image_width",
    "image_height",
    "pothole_count",
    "image_risk_level",
    "conclusion",
    "model_pothole_count",
    "manual_added_count",
    "false_positive_removed_count",
    "review_status",
    "review_note",
    "model_name",
    "model_version",
    "created_at",
    "detection_id",
    "class_name",
    "detection_source",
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

ROAD_SUMMARY_FIELDS = [
    "road_name",
    "total_records",
    "pothole_records",
    "repair_candidate_records",
    "pending_records",
    "final_pothole_total",
    "model_pothole_total",
    "manual_added_total",
    "false_positive_removed_total",
    "highest_risk",
    "recommendation",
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
        manual_added, false_positive_removed = get_correction_counts(
            inspection
        )
        conclusion = build_conclusion(
            road_name=inspection.road_name,
            media_type=inspection.media_type,
            pothole_count=inspection.pothole_count,
            risk_level=inspection.risk_level,
            sampled_frames=inspection.sampled_frames,
            positive_frames=inspection.positive_frames,
            review_status=inspection.review_status,
            model_pothole_count=inspection.model_pothole_count,
            manual_added_count=manual_added,
            false_positive_removed_count=false_positive_removed,
        )
        for detection in inspection.detections:
            writer.writerow(
                {
                    "inspection_id": inspection.id,
                    "original_filename": inspection.original_filename,
                    "road_name": inspection.road_name or "",
                    "weather_condition": inspection.weather_condition,
                    "media_type": inspection.media_type,
                    "sampled_frames": inspection.sampled_frames,
                    "positive_frames": inspection.positive_frames,
                    "representative_timestamp_sec": (
                        inspection.representative_timestamp_sec
                    ),
                    "image_width": inspection.image_width,
                    "image_height": inspection.image_height,
                    "pothole_count": inspection.pothole_count,
                    "image_risk_level": inspection.risk_level,
                    "conclusion": conclusion,
                    "model_pothole_count": inspection.model_pothole_count,
                    "manual_added_count": manual_added,
                    "false_positive_removed_count": false_positive_removed,
                    "review_status": inspection.review_status,
                    "review_note": inspection.review_note or "",
                    "model_name": inspection.model_name,
                    "model_version": inspection.model_version,
                    "created_at": inspection.created_at,
                    "detection_id": detection.id,
                    "class_name": detection.class_name,
                    "detection_source": detection.source,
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


def build_road_summary_csv(summaries) -> str:
    buffer = StringIO()
    writer = csv.DictWriter(
        buffer,
        fieldnames=ROAD_SUMMARY_FIELDS,
        extrasaction="ignore",
    )
    writer.writeheader()
    for item in summaries:
        writer.writerow(item.model_dump())
    return buffer.getvalue()
