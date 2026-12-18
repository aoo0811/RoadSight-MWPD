from pathlib import Path

from scripts.check_model import (
    normalize_names,
    sha256_file,
    validate_class_names,
)


def test_sha256_file(tmp_path: Path) -> None:
    sample = tmp_path / "sample.pt"
    sample.write_bytes(b"abc")

    expected = (
        "ba7816bf8f01cfea414140de5dae2223"
        "b00361a396177a9cb410ff61f20015ad"
    )

    assert sha256_file(sample) == expected


def test_normalize_dict_names() -> None:
    assert normalize_names({0: "pothole"}) == {0: "pothole"}


def test_normalize_list_names() -> None:
    assert normalize_names(["pothole"]) == {0: "pothole"}


def test_valid_class_names() -> None:
    assert validate_class_names({0: "pothole"}) == []


def test_invalid_class_names() -> None:
    errors = validate_class_names({0: "Pothole"})
    assert errors
