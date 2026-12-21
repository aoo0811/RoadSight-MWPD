from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ApiModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class WeatherCondition(StrEnum):
    UNKNOWN = "unknown"
    DAY = "day"
    TWILIGHT = "twilight"
    NIGHT = "night"
    RAIN = "rain"


class ReviewStatus(StrEnum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    CORRECTED = "corrected"
    REJECTED = "rejected"


class RiskLevel(StrEnum):
    NONE = "none"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class HealthResponse(ApiModel):
    status: Literal["ok"]


class BBox(ApiModel):
    x1: float = Field(ge=0, le=1)
    y1: float = Field(ge=0, le=1)
    x2: float = Field(ge=0, le=1)
    y2: float = Field(ge=0, le=1)

    @model_validator(mode="after")
    def validate_coordinates(self) -> BBox:
        if self.x2 <= self.x1:
            raise ValueError("x2 must be greater than x1")
        if self.y2 <= self.y1:
            raise ValueError("y2 must be greater than y1")
        return self

    @property
    def area_ratio(self) -> float:
        return (self.x2 - self.x1) * (self.y2 - self.y1)


class DetectionItem(ApiModel):
    id: str
    class_name: Literal["pothole"] = "pothole"
    confidence: float = Field(ge=0, le=1)
    bbox: BBox
    area_ratio: float = Field(ge=0, le=1)
    risk_score: int = Field(ge=0, le=100)
    risk_level: RiskLevel
    source: Literal["model", "manual"] = "model"


class InspectionFrameItem(ApiModel):
    index: int = Field(ge=0)
    timestamp_sec: float = Field(ge=0)
    original_url: str
    annotated_url: str
    pothole_count: int = Field(ge=0)
    risk_level: RiskLevel
    max_risk_score: int = Field(default=0, ge=0, le=100)
    is_representative: bool = False


class InspectionResponse(ApiModel):
    id: str
    original_filename: str
    weather_condition: WeatherCondition
    image_width: int = Field(gt=0)
    image_height: int = Field(gt=0)
    pothole_count: int = Field(ge=0)
    risk_level: RiskLevel
    review_status: ReviewStatus
    review_note: str | None = None
    original_url: str
    annotated_url: str
    model_name: str
    model_version: str
    created_at: str
    conclusion: str
    road_name: str | None = None
    media_type: Literal["image", "video"] = "image"
    sampled_frames: int = 1
    positive_frames: int = 0
    representative_timestamp_sec: float = 0.0
    model_pothole_count: int = 0
    manual_added_count: int = 0
    false_positive_removed_count: int = 0
    detections: list[DetectionItem] = Field(default_factory=list)
    frames: list[InspectionFrameItem] = Field(default_factory=list)


class InspectionStatsResponse(ApiModel):
    total: int = Field(ge=0)
    high_risk: int = Field(ge=0)
    pending_review: int = Field(ge=0)
    pothole_total: int = Field(ge=0)
    risk_distribution: dict[str, int] = Field(default_factory=dict)
    weather_distribution: dict[str, int] = Field(default_factory=dict)
    review_distribution: dict[str, int] = Field(default_factory=dict)


class ReviewRequest(ApiModel):
    review_status: ReviewStatus
    review_note: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def reject_pending_as_action(self) -> ReviewRequest:
        if self.review_status in {
            ReviewStatus.PENDING,
            ReviewStatus.CORRECTED,
        }:
            raise ValueError("Review status must be confirmed or rejected")
        return self


class ManualDetectionRequest(ApiModel):
    bbox: BBox


class RoadSummaryItem(ApiModel):
    road_name: str
    total_records: int = Field(ge=0)
    pothole_records: int = Field(ge=0)
    repair_candidate_records: int = Field(ge=0)
    pending_records: int = Field(ge=0)
    final_pothole_total: int = Field(ge=0)
    model_pothole_total: int = Field(ge=0)
    manual_added_total: int = Field(ge=0)
    false_positive_removed_total: int = Field(ge=0)
    highest_risk: RiskLevel
    recommendation: str


class ModelStatusResponse(ApiModel):
    available: bool
    model_path: str
    class_names: list[str] = Field(default_factory=list)
    input_size: int | None = None
    model_hash: str | None = None


class ErrorResponse(ApiModel):
    detail: str
