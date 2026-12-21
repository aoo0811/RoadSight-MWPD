# RoadSight / 路巡智检

基于 MWPD 数据集和 YOLO11s 的多天气道路坑洞检测、人工复核与维护清单导出系统。

## 主要功能

- 上传 JPG、JPEG、PNG 道路图片并校验格式、大小和完整性；
- 上传 MP4、MOV、AVI、MKV 道路视频，按 1 帧/秒抽样并最多分析 12 帧；
- 同一视频的全部抽帧原图与标注图按记录归档，可在检测记录页左右切换或按缩略图浏览；
- 使用与训练一致的 `640×640` 拉伸预处理执行 YOLO 检测；
- 输出检测框、置信度、坑洞数量和视觉风险提示；
- 关联道路名称或路段，并生成是否发现疑似坑洞及是否需要人工复核的结论；
- 生成原图与带框结果图；
- 使用 SQLite 保存检测记录；
- 支持检测记录筛选、分页、人工确认、误检标记和删除；
- 支持按条件导出 CSV；
- 提供模型真实加载状态与真实模型冒烟测试。

前端使用原生 HTML、CSS 和 JavaScript，由 FastAPI 同源托管，不再依赖 Streamlit 或 Node.js 开发服务器。

## 项目结构

```text
app/                FastAPI 后端、检测器、评分与数据库
web/                原生 HTML / CSS / JavaScript 前端
tests/              自动测试
scripts/            模型检查和真实模型冒烟测试
models/             best.pt 模型目录
storage/            本地数据库与上传图片（不提交 Git）
reproduce_mwpd/     数据清洗、训练代码、数据与实验记录
```

## 环境准备

建议使用 Python 3.11 或 3.13。

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

真实模型推理需要 PyTorch。如果尚未安装：

```powershell
python -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
```

项目 `vendor/` 中已包含 Ultralytics 运行时。

## 模型

将模型放置到：

```text
models/best.pt
```

模型类别必须为：

```text
0 = pothole
```

检查模型：

```powershell
python -m scripts.check_model --model models/best.pt --data-yaml reproduce_mwpd/dataset/mwpd/data.yaml
```

真实模型冒烟测试：

```powershell
python -m scripts.smoke_test_model
```

## 启动系统

前后端由同一个 FastAPI 进程提供：

```powershell
python -m uvicorn app.main:app --reload
```

访问前端：

```text
http://127.0.0.1:8000/
```

接口文档：

```text
http://127.0.0.1:8000/docs
```

模型状态：

```text
http://127.0.0.1:8000/api/v1/model/status
```

## 自动测试

```powershell
python -m pytest -q
```

## 数据集

本项目使用 Multi-Weather Pothole Detection（MWPD）数据集：

```text
DOI: 10.17632/d4n32gbmk4.1
```

数据图片不直接提交到普通 Git。`reproduce_mwpd/` 中保留了数据清洗、划分、训练代码与实验记录。
