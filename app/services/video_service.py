from __future__ import annotations

import tempfile
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import BinaryIO

import cv2
from sqlalchemy.orm import Session

from app.config import AppConfig, load_config
from app.schemas import InspectionResponse, WeatherCondition
from app.services.detector import DetectorOutput, DetectorProtocol, create_detector
from app.services.inspection_service import (
    PrecomputedFrame,
    process_inspection,
)
from app.services.risk import RiskScorer

READ_CHUNK_SIZE = 1024 * 1024


class VideoValidationError(ValueError):
    pass


@dataclass(slots=True)
class SampledFrame:
    image_bytes: bytes
    image_width: int
    image_height: int
    timestamp_sec: float
    outputs: list[DetectorOutput]
    max_risk_score: int
    max_confidence: float


def _store_temporary_video(
    source: BinaryIO,
    original_filename: str,
    config: AppConfig,
) -> tuple[Path, str]:
    safe_name = Path(original_filename).name
    extension = Path(safe_name).suffix.lower()
    video_config = config.video

    if extension not in video_config.allowed_extensions:
        allowed = ", ".join(video_config.allowed_extensions)
        raise VideoValidationError(
            f"Unsupported video format: {extension or 'no extension'}; "
            f"allowed: {allowed}"
        )

    max_bytes = video_config.max_size_mb * 1024 * 1024
    total_bytes = 0
    temp_file = tempfile.NamedTemporaryFile(
        prefix="mwpd-video-",
        suffix=extension,
        delete=False,
    )
    path = Path(temp_file.name)

    try:
        while True:
            chunk = source.read(READ_CHUNK_SIZE)
            if not chunk:
                break
            total_bytes += len(chunk)
            if total_bytes > max_bytes:
                raise VideoValidationError(
                    f"Video exceeds the {video_config.max_size_mb} MB limit"
                )
            temp_file.write(chunk)
        if total_bytes == 0:
            raise VideoValidationError("Uploaded video is empty")
    except Exception:
        temp_file.close()
        path.unlink(missing_ok=True)
        raise
    else:
        temp_file.close()

    return path, safe_name


def _encode_frame(image) -> bytes:
    success, encoded = cv2.imencode(
        ".jpg",
        image,
        [int(cv2.IMWRITE_JPEG_QUALITY), 95],
    )
    if not success:
        raise VideoValidationError("Unable to encode a sampled video frame")
    return encoded.tobytes()


def _analyze_video(
    video_path: Path,
    config: AppConfig,
    detector: DetectorProtocol,
) -> tuple[list[SampledFrame], int, int]:
    capture = cv2.VideoCapture(str(video_path))
    if not capture.isOpened():
        capture.release()
        raise VideoValidationError(
            "Unable to read the video. The file may be corrupted or use "
            "an unsupported codec."
        )

    source_fps = capture.get(cv2.CAP_PROP_FPS)
    if not source_fps or source_fps <= 0:
        source_fps = 25.0

    frame_interval = max(
        1,
        round(source_fps / config.video.sample_fps),
    )
    risk_scorer = RiskScorer(config)
    samples: list[SampledFrame] = []
    positive_frames = 0
    frame_number = 0
    best_index: int | None = None

    with tempfile.TemporaryDirectory(prefix="mwpd-frames-") as temp_dir:
        frame_path = Path(temp_dir) / "sample.jpg"

        while len(samples) < config.video.max_frames:
            ok, frame = capture.read()
            if not ok:
                break

            if frame_number % frame_interval == 0:
                image_bytes = _encode_frame(frame)
                frame_path.write_bytes(image_bytes)
                outputs = detector.predict(frame_path)
                assessments = [
                    risk_scorer.score_detection(
                        output.confidence,
                        output.bbox,
                    )
                    for output in outputs
                ]
                sample = SampledFrame(
                    image_bytes=image_bytes,
                    image_width=int(frame.shape[1]),
                    image_height=int(frame.shape[0]),
                    timestamp_sec=frame_number / source_fps,
                    outputs=outputs,
                    max_risk_score=max(
                        (item.risk_score for item in assessments),
                        default=0,
                    ),
                    max_confidence=max(
                        (output.confidence for output in outputs),
                        default=0.0,
                    ),
                )
                samples.append(sample)
                sample_index = len(samples) - 1
                if outputs:
                    positive_frames += 1
                    if best_index is None or (
                        sample.max_risk_score,
                        sample.max_confidence,
                        len(sample.outputs),
                    ) > (
                        samples[best_index].max_risk_score,
                        samples[best_index].max_confidence,
                        len(samples[best_index].outputs),
                    ):
                        best_index = sample_index

            frame_number += 1

    capture.release()

    if not samples:
        raise VideoValidationError("No readable frames found in the video")

    return samples, best_index if best_index is not None else 0, positive_frames


def process_video_inspection(
    source: BinaryIO,
    original_filename: str,
    weather_condition: WeatherCondition,
    road_name: str | None,
    db: Session,
    config: AppConfig | None = None,
    detector: DetectorProtocol | None = None,
) -> InspectionResponse:
    active_config = config or load_config()
    active_detector = detector or create_detector(active_config)
    temporary_path: Path | None = None

    try:
        temporary_path, safe_video_name = _store_temporary_video(
            source,
            original_filename,
            active_config,
        )
        samples, representative_index, positive_frames = _analyze_video(
            temporary_path,
            active_config,
            active_detector,
        )
        representative = samples[representative_index]
        precomputed_frames = [
            PrecomputedFrame(
                image_bytes=sample.image_bytes,
                image_width=sample.image_width,
                image_height=sample.image_height,
                timestamp_sec=sample.timestamp_sec,
                outputs=sample.outputs,
                is_representative=(index == representative_index),
            )
            for index, sample in enumerate(samples)
        ]

        return process_inspection(
            source=BytesIO(representative.image_bytes),
            original_filename=safe_video_name,
            storage_filename=f"{Path(safe_video_name).stem}.jpg",
            weather_condition=weather_condition,
            road_name=road_name,
            db=db,
            config=active_config,
            detector=active_detector,
            precomputed_outputs=representative.outputs,
            precomputed_frames=precomputed_frames,
            media_type="video",
            sampled_frames=len(samples),
            positive_frames=positive_frames,
            representative_timestamp_sec=representative.timestamp_sec,
        )
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
