from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np
from PIL import Image

from app.config import AppConfig, load_config, resolve_project_path
from app.schemas import BBox

VENDOR_DIR = Path(__file__).resolve().parents[2] / "vendor"
if VENDOR_DIR.is_dir() and str(VENDOR_DIR) not in sys.path:
    sys.path.insert(0, str(VENDOR_DIR))


@dataclass(frozen=True, slots=True)
class DetectorOutput:
    class_name: str
    confidence: float
    bbox: BBox

    def __post_init__(self) -> None:
        if self.class_name != "pothole":
            raise ValueError("Detection class must be pothole")
        if not 0 <= self.confidence <= 1:
            raise ValueError("confidence must be between 0 and 1")


class DetectorProtocol(Protocol):
    def predict(self, image_path: str | Path) -> list[DetectorOutput]:
        ...


class MockDetector:
    def __init__(
        self,
        outputs: list[DetectorOutput] | None = None,
    ) -> None:
        self.outputs = outputs or [
            DetectorOutput(
                class_name="pothole",
                confidence=0.87,
                bbox=BBox(
                    x1=0.20,
                    y1=0.50,
                    x2=0.45,
                    y2=0.80,
                ),
            )
        ]

    def predict(self, image_path: str | Path) -> list[DetectorOutput]:
        path = Path(image_path)
        if not path.exists():
            raise FileNotFoundError(f"Image not found: {path}")
        return list(self.outputs)


class YoloDetector:
    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self.detector_config = config.detector

        self.weights_path = resolve_project_path(
            self.detector_config.weights
        )
        if not self.weights_path.exists():
            raise FileNotFoundError(
                f"YOLO model file not found: {self.weights_path}"
            )

        try:
            from ultralytics import YOLO
        except ImportError as exc:
            raise ImportError(
                "Ultralytics is not installed. Extract it into the vendor "
                "directory."
            ) from exc

        self.model = YOLO(str(self.weights_path))

        raw_names = self.model.names
        if isinstance(raw_names, dict):
            self.class_names = {
                int(index): str(name)
                for index, name in raw_names.items()
            }
        else:
            self.class_names = {
                index: str(name)
                for index, name in enumerate(raw_names)
            }

        if "pothole" not in self.class_names.values():
            raise ValueError(
                f"Model classes do not include pothole; actual classes: "
                f"{self.class_names}"
            )

        self.pothole_class_ids = {
            index
            for index, name in self.class_names.items()
            if name == "pothole"
        }

        self.confidence_threshold = (
            self.detector_config.confidence_threshold
        )
        self.nms_iou = self.detector_config.nms_iou
        self.input_size = self.detector_config.input_size
        self.min_box_px = self.detector_config.min_box_px

    def predict(
        self,
        image_path: str | Path,
    ) -> list[DetectorOutput]:
        path = Path(image_path)
        if not path.exists():
            raise FileNotFoundError(f"Image not found: {path}")

        with Image.open(path) as source:
            # 训练图片被直接拉伸到 input_size × input_size，
            # 推理阶段保持相同预处理，避免训练与使用时的尺度偏差。
            rgb_image = source.convert("RGB").resize(
                (self.input_size, self.input_size),
                Image.Resampling.BILINEAR,
            )
            width, height = rgb_image.size
            image_array = np.asarray(
                rgb_image,
                dtype=np.uint8,
            ).copy()

        # Ultralytics 的 numpy 输入使用 BGR 通道顺序。
        bgr_image = image_array[:, :, ::-1].copy()

        results = self.model.predict(
            source=bgr_image,
            imgsz=self.input_size,
            conf=self.confidence_threshold,
            iou=self.nms_iou,
            classes=sorted(self.pothole_class_ids),
            verbose=False,
        )

        if not results:
            return []

        boxes = results[0].boxes
        if boxes is None or len(boxes) == 0:
            return []

        outputs: list[DetectorOutput] = []

        for box in boxes:
            class_id = int(box.cls[0].item())
            if class_id not in self.pothole_class_ids:
                continue

            confidence = float(box.conf[0].item())
            x1_px, y1_px, x2_px, y2_px = [
                float(value)
                for value in box.xyxy[0].tolist()
            ]

            width_px = x2_px - x1_px
            height_px = y2_px - y1_px

            if (
                width_px < self.min_box_px
                or height_px < self.min_box_px
            ):
                continue

            x1 = max(0.0, min(x1_px / width, 1.0))
            y1 = max(0.0, min(y1_px / height, 1.0))
            x2 = max(0.0, min(x2_px / width, 1.0))
            y2 = max(0.0, min(y2_px / height, 1.0))

            if x2 <= x1 or y2 <= y1:
                continue

            outputs.append(
                DetectorOutput(
                    class_name="pothole",
                    confidence=confidence,
                    bbox=BBox(
                        x1=x1,
                        y1=y1,
                        x2=x2,
                        y2=y2,
                    ),
                )
            )

        return outputs


_YOLO_DETECTOR_CACHE: dict[tuple[object, ...], YoloDetector] = {}


def create_detector(
    config: AppConfig | None = None,
) -> DetectorProtocol:
    active_config = config or load_config()

    if active_config.detector.mode == "mock":
        return MockDetector()

    if active_config.detector.mode == "yolo":
        detector_config = active_config.detector
        cache_key = (
            str(resolve_project_path(detector_config.weights)),
            tuple(detector_config.class_names),
            detector_config.confidence_threshold,
            detector_config.nms_iou,
            detector_config.input_size,
            detector_config.min_box_px,
        )
        detector = _YOLO_DETECTOR_CACHE.get(cache_key)
        if detector is None:
            detector = YoloDetector(active_config)
            _YOLO_DETECTOR_CACHE[cache_key] = detector
        return detector

    raise ValueError(
        f"Unknown detector mode: {active_config.detector.mode}"
    )
