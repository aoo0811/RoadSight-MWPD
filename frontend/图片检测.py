from __future__ import annotations

import httpx
import streamlit as st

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
    "none": "#6b7280",
    "low": "#15803d",
    "medium": "#c2410c",
    "high": "#b91c1c",
}

st.set_page_config(
    page_title="MWPD 路面坑洞检测",
    page_icon="🛣️",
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

    .hero {
        padding: 1.6rem 1.8rem;
        border-radius: 18px;
        background: linear-gradient(120deg, #172554, #1d4ed8);
        color: white;
        margin-bottom: 1.5rem;
    }

    .hero h1 {
        margin: 0;
        font-size: 2rem;
        line-height: 1.25;
    }

    .hero p {
        margin: 0.55rem 0 0;
        color: #dbeafe;
        font-size: 1rem;
    }

    .section-title {
        margin-top: 0.5rem;
        margin-bottom: 0.8rem;
        font-size: 1.25rem;
        font-weight: 700;
        color: #0f172a;
    }

    .notice {
        padding: 0.8rem 1rem;
        border-radius: 10px;
        background: #fff7ed;
        border: 1px solid #fdba74;
        color: #9a3412;
        margin-bottom: 1rem;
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
    """
    <div class="hero">
        <h1>MWPD 多天气路面坑洞检测</h1>
        <p>上传道路图片，自动标出疑似坑洞，并给出视觉风险提示。</p>
    </div>
    """,
    unsafe_allow_html=True,
)


def check_api() -> dict | None:
    try:
        response = httpx.get(
            f"{API_BASE_URL}/api/v1/health",
            timeout=5.0,
        )
        response.raise_for_status()
        return response.json()
    except httpx.HTTPError:
        return None


api_health = check_api()

if api_health is None:
    st.error(
        "后端服务未启动。请先在另一个 PowerShell 窗口运行："
    )
    st.code(
        "python -m uvicorn app.main:app --reload",
        language="powershell",
    )
    st.stop()


st.markdown(
    '<div class="section-title">上传道路图片</div>',
    unsafe_allow_html=True,
)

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
    if uploaded_file is None:
        st.warning("请先上传一张道路图片。")
    else:
        with st.spinner("正在检测并生成结果..."):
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
                    st.session_state["preview_name"] = (
                        uploaded_file.name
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
            <div class="notice">
                当前使用模拟检测器，检测框不是真实模型结果。
                该模式仅用于验证上传、风险评分和数据保存流程。
            </div>
            """,
            unsafe_allow_html=True,
        )

    risk_level = result["risk_level"]
    risk_label = RISK_LABELS.get(risk_level, risk_level)
    risk_color = RISK_COLORS.get(risk_level, "#6b7280")

    st.markdown(
        '<div class="section-title">检测结果</div>',
        unsafe_allow_html=True,
    )

    metric_1, metric_2, metric_3 = st.columns(3)

    metric_1.metric(
        "坑洞数量",
        result["pothole_count"],
    )
    metric_2.metric(
        "整体风险",
        risk_label,
    )
    metric_3.metric(
        "图片尺寸",
        f'{result["image_width"]} × {result["image_height"]}',
    )

    st.markdown(
        f"""
        <div style="
            margin: 0.8rem 0 1.2rem;
            padding: 0.8rem 1rem;
            border-left: 5px solid {risk_color};
            background: #f8fafc;
            border-radius: 8px;
        ">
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
        '<div class="section-title">检测明细</div>',
        unsafe_allow_html=True,
    )

    detections = result.get("detections", [])

    if not detections:
        st.info("当前图片未检测到坑洞。")
    else:
        rows = []
        for index, detection in enumerate(detections, start=1):
            bbox = detection["bbox"]
            rows.append(
                {
                    "序号": index,
                    "类别": "坑洞",
                    "置信度": round(
                        detection["confidence"],
                        3,
                    ),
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
                "拍摄环境": weather_label,
                "模型": result["model_name"],
                "模型版本": result["model_version"],
                "审核状态": result["review_status"],
                "创建时间": result["created_at"],
            }
        )
