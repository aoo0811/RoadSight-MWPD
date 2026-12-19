from __future__ import annotations

import sys
from html import escape
from pathlib import Path

import httpx
import streamlit as st

FRONTEND_DIR = Path(__file__).resolve().parents[1]
if str(FRONTEND_DIR) not in sys.path:
    sys.path.insert(0, str(FRONTEND_DIR))

from ui_theme import badge, empty_state, inject_theme, kpi_grid, page_header

API_BASE_URL = "http://127.0.0.1:8000"
PAGE_SIZE = 50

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
    page_title="检测记录",
    page_icon="📋",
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
    "检测记录",
    "查看历史检测结果，人工确认有效坑洞或标记误检。",
    api_online=online,
)

if not online:
    empty_state(
        "暂时无法读取检测记录",
        "后端服务未连接。请先启动 FastAPI，再刷新本页面。",
        "!",
    )
    st.code(
        "python -m uvicorn app.main:app --reload",
        language="powershell",
    )
    st.stop()


try:
    stats_response = httpx.get(
        f"{API_BASE_URL}/api/v1/inspections/stats",
        timeout=15.0,
    )
    stats_response.raise_for_status()
    stats = stats_response.json()
except httpx.HTTPError as exc:
    empty_state(
        "检测记录加载失败",
        f"接口请求出现错误：{exc}",
        "!",
    )
    st.stop()


kpi_grid(
    [
        ("累计检测", stats["total"], "全部已保存记录", False),
        ("高风险记录", stats["high_risk"], "建议优先复核", True),
        ("待人工审核", stats["pending_review"], "确认或标记误检", False),
        ("识别坑洞", stats["pothole_total"], "所有图片合计", False),
    ]
)

st.markdown('<div class="cl-section-title">筛选条件</div>', unsafe_allow_html=True)

filter_col_1, filter_col_2, filter_col_3 = st.columns(3)

with filter_col_1:
    weather_label = st.selectbox("拍摄环境", list(WEATHER_VALUES))

with filter_col_2:
    risk_label = st.selectbox("风险等级", list(RISK_VALUES))

with filter_col_3:
    review_label = st.selectbox("审核状态", list(REVIEW_VALUES))

filter_params: dict[str, str] = {}

if WEATHER_VALUES[weather_label] is not None:
    filter_params["weather_condition"] = WEATHER_VALUES[weather_label]

if RISK_VALUES[risk_label] is not None:
    filter_params["risk_level"] = RISK_VALUES[risk_label]

if REVIEW_VALUES[review_label] is not None:
    filter_params["review_status"] = REVIEW_VALUES[review_label]

try:
    probe_response = httpx.get(
        f"{API_BASE_URL}/api/v1/inspections",
        params={
            **filter_params,
            "limit": 1,
            "offset": 0,
        },
        timeout=15.0,
    )
    probe_response.raise_for_status()
except httpx.HTTPError as exc:
    empty_state("筛选失败", f"无法读取筛选结果：{exc}", "!")
    st.stop()

total_records = int(
    probe_response.headers.get(
        "X-Total-Count",
        len(probe_response.json()),
    )
)

if total_records == 0:
    empty_state(
        "没有符合条件的记录",
        "尝试调整拍摄环境、风险等级或审核状态筛选条件。",
    )
    st.stop()

total_pages = max(
    1,
    (total_records + PAGE_SIZE - 1) // PAGE_SIZE,
)
page = st.number_input(
    "页码",
    min_value=1,
    max_value=total_pages,
    value=1,
    step=1,
)

try:
    filtered_response = httpx.get(
        f"{API_BASE_URL}/api/v1/inspections",
        params={
            **filter_params,
            "limit": PAGE_SIZE,
            "offset": (int(page) - 1) * PAGE_SIZE,
        },
        timeout=15.0,
    )
    filtered_response.raise_for_status()
    records = filtered_response.json()
except httpx.HTTPError as exc:
    empty_state("筛选失败", f"无法读取筛选结果：{exc}", "!")
    st.stop()

st.caption(
    f"共找到 {total_records} 条检测记录，"
    f"当前第 {int(page)} / {total_pages} 页"
)

records_by_id: dict[str, dict] = {}
record_labels: dict[str, str] = {}
for record in records:
    risk = RISK_LABELS.get(record["risk_level"], record["risk_level"])
    review = REVIEW_LABELS.get(
        record["review_status"],
        record["review_status"],
    )
    label = (
        f'{record["created_at"]}  |  '
        f'{record["original_filename"]}  |  '
        f'{WEATHER_LABELS.get(record["weather_condition"], record["weather_condition"])}  |  '
        f"{risk}  |  {review}"
    )
    records_by_id[record["id"]] = record
    record_labels[record["id"]] = label

selected_id = st.selectbox(
    "选择一条检测记录",
    options=list(records_by_id),
    format_func=lambda record_id: record_labels[record_id],
)
record = records_by_id[selected_id]

st.markdown(
    f"""
    <div class="cl-record-summary">
        <strong>{escape(record["original_filename"])}</strong>
        <span style="color:#64748b;margin-left:0.7rem;font-size:0.78rem;">
            {escape(record["created_at"])}
        </span>
    </div>
    """,
    unsafe_allow_html=True,
)

kpi_grid(
    [
        ("坑洞数量", f'{record["pothole_count"]} 个', "当前图片", False),
        (
            "图片风险",
            RISK_LABELS.get(record["risk_level"], record["risk_level"]),
            f'最高分 {max((item["risk_score"] for item in record["detections"]), default=0)}',
            record["risk_level"] == "high",
        ),
        (
            "审核状态",
            REVIEW_LABELS.get(
                record["review_status"],
                record["review_status"],
            ),
            "支持人工复核",
            False,
        ),
        (
            "图片尺寸",
            f'{record["image_width"]} × {record["image_height"]}',
            "原始分辨率",
            False,
        ),
    ]
)

st.markdown('<div class="cl-section-title">图片对比</div>', unsafe_allow_html=True)
original_tab, annotated_tab = st.tabs(["原始图片", "检测结果图"])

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

st.markdown('<div class="cl-section-title">检测明细</div>', unsafe_allow_html=True)

if record["detections"]:
    rows = []
    for index, detection in enumerate(record["detections"], start=1):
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

    st.dataframe(rows, use_container_width=True, hide_index=True)
else:
    empty_state(
        "这张图片没有检测到坑洞",
        "检测记录仍然保留，可以继续查看原图或执行人工审核。",
    )

st.markdown('<div class="cl-section-title">人工审核</div>', unsafe_allow_html=True)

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
    confirm_delete = st.checkbox("我确认要删除这条记录")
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
