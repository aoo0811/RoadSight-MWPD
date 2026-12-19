from __future__ import annotations

import sys
from pathlib import Path

import httpx
import streamlit as st

FRONTEND_DIR = Path(__file__).resolve().parent
if str(FRONTEND_DIR) not in sys.path:
    sys.path.insert(0, str(FRONTEND_DIR))

from ui_theme import empty_state, inject_theme, kpi_grid, page_header

API_BASE_URL = "http://127.0.0.1:8000"

WEATHER_LABELS = {
    "未指定": "unknown",
    "白天": "day",
    "黄昏": "twilight",
    "夜间": "night",
    "雨天": "rain",
}

RISK_LABELS = {
    "none": "未发现",
    "low": "低风险",
    "medium": "中风险",
    "high": "高风险",
}

RISK_COLORS = {
    "none": "#64748b",
    "low": "#15803d",
    "medium": "#c2410c",
    "high": "#b91c1c",
}

WEATHER_DISPLAY = {
    value: label
    for label, value in WEATHER_LABELS.items()
}

REVIEW_LABELS = {
    "pending": "待审核",
    "confirmed": "已确认",
    "rejected": "误检",
}

st.set_page_config(
    page_title="MWPD 路面坑洞检测",
    page_icon="🛣️",
    layout="wide",
    initial_sidebar_state="expanded",
)

inject_theme()


def check_api() -> bool:
    try:
        response = httpx.get(
            f"{API_BASE_URL}/api/v1/health",
            timeout=5.0,
        )
        return response.status_code == 200
    except httpx.HTTPError:
        return False


online = check_api()
page_header(
    "图片检测",
    "上传道路图片，自动定位疑似坑洞并生成视觉风险提示。",
    eyebrow="MULTI-WEATHER POTHOLE DETECTION",
    api_online=online,
)

if not online:
    empty_state(
        "暂时无法执行检测",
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
        支持 JPG、JPEG 和 PNG，单张图片最大 10 MB。
        上传内容会先执行格式与完整性校验。
    </div>
    """,
    unsafe_allow_html=True,
)

st.markdown('<div class="cl-section-title">上传道路图片</div>', unsafe_allow_html=True)

with st.form("upload_form", clear_on_submit=False):
    left, right = st.columns([2, 1])

    with left:
        uploaded_file = st.file_uploader(
            "选择图片",
            type=["jpg", "jpeg", "png"],
            help="支持 JPG、JPEG、PNG，最大 10 MB。",
        )

    with right:
        weather_label = st.selectbox(
            "拍摄环境",
            options=list(WEATHER_LABELS),
            index=0,
        )

    submitted = st.form_submit_button(
        "开始检测",
        type="primary",
        use_container_width=True,
    )

if submitted:
    # 新请求开始时移除上一次结果，失败时不再显示旧图片结果。
    st.session_state.pop("inspection_result", None)
    if uploaded_file is None:
        st.warning("请先上传一张道路图片。")
    else:
        with st.spinner("正在执行检测并生成标注结果..."):
            try:
                response = httpx.post(
                    f"{API_BASE_URL}/api/v1/inspections",
                    files={
                        "image": (
                            uploaded_file.name,
                            uploaded_file.getvalue(),
                            uploaded_file.type
                            or "application/octet-stream",
                        )
                    },
                    data={
                        "weather_condition": WEATHER_LABELS[
                            weather_label
                        ]
                    },
                    timeout=120.0,
                )

                if response.status_code == 201:
                    st.session_state["inspection_result"] = (
                        response.json()
                    )
                else:
                    try:
                        detail = response.json().get(
                            "detail",
                            response.text,
                        )
                    except ValueError:
                        detail = response.text

                    st.error(f"检测失败：{detail}")

            except httpx.HTTPError as exc:
                st.error(f"无法连接后端服务：{exc}")


result = st.session_state.get("inspection_result")

if result:
    if result.get("model_name") == "mock":
        st.markdown(
            """
            <div class="cl-info-strip" style="border-left-color:#f97316;">
                当前使用模拟检测器，检测框不是真实模型输出。
                该模式仅用于验证上传、风险评分和数据保存流程。
            </div>
            """,
            unsafe_allow_html=True,
        )

    risk_level = result["risk_level"]
    risk_label = RISK_LABELS.get(risk_level, risk_level)
    risk_color = RISK_COLORS.get(risk_level, "#64748b")

    st.markdown(
        '<div class="cl-section-title">检测结果</div>',
        unsafe_allow_html=True,
    )

    kpi_grid(
        [
            ("坑洞数量", f'{result["pothole_count"]} 个', "当前图片", False),
            (
                "整体风险",
                risk_label,
                "视觉风险提示",
                risk_level == "high",
            ),
            (
                "图片尺寸",
                f'{result["image_width"]} × {result["image_height"]}',
                "原始分辨率",
                False,
            ),
            (
                "审核状态",
                REVIEW_LABELS.get(
                    result["review_status"],
                    result["review_status"],
                ),
                "可在检测记录中处理",
                False,
            ),
        ]
    )

    st.markdown(
        f"""
        <div class="cl-record-summary" style="border-left:4px solid {risk_color};">
            当前图片风险等级为
            <strong style="color:{risk_color};">{risk_label}</strong>。
            该结果仅用于视觉排序，不代表真实坑洞深度或工程严重程度。
        </div>
        """,
        unsafe_allow_html=True,
    )

    original_tab, annotated_tab = st.tabs(
        ["原始图片", "检测结果图"]
    )

    with original_tab:
        st.image(
            f'{API_BASE_URL}{result["original_url"]}',
            use_container_width=True,
        )

    with annotated_tab:
        st.image(
            f'{API_BASE_URL}{result["annotated_url"]}',
            use_container_width=True,
        )

    st.markdown(
        '<div class="cl-section-title">检测明细</div>',
        unsafe_allow_html=True,
    )

    detections = result.get("detections", [])

    if not detections:
        empty_state(
            "当前图片未检测到坑洞",
            "记录已经保存，可以继续查看原图或返回检测记录页面。",
        )
    else:
        rows = []
        for index, detection in enumerate(detections, start=1):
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

    with st.expander("查看技术信息"):
        st.json(
            {
                "检测记录 ID": result["id"],
                "拍摄环境": WEATHER_DISPLAY.get(
                    result["weather_condition"],
                    result["weather_condition"],
                ),
                "模型": result["model_name"],
                "模型版本": result["model_version"],
                "审核状态": REVIEW_LABELS.get(
                    result["review_status"],
                    result["review_status"],
                ),
                "创建时间": result["created_at"],
            }
        )
