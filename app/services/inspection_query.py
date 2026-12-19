from __future__ import annotations

from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.config import AppConfig, load_config, resolve_project_path
from app.db_models import Inspection
from app.schemas import (
    BBox,
    DetectionItem,
    InspectionResponse,
    InspectionStatsResponse,
    ReviewStatus,
    RiskLevel,
    WeatherCondition,
)


def _with_detections():
    return select(Inspection).options(
        selectinload(Inspection.detections)
    )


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
        )
        for item in inspection.detections
    ]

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
        detections=detections,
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
                Inspection.risk_level == RiskLevel.HIGH.value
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
        db.scalar(select(func.sum(Inspection.pothole_count))) or 0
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
        raise ValueError(f"拒绝删除目录外文件：{resolved_path}")

    resolved_path.unlink(missing_ok=True)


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

    upload_path = (
        resolve_project_path(active_config.storage.upload_dir)
        / inspection.stored_filename
    )
    annotated_path = (
        resolve_project_path(active_config.storage.annotated_dir)
        / inspection.annotated_filename
    )

    db.delete(inspection)
    db.commit()

    _safe_unlink(
        upload_path,
        resolve_project_path(active_config.storage.upload_dir),
    )
    _safe_unlink(
        annotated_path,
        resolve_project_path(active_config.storage.annotated_dir),
    )
    return True
