from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import BinaryIO

from PIL import Image, ImageOps, UnidentifiedImageError

from app.config import AppConfig, load_config, resolve_project_path


class ImageValidationError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class StoredImage:
    path: Path
    original_filename: str
    width: int
    height: int


def store_uploaded_image(
    source: BinaryIO,
    original_filename: str,
    inspection_id: str,
    config: AppConfig | None = None,
) -> StoredImage:
    active_config = config or load_config()

    safe_name = Path(original_filename).name
    extension = Path(safe_name).suffix.lower()

    if extension not in active_config.upload.allowed_extensions:
        allowed = ", ".join(active_config.upload.allowed_extensions)
        raise ImageValidationError(
            f"不支持的图片格式：{extension or '无扩展名'}；允许：{allowed}"
        )

    max_bytes = active_config.upload.max_size_mb * 1024 * 1024
    image_bytes = source.read(max_bytes + 1)

    if not image_bytes:
        raise ImageValidationError("上传文件为空")

    if len(image_bytes) > max_bytes:
        raise ImageValidationError(
            f"图片超过 {active_config.upload.max_size_mb} MB 限制"
        )

    try:
        with Image.open(BytesIO(image_bytes)) as image:
            image.verify()

        with Image.open(BytesIO(image_bytes)) as image:
            normalized = ImageOps.exif_transpose(image)
            normalized = normalized.convert("RGB")
            normalized.load()
            width, height = normalized.size

            upload_dir = resolve_project_path(
                active_config.storage.upload_dir
            )
            upload_dir.mkdir(parents=True, exist_ok=True)

            target_path = upload_dir / f"{inspection_id}.jpg"
            normalized.save(
                target_path,
                format="JPEG",
                quality=95,
                optimize=True,
            )
    except (UnidentifiedImageError, OSError) as exc:
        raise ImageValidationError("文件不是有效图片或图片已损坏") from exc

    return StoredImage(
        path=target_path,
        original_filename=safe_name,
        width=width,
        height=height,
    )


def build_annotated_path(
    inspection_id: str,
    config: AppConfig | None = None,
) -> Path:
    active_config = config or load_config()
    annotated_dir = resolve_project_path(
        active_config.storage.annotated_dir
    )
    annotated_dir.mkdir(parents=True, exist_ok=True)
    return annotated_dir / f"{inspection_id}_annotated.jpg"
