from __future__ import annotations

import json
import shutil
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.config import AppConfig, load_config, resolve_project_path
from app.db_models import Inspection
from app.schemas import (
    BBox,
    DetectionItem,
    InspectionFrameItem,
    InspectionResponse,
    InspectionStatsResponse,
    RoadSummaryItem,
    ReviewStatus,
    RiskLevel,
    WeatherCondition,
)
from app.services.conclusion import build_conclusion, get_correction_counts


def _with_detections():
    return select(Inspection).options(
        selectinload(Inspection.detections)
    )


def _load_inspection_frames(
    inspection: Inspection,
    detections: list[DetectionItem],
) -> list[InspectionFrameItem]:
    frames: list[InspectionFrameItem] = []
    if inspection.frames_json:
        try:
            frames = [
                InspectionFrameItem.model_validate(item)
                for item in json.loads(inspection.frames_json)
            ]
        except (TypeError, ValueError):
            frames = []

    if not frames and inspection.media_type == "video":
        frames = [
            InspectionFrameItem(
                index=0,
                timestamp_sec=inspection.representative_timestamp_sec,
                original_url=f"/uploads/{inspection.stored_filename}",
                annotated_url=(
                    f"/annotated/{inspection.annotated_filename}"
                ),
                pothole_count=inspection.pothole_count,
                risk_level=RiskLevel(inspection.risk_level),
                max_risk_score=max(
                    (item.risk_score for item in detections),
                    default=0,
                ),
                is_representative=True,
            )
        ]

    current_max_score = max(
        (item.risk_score for item in detections),
        default=0,
    )
    result: list[InspectionFrameItem] = []
    for frame in frames:
        if frame.is_representative:
            frame = frame.model_copy(
                update={
                    "original_url": (
                        f"/uploads/{inspection.stored_filename}"
                    ),
                    "annotated_url": (
                        f"/annotated/{inspection.annotated_filename}"
                    ),
                    "pothole_count": inspection.pothole_count,
                    "risk_level": RiskLevel(inspection.risk_level),
                    "max_risk_score": current_max_score,
                }
            )
        result.append(frame)
    return result


def inspection_to_response(
    inspection: Inspection,
) -> InspectionResponse:
    detections = [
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

    manual_added_count, false_positive_removed_count = (
        get_correction_counts(inspection)
    )
    frames = _load_inspection_frames(inspection, detections)
    conclusion = build_conclusion(
        road_name=inspection.road_name,
        media_type=inspection.media_type,
        pothole_count=inspection.pothole_count,
        risk_level=inspection.risk_level,
        sampled_frames=inspection.sampled_frames,
        positive_frames=inspection.positive_frames,
        review_status=inspection.review_status,
        model_pothole_count=inspection.model_pothole_count,
        manual_added_count=manual_added_count,
        false_positive_removed_count=false_positive_removed_count,
    )

    return InspectionResponse(
        id=inspection.id,
        original_filename=inspection.original_filename,
        weather_condition=WeatherCondition(
            inspection.weather_condition
        ),
        image_width=inspection.image_width,
        image_height=inspection.image_height,
        pothole_count=inspection.pothole_count,
        risk_level=RiskLevel(inspection.risk_level),
        review_status=ReviewStatus(inspection.review_status),
        review_note=inspection.review_note,
        original_url=f"/uploads/{inspection.stored_filename}",
        annotated_url=f"/annotated/{inspection.annotated_filename}",
        model_name=inspection.model_name,
        model_version=inspection.model_version,
        created_at=inspection.created_at,
        conclusion=conclusion,
        road_name=inspection.road_name,
        media_type=inspection.media_type,
        sampled_frames=inspection.sampled_frames,
        positive_frames=inspection.positive_frames,
        representative_timestamp_sec=(
            inspection.representative_timestamp_sec
        ),
        model_pothole_count=inspection.model_pothole_count,
        manual_added_count=manual_added_count,
        false_positive_removed_count=false_positive_removed_count,
        detections=detections,
        frames=frames,
    )


def get_inspection(
    inspection_id: str,
    db: Session,
) -> InspectionResponse | None:
    inspection = db.scalar(
        _with_detections().where(Inspection.id == inspection_id)
    )
    return inspection_to_response(inspection) if inspection else None


def list_inspections(
    db: Session,
    weather_condition: WeatherCondition | None = None,
    risk_level: RiskLevel | None = None,
    review_status: ReviewStatus | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[InspectionResponse]:
    statement = _apply_filters(
        _with_detections(),
        weather_condition=weather_condition,
        risk_level=risk_level,
        review_status=review_status,
    )

    statement = (
        statement
        .order_by(Inspection.created_at.desc())
        .offset(offset)
        .limit(limit)
    )

    inspections = db.scalars(statement).all()
    return [
        inspection_to_response(inspection)
        for inspection in inspections
    ]


def _apply_filters(
    statement,
    weather_condition: WeatherCondition | None = None,
    risk_level: RiskLevel | None = None,
    review_status: ReviewStatus | None = None,
):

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

    return statement


def count_inspections(
    db: Session,
    weather_condition: WeatherCondition | None = None,
    risk_level: RiskLevel | None = None,
    review_status: ReviewStatus | None = None,
) -> int:
    statement = _apply_filters(
        select(func.count(Inspection.id)),
        weather_condition=weather_condition,
        risk_level=risk_level,
        review_status=review_status,
    )
    return int(db.scalar(statement) or 0)


def get_inspection_stats(
    db: Session,
) -> InspectionStatsResponse:
    total = int(
        db.scalar(select(func.count(Inspection.id))) or 0
    )
    high_risk = int(
        db.scalar(
            select(func.count(Inspection.id)).where(
                Inspection.risk_level == RiskLevel.HIGH.value,
                Inspection.review_status
                != ReviewStatus.REJECTED.value,
            )
        )
        or 0
    )
    pending_review = int(
        db.scalar(
            select(func.count(Inspection.id)).where(
                Inspection.review_status == ReviewStatus.PENDING.value
            )
        )
        or 0
    )
    pothole_total = int(
        db.scalar(
            select(func.sum(Inspection.pothole_count)).where(
                Inspection.review_status
                != ReviewStatus.REJECTED.value
            )
        )
        or 0
    )

    risk_counts = _group_counts(db, Inspection.risk_level)
    weather_counts = _group_counts(db, Inspection.weather_condition)
    review_counts = _group_counts(db, Inspection.review_status)

    return InspectionStatsResponse(
        total=total,
        high_risk=high_risk,
        pending_review=pending_review,
        pothole_total=pothole_total,
        risk_distribution={
            level.value: risk_counts.get(level.value, 0)
            for level in RiskLevel
        },
        weather_distribution={
            condition.value: weather_counts.get(condition.value, 0)
            for condition in WeatherCondition
        },
        review_distribution={
            status.value: review_counts.get(status.value, 0)
            for status in ReviewStatus
        },
    )


def get_road_summary(
    db: Session,
) -> list[RoadSummaryItem]:
    inspections = db.scalars(
        _with_detections().order_by(Inspection.created_at.desc())
    ).all()
    grouped: dict[str, list[Inspection]] = {}
    for inspection in inspections:
        road_name = (
            (inspection.road_name or "").strip()
            or "Unassigned road / section"
        )
        grouped.setdefault(road_name, []).append(inspection)

    ranking = {
        RiskLevel.NONE: 0,
        RiskLevel.LOW: 1,
        RiskLevel.MEDIUM: 2,
        RiskLevel.HIGH: 3,
    }
    summaries: list[RoadSummaryItem] = []

    for road_name, road_inspections in grouped.items():
        effective = [
            item
            for item in road_inspections
            if item.review_status != ReviewStatus.REJECTED.value
        ]
        pothole_records = [
            item for item in effective if item.pothole_count > 0
        ]
        repair_candidates = [
            item
            for item in pothole_records
            if item.review_status in {
                ReviewStatus.CONFIRMED.value,
                ReviewStatus.CORRECTED.value,
            }
        ]
        pending_records = [
            item
            for item in pothole_records
            if item.review_status == ReviewStatus.PENDING.value
        ]
        highest_risk = max(
            (
                RiskLevel(item.risk_level)
                for item in effective
            ),
            key=ranking.__getitem__,
            default=RiskLevel.NONE,
        )
        manual_added = sum(
            get_correction_counts(inspection)[0]
            for inspection in effective
        )
        removed_false_positives = sum(
            get_correction_counts(inspection)[1]
            for inspection in effective
        )

        if repair_candidates:
            recommendation = "Recommended for repair candidate list"
        elif pending_records:
            recommendation = "Suspected findings; awaiting manual review"
        else:
            recommendation = "No potholes requiring repair found"

        summaries.append(
            RoadSummaryItem(
                road_name=road_name,
                total_records=len(road_inspections),
                pothole_records=len(pothole_records),
                repair_candidate_records=len(repair_candidates),
                pending_records=len(pending_records),
                final_pothole_total=sum(
                    item.pothole_count for item in effective
                ),
                model_pothole_total=sum(
                    int(item.model_pothole_count or 0)
                    for item in road_inspections
                    if item.review_status
                    != ReviewStatus.REJECTED.value
                ),
                manual_added_total=manual_added,
                false_positive_removed_total=removed_false_positives,
                highest_risk=highest_risk,
                recommendation=recommendation,
            )
        )

    summaries.sort(
        key=lambda item: (
            item.repair_candidate_records,
            ranking[item.highest_risk],
            item.pending_records,
        ),
        reverse=True,
    )
    return summaries


def _group_counts(db: Session, column) -> dict[str, int]:
    rows = db.execute(
        select(column, func.count(Inspection.id)).group_by(column)
    ).all()
    return {
        str(value): int(count)
        for value, count in rows
    }


def review_inspection(
    inspection_id: str,
    status: ReviewStatus,
    note: str | None,
    db: Session,
) -> InspectionResponse | None:
    inspection = db.scalar(
        _with_detections().where(Inspection.id == inspection_id)
    )
    if inspection is None:
        return None

    inspection.review_status = status.value
    if note is not None:
        inspection.review_note = note

    db.commit()
    db.refresh(inspection)
    return inspection_to_response(inspection)


def _safe_unlink(path: Path, base_directory: Path) -> None:
    resolved_path = path.resolve()
    resolved_base = base_directory.resolve()

    if not resolved_path.is_relative_to(resolved_base):
        raise ValueError(f"Refusing to delete a file outside storage: {resolved_path}")

    resolved_path.unlink(missing_ok=True)


def _safe_remove_tree(path: Path, base_directory: Path) -> None:
    resolved_path = path.resolve()
    resolved_base = base_directory.resolve()

    if (
        resolved_path == resolved_base
        or not resolved_path.is_relative_to(resolved_base)
    ):
        raise ValueError(f"Refusing to delete a directory outside storage: {resolved_path}")

    if resolved_path.is_dir():
        shutil.rmtree(resolved_path)


def delete_inspection(
    inspection_id: str,
    db: Session,
    config: AppConfig | None = None,
) -> bool:
    active_config = config or load_config()
    inspection = db.scalar(
        _with_detections().where(Inspection.id == inspection_id)
    )
    if inspection is None:
        return False

    upload_base = resolve_project_path(
        active_config.storage.upload_dir
    )
    annotated_base = resolve_project_path(
        active_config.storage.annotated_dir
    )
    upload_path = upload_base / inspection.stored_filename
    annotated_path = annotated_base / inspection.annotated_filename
    upload_frames_path = upload_base / "frames" / inspection.id
    annotated_frames_path = annotated_base / "frames" / inspection.id

    db.delete(inspection)
    db.commit()

    _safe_unlink(
        upload_path,
        upload_base,
    )
    _safe_unlink(
        annotated_path,
        annotated_base,
    )
    _safe_remove_tree(upload_frames_path, upload_base)
    _safe_remove_tree(annotated_frames_path, annotated_base)
    return True
