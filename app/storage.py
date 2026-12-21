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
            f"Unsupported image format: {extension or 'no extension'}; "
            f"allowed: {allowed}"
        )

    max_bytes = active_config.upload.max_size_mb * 1024 * 1024
    image_bytes = source.read(max_bytes + 1)

    if not image_bytes:
        raise ImageValidationError("Uploaded file is empty")

    if len(image_bytes) > max_bytes:
        raise ImageValidationError(
            f"Image exceeds the {active_config.upload.max_size_mb} MB limit"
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
        raise ImageValidationError(
            "File is not a valid image or the image is corrupted"
        ) from exc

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


def build_frame_storage_paths(
    inspection_id: str,
    frame_number: int,
    config: AppConfig | None = None,
) -> tuple[Path, Path]:
    """Return the original and annotated paths for one sampled video frame."""

    active_config = config or load_config()
    upload_dir = (
        resolve_project_path(active_config.storage.upload_dir)
        / "frames"
        / inspection_id
    )
    annotated_dir = (
        resolve_project_path(active_config.storage.annotated_dir)
        / "frames"
        / inspection_id
    )
    filename = f"frame_{frame_number:02d}.jpg"
    return (
        upload_dir / filename,
        annotated_dir / f"frame_{frame_number:02d}_annotated.jpg",
    )
