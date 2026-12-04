from __future__ import annotations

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
    page_title="检测记录",
    page_icon="📋",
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

    div[data-testid="stMetric"] {
        background: #f8fafc;
        border: 1px solid #e2e8f0;
        border-radius: 12px;
        padding: 0.8rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

st.markdown(
    '<div class="page-title">检测记录</div>',
    unsafe_allow_html=True,
)
st.markdown(
    """
    <div class="page-subtitle">
        查看历史检测结果，人工确认有效坑洞或标记误检。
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
    st.error(
        "无法连接后端服务。请先启动 FastAPI："
    )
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
    )

with filter_col_2:
    risk_label = st.selectbox(
        "风险等级",
        ["全部", "未发现", "低风险", "中风险", "高风险"],
    )

with filter_col_3:
    review_label = st.selectbox(
        "审核状态",
        ["全部", "待审核", "已确认", "误检"],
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

params: dict[str, str | int] = {
    "limit": 200,
    "offset": 0,
}

if weather_label != "全部":
    params["weather_condition"] = WEATHER_VALUES[weather_label]

if risk_label != "全部":
    params["risk_level"] = RISK_VALUES[risk_label]

if review_label != "全部":
    params["review_status"] = REVIEW_VALUES[review_label]


try:
    list_response = httpx.get(
        f"{API_BASE_URL}/api/v1/inspections",
        params=params,
        timeout=15.0,
    )
    list_response.raise_for_status()
    records = list_response.json()
except httpx.HTTPError as exc:
    st.error(f"读取检测记录失败：{exc}")
    st.stop()


if not records:
    st.info("当前筛选条件下没有检测记录。")
    st.stop()


st.caption(f"共找到 {len(records)} 条检测记录")

option_labels = {}
for record in records:
    label = (
        f'{record["created_at"]}  |  '
        f'{record["original_filename"]}  |  '
        f'{WEATHER_LABELS.get(record["weather_condition"], record["weather_condition"])}  |  '
        f'{RISK_LABELS.get(record["risk_level"], record["risk_level"])}  |  '
        f'{REVIEW_LABELS.get(record["review_status"], record["review_status"])}'
    )
    option_labels[label] = record

selected_label = st.selectbox(
    "选择一条检测记录",
    options=list(option_labels),
)

record = option_labels[selected_label]

metric_1, metric_2, metric_3, metric_4 = st.columns(4)

metric_1.metric("坑洞数量", record["pothole_count"])
metric_2.metric(
    "风险等级",
    RISK_LABELS.get(record["risk_level"], record["risk_level"]),
)
metric_3.metric(
    "审核状态",
    REVIEW_LABELS.get(record["review_status"], record["review_status"]),
)
metric_4.metric(
    "图片尺寸",
    f'{record["image_width"]} × {record["image_height"]}',
)

st.markdown("### 图片对比")

original_tab, annotated_tab = st.tabs(
    ["原始图片", "检测结果图"]
)

with original_tab:
    st.image(
        f'{API_BASE_URL}{record["original_url"]}',
        use_container_width=True,
    )

with annotated_tab:
    st.image(
        f'{API_BASE_URL}{record["annotated_url"]}',
        use_container_width=True,
    )

st.markdown("### 检测明细")

if record["detections"]:
    rows = []
    for index, detection in enumerate(
        record["detections"],
        start=1,
    ):
        bbox = detection["bbox"]
        rows.append(
            {
                "序号": index,
                "类别": "坑洞",
                "置信度": round(detection["confidence"], 3),
                "风险分数": detection["risk_score"],
                "风险等级": RISK_LABELS.get(
                    detection["risk_level"],
                    detection["risk_level"],
                ),
                "X1": round(bbox["x1"], 4),
                "Y1": round(bbox["y1"], 4),
                "X2": round(bbox["x2"], 4),
                "Y2": round(bbox["y2"], 4),
            }
        )

    st.dataframe(
        rows,
        use_container_width=True,
        hide_index=True,
    )
else:
    st.info("该图片没有检测到坑洞。")

st.markdown("### 人工审核")

with st.form("review_form"):
    action_label = st.radio(
        "审核结果",
        ["确认有效坑洞", "标记为误检"],
        horizontal=True,
    )
    review_note = st.text_area(
        "审核备注",
        value=record.get("review_note") or "",
        placeholder="例如：现场确认存在坑洞。",
    )
    review_submitted = st.form_submit_button(
        "保存审核结果",
        type="primary",
    )

if review_submitted:
    status_value = (
        "confirmed"
        if action_label == "确认有效坑洞"
        else "rejected"
    )

    try:
        review_response = httpx.patch(
            f'{API_BASE_URL}/api/v1/inspections/{record["id"]}/review',
            json={
                "review_status": status_value,
                "review_note": review_note.strip() or None,
            },
            timeout=15.0,
        )
        review_response.raise_for_status()
        st.success("审核结果已保存。")
        st.rerun()
    except httpx.HTTPError as exc:
        st.error(f"保存审核结果失败：{exc}")

with st.expander("删除这条检测记录"):
    st.warning("删除后，数据库记录、原图和标注图都会被移除。")
    confirm_delete = st.checkbox(
        "我确认要删除这条记录",
    )
    delete_clicked = st.button(
        "确认删除",
        disabled=not confirm_delete,
    )

    if delete_clicked:
        try:
            delete_response = httpx.delete(
                f'{API_BASE_URL}/api/v1/inspections/{record["id"]}',
                timeout=15.0,
            )
            delete_response.raise_for_status()
            st.success("检测记录已删除。")
            st.rerun()
        except httpx.HTTPError as exc:
            st.error(f"删除记录失败：{exc}")
