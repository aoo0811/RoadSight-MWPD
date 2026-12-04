from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from app.config import AppConfig, load_config
from app.schemas import BBox


@dataclass(frozen=True, slots=True)
class DetectorOutput:
    class_name: str
    confidence: float
    bbox: BBox

    def __post_init__(self) -> None:
        if self.class_name != "pothole":
            raise ValueError("检测类别必须为 pothole")
        if not 0 <= self.confidence <= 1:
            raise ValueError("confidence 必须在 0 到 1 之间")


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
            raise FileNotFoundError(f"图片不存在：{path}")
        return list(self.outputs)


def create_detector(
    config: AppConfig | None = None,
) -> DetectorProtocol:
    active_config = config or load_config()

    if active_config.detector.mode == "mock":
        return MockDetector()

    raise NotImplementedError(
        "YOLO 检测器尚未接入。请先使用 detector.mode: mock。"
    )
