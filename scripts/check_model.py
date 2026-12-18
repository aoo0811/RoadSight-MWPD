from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[1]
VENDOR_DIR = PROJECT_ROOT / "vendor"
if VENDOR_DIR.is_dir() and str(VENDOR_DIR) not in sys.path:
    sys.path.insert(0, str(VENDOR_DIR))

EXPECTED_NAMES = {0: "pothole"}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def normalize_names(raw_names: Any) -> dict[int, str]:
    if isinstance(raw_names, dict):
        return {
            int(index): str(name)
            for index, name in raw_names.items()
        }

    if isinstance(raw_names, (list, tuple)):
        return {
            index: str(name)
            for index, name in enumerate(raw_names)
        }

    raise ValueError(f"无法识别类别格式：{raw_names}")


def validate_class_names(names: dict[int, str]) -> list[str]:
    errors: list[str] = []

    if names != EXPECTED_NAMES:
        errors.append(
            f"类别必须严格为 {EXPECTED_NAMES}，实际为 {names}"
        )

    return errors


def read_data_yaml(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None

    with path.open("r", encoding="utf-8") as file:
        data = yaml.safe_load(file)

    if not isinstance(data, dict):
        raise ValueError("data.yaml 内容必须是字典")

    return data


def check_model(
    model_path: Path,
    data_yaml_path: Path | None = None,
) -> int:
    print(f"模型路径：{model_path}")

    if not model_path.exists():
        print("检查失败：模型文件不存在")
        return 2

    if not model_path.is_file():
        print("检查失败：模型路径不是文件")
        return 2

    if model_path.suffix.lower() != ".pt":
        print("检查失败：模型文件扩展名必须是 .pt")
        return 2

    size_mb = model_path.stat().st_size / (1024 * 1024)
    model_hash = sha256_file(model_path)

    print(f"文件大小：{size_mb:.2f} MB")
    print(f"SHA256：{model_hash}")

    try:
        from ultralytics import YOLO
    except ImportError:
        print(
            "检查失败：未安装 ultralytics，请先安装模型依赖"
        )
        return 3

    try:
        model = YOLO(str(model_path))
        names = normalize_names(model.names)
    except Exception as exc:
        print(f"检查失败：YOLO 无法加载模型：{exc}")
        return 4

    print(f"模型类别：{names}")

    errors = validate_class_names(names)

    if data_yaml_path is not None:
        print(f"data.yaml：{data_yaml_path}")

        if not data_yaml_path.exists():
            errors.append(f"data.yaml 不存在：{data_yaml_path}")
        else:
            try:
                data_config = read_data_yaml(data_yaml_path)
                if data_config is None:
                    errors.append("data.yaml 无法读取")
                else:
                    data_names = normalize_names(
                        data_config.get("names")
                    )
                    print(f"data.yaml 类别：{data_names}")

                    if data_names != names:
                        errors.append(
                            "模型类别与 data.yaml 类别不一致"
                        )
            except Exception as exc:
                errors.append(f"data.yaml 检查失败：{exc}")

    if errors:
        print("检查未通过：")
        for error in errors:
            print(f"- {error}")
        return 1

    print("检查通过：模型可用于 Civic 项目")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="检查 MWPD YOLO 模型交付文件"
    )
    parser.add_argument(
        "--model",
        type=Path,
        default=Path("models/best.pt"),
        help="best.pt 文件路径",
    )
    parser.add_argument(
        "--data-yaml",
        type=Path,
        default=None,
        help="可选的 data.yaml 路径",
    )

    arguments = parser.parse_args(argv)
    return check_model(
        model_path=arguments.model,
        data_yaml_path=arguments.data_yaml,
    )


if __name__ == "__main__":
    raise SystemExit(main())
