from functools import lru_cache
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class ProjectConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    version: str


class StorageConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    root_dir: Path
    upload_dir: Path
    annotated_dir: Path


class DatabaseConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: str


class UploadConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_size_mb: int = Field(gt=0)
    allowed_extensions: list[str]

    @field_validator("allowed_extensions")
    @classmethod
    def normalize_extensions(cls, values: list[str]) -> list[str]:
        return [value.lower() for value in values]


class VideoConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_size_mb: int = Field(default=100, gt=0)
    allowed_extensions: list[str]
    sample_fps: float = Field(default=1.0, gt=0, le=10)
    max_frames: int = Field(default=12, ge=1, le=120)

    @field_validator("allowed_extensions")
    @classmethod
    def normalize_extensions(cls, values: list[str]) -> list[str]:
        return [value.lower() for value in values]


class DetectorConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: Literal["mock", "yolo"]
    weights: Path
    class_names: list[str] = Field(default_factory=lambda: ["pothole"])
    confidence_threshold: float = Field(ge=0, le=1)
    nms_iou: float = Field(ge=0, le=1)
    input_size: int = Field(default=640, ge=320, le=2048)
    min_box_px: int = Field(default=24, ge=1)

    @field_validator("class_names")
    @classmethod
    def validate_class_names(cls, values: list[str]) -> list[str]:
        if values != ["pothole"]:
            raise ValueError("The supported class must be ['pothole']")
        return values


class RiskConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    area_reference: float = Field(gt=0, le=1)
    area_weight: int = Field(gt=0)
    confidence_weight: int = Field(gt=0)
    low_max: int = Field(ge=0, le=100)
    medium_max: int = Field(ge=0, le=100)

    @field_validator("medium_max")
    @classmethod
    def validate_thresholds(cls, value: int, info):
        low_max = info.data.get("low_max")
        if low_max is not None and value <= low_max:
            raise ValueError("medium_max must be greater than low_max")
        return value


class AppConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project: ProjectConfig
    storage: StorageConfig
    database: DatabaseConfig
    upload: UploadConfig
    video: VideoConfig
    detector: DetectorConfig
    risk: RiskConfig


def resolve_project_path(path: Path) -> Path:
    if path.is_absolute():
        return path
    return (PROJECT_ROOT / path).resolve()


@lru_cache(maxsize=1)
def load_config(config_path: str | Path = PROJECT_ROOT / "config.yaml") -> AppConfig:
    path = Path(config_path)
    if not path.is_absolute():
        path = PROJECT_ROOT / path

    with path.open("r", encoding="utf-8") as file:
        raw_config = yaml.safe_load(file)

    return AppConfig.model_validate(raw_config)


def ensure_project_directories(config: AppConfig) -> None:
    directories = (
        resolve_project_path(config.storage.root_dir),
        resolve_project_path(config.storage.upload_dir),
        resolve_project_path(config.storage.annotated_dir),
    )
    for directory in directories:
        directory.mkdir(parents=True, exist_ok=True)
