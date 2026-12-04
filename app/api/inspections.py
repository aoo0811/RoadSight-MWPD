from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.config import AppConfig, load_config
from app.database import get_db
from app.schemas import InspectionResponse, WeatherCondition
from app.services.detector import DetectorProtocol, create_detector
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
    return create_detector(config)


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
