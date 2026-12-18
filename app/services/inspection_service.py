from __future__ import annotations

from pathlib import Path
from typing import BinaryIO
from uuid import uuid4

from sqlalchemy.orm import Session

from app.config import AppConfig, load_config
from app.db_models import Detection, Inspection
from app.schemas import (
    DetectionItem,
    InspectionResponse,
    RiskLevel,
    WeatherCondition,
)
from app.services.annotator import draw_detections
from app.services.detector import DetectorProtocol, create_detector
from app.services.risk import RiskScorer
from app.storage import build_annotated_path, store_uploaded_image


def _unlink_quietly(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass


def process_inspection(
    source: BinaryIO,
    original_filename: str,
    weather_condition: WeatherCondition,
    db: Session,
    config: AppConfig | None = None,
    detector: DetectorProtocol | None = None,
) -> InspectionResponse:
    active_config = config or load_config()
    active_detector = detector or create_detector(active_config)
    risk_scorer = RiskScorer(active_config)

    inspection_id = uuid4().hex
    stored_image = store_uploaded_image(
        source=source,
        original_filename=original_filename,
        inspection_id=inspection_id,
        config=active_config,
    )

    detector_outputs = active_detector.predict(stored_image.path)

    detection_items: list[DetectionItem] = []
    db_detections: list[Detection] = []

    for detector_output in detector_outputs:
        assessment = risk_scorer.score_detection(
            confidence=detector_output.confidence,
            bbox=detector_output.bbox,
        )

        detection_item = DetectionItem(
            id=uuid4().hex,
            class_name="pothole",
            confidence=detector_output.confidence,
            bbox=detector_output.bbox,
            area_ratio=assessment.area_ratio,
            risk_score=assessment.risk_score,
            risk_level=assessment.risk_level,
        )
        detection_items.append(detection_item)

        db_detections.append(
            Detection(
                id=detection_item.id,
                class_name=detection_item.class_name,
                confidence=detection_item.confidence,
                x1=detection_item.bbox.x1,
                y1=detection_item.bbox.y1,
                x2=detection_item.bbox.x2,
                y2=detection_item.bbox.y2,
                area_ratio=detection_item.area_ratio,
                risk_score=detection_item.risk_score,
                risk_level=detection_item.risk_level.value,
            )
        )

    overall_risk = risk_scorer.overall_level(
        [item.risk_level for item in detection_items]
    )

    annotated_path = build_annotated_path(
        inspection_id=inspection_id,
        config=active_config,
    )
    draw_detections(
        image_path=stored_image.path,
        output_path=annotated_path,
        detections=detection_items,
    )

    model_name = (
        "mock"
        if active_config.detector.mode == "mock"
        else Path(active_config.detector.weights).stem
    )

    inspection = Inspection(
        id=inspection_id,
        original_filename=stored_image.original_filename,
        stored_filename=stored_image.path.name,
        annotated_filename=annotated_path.name,
        image_width=stored_image.width,
        image_height=stored_image.height,
        weather_condition=weather_condition.value,
        pothole_count=len(detection_items),
        risk_level=overall_risk.value,
        review_status="pending",
        review_note=None,
        model_name=model_name,
        model_version=active_config.project.version,
    )
    inspection.detections.extend(db_detections)

    try:
        db.add(inspection)
        db.commit()
    except Exception:
        db.rollback()
        _unlink_quietly(stored_image.path)
        _unlink_quietly(annotated_path)
        raise

    db.refresh(inspection)

    return InspectionResponse(
        id=inspection.id,
        original_filename=inspection.original_filename,
        weather_condition=WeatherCondition(inspection.weather_condition),
        image_width=inspection.image_width,
        image_height=inspection.image_height,
        pothole_count=inspection.pothole_count,
        risk_level=RiskLevel(inspection.risk_level),
        review_status=inspection.review_status,
        review_note=inspection.review_note,
        original_url=f"/uploads/{inspection.stored_filename}",
        annotated_url=f"/annotated/{inspection.annotated_filename}",
        model_name=inspection.model_name,
        model_version=inspection.model_version,
        created_at=inspection.created_at,
        detections=detection_items,
    )
