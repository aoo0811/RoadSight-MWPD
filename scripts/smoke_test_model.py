from __future__ import annotations

import time
from pathlib import Path

from app.config import load_config
from app.services.detector import YoloDetector, create_detector


def main() -> int:
    config = load_config()
    if config.detector.mode != "yolo":
        print("模型冒烟测试需要将 detector.mode 设置为 yolo")
        return 2

    image_path = Path("data/demo_inputs/test.jpg")
    if not image_path.exists():
        print(f"测试图片不存在：{image_path}")
        return 2

    detector = create_detector(config)
    if not isinstance(detector, YoloDetector):
        print("当前检测器不是 YOLO")
        return 3

    started = time.perf_counter()
    results = detector.predict(image_path)
    elapsed_ms = (time.perf_counter() - started) * 1000

    print("model_mode:", config.detector.mode)
    print("classes:", detector.class_names)
    print("detections:", len(results))
    print("top_confidences:", [round(item.confidence, 4) for item in results[:5]])
    print(f"elapsed_ms: {elapsed_ms:.1f}")

    if not results:
        print("冒烟测试失败：真实模型没有返回任何检测结果")
        return 1
    if any(item.class_name != "pothole" for item in results):
        print("冒烟测试失败：检测结果类别必须是 pothole")
        return 1

    print("冒烟测试通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
