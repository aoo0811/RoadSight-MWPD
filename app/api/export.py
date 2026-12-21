from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas import ReviewStatus, RiskLevel, WeatherCondition
from app.services.csv_export import (
    build_csv_content,
    build_road_summary_csv,
    get_export_inspections,
)
from app.services.inspection_query import get_road_summary

router = APIRouter(
    prefix="/api/v1",
    tags=["export"],
)


@router.get("/export.csv")
def export_inspections_csv(
    weather_condition: WeatherCondition | None = Query(default=None),
    risk_level: RiskLevel | None = Query(default=None),
    review_status: ReviewStatus | None = Query(default=None),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    inspections = get_export_inspections(
        db=db,
        weather_condition=weather_condition,
        risk_level=risk_level,
        review_status=review_status,
    )

    csv_content = build_csv_content(inspections)
    content = "\ufeff" + csv_content

    return StreamingResponse(
        iter([content]),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": (
                'attachment; filename="mwpd_inspections.csv"'
            )
        },
    )


@router.get("/export/road-summary.csv")
def export_road_summary_csv(
    db: Session = Depends(get_db),
) -> StreamingResponse:
    summaries = get_road_summary(db)
    content = "\ufeff" + build_road_summary_csv(summaries)
    return StreamingResponse(
        iter([content]),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": (
                'attachment; filename="mwpd_road_summary.csv"'
            )
        },
    )
