from __future__ import annotations

from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.config import AppConfig, load_config, resolve_project_path
from app.db_models import Detection, Inspection
from app.schemas import (
    BBox,
    DetectionItem,
    InspectionResponse,
    ReviewStatus,
    RiskLevel,
)
from app.services.annotator import draw_detections
from app.services.inspection_query import inspection_to_response
from app.services.risk import RiskScorer
from app.storage import build_annotated_path


def _get_inspection_entity(
    inspection_id: str,
    db: Session,
) -> Inspection | None:
    return db.scalar(
        select(Inspection)
        .options(selectinload(Inspection.detections))
        .where(Inspection.id == inspection_id)
    )


def _detection_items(inspection: Inspection) -> list[DetectionItem]:
    return [
        DetectionItem(
            id=item.id,
            class_name="pothole",
            confidence=item.confidence,
            bbox=BBox(
                x1=item.x1,
                y1=item.y1,
                x2=item.x2,
                y2=item.y2,
            ),
            area_ratio=item.area_ratio,
            risk_score=item.risk_score,
            risk_level=RiskLevel(item.risk_level),
            source=item.source,
        )
        for item in inspection.detections
    ]


def _redraw_and_refresh(
    inspection: Inspection,
    db: Session,
    config: AppConfig,
) -> InspectionResponse:
    inspection.pothole_count = len(inspection.detections)
    overall = RiskScorer(config).overall_level(
        [RiskLevel(item.risk_level) for item in inspection.detections]
    )
    inspection.risk_level = overall.value
    inspection.review_status = ReviewStatus.CORRECTED.value

    upload_path = (
        resolve_project_path(config.storage.upload_dir)
        / inspection.stored_filename
    )
    annotated_path = build_annotated_path(inspection.id, config)
    draw_detections(
        upload_path,
        annotated_path,
        _detection_items(inspection),
    )
    db.commit()
    db.refresh(inspection)
    return inspection_to_response(inspection)


def add_manual_detection(
    inspection_id: str,
    bbox: BBox,
    db: Session,
    config: AppConfig | None = None,
) -> InspectionResponse | None:
    active_config = config or load_config()
    inspection = _get_inspection_entity(inspection_id, db)
    if inspection is None:
        return None

    confidence = 1.0
    assessment = RiskScorer(active_config).score_detection(
        confidence,
        bbox,
    )
    detection = Detection(
        id=uuid4().hex,
        class_name="pothole",
        source="manual",
        confidence=confidence,
        x1=bbox.x1,
        y1=bbox.y1,
        x2=bbox.x2,
        y2=bbox.y2,
        area_ratio=assessment.area_ratio,
        risk_score=assessment.risk_score,
        risk_level=assessment.risk_level.value,
    )
    inspection.detections.append(detection)

    try:
        return _redraw_and_refresh(inspection, db, active_config)
    except Exception:
        db.rollback()
        raise


def delete_detection(
    inspection_id: str,
    detection_id: str,
    db: Session,
    config: AppConfig | None = None,
) -> InspectionResponse | None:
    active_config = config or load_config()
    inspection = _get_inspection_entity(inspection_id, db)
    if inspection is None:
        return None

    detection = next(
        (
            item
            for item in inspection.detections
            if item.id == detection_id
        ),
        None,
    )
    if detection is None:
        return None

    inspection.detections.remove(detection)
    try:
        return _redraw_and_refresh(inspection, db, active_config)
    except Exception:
        db.rollback()
        raise
