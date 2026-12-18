from __future__ import annotations

import hashlib
from pathlib import Path

from fastapi import APIRouter, Depends

from app.config import AppConfig, load_config, resolve_project_path
from app.schemas import ModelStatusResponse
from app.services.detector import create_detector

router = APIRouter(
    prefix="/api/v1/model",
    tags=["model"],
)


def get_model_config() -> AppConfig:
    return load_config()


def calculate_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return f"sha256:{digest.hexdigest()}"


@router.get(
    "/status",
    response_model=ModelStatusResponse,
)
def get_model_status(
    config: AppConfig = Depends(get_model_config),
) -> ModelStatusResponse:
    detector_config = config.detector

    if detector_config.mode == "mock":
        return ModelStatusResponse(
            available=True,
            model_path="mock",
            class_names=detector_config.class_names,
            input_size=detector_config.input_size,
            model_hash=None,
        )

    weights_path = resolve_project_path(detector_config.weights)

    if not weights_path.exists():
        return ModelStatusResponse(
            available=False,
            model_path=str(weights_path),
            class_names=detector_config.class_names,
            input_size=detector_config.input_size,
            model_hash=None,
        )

    try:
        detector = create_detector(config)
    except (FileNotFoundError, ImportError, ValueError):
        return ModelStatusResponse(
            available=False,
            model_path=str(weights_path),
            class_names=detector_config.class_names,
            input_size=detector_config.input_size,
            model_hash=calculate_sha256(weights_path),
        )

    actual_names = [
        name
        for _, name in sorted(detector.class_names.items())
    ]

    return ModelStatusResponse(
        available=True,
        model_path=str(weights_path),
        class_names=actual_names,
        input_size=detector_config.input_size,
        model_hash=calculate_sha256(weights_path),
    )
