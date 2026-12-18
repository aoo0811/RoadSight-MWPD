#!/usr/bin/env bash
# MWPD pothole detector: end-to-end setup + train + validate on a fresh Linux GPU box.
#
# Run inside tmux so a browser disconnect cannot kill training:
#   tmux new -s mwpd          # then:
#   bash setup_and_train.sh
#   Ctrl-b d                  # detach; reattach later with: tmux attach -t mwpd
#
# Everything is overridable from the environment, e.g.
#   MODEL=yolo11s.pt EPOCHS=150 IMGSZ=768 BATCH=32 bash setup_and_train.sh
#   TORCH_INDEX=https://download.pytorch.org/whl/cu126 bash setup_and_train.sh
#   PYTHON=/root/miniconda3/envs/mwpd/bin/python bash setup_and_train.sh
#
# Layout expected next to this script (that is what the bundle zip contains):
#   setup_and_train.sh
#   mwpd/            processed dataset: data.yaml + images/ + labels/ + annotations/
#   CivicLens-main/  project code (weights get copied into vision/models/)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DATA="$ROOT/mwpd"
CODE="$ROOT/CivicLens-main"

MODEL="${MODEL:-yolo11n.pt}"
EPOCHS="${EPOCHS:-100}"
IMGSZ="${IMGSZ:-640}"
BATCH="${BATCH:--1}"                 # -1 = ultralytics auto batch (60% of VRAM)
WORKERS="${WORKERS:-8}"
TORCH_INDEX="${TORCH_INDEX:-https://download.pytorch.org/whl/cu128}"
RUN_NAME="mwpd_$(basename "${MODEL%%.*}")"
export PIP_NO_CACHE_DIR=1            # keep the 30G system disk from filling up

say() { printf '\n==== %s\n' "$*"; }
die() { printf '\nERROR: %s\n' "$*" >&2; exit 1; }

py_ok() { "$1" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 9) else 1)' 2>/dev/null; }

pick_python() {
  if [ -n "${PYTHON:-}" ]; then echo "$PYTHON"; return; fi
  for cand in "$HOME/miniconda3/envs/mwpd/bin/python" \
              "$HOME/anaconda3/envs/mwpd/bin/python" \
              /root/miniconda3/envs/mwpd/bin/python \
              python3.12 python3.11 python3.10 python3; do
    if command -v "$cand" >/dev/null 2>&1 && py_ok "$cand"; then echo "$cand"; return; fi
  done
  echo python3
}

PYTHON="$(pick_python)"

say "0/6 preconditions"
[ -f "$DATA/data.yaml" ] || die "missing $DATA/data.yaml - unzip the bundle first"
command -v "$PYTHON" >/dev/null || die "$PYTHON not found"
echo "python: $("$PYTHON" -V 2>&1)  ($PYTHON)"
if ! py_ok "$PYTHON"; then
  die "python >= 3.9 is required (current is $("$PYTHON" -V 2>&1)).
Current torch/ultralytics wheels only ship for 3.9-3.13.
On this AutoDL image the base env is 3.8, so make a 3.10 env first:

  conda create -n mwpd python=3.10 -y
  conda activate mwpd

then rerun (the script will pick that env up automatically):

  bash setup_and_train.sh

or point it at any interpreter explicitly:

  PYTHON=\$(command -v python3.10) bash setup_and_train.sh"
fi
[ -f /etc/network_turbo ] && echo "tip: 'source /etc/network_turbo' speeds up pip/github on AutoDL"
df -h "$ROOT" | tail -n 1
if command -v nvidia-smi >/dev/null; then
  nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader
else
  echo "WARNING: nvidia-smi not found - no driver, training will fall back to CPU and be very slow"
fi

say "1/6 virtualenv"
if [ ! -d "$ROOT/.venv" ]; then
  "$PYTHON" -m venv "$ROOT/.venv"
fi
# shellcheck disable=SC1091
source "$ROOT/.venv/bin/activate"
python -m pip install --upgrade pip >/dev/null

say "2/6 torch (CUDA build from $TORCH_INDEX)"
if python -c "import torch" 2>/dev/null; then
  echo "torch already installed: $(python -c 'import torch;print(torch.__version__)')"
else
  python -m pip install torch torchvision --index-url "$TORCH_INDEX"
fi
python - <<'PY'
import sys, torch
print("torch", torch.__version__, "| cuda build:", torch.version.cuda)
if not torch.cuda.is_available():
    sys.exit("CUDA is not available to torch: check the driver, or reinstall torch with the "
             "wheel index matching 'nvidia-smi' (cu126 / cu128 / cu129).\n"
             "Reinstall with: pip uninstall -y torch torchvision && "
             "TORCH_INDEX=https://download.pytorch.org/whl/cu126 bash setup_and_train.sh")
print("device:", torch.cuda.get_device_name(0),
      "| VRAM:", round(torch.cuda.get_device_properties(0).total_memory / 2**30, 1), "GiB")
PY

say "3/6 ultralytics"
python -m pip install "ultralytics>=8.3.0" pyyaml | tail -n 3
python -c "import ultralytics; print('ultralytics', ultralytics.__version__)"

say "4/6 dataset sanity + data.yaml relocate"
python - "$DATA" <<'PY'
import csv, sys
from pathlib import Path

root = Path(sys.argv[1])
for split in ("train", "valid", "test"):
    stems = {p.stem for p in (root / "images" / split).glob("*")}
    labels = {p.stem for p in (root / "labels" / split).glob("*.txt")}
    print(f"  {split:<5} images={len(stems):>5} labels={len(labels):>5} "
          f"missing_labels={len(stems - labels)}")
    if not stems:
        sys.exit(f"split {split} is empty")

splits = root / "splits.csv"
if splits.is_file():
    groups = {}
    with open(splits, encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            groups.setdefault(row["group"], set()).add(row["split"])
    leaked = [g for g, v in groups.items() if len(v) > 1]
    print(f"  groups={len(groups)} leaked_across_splits={len(leaked)}")
    if leaked:
        sys.exit(f"group leakage detected: {leaked[:5]}")

yaml_path = root / "data.yaml"
lines = yaml_path.read_text(encoding="utf-8").splitlines()
lines = [f"path: {root}" if line.startswith("path:") else line for line in lines]
yaml_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
print("  data.yaml now:")
for line in lines:
    print("   ", line)
PY

say "5/6 training: $MODEL  epochs=$EPOCHS  imgsz=$IMGSZ  batch=$BATCH"
mkdir -p "$ROOT/runs"
yolo detect train \
  model="$MODEL" \
  data="$DATA/data.yaml" \
  imgsz="$IMGSZ" epochs="$EPOCHS" batch="$BATCH" workers="$WORKERS" \
  device=0 amp=True cache=False patience=30 seed=42 \
  project="$ROOT/runs" name="$RUN_NAME" exist_ok=True plots=True 2>&1 | tee "$ROOT/runs/train.log"

BEST="$ROOT/runs/$RUN_NAME/weights/best.pt"
[ -f "$BEST" ] || die "training finished without $BEST - check $ROOT/runs/train.log"

say "6/6 validating best.pt on the held-out test split"
yolo detect val model="$BEST" data="$DATA/data.yaml" split=test imgsz="$IMGSZ" \
  project="$ROOT/runs" name="${RUN_NAME}_test" exist_ok=True 2>&1 | tee "$ROOT/runs/val_test.log"

if [ -d "$CODE" ]; then
  mkdir -p "$CODE/vision/models"
  WEIGHTS_REL="vision/models/${RUN_NAME}.pt"
  cp "$BEST" "$CODE/$WEIGHTS_REL"
  python - "$CODE/config.yaml" "$WEIGHTS_REL" <<'PY'
import sys
from pathlib import Path

cfg, rel = Path(sys.argv[1]), sys.argv[2]
if not cfg.is_file():
    sys.exit(0)
lines = cfg.read_text(encoding="utf-8").splitlines()
for i, line in enumerate(lines):
    if line.strip().startswith("weights:"):
        lines[i] = f'  weights: "{rel}"'
        break
cfg.write_text("\n".join(lines) + "\n", encoding="utf-8")
print(f"\nconfig.yaml -> detection.weights: {rel}")
PY
  echo "weights copied to $CODE/$WEIGHTS_REL"
fi

say "done"
echo "weights : $BEST"
echo "log     : $ROOT/runs/train.log"
echo "curves  : $ROOT/runs/$RUN_NAME/results.png"
echo "test mAP: $ROOT/runs/val_test.log"
