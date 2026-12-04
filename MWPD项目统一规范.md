# MWPD 坑洞检测项目统一规范

**版本：** v1.0  
**状态：** 团队统一基线  
**项目名称：** 基于 MWPD 的多天气路面坑洞检测与视觉风险分级系统  
**数据集：** Multi-Weather Pothole Detection (MWPD)，Version 1  
**数据集 DOI：** 10.17632/d4n32gbmk4.1

> 本文档只定义全组必须统一的事项。接口字段、枚举值、坐标格式和模型交付内容确定后，前后端与训练可以并行开发。

## 1. 项目边界

### 1.1 核心流程

```text
上传道路图片
→ YOLO 检测 pothole
→ 返回检测框、置信度和坑洞数量
→ 计算视觉风险分数
→ 人工确认或拒绝
→ 保存记录并导出 CSV
```

### 1.2 MVP 必须实现

- 单张 JPG/JPEG/PNG 图片上传；
- `pothole` 单类别目标检测；
- 原图和带检测框的结果图；
- 检测框、置信度、坑洞数量；
- 视觉风险分数和风险等级；
- 检测记录保存与查询；
- 人工审核；
- CSV 导出。

### 1.3 第一版不实现

- 视频、GPS、路线巡检；
- 坑洞真实深度或物理尺寸；
- 多帧去重；
- 天气自动分类；
- 自动派发维修工单；
- AWS、任务队列和用户权限系统。

> CivicLens 仅作为产品思路参考，不作为本项目的代码或架构依赖。

## 2. 统一技术栈

| 模块 | 统一方案 |
|---|---|
| Python | 3.11 |
| 模型 | Ultralytics YOLO，加载 `models/best.pt` |
| 后端 | FastAPI |
| 数据库 | SQLite |
| 图像处理 | Pillow + OpenCV |
| 前端 | Streamlit |
| 测试 | pytest |
| 文件存储 | 本地目录 |

## 3. 统一业务枚举

### 3.1 类别

```text
pothole
```

全项目统一使用小写 `pothole`。模型中的类别名称必须与其完全一致。

### 3.2 天气条件

```text
unknown
day
twilight
night
rain
```

天气条件由上传者手动选择，第一版不做自动判断。

### 3.3 审核状态

```text
pending       等待人工确认
confirmed     人工确认为有效坑洞
rejected      人工确认为误检
```

### 3.4 风险等级

```text
none
low
medium
high
```

没有检测结果时，风险等级为 `none`。

## 4. 统一数据结构

### 4.1 边界框

接口和数据库统一使用相对于原图宽高归一化的左上角、右下角坐标：

```json
{
  "x1": 0.20,
  "y1": 0.50,
  "x2": 0.45,
  "y2": 0.80
}
```

约束：

```text
0 <= x1 < x2 <= 1
0 <= y1 < y2 <= 1
```

YOLO 标签到该格式的转换由模型适配层完成，其他模块不得直接处理 YOLO 原始坐标。

### 4.2 单个检测结果

```json
{
  "id": "det_001",
  "class_name": "pothole",
  "confidence": 0.87,
  "bbox": {
    "x1": 0.20,
    "y1": 0.50,
    "x2": 0.45,
    "y2": 0.80
  },
  "area_ratio": 0.075,
  "risk_score": 69,
  "risk_level": "medium"
}
```

字段约束：

| 字段 | 类型 | 约束 |
|---|---|---|
| `class_name` | string | 固定为 `pothole` |
| `confidence` | number | `0～1` |
| `area_ratio` | number | `0～1` |
| `risk_score` | integer | `0～100` |
| `risk_level` | string | `none/low/medium/high` |

### 4.3 一次图片检测

```json
{
  "id": "insp_001",
  "original_filename": "road_night_001.jpg",
  "weather_condition": "night",
  "pothole_count": 1,
  "risk_level": "medium",
  "review_status": "pending",
  "original_url": "/uploads/insp_001.jpg",
  "annotated_url": "/annotated/insp_001.jpg",
  "model_name": "yolov8n-mwpd",
  "model_version": "v1",
  "created_at": "2026-12-03T10:30:00Z",
  "detections": []
}
```

## 5. 风险分数统一规则

视觉风险分数只用于图片结果排序，不代表真实坑洞深度或工程严重程度。

```text
area_ratio = (x2 - x1) × (y2 - y1)

risk_score = round(
    65 × min(area_ratio / 0.10, 1.0)
  + 35 × confidence
)
```

等级划分：

```text
0～39   low
40～69  medium
70～100 high
```

图片有多个检测结果时，图片整体风险等级取最高的单个坑洞风险等级。

## 6. 数据库统一结构

### 6.1 `inspections`

| 字段 | 说明 |
|---|---|
| `id` | 检测任务 ID，UUID 字符串 |
| `original_filename` | 用户上传的文件名 |
| `stored_filename` | 本地保存的文件名 |
| `annotated_filename` | 标注结果文件名 |
| `image_width` | 原图宽度 |
| `image_height` | 原图高度 |
| `weather_condition` | 天气枚举 |
| `pothole_count` | 坑洞数量 |
| `risk_level` | 图片整体风险等级 |
| `review_status` | 审核状态 |
| `review_note` | 人工备注 |
| `model_name` | 模型名称 |
| `model_version` | 模型版本 |
| `created_at` | UTC ISO 8601 时间 |

### 6.2 `detections`

| 字段 | 说明 |
|---|---|
| `id` | 检测框 ID |
| `inspection_id` | 外键，指向 `inspections.id` |
| `class_name` | 固定为 `pothole` |
| `confidence` | 置信度 |
| `x1`, `y1`, `x2`, `y2` | 归一化边界框 |
| `area_ratio` | 检测框相对面积 |
| `risk_score` | 0～100 风险分数 |
| `risk_level` | 单个检测框风险等级 |
| `created_at` | UTC ISO 8601 时间 |

## 7. 必需 API 接口

基础路径：

```text
/api/v1
```

### 7.1 健康检查

```http
GET /api/v1/health
```

```json
{
  "status": "ok"
}
```

### 7.2 模型状态

```http
GET /api/v1/model/status
```

```json
{
  "available": true,
  "model_path": "models/best.pt",
  "class_names": ["pothole"],
  "input_size": 640,
  "model_hash": "sha256:..."
}
```

模型不可用时返回 `available: false`，但不能影响健康检查。

### 7.3 上传并检测图片

```http
POST /api/v1/inspections
Content-Type: multipart/form-data
```

表单字段：

| 字段 | 必填 | 说明 |
|---|---|---|
| `image` | 是 | JPG/JPEG/PNG，最大 10 MB |
| `weather_condition` | 否 | 默认 `unknown` |

成功响应：`201 Created`

```json
{
  "id": "insp_001",
  "pothole_count": 1,
  "risk_level": "medium",
  "review_status": "pending",
  "original_url": "/uploads/insp_001.jpg",
  "annotated_url": "/annotated/insp_001.jpg",
  "detections": [
    {
      "id": "det_001",
      "class_name": "pothole",
      "confidence": 0.87,
      "bbox": {
        "x1": 0.20,
        "y1": 0.50,
        "x2": 0.45,
        "y2": 0.80
      },
      "area_ratio": 0.075,
      "risk_score": 69,
      "risk_level": "medium"
    }
  ]
}
```

### 7.4 查询检测列表

```http
GET /api/v1/inspections
```

可选查询参数：

```text
weather_condition
risk_level
review_status
date_from
date_to
```

### 7.5 查询单个检测

```http
GET /api/v1/inspections/{id}
```

### 7.6 人工审核

```http
PATCH /api/v1/inspections/{id}/review
Content-Type: application/json
```

请求：

```json
{
  "review_status": "confirmed",
  "review_note": "现场图片确认存在坑洞"
}
```

响应返回更新后的检测任务。

### 7.7 导出 CSV

```http
GET /api/v1/export.csv
```

支持与列表查询相同的筛选参数。

### 7.8 删除检测记录

```http
DELETE /api/v1/inspections/{id}
```

删除数据库记录及对应的原图、标注图。

## 8. 统一错误格式

```json
{
  "detail": "错误说明"
}
```

接口状态码：

| 状态码 | 场景 |
|---|---|
| `400` | 请求参数错误 |
| `404` | 检测记录不存在 |
| `413` | 图片超过 10 MB |
| `422` | 图片格式或字段不合法 |
| `503` | 模型文件未就绪或无法加载 |

模型未交付时，上传接口返回 `503`，不得退回模拟结果冒充真实检测。

## 9. 本地文件目录

```text
storage/
├── uploads/{inspection_id}.jpg
└── annotated/{inspection_id}.jpg
```

要求：

- 原图只保存，不覆盖；
- 标注图尺寸与原图一致；
- 使用 UUID 生成文件名；
- 数据库只保存相对路径，不保存本机绝对路径。

## 10. 模型交付规范

角色 A 统一交付：

```text
handoff/
├── best.pt
├── data.yaml
├── metrics.json
├── test_manifest.csv
├── threshold_recommendation.json
└── known_failures.md
```

其中：

- `best.pt` 必须是 MWPD 训练模型，类别名必须为 `pothole`；
- `data.yaml` 必须包含训练、验证和测试集路径及类别名称；
- `metrics.json` 必须包含 Precision、Recall、mAP50、mAP50-95 和输入尺寸；
- `test_manifest.csv` 固定最终验收使用的测试图片；
- `threshold_recommendation.json` 提供置信度、NMS 和输入尺寸；
- `known_failures.md` 记录夜间、雨天和小目标等已知失败情况。

## 11. 统一验收条件

1. 项目在未放入模型时可以启动，模型接口返回未就绪；
2. 放入 `best.pt` 后，模型接口显示已加载且类别为 `pothole`；
3. 上传图片后能返回检测框、置信度、数量、风险分数和结果图；
4. 原图与结果图尺寸一致；
5. 检测结果和审核状态刷新后不丢失；
6. 列表筛选和 CSV 导出结果一致；
7. 白天、黄昏、夜间、雨天至少各测试一张图片；
8. 无坑洞图片能正常返回 `pothole_count: 0`、`risk_level: "none"`；
9. 模型不可用时返回明确错误，不崩溃、不伪造检测结果；
10. 至少记录一张漏检和一张误检作为已知限制。

## 12. 不可擅自修改的统一项

以下内容如要修改，必须全组确认：

- 类别名 `pothole`；
- 天气、审核和风险状态枚举；
- 边界框 `x1/y1/x2/y2` 归一化格式；
- API 路径和字段名称；
- 风险评分公式和等级阈值；
- 数据库表及字段；
- 模型交付目录和文件格式。
