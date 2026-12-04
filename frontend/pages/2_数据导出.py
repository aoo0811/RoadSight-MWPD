from __future__ import annotations

import csv
from datetime import datetime
from io import StringIO

import httpx
import streamlit as st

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

st.set_page_config(
    page_title="数据导出",
    page_icon="📥",
    layout="wide",
)

st.markdown(
    """
    <style>
    .block-container {
        max-width: 1180px;
        padding-top: 1.8rem;
        padding-bottom: 3rem;
    }

    .page-title {
        font-size: 2rem;
        font-weight: 750;
        color: #0f172a;
        margin-bottom: 0.3rem;
    }

    .page-subtitle {
        color: #64748b;
        margin-bottom: 1.5rem;
    }

    .export-note {
        padding: 0.9rem 1rem;
        border-radius: 10px;
        background: #eff6ff;
        border: 1px solid #93c5fd;
        color: #1e3a8a;
        margin: 1rem 0;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

st.markdown(
    '<div class="page-title">数据导出</div>',
    unsafe_allow_html=True,
)
st.markdown(
    """
    <div class="page-subtitle">
        按拍摄环境、风险等级或审核状态导出检测结果。
    </div>
    """,
    unsafe_allow_html=True,
)

st.markdown(
    """
    <div class="export-note">
        导出的 CSV 中，一行代表一个检测到的坑洞。
        Excel 可以直接打开该文件。
    </div>
    """,
    unsafe_allow_html=True,
)


def api_available() -> bool:
    try:
        response = httpx.get(
            f"{API_BASE_URL}/api/v1/health",
            timeout=5.0,
        )
        return response.status_code == 200
    except httpx.HTTPError:
        return False


if not api_available():
    st.error("无法连接后端服务。")
    st.code(
        "python -m uvicorn app.main:app --reload",
        language="powershell",
    )
    st.stop()


st.markdown("### 筛选条件")

filter_col_1, filter_col_2, filter_col_3 = st.columns(3)

with filter_col_1:
    weather_label = st.selectbox(
        "拍摄环境",
        ["全部", "未指定", "白天", "黄昏", "夜间", "雨天"],
        key="export_weather",
    )

with filter_col_2:
    risk_label = st.selectbox(
        "风险等级",
        ["全部", "未发现", "低风险", "中风险", "高风险"],
        key="export_risk",
    )

with filter_col_3:
    review_label = st.selectbox(
        "审核状态",
        ["全部", "待审核", "已确认", "误检"],
        key="export_review",
    )

WEATHER_VALUES = {
    "未指定": "unknown",
    "白天": "day",
    "黄昏": "twilight",
    "夜间": "night",
    "雨天": "rain",
}

RISK_VALUES = {
    "未发现": "none",
    "低风险": "low",
    "中风险": "medium",
    "高风险": "high",
}

REVIEW_VALUES = {
    "待审核": "pending",
    "已确认": "confirmed",
    "误检": "rejected",
}

params: dict[str, str] = {}

if weather_label != "全部":
    params["weather_condition"] = WEATHER_VALUES[weather_label]

if risk_label != "全部":
    params["risk_level"] = RISK_VALUES[risk_label]

if review_label != "全部":
    params["review_status"] = REVIEW_VALUES[review_label]


try:
    response = httpx.get(
        f"{API_BASE_URL}/api/v1/export.csv",
        params=params,
        timeout=30.0,
    )
    response.raise_for_status()
except httpx.HTTPError as exc:
    st.error(f"获取导出数据失败：{exc}")
    st.stop()


csv_bytes = response.content
csv_text = csv_bytes.decode("utf-8-sig")
reader = csv.DictReader(StringIO(csv_text))
rows = list(reader)

if not rows:
    st.info(
        "当前筛选条件下没有检测数据。"
        "没有坑洞的图片不会产生 CSV 数据行。"
    )
    st.stop()

st.success(f"共找到 {len(rows)} 条坑洞检测记录。")


preview_rows = []
for row in rows[:100]:
    preview_rows.append(
        {
            "记录 ID": row["inspection_id"],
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

st.markdown("### 数据预览")
st.caption(
    f"最多预览前 100 行；实际导出包含全部 {len(rows)} 行。"
)
st.dataframe(
    preview_rows,
    use_container_width=True,
    hide_index=True,
)


timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
filename = f"mwpd_detections_{timestamp}.csv"

st.download_button(
    label="下载完整 CSV",
    data=csv_bytes,
    file_name=filename,
    mime="text/csv",
    type="primary",
    use_container_width=True,
)

with st.expander("查看 CSV 字段"):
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
