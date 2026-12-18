from __future__ import annotations

from html import escape

import streamlit as st


THEME_CSS = """
<style>
:root {
    --navy: #0b1f3a;
    --navy-2: #17345b;
    --ink: #172033;
    --muted: #64748b;
    --line: #dde5ee;
    --page: #eef2f6;
    --orange: #f97316;
}

.stApp {
    background: var(--page);
    color: var(--ink);
}

header[data-testid="stHeader"] {
    background: transparent;
}

[data-testid="stAppDeployButton"],
[data-testid="stMainMenu"],
#MainMenu,
footer {
    visibility: hidden;
}

[data-testid="stToolbar"],
[data-testid="collapsedControl"],
[data-testid="stExpandSidebarButton"] {
    visibility: visible !important;
}

[data-testid="collapsedControl"],
[data-testid="stExpandSidebarButton"] {
    display: flex !important;
    z-index: 999999;
}

[data-testid="stSidebarCollapseButton"] button {
    color: #dce8f7 !important;
}

.block-container {
    max-width: 1280px;
    padding-top: 2rem;
    padding-bottom: 3rem;
}

[data-testid="stSidebar"] {
    background: var(--navy);
}

[data-testid="stSidebar"] * {
    color: #dce8f7;
}

[data-testid="stSidebarNav"] a {
    border-radius: 10px;
    margin: 2px 8px;
}

[data-testid="stSidebarNav"] a:hover {
    background: #17345b;
}

[data-testid="stSidebarNav"] a[aria-current="page"] {
    background: #17345b;
    box-shadow: inset 3px 0 0 var(--orange);
}

h1, h2, h3 {
    color: var(--ink);
    letter-spacing: -0.025em;
}

.cl-page-head {
    display: flex;
    justify-content: space-between;
    gap: 1rem;
    align-items: flex-start;
    margin-bottom: 1.5rem;
}

.cl-eyebrow {
    color: #64748b;
    font-size: 0.69rem;
    font-weight: 800;
    letter-spacing: 0.15em;
    margin-bottom: 0.45rem;
}

.cl-title {
    color: var(--ink);
    font-size: 2rem;
    font-weight: 850;
    line-height: 1.18;
    margin: 0;
}

.cl-subtitle {
    color: var(--muted);
    font-size: 0.9rem;
    margin-top: 0.45rem;
}

.cl-api-ok,
.cl-api-offline {
    display: inline-flex;
    align-items: center;
    gap: 0.55rem;
    border-radius: 12px;
    background: #ffffff;
    border: 1px solid var(--line);
    padding: 0.65rem 0.85rem;
    color: #475569;
    font-size: 0.75rem;
    white-space: nowrap;
}

.cl-api-ok::before,
.cl-api-offline::before {
    content: "";
    width: 0.5rem;
    height: 0.5rem;
    border-radius: 50%;
}

.cl-api-ok::before {
    background: #22c55e;
    box-shadow: 0 0 0 4px #dcfce7;
}

.cl-api-offline::before {
    background: #ef4444;
    box-shadow: 0 0 0 4px #fee2e2;
}

.cl-kpi-grid {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 0.9rem;
    margin-bottom: 1.1rem;
}

.cl-kpi {
    background: #ffffff;
    border: 1px solid var(--line);
    border-radius: 16px;
    padding: 1rem 1.05rem;
    box-shadow: 0 8px 22px rgba(15, 35, 60, 0.035);
}

.cl-kpi.warn {
    background: #fff7ed;
    border-color: #fed7aa;
}

.cl-kpi-label {
    color: var(--muted);
    font-size: 0.72rem;
    margin-bottom: 0.6rem;
}

.cl-kpi-value {
    color: var(--ink);
    font-size: 1.65rem;
    font-weight: 850;
    line-height: 1;
}

.cl-kpi.warn .cl-kpi-value {
    color: #c2410c;
}

.cl-kpi-hint {
    color: #94a3b8;
    font-size: 0.67rem;
    margin-top: 0.45rem;
}

.cl-section-title {
    color: var(--ink);
    font-size: 1rem;
    font-weight: 800;
    margin: 1.2rem 0 0.75rem;
}

.cl-badge {
    display: inline-flex;
    align-items: center;
    border-radius: 999px;
    padding: 0.28rem 0.58rem;
    font-size: 0.67rem;
    font-weight: 800;
}

.cl-badge.high {
    color: #b91c1c;
    background: #fee2e2;
}

.cl-badge.medium {
    color: #c2410c;
    background: #ffedd5;
}

.cl-badge.low {
    color: #15803d;
    background: #dcfce7;
}

.cl-badge.none,
.cl-badge.pending {
    color: #475569;
    background: #e2e8f0;
}

.cl-badge.confirmed {
    color: #15803d;
    background: #dcfce7;
}

.cl-badge.rejected {
    color: #b91c1c;
    background: #fee2e2;
}

.cl-empty {
    background: #ffffff;
    border: 1px dashed #cbd5e1;
    border-radius: 18px;
    padding: 2.6rem 1.5rem;
    text-align: center;
    margin: 1rem 0;
}

.cl-empty-icon {
    width: 3rem;
    height: 3rem;
    display: grid;
    place-items: center;
    border-radius: 14px;
    margin: 0 auto 0.8rem;
    background: #fff7ed;
    color: #c2410c;
    font-size: 1.2rem;
}

.cl-empty-title {
    color: var(--ink);
    font-weight: 800;
    font-size: 1rem;
}

.cl-empty-text {
    color: var(--muted);
    font-size: 0.8rem;
    margin-top: 0.4rem;
}

.cl-record-summary {
    background: #ffffff;
    border: 1px solid var(--line);
    border-radius: 16px;
    padding: 1rem;
    margin: 0.5rem 0 1rem;
}

div[data-testid="stForm"],
div[data-testid="stExpander"] {
    background: #ffffff;
    border-color: var(--line);
    border-radius: 14px;
}

div[data-testid="stMetric"] {
    background: #ffffff;
    border: 1px solid var(--line);
    border-radius: 14px;
    padding: 0.8rem;
}

div.stButton > button[kind="primary"],
div.stDownloadButton > button[kind="primary"],
button[kind="primary"] {
    background: var(--orange);
    border-color: var(--orange);
    color: #ffffff;
    font-weight: 800;
}

div.stButton > button,
div.stDownloadButton > button {
    border-radius: 9px;
    font-weight: 700;
}

[data-testid="stDataFrame"] {
    border: 1px solid var(--line);
    border-radius: 13px;
    overflow: hidden;
    background: #ffffff;
}

.cl-info-strip {
    background: #ffffff;
    border: 1px solid var(--line);
    border-left: 4px solid var(--orange);
    border-radius: 12px;
    padding: 0.8rem 1rem;
    color: #475569;
    font-size: 0.8rem;
    margin: 0.7rem 0 1rem;
}

.cl-stat-list {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 0.7rem;
    margin: 1rem 0;
}

.cl-stat {
    background: #fbfdff;
    border: 1px solid #e7edf4;
    border-radius: 11px;
    padding: 0.75rem;
}

.cl-stat-label {
    color: #94a3b8;
    font-size: 0.67rem;
}

.cl-stat-value {
    color: var(--ink);
    font-size: 0.92rem;
    font-weight: 800;
    margin-top: 0.3rem;
}

@media (max-width: 900px) {
    .cl-kpi-grid,
    .cl-stat-list {
        grid-template-columns: repeat(2, minmax(0, 1fr));
    }
}
</style>
"""


def inject_theme() -> None:
    st.markdown(THEME_CSS, unsafe_allow_html=True)


def page_header(
    title: str,
    subtitle: str,
    *,
    eyebrow: str = "ROAD ANOMALY MANAGEMENT",
    api_online: bool = True,
) -> None:
    status_class = "cl-api-ok" if api_online else "cl-api-offline"
    status_text = "后端已连接" if api_online else "后端未连接"

    st.markdown(
        f"""
        <div class="cl-page-head">
            <div>
                <div class="cl-eyebrow">{escape(eyebrow)}</div>
                <h1 class="cl-title">{escape(title)}</h1>
                <div class="cl-subtitle">{escape(subtitle)}</div>
            </div>
            <div class="{status_class}">{status_text}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def kpi_grid(
    cards: list[tuple[str, str | int, str, bool]],
) -> None:
    card_html = []
    for label, value, hint, warn in cards:
        css_class = "cl-kpi warn" if warn else "cl-kpi"
        card_html.append(
            f'<div class="{css_class}">'
            f'<div class="cl-kpi-label">{escape(str(label))}</div>'
            f'<div class="cl-kpi-value">{escape(str(value))}</div>'
            f'<div class="cl-kpi-hint">{escape(str(hint))}</div>'
            "</div>"
        )

    st.markdown(
        f'<div class="cl-kpi-grid">{"".join(card_html)}</div>',
        unsafe_allow_html=True,
    )


def empty_state(title: str, text: str, icon: str = "⌕") -> None:
    st.markdown(
        f"""
        <div class="cl-empty">
            <div class="cl-empty-icon">{escape(icon)}</div>
            <div class="cl-empty-title">{escape(title)}</div>
            <div class="cl-empty-text">{escape(text)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def badge(text: str, kind: str) -> str:
    return (
        f'<span class="cl-badge {escape(kind)}">'
        f"{escape(text)}</span>"
    )
