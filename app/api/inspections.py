from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Response,
    UploadFile,
)
from sqlalchemy.orm import Session

from app.config import AppConfig, load_config
from app.database import get_db
from app.schemas import (
    InspectionResponse,
    InspectionStatsResponse,
    ReviewRequest,
    ReviewStatus,
    RiskLevel,
    WeatherCondition,
)
from app.services.detector import DetectorProtocol, create_detector
from app.services.inspection_query import (
    count_inspections,
    delete_inspection,
    get_inspection,
    get_inspection_stats,
    list_inspections,
    review_inspection,
)
from app.services.inspection_service import process_inspection
from app.storage import ImageValidationError

router = APIRouter(
    prefix="/api/v1/inspections",
    tags=["inspections"],
)


def get_app_config() -> AppConfig:
    return load_config()


def get_detection_backend(
    config: AppConfig = Depends(get_app_config),
) -> DetectorProtocol:
    try:
        return create_detector(config)
    except (FileNotFoundError, ImportError, ValueError) as exc:
        raise HTTPException(
            status_code=503,
            detail=str(exc),
        ) from exc

@router.post(
    "",
    response_model=InspectionResponse,
    status_code=201,
)
def create_inspection(
    image: UploadFile = File(...),
    weather_condition: WeatherCondition = Form(
        default=WeatherCondition.UNKNOWN
    ),
    db: Session = Depends(get_db),
    config: AppConfig = Depends(get_app_config),
    detector: DetectorProtocol = Depends(get_detection_backend),
) -> InspectionResponse:
    try:
        return process_inspection(
            source=image.file,
            original_filename=image.filename or "upload.jpg",
            weather_condition=weather_condition,
            db=db,
            config=config,
            detector=detector,
        )
    except ImageValidationError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc
    except NotImplementedError as exc:
        raise HTTPException(
            status_code=503,
            detail=str(exc),
        ) from exc


@router.get(
    "",
    response_model=list[InspectionResponse],
)
def get_inspection_list(
    response: Response,
    weather_condition: WeatherCondition | None = Query(default=None),
    risk_level: RiskLevel | None = Query(default=None),
    review_status: ReviewStatus | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[InspectionResponse]:
    total = count_inspections(
        db=db,
        weather_condition=weather_condition,
        risk_level=risk_level,
        review_status=review_status,
    )
    response.headers["X-Total-Count"] = str(total)

    return list_inspections(
        db=db,
        weather_condition=weather_condition,
        risk_level=risk_level,
        review_status=review_status,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/stats",
    response_model=InspectionStatsResponse,
)
def get_inspection_statistics(
    db: Session = Depends(get_db),
) -> InspectionStatsResponse:
    return get_inspection_stats(db)


@router.get(
    "/{inspection_id}",
    response_model=InspectionResponse,
)
def get_inspection_detail(
    inspection_id: str,
    db: Session = Depends(get_db),
) -> InspectionResponse:
    result = get_inspection(inspection_id, db)
    if result is None:
        raise HTTPException(
            status_code=404,
            detail="检测记录不存在",
        )
    return result


@router.patch(
    "/{inspection_id}/review",
    response_model=InspectionResponse,
)
def update_inspection_review(
    inspection_id: str,
    payload: ReviewRequest,
    db: Session = Depends(get_db),
) -> InspectionResponse:
    result = review_inspection(
        inspection_id=inspection_id,
        status=payload.review_status,
        note=payload.review_note,
        db=db,
    )
    if result is None:
        raise HTTPException(
            status_code=404,
            detail="检测记录不存在",
        )
    return result


@router.delete(
    "/{inspection_id}",
    status_code=204,
)
def remove_inspection(
    inspection_id: str,
    db: Session = Depends(get_db),
    config: AppConfig = Depends(get_app_config),
) -> Response:
    deleted = delete_inspection(
        inspection_id=inspection_id,
        db=db,
        config=config,
    )
    if not deleted:
        raise HTTPException(
            status_code=404,
            detail="检测记录不存在",
        )
    return Response(status_code=204)
