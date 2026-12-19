from __future__ import annotations

import csv
import sys
from datetime import datetime
from io import StringIO
from pathlib import Path

import httpx
import streamlit as st

FRONTEND_DIR = Path(__file__).resolve().parents[1]
if str(FRONTEND_DIR) not in sys.path:
    sys.path.insert(0, str(FRONTEND_DIR))

from ui_theme import empty_state, inject_theme, kpi_grid, page_header

API_BASE_URL = "http://127.0.0.1:8000"

WEATHER_LABELS = {
    "unknown": "未指定",
    "day": "白天",
    "twilight": "黄昏",
    "night": "夜间",
    "rain": "雨天",
}

RISK_LABELS = {
    "none": "未发现",
    "low": "低风险",
    "medium": "中风险",
    "high": "高风险",
}

REVIEW_LABELS = {
    "pending": "待审核",
    "confirmed": "已确认",
    "rejected": "误检",
}

WEATHER_VALUES = {
    "全部": None,
    "未指定": "unknown",
    "白天": "day",
    "黄昏": "twilight",
    "夜间": "night",
    "雨天": "rain",
}

RISK_VALUES = {
    "全部": None,
    "未发现": "none",
    "低风险": "low",
    "中风险": "medium",
    "高风险": "high",
}

REVIEW_VALUES = {
    "全部": None,
    "待审核": "pending",
    "已确认": "confirmed",
    "误检": "rejected",
}

st.set_page_config(
    page_title="数据导出",
    page_icon="📥",
    layout="wide",
    initial_sidebar_state="expanded",
)

inject_theme()


def api_available() -> bool:
    try:
        response = httpx.get(
            f"{API_BASE_URL}/api/v1/health",
            timeout=5.0,
        )
        return response.status_code == 200
    except httpx.HTTPError:
        return False


online = api_available()
page_header(
    "数据导出",
    "按拍摄环境、风险等级或审核状态导出维护清单。",
    eyebrow="ROAD ANOMALY EXPORT",
    api_online=online,
)

if not online:
    empty_state(
        "暂时无法生成导出文件",
        "后端服务未连接。请先启动 FastAPI，再刷新本页面。",
        "!",
    )
    st.code(
        "python -m uvicorn app.main:app --reload",
        language="powershell",
    )
    st.stop()

st.markdown(
    """
    <div class="cl-info-strip">
        CSV 中一行代表一个检测到的坑洞。文件使用 UTF-8 编码，
        可以直接用 Excel 打开。
    </div>
    """,
    unsafe_allow_html=True,
)

st.markdown('<div class="cl-section-title">筛选条件</div>', unsafe_allow_html=True)

filter_col_1, filter_col_2, filter_col_3 = st.columns(3)

with filter_col_1:
    weather_label = st.selectbox(
        "拍摄环境",
        list(WEATHER_VALUES),
        key="export_weather",
    )

with filter_col_2:
    risk_label = st.selectbox(
        "风险等级",
        list(RISK_VALUES),
        key="export_risk",
    )

with filter_col_3:
    review_label = st.selectbox(
        "审核状态",
        list(REVIEW_VALUES),
        key="export_review",
    )

params: dict[str, str] = {}

if WEATHER_VALUES[weather_label] is not None:
    params["weather_condition"] = WEATHER_VALUES[weather_label]

if RISK_VALUES[risk_label] is not None:
    params["risk_level"] = RISK_VALUES[risk_label]

if REVIEW_VALUES[review_label] is not None:
    params["review_status"] = REVIEW_VALUES[review_label]

try:
    response = httpx.get(
        f"{API_BASE_URL}/api/v1/export.csv",
        params=params,
        timeout=30.0,
    )
    response.raise_for_status()
except httpx.HTTPError as exc:
    empty_state("导出数据获取失败", f"接口请求出现错误：{exc}", "!")
    st.stop()

csv_bytes = response.content
csv_text = csv_bytes.decode("utf-8-sig")
rows = list(csv.DictReader(StringIO(csv_text)))

if not rows:
    empty_state(
        "当前条件下没有可导出的数据",
        "请先完成图片检测，或调整拍摄环境、风险和审核状态筛选条件。",
    )
    st.stop()

unique_inspection_count = len({row["inspection_id"] for row in rows})
high_risk_count = sum(
    1 for row in rows if row["risk_level"] == "high"
)
confirmed_count = len(
    {
        row["inspection_id"]
        for row in rows
        if row["review_status"] == "confirmed"
    }
)

kpi_grid(
    [
        ("检测记录", unique_inspection_count, "去重后的图片任务", False),
        ("坑洞数据行", len(rows), "每行对应一个坑洞", False),
        ("高风险坑洞", high_risk_count, "建议优先处理", True),
        ("已确认记录", confirmed_count, "人工审核通过", False),
    ]
)

preview_rows = []
for row in rows[:100]:
    preview_rows.append(
        {
            "记录 ID": row["inspection_id"][:8],
            "原始图片": row["original_filename"],
            "拍摄环境": WEATHER_LABELS.get(
                row["weather_condition"],
                row["weather_condition"],
            ),
            "坑洞数量": row["pothole_count"],
            "图片风险": RISK_LABELS.get(
                row["image_risk_level"],
                row["image_risk_level"],
            ),
            "审核状态": REVIEW_LABELS.get(
                row["review_status"],
                row["review_status"],
            ),
            "置信度": round(float(row["confidence"]), 3),
            "坑洞风险分": row["risk_score"],
            "坑洞风险": RISK_LABELS.get(
                row["risk_level"],
                row["risk_level"],
            ),
        }
    )

st.markdown('<div class="cl-section-title">数据预览</div>', unsafe_allow_html=True)
st.caption(f"最多预览前 100 行；实际导出包含全部 {len(rows)} 行。")
st.dataframe(
    preview_rows,
    use_container_width=True,
    hide_index=True,
)

timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
filename = f"mwpd_detections_{timestamp}.csv"

st.markdown('<div class="cl-section-title">下载文件</div>', unsafe_allow_html=True)
st.download_button(
    label="下载完整 CSV",
    data=csv_bytes,
    file_name=filename,
    mime="text/csv",
    type="primary",
    use_container_width=True,
)

with st.expander("查看 CSV 字段说明"):
    st.code(
        "\n".join(
            [
                "inspection_id：检测记录 ID",
                "original_filename：原始文件名",
                "weather_condition：拍摄环境",
                "pothole_count：图片中的坑洞数量",
                "image_risk_level：图片整体风险",
                "review_status：人工审核状态",
                "detection_id：单个坑洞 ID",
                "confidence：置信度",
                "x1、y1、x2、y2：归一化检测框",
                "risk_score：单个坑洞风险分数",
                "annotated_url：标注图地址",
            ]
        ),
        language="text",
    )
