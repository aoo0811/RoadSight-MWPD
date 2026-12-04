from io import BytesIO

import pytest
from PIL import Image

from app.config import load_config
from app.storage import (
    ImageValidationError,
    build_annotated_path,
    store_uploaded_image,
)


def create_png_bytes(size: tuple[int, int] = (200, 100)) -> bytes:
    buffer = BytesIO()
    image = Image.new("RGB", size, color=(120, 120, 120))
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def create_test_config(tmp_path):
    config = load_config().model_copy(deep=True)
    config.storage.upload_dir = tmp_path / "uploads"
    config.storage.annotated_dir = tmp_path / "annotated"
    config.upload.max_size_mb = 1
    return config


def test_store_valid_image(tmp_path) -> None:
    config = create_test_config(tmp_path)

    result = store_uploaded_image(
        source=BytesIO(create_png_bytes()),
        original_filename="road.png",
        inspection_id="insp_001",
        config=config,
    )

    assert result.path.exists()
    assert result.path.name == "insp_001.jpg"
    assert result.width == 200
    assert result.height == 100
    assert result.original_filename == "road.png"


def test_reject_unsupported_extension(tmp_path) -> None:
    config = create_test_config(tmp_path)

    with pytest.raises(ImageValidationError):
        store_uploaded_image(
            source=BytesIO(create_png_bytes()),
            original_filename="road.gif",
            inspection_id="insp_002",
            config=config,
        )


def test_reject_empty_file(tmp_path) -> None:
    config = create_test_config(tmp_path)

    with pytest.raises(ImageValidationError):
        store_uploaded_image(
            source=BytesIO(b""),
            original_filename="road.jpg",
            inspection_id="insp_003",
            config=config,
        )


def test_reject_corrupt_image(tmp_path) -> None:
    config = create_test_config(tmp_path)

    with pytest.raises(ImageValidationError):
        store_uploaded_image(
            source=BytesIO(b"not-an-image"),
            original_filename="road.jpg",
            inspection_id="insp_004",
            config=config,
        )


def test_reject_oversized_file(tmp_path) -> None:
    config = create_test_config(tmp_path)
    oversized = b"x" * (1024 * 1024 + 1)

    with pytest.raises(ImageValidationError):
        store_uploaded_image(
            source=BytesIO(oversized),
            original_filename="road.jpg",
            inspection_id="insp_005",
            config=config,
        )


def test_build_annotated_path(tmp_path) -> None:
    config = create_test_config(tmp_path)

    result = build_annotated_path("insp_006", config=config)

    assert result.name == "insp_006_annotated.jpg"
    assert result.parent == tmp_path / "annotated"
