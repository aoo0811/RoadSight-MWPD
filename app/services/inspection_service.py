from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO
from uuid import uuid4

from sqlalchemy.orm import Session

from app.config import AppConfig, load_config
from app.db_models import Detection, Inspection
from app.schemas import (
    DetectionItem,
    InspectionFrameItem,
    InspectionResponse,
    RiskLevel,
    WeatherCondition,
)
from app.services.annotator import draw_detections
from app.services.conclusion import build_conclusion
from app.services.detector import (
    DetectorOutput,
    DetectorProtocol,
    create_detector,
)
from app.services.risk import RiskScorer
from app.storage import (
    build_annotated_path,
    build_frame_storage_paths,
    store_uploaded_image,
)


@dataclass(slots=True)
class PrecomputedFrame:
    image_bytes: bytes
    image_width: int
    image_height: int
    timestamp_sec: float
    outputs: list[DetectorOutput]
    is_representative: bool = False


def _unlink_quietly(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass


def _score_outputs(
    detector_outputs: list[DetectorOutput],
    risk_scorer: RiskScorer,
) -> list[DetectionItem]:
    items: list[DetectionItem] = []
    for detector_output in detector_outputs:
        assessment = risk_scorer.score_detection(
            confidence=detector_output.confidence,
            bbox=detector_output.bbox,
        )
        items.append(
            DetectionItem(
                id=uuid4().hex,
                class_name="pothole",
                confidence=detector_output.confidence,
                bbox=detector_output.bbox,
                area_ratio=assessment.area_ratio,
                risk_score=assessment.risk_score,
                risk_level=assessment.risk_level,
                source="model",
            )
        )
    return items


def _cleanup_frame_directories(frame_paths: list[Path]) -> None:
    seen: set[Path] = set()
    for path in frame_paths:
        parent = path.parent
        if parent in seen:
            continue
        seen.add(parent)
        try:
            parent.rmdir()
        except OSError:
            pass


def process_inspection(
    source: BinaryIO,
    original_filename: str,
    weather_condition: WeatherCondition,
    db: Session,
    config: AppConfig | None = None,
    detector: DetectorProtocol | None = None,
    precomputed_outputs: list[DetectorOutput] | None = None,
    media_type: str = "image",
    road_name: str | None = None,
    sampled_frames: int = 1,
    positive_frames: int | None = None,
    representative_timestamp_sec: float = 0.0,
    storage_filename: str | None = None,
    precomputed_frames: list[PrecomputedFrame] | None = None,
) -> InspectionResponse:
    active_config = config or load_config()
    active_detector = detector or create_detector(active_config)
    risk_scorer = RiskScorer(active_config)
    display_filename = Path(original_filename).name

    inspection_id = uuid4().hex
    stored_image = store_uploaded_image(
        source=source,
        original_filename=storage_filename or original_filename,
        inspection_id=inspection_id,
        config=active_config,
    )

    detector_outputs = (
        list(precomputed_outputs)
        if precomputed_outputs is not None
        else active_detector.predict(stored_image.path)
    )

    detection_items = _score_outputs(detector_outputs, risk_scorer)
    db_detections = [
        Detection(
            id=detection_item.id,
            class_name=detection_item.class_name,
            source="model",
            confidence=detection_item.confidence,
            x1=detection_item.bbox.x1,
            y1=detection_item.bbox.y1,
            x2=detection_item.bbox.x2,
            y2=detection_item.bbox.y2,
            area_ratio=detection_item.area_ratio,
            risk_score=detection_item.risk_score,
            risk_level=detection_item.risk_level.value,
        )
        for detection_item in detection_items
    ]

    overall_risk = risk_scorer.overall_level(
        [item.risk_level for item in detection_items]
    )
    if positive_frames is None:
        positive_frames = 1 if detection_items else 0

    annotated_path = build_annotated_path(
        inspection_id=inspection_id,
        config=active_config,
    )

    model_name = (
        "mock"
        if active_config.detector.mode == "mock"
        else Path(active_config.detector.weights).stem
    )
    frames_meta: list[dict[str, object]] = []
    frame_paths: list[Path] = []

    try:
        draw_detections(
            image_path=stored_image.path,
            output_path=annotated_path,
            detections=detection_items,
        )

        if precomputed_frames:
            representative_indexes = [
                index
                for index, frame in enumerate(precomputed_frames)
                if frame.is_representative
            ]
            if len(representative_indexes) != 1:
                raise ValueError(
                    "Sampled video frames must contain exactly one "
                    "representative frame"
                )

            sampled_frames = len(precomputed_frames)
            for frame_index, frame in enumerate(precomputed_frames):
                if frame.is_representative:
                    frame_items = detection_items
                    frame_risk = overall_risk
                    frame_original_url = (
                        f"/uploads/{stored_image.path.name}"
                    )
                    frame_annotated_url = (
                        f"/annotated/{annotated_path.name}"
                    )
                else:
                    frame_items = _score_outputs(
                        frame.outputs,
                        risk_scorer,
                    )
                    frame_risk = risk_scorer.overall_level(
                        [item.risk_level for item in frame_items]
                    )
                    upload_frame_path, annotated_frame_path = (
                        build_frame_storage_paths(
                            inspection_id,
                            frame_index + 1,
                            active_config,
                        )
                    )
                    upload_frame_path.parent.mkdir(
                        parents=True,
                        exist_ok=True,
                    )
                    frame_paths.extend(
                        [upload_frame_path, annotated_frame_path]
                    )
                    upload_frame_path.write_bytes(frame.image_bytes)
                    draw_detections(
                        image_path=upload_frame_path,
                        output_path=annotated_frame_path,
                        detections=frame_items,
                    )
                    frame_original_url = (
                        f"/uploads/frames/{inspection_id}/"
                        f"{upload_frame_path.name}"
                    )
                    frame_annotated_url = (
                        f"/annotated/frames/{inspection_id}/"
                        f"{annotated_frame_path.name}"
                    )

                frames_meta.append(
                    {
                        "index": frame_index,
                        "timestamp_sec": frame.timestamp_sec,
                        "original_url": frame_original_url,
                        "annotated_url": frame_annotated_url,
                        "pothole_count": len(frame_items),
                        "risk_level": frame_risk.value,
                        "max_risk_score": max(
                            (
                                item.risk_score
                                for item in frame_items
                            ),
                            default=0,
                        ),
                        "is_representative": (
                            frame.is_representative
                        ),
                    }
                )

        inspection = Inspection(
            id=inspection_id,
            original_filename=display_filename,
            stored_filename=stored_image.path.name,
            annotated_filename=annotated_path.name,
            image_width=stored_image.width,
            image_height=stored_image.height,
            weather_condition=weather_condition.value,
            road_name=(road_name or "").strip() or None,
            media_type=media_type,
            sampled_frames=sampled_frames,
            positive_frames=positive_frames,
            representative_timestamp_sec=representative_timestamp_sec,
            frames_json=(
                json.dumps(
                    frames_meta,
                    ensure_ascii=False,
                    separators=(",", ":"),
                )
                if frames_meta
                else None
            ),
            pothole_count=len(detection_items),
            model_pothole_count=len(detection_items),
            risk_level=overall_risk.value,
            review_status="pending",
            review_note=None,
            model_name=model_name,
            model_version=active_config.project.version,
        )
        inspection.detections.extend(db_detections)
        db.add(inspection)
        db.commit()
    except Exception:
        db.rollback()
        _unlink_quietly(stored_image.path)
        _unlink_quietly(annotated_path)
        for frame_path in frame_paths:
            _unlink_quietly(frame_path)
        _cleanup_frame_directories(frame_paths)
        raise

    db.refresh(inspection)

    conclusion = build_conclusion(
        road_name=inspection.road_name,
        media_type=inspection.media_type,
        pothole_count=inspection.pothole_count,
        risk_level=inspection.risk_level,
        sampled_frames=inspection.sampled_frames,
        positive_frames=inspection.positive_frames,
        review_status=inspection.review_status,
        model_pothole_count=inspection.model_pothole_count,
        manual_added_count=0,
        false_positive_removed_count=0,
    )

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
        conclusion=conclusion,
        road_name=inspection.road_name,
        media_type=inspection.media_type,
        sampled_frames=inspection.sampled_frames,
        positive_frames=inspection.positive_frames,
        representative_timestamp_sec=(
            inspection.representative_timestamp_sec
        ),
        model_pothole_count=inspection.model_pothole_count,
        manual_added_count=0,
        false_positive_removed_count=0,
        detections=detection_items,
        frames=[
            InspectionFrameItem.model_validate(item)
            for item in frames_meta
        ],
    )
