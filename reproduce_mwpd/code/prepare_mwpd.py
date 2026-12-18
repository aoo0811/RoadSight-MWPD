#!/usr/bin/env python3
"""Rebuild the MWPD pothole dataset into leak-free, filtered splits (+ COCO).

Why this exists:
- Roboflow exported several augmented copies per source image and then split
  randomly, so the same scene sits in train/valid/test. Measured on the shipped
  files: 83 of 94 test sources also appear in train. Metrics on that split are
  inflated.
- Its salt-and-pepper augmentation leaves a share of images unusable.
- Ultralytics eats YOLO txt, but torchvision / MMDetection need COCO.

What it does:
1. Groups every image by source (video / capture session / photo id) so all
   variants of one scene land in the same split.
2. Optionally drops corrupt images (impulse noise, blown-out frames, extreme
   blur) and writes a per-image quality report.
3. Re-splits whole groups train/valid/test and copies images + labels into
   <out>/images/<split> and <out>/labels/<split>.
4. Writes <out>/data.yaml, <out>/annotations/instances_<split>.json and
   <out>/splits.csv so every number is reproducible.

Usage:
    python scripts/prepare_mwpd.py                     # defaults, full run
    python scripts/prepare_mwpd.py --dry-run           # plan + report only
    python scripts/prepare_mwpd.py --keep-all --no-coco
    python scripts/prepare_mwpd.py --negatives ../data/no-pothole --link

Defaults point at the MWPD export next to this repo:
    ../data/Multi-Weather Pothole Detection (MWPD)/.../MWPD
and write to ../data/processed/mwpd.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import random
import re
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

try:
    import cv2
    import numpy as np
except ImportError as exc:  # pragma: no cover - env problem, not logic
    raise SystemExit(
        "prepare_mwpd.py needs opencv + numpy (pip install opencv-python numpy)"
    ) from exc

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
DATA_ROOT = PROJECT_ROOT.parent / "data"
DEFAULT_SRC = (
    DATA_ROOT
    / "Multi-Weather Pothole Detection (MWPD)"
    / "Multi-Weather Pothole Detection (MWPD)"
    / "MWPD"
    / "MWPD"
)
DEFAULT_OUT = DATA_ROOT / "processed" / "mwpd"

SPLITS = ("train", "valid", "test")
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
ROBOFLOW_TAIL = re.compile(r"\.rf\.[0-9a-fA-F]+\.(?:jpe?g|png|bmp|webp)$", re.I)
HOST_TAIL = re.compile(r"\.(?:jpe?g|png|bmp|webp)$", re.I)
VIDEO_FRAME = re.compile(r"^(.*(?:mp4|mov|avi|mkv))-\d+$", re.I)
NIGHT_VIDEO = re.compile(r"^(Vid_.+?)_\d{6,}$")
SESSION = re.compile(r"^(\d{8})_\d{6}")
NUM_RE = re.compile(r"^\s*-?[\d.]+\s*$")


@dataclass
class Sample:
    path: Path
    label: Path | None
    orig_split: str
    group: str = ""
    width: int = 0
    height: int = 0
    blur_var: float = 0.0
    impulse_frac: float = 0.0
    extreme_frac: float = 0.0
    gray_std: float = 0.0
    boxes: int = 0
    keep: bool = True
    reason: str = ""
    out_split: str = ""
    out_name: str = ""
    label_warnings: int = 0


def source_group(filename: str) -> str:
    """Map an exported filename to the scene it came from.

    ``101_jpg.rf.04e8....jpg``            -> ``101_jpg``
    ``20240220_062512_mp4-0251_...jpg``   -> ``20240220_062512_mp4``
    ``IMG_1889_MOV-0194_...jpg``          -> ``IMG_1889_MOV``
    ``Vid_Pr_night_00000096_...jpg``      -> ``Vid_Pr_night``
    ``20240617_185301_...jpg``            -> ``20240617`` (same capture session)
    """
    stem = ROBOFLOW_TAIL.sub("", filename)
    if stem == filename:
        stem = HOST_TAIL.sub("", stem)
    stem = re.sub(r"_(?:jpe?g|png|bmp|webp)$", "", stem, flags=re.I)

    for pattern in (VIDEO_FRAME, NIGHT_VIDEO, SESSION):
        match = pattern.match(stem)
        if match:
            return match.group(1).lower()
    return stem.lower()


def collect_samples(src: Path) -> list[Sample]:
    samples: list[Sample] = []
    for split in SPLITS:
        img_dir = src / split / "images"
        lbl_dir = src / split / "labels"
        if not img_dir.is_dir():
            continue
        for img in sorted(img_dir.iterdir()):
            if img.suffix.lower() not in IMAGE_EXTS:
                continue
            label = lbl_dir / (img.stem + ".txt")
            samples.append(
                Sample(
                    path=img,
                    label=label if label.is_file() else None,
                    orig_split=split,
                    group=source_group(img.name),
                )
            )
    return samples


def add_negatives(samples: list[Sample], folder: Path) -> None:
    for img in sorted(folder.iterdir()):
        if img.suffix.lower() not in IMAGE_EXTS:
            continue
        samples.append(
            Sample(
                path=img,
                label=None,
                orig_split="negative",
                group=source_group(img.name),
            )
        )


def _read_label(
    sample: Sample, nc: int, track_warnings: bool = False
) -> list[tuple[int, float, float, float, float]]:
    if sample.label is None:
        return []
    rows: list[tuple[int, float, float, float, float]] = []
    with open(sample.label, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            parts = line.split()
            if not parts:
                continue
            if len(parts) != 5 or not all(NUM_RE.match(p) for p in parts):
                sample.label_warnings += int(track_warnings)
                continue
            cls = int(round(float(parts[0])))
            if cls < 0 or cls >= nc:
                sample.label_warnings += int(track_warnings)
                continue
            cx, cy, w, h = (float(p) for p in parts[1:])
            if w <= 0 or h <= 0:
                sample.label_warnings += int(track_warnings)
                continue
            rows.append((cls, cx, cy, w, h))
    return rows


def measure(sample: Sample, nc: int) -> None:
    try:
        with open(sample.path, "rb") as fh:
            buffer = np.frombuffer(fh.read(), np.uint8)
        image = cv2.imdecode(buffer, cv2.IMREAD_COLOR)
    except Exception:  # unreadable or undecodable file
        image = None
    if image is None:
        sample.keep = False
        sample.reason = "unreadable"
        return

    sample.height, sample.width = image.shape[:2]
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    median = cv2.medianBlur(gray, 3)
    sample.blur_var = float(cv2.Laplacian(gray, cv2.CV_32F).var())
    sample.impulse_frac = float(
        (np.abs(gray.astype(np.int16) - median.astype(np.int16)) > 64).mean()
    )
    sample.extreme_frac = float(((gray <= 5) | (gray >= 250)).mean())
    sample.gray_std = float(gray.std())
    sample.boxes = 0 if sample.label is None else len(
        _read_label(sample, nc, track_warnings=True)
    )
    if sample.label is None and sample.orig_split != "negative":
        sample.keep = False
        sample.reason = "missing_label"


def reject_reason(sample: Sample, args: argparse.Namespace) -> str:
    if not sample.keep:
        return sample.reason
    if sample.impulse_frac > args.max_impulse:
        return f"salt_pepper_noise({sample.impulse_frac:.3f})"
    if sample.extreme_frac > args.max_extreme:
        return f"blown_out({sample.extreme_frac:.3f})"
    if args.min_blur > 0 and sample.blur_var < args.min_blur:
        return f"too_blurry({sample.blur_var:.1f})"
    return ""


def plan_split(samples: list[Sample], ratios: dict[str, float], seed: int) -> None:
    """Assign whole groups to splits, greedily balancing image counts."""
    per_group: dict[str, list[Sample]] = {}
    for sample in samples:
        per_group.setdefault(sample.group, []).append(sample)

    groups = sorted(per_group)
    random.Random(seed).shuffle(groups)

    total = len(samples)
    remaining = {name: total * ratio for name, ratio in ratios.items()}
    for group in groups:
        target = max(remaining, key=lambda name: remaining[name])
        for sample in per_group[group]:
            sample.out_split = target
        remaining[target] -= len(per_group[group])


def _copy_or_link(src: Path, dst: Path, use_link: bool) -> None:
    if use_link:
        try:
            os.link(src, dst)
            return
        except OSError:
            pass  # different volume: fall through to a real copy
    shutil.copy2(src, dst)


def materialize(samples: list[Sample], out: Path, nc: int, names: list[str], args) -> None:
    for sub in ("images", "labels"):
        for split in SPLITS:
            (out / sub / split).mkdir(parents=True, exist_ok=True)

    used: dict[str, set[str]] = {split: set() for split in SPLITS}
    for sample in samples:
        split = sample.out_split
        name = sample.path.name
        if name in used[split]:
            stem, suffix = os.path.splitext(name)
            index = 2
            while f"{stem}__dup{index}{suffix}" in used[split]:
                index += 1
            name = f"{stem}__dup{index}{suffix}"
        used[split].add(name)
        sample.out_name = name

        _copy_or_link(sample.path, out / "images" / split / name, args.link)

        dest_label = out / "labels" / split / (Path(name).stem + ".txt")
        if sample.label is None or sample.label_warnings:
            rows = _read_label(sample, nc)
            with open(dest_label, "w", encoding="utf-8") as fh:
                for cls, cx, cy, w, h in rows:
                    fh.write(f"{cls} {cx:.6f} {cy:.6f} {w:.6f} {h:.6f}\n")
        else:
            shutil.copy2(sample.label, dest_label)


def write_yaml(out: Path, names: list[str]) -> None:
    lines = [
        "# generated by scripts/prepare_mwpd.py - do not edit by hand",
        f"path: {out.as_posix()}",
        "train: images/train",
        "val: images/valid",
        "test: images/test",
        f"nc: {len(names)}",
        "names: [" + ", ".join(f"'{n}'" for n in names) + "]",
    ]
    (out / "data.yaml").write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_coco(samples: list[Sample], out: Path, names: list[str], nc: int) -> None:
    ann_dir = out / "annotations"
    ann_dir.mkdir(parents=True, exist_ok=True)
    for split in SPLITS:
        images, annotations = [], []
        next_image_id = next_ann_id = 1
        for sample in (s for s in samples if s.out_split == split):
            images.append(
                {
                    "id": next_image_id,
                    "file_name": f"images/{split}/{sample.out_name}",
                    "width": sample.width,
                    "height": sample.height,
                }
            )
            for cls, cx, cy, w, h in _read_label(sample, nc):
                bw, bh = w * sample.width, h * sample.height
                annotations.append(
                    {
                        "id": next_ann_id,
                        "image_id": next_image_id,
                        "category_id": cls + 1,
                        "bbox": [
                            round((cx - w / 2) * sample.width, 3),
                            round((cy - h / 2) * sample.height, 3),
                            round(bw, 3),
                            round(bh, 3),
                        ],
                        "area": round(bw * bh, 3),
                        "iscrowd": 0,
                        "segmentation": [],
                    }
                )
                next_ann_id += 1
            next_image_id += 1

        payload = {
            "info": {
                "description": "MWPD potholes, leak-free splits",
                "date_created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            },
            "licenses": [],
            "images": images,
            "annotations": annotations,
            "categories": [
                {"id": i + 1, "name": name, "supercategory": "road_damage"}
                for i, name in enumerate(names)
            ],
        }
        path = ann_dir / f"instances_{split}.json"
        path.write_text(json.dumps(payload), encoding="utf-8")


def write_reports(
    samples: list[Sample], kept_samples: list[Sample], out: Path, meta: dict
) -> None:
    with open(out / "quality_report.csv", "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(
            [
                "file",
                "group",
                "orig_split",
                "split",
                "width",
                "height",
                "boxes",
                "blur_var",
                "impulse_frac",
                "extreme_frac",
                "gray_std",
                "kept",
                "reason",
            ]
        )
        for s in sorted(samples, key=lambda s: (s.out_split, s.path.name)):
            writer.writerow(
                [
                    s.path.name,
                    s.group,
                    s.orig_split,
                    s.out_split,
                    s.width,
                    s.height,
                    s.boxes,
                    round(s.blur_var, 2),
                    round(s.impulse_frac, 4),
                    round(s.extreme_frac, 4),
                    round(s.gray_std, 2),
                    int(s.keep),
                    s.reason,
                ]
            )

    with open(out / "splits.csv", "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["file", "group", "split", "orig_split", "boxes"])
        for s in sorted(kept_samples, key=lambda s: (s.out_split, s.group, s.path.name)):
            writer.writerow([s.path.name, s.group, s.out_split, s.orig_split, s.boxes])

    (out / "manifest.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")


def summarize(samples: list[Sample], src: Path) -> dict:
    kept = [s for s in samples if s.keep]
    stats = {}
    for split in SPLITS:
        rows = [s for s in kept if s.out_split == split]
        stats[split] = {
            "images": len(rows),
            "boxes": sum(s.boxes for s in rows),
            "groups": len({s.group for s in rows}),
        }
    stats["filtered_out"] = len(samples) - len(kept)
    stats["groups_total"] = len({s.group for s in samples})
    stats["label_warnings"] = sum(s.label_warnings for s in samples)

    group_splits: dict[str, set[str]] = {}
    for s in kept:
        group_splits.setdefault(s.group, set()).add(s.out_split)
    stats["groups_in_multiple_splits"] = sum(
        1 for splits in group_splits.values() if len(splits) > 1
    )
    stats["source"] = str(src)
    stats["source_groups"] = len({s.group for s in samples if s.orig_split != "negative"})
    return stats


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--src", type=Path, default=DEFAULT_SRC, help="Roboflow export root")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT, help="output dataset root")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument(
        "--ratios",
        type=float,
        nargs=3,
        default=(0.70, 0.15, 0.15),
        metavar=("TRAIN", "VAL", "TEST"),
        help="image share per split (group-level assignment)",
    )
    ap.add_argument("--names", default="pothole", help="comma separated class names")
    ap.add_argument(
        "--max-impulse",
        type=float,
        default=0.02,
        help="drop images whose salt/pepper impulse fraction exceeds this (default 0.02)",
    )
    ap.add_argument(
        "--max-extreme",
        type=float,
        default=0.50,
        help="drop images with more near-black/near-white pixels than this (default 0.5)",
    )
    ap.add_argument(
        "--min-blur",
        type=float,
        default=0.0,
        help="drop images below this Laplacian variance; 0 disables (default 0)",
    )
    ap.add_argument("--keep-all", action="store_true", help="disable quality filtering")
    ap.add_argument("--no-coco", action="store_true", help="skip COCO json export")
    ap.add_argument(
        "--negatives",
        type=Path,
        default=None,
        help="optional folder of pothole-free images (added with empty labels)",
    )
    ap.add_argument(
        "--link",
        action="store_true",
        help="hardlink images instead of copying (same volume only)",
    )
    ap.add_argument("--dry-run", action="store_true", help="measure and plan, write nothing")
    args = ap.parse_args(argv)

    ratio_sum = sum(args.ratios)
    if abs(ratio_sum - 1.0) > 1e-6:
        ap.error(f"--ratios must sum to 1.0, got {ratio_sum}")
    if args.keep_all:
        args.max_impulse = float("inf")
        args.max_extreme = float("inf")
        args.min_blur = 0.0
    args.names = [n.strip() for n in args.names.split(",") if n.strip()]
    if not args.names:
        ap.error("--names needs at least one class")
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    src: Path = args.src.resolve()
    out: Path = args.out.resolve()
    if not src.is_dir():
        print(f"error: source not found: {src}", file=sys.stderr)
        return 1
    if out == src or src in out.parents:
        print("error: --out must live outside --src", file=sys.stderr)
        return 1

    samples = collect_samples(src)
    if args.negatives:
        if not args.negatives.is_dir():
            print(f"error: negatives folder not found: {args.negatives}", file=sys.stderr)
            return 1
        add_negatives(samples, args.negatives.resolve())
    if not samples:
        print(f"error: no images under {src}", file=sys.stderr)
        return 1

    print(f"scanning {len(samples)} images from {src}")
    cv2.setNumThreads(1)  # avoid oversubscription under the thread pool
    with ThreadPoolExecutor(max_workers=min(8, os.cpu_count() or 4)) as pool:
        futures = [pool.submit(measure, s, len(args.names)) for s in samples]
        for index, future in enumerate(futures, 1):
            future.result()
            if index % 500 == 0:
                print(f"  measured {index}/{len(samples)}")

    for sample in samples:
        if sample.reason:
            sample.keep = False
            continue
        reason = reject_reason(sample, args)
        if reason:
            sample.keep = False
            sample.reason = reason

    kept = [s for s in samples if s.keep]
    counts = {name: int(round(len(kept) * r)) for name, r in zip(SPLITS, args.ratios)}
    ratios = {name: count / len(kept) if kept else 0.0 for name, count in counts.items()}
    plan_split(kept, ratios, args.seed)

    stats = summarize(samples, src)
    print("\nplanned splits (leak-free, whole source groups):")
    for split in SPLITS:
        print(
            f"  {split:<5} images={stats[split]['images']:>5}"
            f" boxes={stats[split]['boxes']:>5} groups={stats[split]['groups']:>4}"
        )
    print(f"  groups total ... {stats['groups_total']}")
    print(f"  groups in >1 split ... {stats['groups_in_multiple_splits']} (must be 0)")
    print(f"  filtered out ... {stats['filtered_out']}")
    if stats["label_warnings"]:
        print(f"  malformed label lines ... {stats['label_warnings']}")

    if stats["groups_in_multiple_splits"]:
        print("error: group split leaked; aborting", file=sys.stderr)
        return 1

    if args.dry_run:
        print("\ndry run: nothing written")
        return 0

    out.mkdir(parents=True, exist_ok=True)
    materialize(kept, out, len(args.names), args.names, args)
    write_yaml(out, args.names)
    if not args.no_coco:
        write_coco(kept, out, args.names, len(args.names))
    meta = {
        "generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": str(src),
        "seed": args.seed,
        "ratios": dict(zip(SPLITS, args.ratios)),
        "filters": {
            "max_impulse": args.max_impulse,
            "max_extreme": args.max_extreme,
            "min_blur": args.min_blur,
        },
        "names": args.names,
        "stats": stats,
    }
    write_reports(samples, kept, out, meta)

    print(f"\nwrote {out}")
    print(f"  {out / 'data.yaml'}")
    if not args.no_coco:
        print(f"  {out / 'annotations' / 'instances_train.json'}")
    print(f"  {out / 'quality_report.csv'}")
    print(f"  {out / 'splits.csv'}")
    print("\ntrain with: yolo detect train data=\"" + str(out / "data.yaml") + '" model=yolo11n.pt imgsz=640 epochs=100')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
