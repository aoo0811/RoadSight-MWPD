# MWPD 坑洞检测 —— 训练复现包

本包包含复现「YOLO11s / 640px / 200 epochs」坑洞检测模型所需的**全部文件**：已清洗的数据集、训练脚本、权重、训练日志与曲线、以及记录下来的指标。

```
reproduce_mwpd/
├── REPRODUCE.md                  本文件
├── environment.txt               实测环境版本
├── dataset/mwpd/                 已去泄漏/去噪的数据集（2343 张，208 MB）
│   ├── images/{train,valid,test}
│   ├── labels/{train,valid,test}
│   ├── annotations/instances_*.json   COCO 格式（备用）
│   ├── data.yaml                 Ultralytics 数据集描述
│   ├── splits.csv                每张图 → 源场景组 → 划分
│   ├── quality_report.csv        每张图的质量指标与保留/剔除原因
│   └── manifest.json             生成参数与统计（含 0 泄漏自检）
├── code/
│   ├── prepare_mwpd.py           从原始 Roboflow 导出重建本数据集（可选，需原始数据）
│   ├── setup_and_train.sh        一键训练脚本（Linux）
│   └── config.yaml               CivicLens 项目配置（推理接入用）
├── weights/
│   ├── mwpd_yolo11s_v2.pt        最终模型（= runs/mwpd_yolo11s_v2/weights/best.pt）
│   └── best_yolo11n.pt           对照模型（项目基线）
└── logs/
    ├── results_v2_200ep.csv      200 轮训练曲线原始数据
    ├── results_v2_200ep.png      曲线图
    ├── BoxPR_curve.png / confusion_matrix*.png
    ├── val_test_79ep_earlystop.log   79 轮（提前停止）那次在 test 上的结果
    ├── train_79ep_earlystop_reference.log  79 轮那次的完整训练日志
    └── _worst_grid.jpg           漏检最严重的 6 张可视化
```

---

## 1. 数据集状态（复现的前提，请先核对）

| 项 | 值 |
|---|---|
| 类别 | 1 类：`0 = pothole` |
| 图像总数 | **2343**（train 1643 / valid 355 / test 345） |
| 标注框总数 | 6174（train 4401 / valid 933 / test 840） |
| 场景组 | 656，**跨划分泄漏 = 0** |
| 输入尺寸 | 640×640（原始 Roboflow 拉伸导出，未二次处理） |

自查命令：

```bash
find dataset/mwpd/images -name "*.jpg" | wc -l            # 期望 2343
for s in train valid test; do echo -n "$s: "; ls dataset/mwpd/images/$s | wc -l; done
python - <<'PY'
import csv
g = {}
for r in csv.DictReader(open('dataset/mwpd/splits.csv', encoding='utf-8')):
    g.setdefault(r['group'], set()).add(r['split'])
print('groups', len(g), 'leaked', sum(1 for v in g.values() if len(v) > 1))   # 期望 656 / 0
PY
```

---

## 2. 环境

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install torch torchvision                 # GPU 机器；CPU 用 --index-url https://download.pytorch.org/whl/cpu
pip install "ultralytics>=8.3" pyyaml
```

实测版本见 `environment.txt`（Python 3.10.22 / torch 2.14.1+cu130 / ultralytics 8.4.233）。

---

## 3. 修正 data.yaml 的路径（**必做**）

`dataset/mwpd/data.yaml` 里的 `path:` 是制作机器上的绝对路径，需改成你本地解压后的实际路径：

```bash
python - <<'PY'
import pathlib
p = pathlib.Path('dataset/mwpd/data.yaml')
root = p.parent.resolve()
lines = [f'path: {root}' if l.startswith('path:') else l for l in p.read_text().splitlines()]
p.write_text('\n'.join(lines) + '\n')
print(p.read_text())
PY
```

期望看到 `path:` 指向你自己的 `.../reproduce_mwpd/dataset/mwpd`。

---

## 4. 复现训练（最终模型）

```bash
cd reproduce_mwpd
source .venv/bin/activate

yolo detect train \
  model=yolo11s.pt data=dataset/mwpd/data.yaml \
  imgsz=640 epochs=200 batch=32 workers=8 device=0 amp=True \
  patience=200 cos_lr=True seed=42 \
  project=runs name=mwpd_yolo11s_v2 exist_ok=True
```

其余超参均为 Ultralytics 默认值（`lr0=0.01`、`lrf=0.01`、`mosaic=1.0`、`close_mosaic=10`、`nbs=64`、`warmup_epochs=3`、`fliplr=0.5`、`optimizer=auto`→AdamW）。第 3 行两个参数是关键：

- `patience=200`：等于关闭提前停止（默认 30 会在第 79 轮就停，见下）
- `cos_lr=True`：余弦学习率，收敛更稳

训练完成后在 test 上验证：

```bash
yolo detect val model=runs/mwpd_yolo11s_v2/weights/best.pt \
  data=dataset/mwpd/data.yaml split=test imgsz=640
```

时间参考：RTX 4090D（48G）约 **23 分钟**（200 × 6.8 s/epoch）。

---

## 5. 预期结果与容差

| 模型 | 轮数 | P | R | mAP50 | mAP50-95 |
|---|---|---|---|---|---|
| YOLO11n（对照，不在本包训练） | 100 | 0.814 | 0.574 | 0.671 | 0.335 |
| YOLO11s（提前停止，参考） | 79 | 0.719 | 0.557 | 0.622 | 0.306 |
| **YOLO11s（本包主结果）** | **200** | 0.715 | 0.622 | **0.671** | **0.329** |

判读：

- mAP50 落在 **0.65–0.69**、mAP50-95 落在 **0.31–0.35** 即视为复现成功（GPU 型号/驱动/随机数会产生 ±0.02 波动）。
- 若 mAP50 < 0.55，先查 `data.yaml` 的 `path` 是否写对、`labels` 是否与 `images` 一一对应。
- 若只跑了 79 轮就结束，说明漏了 `patience=200`。

单工作点性能（conf=0.25、IoU≥0.5、全 test 集 840 个真值框）：`TP=535 FP=238 FN=305 → P=0.692 R=0.637 F1=0.663`。

在 `logs/results_v2_200ep.csv` 里有逐轮的 P/R/mAP，可直接与自己的结果逐轮比对。

---

## 6. 只做推理验证（不训练）

```python
from ultralytics import YOLO
m = YOLO("weights/mwpd_yolo11s_v2.pt")
print(m.names)                                  # {0: 'pothole'}
r = m.predict("dataset/mwpd/images/test/", conf=0.25, imgsz=640, save=True)[0]
print(len(r.boxes))
```

权重校验：`SHA256 = 6C35FFC0FB59A288B700A9D6C66D1BE9B58B881FCBECD6E300A1BE4ABE37B5F0`，大小 18.31 MB。

---

## 7. 数据集是怎么来的（如需从原始数据重建）

原始数据为 Roboflow 导出的 `Multi-Weather Pothole Detection (MWPD)`（3087 张、8104 框、train/valid/test = 2730/260/97）。它有两个问题：

1. **数据泄漏**：每张源图被增强成多份后随机划分，导致 94 个 test 场景组中有 **83 个**与 train 重合；
2. **增强损坏**：Roboflow 的椒盐噪声（5%）与强模糊把部分图像破坏到不可辨识。

重建方式：

```bash
python code/prepare_mwpd.py --src <MWPD 原始目录> --out <输出目录> --dry-run   # 先看计划
python code/prepare_mwpd.py --src <MWPD 原始目录> --out <输出目录>
```

处理逻辑：按源图（视频号 / 采集会话 / 图片 ID）归组 → 整组分配划分（杜绝泄漏）→ 按脉冲噪声、过曝、模糊阈值剔除 744 张 → 输出 YOLO + COCO 两种格式及质量报告。

---

## 8. 已知限制（不是复现失败）

- 模型只有 `pothole` 一类；`config.yaml` 里若写了 `[pothole, crack]`，`crack` 永远不会被检出。
- 训练图像是 Roboflow 的**拉伸式** 640×640（非等比），自己预处理时需保持同一策略，否则框会系统性偏移。
- 漏检集中于面积 <1% 的小目标（占漏检 49.8%），与亮度/清晰度无关；输出框普遍略大于真值框（标注风格如此）。
