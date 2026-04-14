import sys
import os
import re
import datetime
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
import streamlit as st

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from utils.icons import icon_svg, icon_text
from utils.risk import COLOR_MAP, C_HIGH, C_MID, C_LOW, C_ACCENT, generate_insights
from utils.styles import inject_css, render_sidebar_console, PLT_TEXT, PLT_GRID
from utils.data_loader import init_db, load_sample_docs
from utils.doc_analyzer import analyze_project_docs
from utils.progress_analyzer import build_progress_health, build_change_assessment
from utils.case_matcher import find_similar_cases
from utils.evidence_builder import build_evidence_chain, format_evidence_for_prompt, EvidenceItem
from utils.export_excel import build_project_excel
from utils.export_html import build_project_html
from utils.llm_config import create_llm_client, get_llm_api_key, get_llm_model, get_llm_model_label

PLOTLY_CHART_CONFIG = {
    "displayModeBar": False,
    "displaylogo": False,
}
SOFT_GRID = "rgba(108, 118, 148, 0.08)"
SOFT_GRID_FAINT = "rgba(108, 118, 148, 0.05)"


def _axis_style(showgrid=False, gridcolor=SOFT_GRID, tickfont_color=PLT_TEXT, **overrides):
    axis = dict(
        showgrid=showgrid,
        gridcolor=gridcolor if showgrid else "rgba(0,0,0,0)",
        zeroline=False,
        showline=False,
        linecolor="rgba(0,0,0,0)",
        ticks="",
        tickfont=dict(color=tickfont_color),
    )
    axis.update(overrides)
    return axis


st.set_page_config(page_title="项目详情分析 · 项目风险雷达", layout="wide", initial_sidebar_state="expanded")
inject_css()
render_sidebar_console()
init_db()
load_sample_docs()

st.markdown(f"""
    <div class="hero">
        <div class="hero-scan"></div>
        <div class="hero-glow-left"></div>
        <div class="hero-title"><span class="hero-title-icon">{icon_svg("search", size=24, color="#22b573")}</span> 单项目分析</div>
        <div class="hero-subtitle">
            风险分解 · 证据来源链 · 变更影响评估 · AI 智能诊断 · 报告导出
        </div>
        <div class="hero-tags">
            <span>六维雷达</span><span>证据链</span><span>变更评估</span>
            <span>AI 诊断</span><span>报告导出</span>
        </div>
    </div>
""", unsafe_allow_html=True)

# ── 数据守卫 ──────────────────────────────────────────────────────
if "result" not in st.session_state or "df" not in st.session_state:
    st.markdown(f"""
        <div class="info-card" style="border-left-color:#f0962a;
             background:rgba(240,150,42,0.05);">
            <span class="info-card-icon">{icon_svg("triangle-alert", size=16, color="#f0962a")}</span>
            <span>请先前往「1_数据接入」页面上传或加载数据。</span>
        </div>
    """, unsafe_allow_html=True)
    st.stop()

result     = st.session_state["result"]
df         = st.session_state["df"]
changes    = st.session_state.get("changes")
acceptance = st.session_state.get("acceptance")
payments   = st.session_state.get("payments")
defects    = st.session_state.get("defects")
schedule   = st.session_state.get("schedule")
cases      = st.session_state.get("cases")

# ── 健康评分计算 ──────────────────────────────────────────────────
def _inv(risk_score):
    return round(max(0.0, 100.0 - float(risk_score)), 1)

def calc_cost_deviation(r):
    margin_score   = min(max(r["毛利率"] / 0.30, 0), 1) * 50
    schedule_ratio = r["实际工期"] / max(r["预估工期"], 1)
    schedule_score = max(0, 1 - (schedule_ratio - 1)) * 50
    return round(min(margin_score + schedule_score, 100), 1)

HEALTH_DIMS = ["需求清晰度", "范围稳定度", "排期合理度", "成本工时偏差", "验收可控度", "回款安全度"]

# ── 项目选择 ──────────────────────────────────────────────────────
st.markdown("""
    <style>
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .p3-project-picker-anchor) {
        background-color: var(--secondary-background-color);
        border-radius: var(--radius-lg);
        padding: 22px 22px 18px 22px;
        border: 1px solid rgba(128,128,128,0.12);
        box-shadow: var(--shadow-sm);
        position: relative;
        overflow: hidden;
        animation: fadeInUp 0.35s ease both;
        margin: 6px 0 22px 0;
    }
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .p3-project-picker-anchor):hover {
        transform: translateY(-3px);
        box-shadow: var(--shadow-md);
        border-color: rgba(79,110,247,0.22);
    }
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .p3-project-picker-anchor)::before {
        content: "";
        position: absolute;
        top: 0;
        left: 0;
        right: 0;
        height: 36px;
        background: linear-gradient(180deg, rgba(79,110,247,0.025), transparent);
        pointer-events: none;
    }
    .p3-project-picker-anchor {
        display: none;
    }
    .p3-project-picker-head {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 16px;
        margin-bottom: 12px;
    }
    .p3-project-picker-title-wrap {
        display: flex;
        align-items: center;
        gap: 14px;
    }
    .p3-project-picker-icon {
        width: 44px;
        height: 44px;
        border-radius: 12px;
        display: inline-flex;
        align-items: center;
        justify-content: center;
        font-size: 22px;
        background: rgba(79,110,247,0.10);
        border: 1px solid rgba(79,110,247,0.16);
        box-shadow: inset 0 1px 0 rgba(255,255,255,0.05);
    }
    .p3-project-picker-title {
        color: var(--text-color);
        font-size: 17px;
        font-weight: 800;
        letter-spacing: 0.2px;
        line-height: 1.2;
    }
    .p3-project-picker-sub {
        color: var(--text-color);
        opacity: 0.5;
        font-size: 12px;
        line-height: 1.7;
        margin-top: 4px;
    }
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .p3-project-picker-anchor) .stSelectbox {
        margin: 0;
    }
    .p3-project-picker-meta {
        margin-top: 12px;
        padding-top: 12px;
        border-top: 1px solid rgba(128,128,128,0.10);
        color: var(--text-color);
        opacity: 0.6;
        font-size: 12.5px;
        line-height: 1.7;
    }
    .p3-project-picker-sep {
        display: inline-block;
        margin: 0 8px;
        opacity: 0.28;
    }
    @media (max-width: 760px) {
        .p3-project-picker-head {
            align-items: flex-start;
        }
        .p3-project-picker-title-wrap {
            align-items: flex-start;
        }
        .p3-project-picker-meta {
            line-height: 1.9;
        }
    }
    </style>
""", unsafe_allow_html=True)

project_picker_card = st.container()
with project_picker_card:
    st.markdown('<div class="p3-project-picker-anchor"></div>', unsafe_allow_html=True)
    st.markdown(f"""
        <div class="p3-project-picker-head">
            <div class="p3-project-picker-title-wrap">
                <div class="p3-project-picker-icon">{icon_svg("search", size=22, color="#4f6ef7")}</div>
                <div>
                    <div class="p3-project-picker-title">选择分析项目</div>
                    <div class="p3-project-picker-sub">切换项目后，下方风险分解、证据链与 AI 诊断会自动刷新</div>
                </div>
            </div>
        </div>
    """, unsafe_allow_html=True)
    selected_name = st.selectbox("选择要分析的项目", result["项目名称"].tolist(),
                                  label_visibility="collapsed")

if st.session_state.get("p3_project") != selected_name:
    st.session_state["p3_ai_sections"] = {}
    st.session_state["p3_project"]     = selected_name

row = result[result["项目名称"] == selected_name].iloc[0]
raw = df[df["项目名称"] == selected_name].iloc[0]
pid = raw.get("项目编号", "")

# 计算健康分与毛利风险
health_dims_vals = {
    "需求清晰度":  70.0,
    "范围稳定度":  _inv(row["变更风险"]),
    "排期合理度":  _inv(row["延期风险"]),
    "成本工时偏差": calc_cost_deviation(raw),
    "验收可控度":  _inv(row["验收风险"]),
    "回款安全度":  _inv(row["回款风险"]),
}
health_score     = round(sum(health_dims_vals.values()) / len(health_dims_vals), 1)
gross_margin_val = float(raw.get("毛利率", 0))
margin_risk      = round((1 - min(max(gross_margin_val, 0), 1)) * 100, 1)
level            = row["风险等级"]
badge_class      = {"高风险": "badge-high", "中风险": "badge-medium", "低风险": "badge-low"}[level]
lvl_color        = COLOR_MAP[level]
health_clr       = C_HIGH if health_score < 40 else (C_MID if health_score < 70 else C_LOW)

with project_picker_card:
    st.markdown(
        f"""
            <div class="p3-project-picker-meta">
                当前：<strong>{selected_name}</strong>
                <span class="p3-project-picker-sep">|</span>
                风险等级：<span style="color:{lvl_color};font-weight:700;">{level}</span>
                <span class="p3-project-picker-sep">|</span>
                总风险分：<strong>{row["总风险分"]}</strong>
            </div>
        """,
        unsafe_allow_html=True,
    )

# ══════════════════════════════════════════════════════════════════
# 项目概览：信息卡 + 综合评分
# ══════════════════════════════════════════════════════════════════
st.markdown('<p class="section-title">项目概览</p>', unsafe_allow_html=True)
st.markdown("""
    <style>
    .p3-overview-grid {
        display: grid;
        grid-template-columns: minmax(0, 1.45fr) minmax(360px, 0.95fr);
        gap: 18px;
        align-items: stretch;
        margin: 4px 0 22px 0;
    }
    .p3-overview-card {
        min-height: 338px;
        height: 100%;
        display: flex;
        flex-direction: column;
    }
    .p3-overview-header {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 12px;
        margin-bottom: 16px;
        padding-bottom: 14px;
        border-bottom: 1px solid rgba(128,128,128,0.10);
    }
    .p3-overview-title {
        color: var(--text-color);
        font-size: 16px;
        font-weight: 800;
        letter-spacing: 0.2px;
    }
    .p3-overview-facts {
        display: grid;
        grid-template-columns: repeat(2, minmax(0, 1fr));
        gap: 10px;
        flex: 1;
    }
    .p3-overview-fact {
        background: linear-gradient(180deg, rgba(79,110,247,0.045), rgba(79,110,247,0.02));
        border: 1px solid rgba(128,128,128,0.08);
        border-radius: 12px;
        padding: 12px 14px;
        min-height: 74px;
        display: flex;
        flex-direction: column;
        justify-content: center;
        gap: 7px;
    }
    .p3-overview-fact-label {
        color: var(--text-color);
        opacity: 0.42;
        font-size: 11px;
        letter-spacing: 0.3px;
    }
    .p3-overview-fact-value {
        color: var(--text-color);
        font-size: 14px;
        font-weight: 700;
        line-height: 1.35;
    }
    .p3-overview-score-top {
        display: grid;
        grid-template-columns: 1fr 1px 1fr;
        gap: 16px;
        align-items: center;
        padding-bottom: 16px;
        margin-bottom: 16px;
        border-bottom: 1px solid rgba(128,128,128,0.10);
    }
    .p3-overview-score-divider {
        width: 1px;
        height: 100%;
        background: rgba(128,128,128,0.12);
    }
    .p3-overview-ring-wrap {
        text-align: center;
    }
    .p3-overview-ring {
        width: 78px;
        height: 78px;
        border-radius: 50%;
        margin: 0 auto 8px;
        display: flex;
        align-items: center;
        justify-content: center;
        position: relative;
    }
    .p3-overview-ring::after {
        content: "";
        position: absolute;
        inset: 8px;
        border-radius: 50%;
        background: var(--secondary-background-color);
    }
    .p3-overview-ring-value {
        position: relative;
        z-index: 1;
        font-size: 18px;
        font-weight: 800;
    }
    .p3-overview-ring-label {
        color: var(--text-color);
        opacity: 0.42;
        font-size: 11px;
    }
    .p3-overview-bars {
        display: flex;
        flex-direction: column;
        gap: 11px;
        margin-top: auto;
    }
    .p3-overview-bar-row {
        display: grid;
        grid-template-columns: 84px minmax(0, 1fr) 30px;
        gap: 10px;
        align-items: center;
    }
    .p3-overview-bar-label {
        color: var(--text-color);
        opacity: 0.5;
        font-size: 11px;
        line-height: 1.2;
    }
    .p3-overview-bar-track {
        height: 5px;
        border-radius: 999px;
        background: rgba(128,128,128,0.12);
        overflow: hidden;
    }
    .p3-overview-bar-fill {
        height: 100%;
        border-radius: 999px;
    }
    .p3-overview-bar-value {
        font-size: 11px;
        font-weight: 700;
        text-align: right;
    }
    @media (max-width: 1100px) {
        .p3-overview-grid {
            grid-template-columns: 1fr;
        }
    }
    @media (max-width: 760px) {
        .p3-overview-facts {
            grid-template-columns: 1fr;
        }
    }
    </style>
""", unsafe_allow_html=True)


def overview_fact(label, value_html):
    return (
        '<div class="p3-overview-fact">'
        f'<div class="p3-overview-fact-label">{label}</div>'
        f'<div class="p3-overview-fact-value">{value_html}</div>'
        '</div>'
    )


def overview_ring(label, value, color):
    return (
        '<div class="p3-overview-ring-wrap">'
        f'<div class="p3-overview-ring" '
        f'style="background:conic-gradient({color} {value}%,'
        f' rgba(128,128,128,0.12) {value}%);">'
        f'<span class="p3-overview-ring-value" style="color:{color};">{value}</span>'
        '</div>'
        f'<div class="p3-overview-ring-label">{label}</div>'
        '</div>'
    )


overview_facts_html = "".join([
    overview_fact("客户类型", str(raw["客户类型"])),
    overview_fact("合同金额", f'<span style="font-family:monospace;">¥{float(raw["合同金额"]):,.0f}</span>'),
    overview_fact("项目阶段", str(raw.get("当前阶段", "—"))),
    overview_fact("项目经理", str(raw.get("项目经理", "—"))),
    overview_fact("预估工期", f'{int(raw["预估工期"])} 天'),
    overview_fact("实际工期", f'{int(raw["实际工期"])} 天'),
    overview_fact(
        "毛利率",
        f'<span style="color:{"#22b573" if gross_margin_val >= 0.25 else "#f04f5f"};">'
        f'{round(gross_margin_val * 100, 1)}%</span>',
    ),
    overview_fact(
        "回款比例",
        f'<span style="color:{"#22b573" if raw["回款比例"] >= 0.7 else "#f0962a"};">'
        f'{round(raw["回款比例"] * 100, 1)}%</span>',
    ),
])

overview_bar_rows_html = ""
for dim, v in health_dims_vals.items():
    bar_clr = "#22b573" if v >= 70 else ("#f0962a" if v >= 40 else "#f04f5f")
    overview_bar_rows_html += (
        '<div class="p3-overview-bar-row">'
        f'<div class="p3-overview-bar-label">{dim}</div>'
        '<div class="p3-overview-bar-track">'
        f'<div class="p3-overview-bar-fill" '
        f'style="width:{v}%;background:{bar_clr};box-shadow:1px 0 6px {bar_clr}66;"></div>'
        '</div>'
        f'<div class="p3-overview-bar-value" style="color:{bar_clr};">{int(v)}</div>'
        '</div>'
    )

risk_pct = int(row["总风险分"])
health_pct = int(health_score)

st.markdown(f"""
    <div class="p3-overview-grid">
        <div class="metric-card p3-overview-card" style="text-align:left;padding:24px 22px;">
            <div class="p3-overview-header">
                <div class="p3-overview-title">{selected_name}</div>
                <span class="risk-badge {badge_class}">{level}</span>
            </div>
            <div class="p3-overview-facts">
                {overview_facts_html}
            </div>
        </div>
        <div class="metric-card p3-overview-card" style="padding:24px 20px;">
            <div class="p3-overview-score-top">
                {overview_ring("总风险分", risk_pct, lvl_color)}
                <div class="p3-overview-score-divider"></div>
                {overview_ring("健康评分", health_pct, health_clr)}
            </div>
            <div class="p3-overview-bars">
                {overview_bar_rows_html}
            </div>
        </div>
    </div>
""", unsafe_allow_html=True)

# ══════════════════════════════════════════════════════════════════
# 单项目风险预警
# ══════════════════════════════════════════════════════════════════
_p3_high = []
_p3_mid  = []

if row["总风险分"] >= 70:
    _p3_high.append(f"综合风险分 {row['总风险分']} 分，已达高风险阈值（≥70），需立即关注")
elif row["总风险分"] >= 40:
    _p3_mid.append(f"综合风险分 {row['总风险分']} 分，处于中风险区间（40~70），建议跟踪")

if row["延期风险"] > 60:
    _p3_high.append(f"延期风险 {int(row['延期风险'])} 分：实际工期已大幅超出预估，交付存在严重风险")
if row["回款风险"] > 60:
    _p3_high.append(f"回款风险 {int(row['回款风险'])} 分：回款比例偏低，资金回收存在较大隐患")
if row["质量风险"] > 60:
    _p3_high.append(f"质量风险 {int(row['质量风险'])} 分：缺陷数量较多，质量压力显著")
if row["变更风险"] > 60:
    _p3_mid.append(f"变更风险 {int(row['变更风险'])} 分：需求变更频繁，范围蔓延风险较高")
if row["验收风险"] > 60:
    _p3_mid.append(f"验收风险 {int(row['验收风险'])} 分：验收争议或延迟较多，交付验收存在阻碍")

_p3_has_alert = bool(_p3_high or _p3_mid)
_p3_exp_label = (
    f"风险预警  {len(_p3_high)} 条高风险 · {len(_p3_mid)} 条中风险需关注"
    if _p3_has_alert else "风险预警  当前项目无预警"
)

with st.expander(_p3_exp_label, expanded=_p3_has_alert):
    if not _p3_has_alert:
        st.markdown(f"""
            <div style="display:flex;align-items:center;gap:10px;padding:8px 4px;">
                <span>{icon_svg("circle-check", size=18, color="#22b573")}</span>
                <span style="color:#22b573;font-size:13px;font-weight:600;">
                    该项目各风险维度均在正常范围内，暂无需特别关注。
                </span>
            </div>
        """, unsafe_allow_html=True)
    else:
        if _p3_high:
            _ph_items = "".join(
                f'<div style="display:flex;align-items:flex-start;gap:10px;padding:8px 0;'
                f'border-bottom:1px solid rgba(240,79,95,0.10);">'
                f'<span style="background:#f04f5f;color:#fff;font-size:10px;font-weight:700;'
                f'padding:2px 7px;border-radius:10px;white-space:nowrap;flex-shrink:0;'
                f'margin-top:1px;">高风险</span>'
                f'<span style="color:var(--text-color);font-size:13px;opacity:0.85;'
                f'line-height:1.6;">{a}</span></div>'
                for a in _p3_high
            )
            st.markdown(f"""
                <div style="background:rgba(240,79,95,0.05);border-radius:var(--radius-md);
                            padding:14px 18px;border:1px solid rgba(240,79,95,0.18);
                            border-left:4px solid #f04f5f;margin-bottom:10px;">
                    <div style="color:#f04f5f;font-size:12px;font-weight:700;
                                letter-spacing:0.5px;margin-bottom:8px;">
                        {icon_svg("triangle-alert", size=14, color="#f04f5f")} 高风险预警（{len(_p3_high)} 条）
                    </div>
                    {_ph_items}
                </div>
            """, unsafe_allow_html=True)
        if _p3_mid:
            _pm_items = "".join(
                f'<div style="display:flex;align-items:flex-start;gap:10px;padding:8px 0;'
                f'border-bottom:1px solid rgba(240,150,42,0.10);">'
                f'<span style="background:#f0962a;color:#fff;font-size:10px;font-weight:700;'
                f'padding:2px 7px;border-radius:10px;white-space:nowrap;flex-shrink:0;'
                f'margin-top:1px;">中风险</span>'
                f'<span style="color:var(--text-color);font-size:13px;opacity:0.85;'
                f'line-height:1.6;">{a}</span></div>'
                for a in _p3_mid
            )
            st.markdown(f"""
                <div style="background:rgba(240,150,42,0.05);border-radius:var(--radius-md);
                            padding:14px 18px;border:1px solid rgba(240,150,42,0.18);
                            border-left:4px solid #f0962a;">
                    <div style="color:#f0962a;font-size:12px;font-weight:700;
                                letter-spacing:0.5px;margin-bottom:8px;">
                        {icon_svg("circle-dot", size=14, color="#f0962a")} 中风险提示（{len(_p3_mid)} 条）
                    </div>
                    {_pm_items}
                </div>
            """, unsafe_allow_html=True)

# ── 全局数据预计算（tabs 渲染前，保证所有 tab 都能访问）────────────
_max_risk_dim = max(
    [("延期", row["延期风险"]), ("变更", row["变更风险"]), ("质量", row["质量风险"]),
     ("验收", row["验收风险"]), ("回款", row["回款风险"]), ("毛利", margin_risk)],
    key=lambda x: x[1]
)
_risk_summary = f"总分 {row['总风险分']} · 最高维度：{_max_risk_dim[0]}风险 {int(_max_risk_dim[1])} 分"

# ── 任务进展快照预计算 ────────────────────────────────────────────
_ph = build_progress_health(pid, schedule, changes, defects, acceptance, payments)

_LEVEL_CLR = {"低": C_LOW, "中": C_MID, "高": C_HIGH,
              "良好": C_LOW, "存在逾期": C_MID, "严重逾期": C_HIGH,
              "已通过": C_LOW, "进行中": C_MID, "未通过": C_HIGH,
              "待验收": "#888ea8", "—": "#888ea8"}

_ph_summary = f"进度健康 {_ph.schedule_health} 分 · 变更 {_ph.recent_change_count} 次 · 缺陷 {_ph.recent_defect_count} 个"

# ── 工期外推预计算 ────────────────────────────────────────────────
_est_days    = float(raw.get("预估工期", 0))
_actual_days = float(raw.get("实际工期", 0))
_overrun     = _actual_days - _est_days
_overrun_pct = _overrun / max(_est_days, 1)

_milestone_done_pct = None
if schedule is not None and "项目编号" in schedule.columns:
    _sch_p = schedule[schedule["项目编号"] == pid]
    if not _sch_p.empty and "状态" in _sch_p.columns:
        _total_ms = len(_sch_p)
        _done_ms  = int((_sch_p["状态"].isin(["已完成", "完成"])).sum())
        if _total_ms > 0:
            _milestone_done_pct = _done_ms / _total_ms

if _milestone_done_pct is not None and _milestone_done_pct > 0:
    _projected_total = _actual_days / _milestone_done_pct
    _remaining_days  = round(_projected_total - _actual_days)
    _basis_label     = f"基于里程碑进度（{_done_ms}/{_total_ms} 完成，{round(_milestone_done_pct*100)}%）"
elif _est_days > 0 and _actual_days > 0:
    _projected_total = _est_days * (1 + max(_overrun_pct, 0))
    _remaining_days  = max(0, round(_projected_total - _actual_days))
    _basis_label     = f"基于工期超耗率（超耗 {round(_overrun_pct*100,1)}%）"
else:
    _projected_total = None
    _remaining_days  = None
    _basis_label     = ""

# ── 需求文档 & 相似案例预计算 ────────────────────────────────────
_doc_summary = analyze_project_docs(pid)
_doc_header_summary = (
    f"清晰度 {_doc_summary.clarity_score} 分 · 模糊表述 {_doc_summary.fuzzy_count} 处"
    if _doc_summary else "未上传文档"
)

_similar_cases = find_similar_cases(raw, cases, top_n=3) if cases is not None else []
_case_header_summary = (
    f"找到 {len(_similar_cases)} 条相似案例" if _similar_cases
    else ("未加载案例库" if cases is None else "未找到相似案例")
)

# ── 证据链预计算（AI 诊断和证据链 expander 均依赖此数据）─────────
_evidence_chain = build_evidence_chain(
    project_id    = pid,
    project_row   = raw,
    result_row    = row,
    schedule      = schedule,
    changes       = changes,
    defects       = defects,
    acceptance    = acceptance,
    payments      = payments,
    doc_summary   = st.session_state.get("p3_doc_summary"),
    similar_cases = _similar_cases,
)
st.session_state["p3_evidence_chain"] = _evidence_chain

_ev_high = sum(1 for e in _evidence_chain if e.risk_level == "高")
_ev_mid  = sum(1 for e in _evidence_chain if e.risk_level == "中")
_ev_summary = f"共 {len(_evidence_chain)} 条 · 高风险 {_ev_high} · 中风险 {_ev_mid}"

# ── 变更影响评估预计算 ────────────────────────────────────────────
_ca = build_change_assessment(
    project_id=pid,
    changes=changes,
    estimated_days=float(raw["预估工期"]),
    contract_amount=float(raw["合同金额"]),
)

_ca_summary = (
    f"{_ca.chg_count} 次变更 · 影响工期 {int(_ca.impact_days_sum)} 天 · 工期影响比 {_ca.delay_ratio*100:.0f}%"
    if _ca else ("未加载变更记录" if changes is None else "暂无变更记录")
)

SEV_COLOR = {"high": "#f04f5f", "medium": "#f0962a", "low": "#22b573"}
SEV_BG    = {"high": "rgba(240,79,95,0.04)", "medium": "rgba(240,150,42,0.04)",
             "low":  "rgba(34,181,115,0.04)"}
SEV_LABEL = {"high": "高风险", "medium": "中风险", "low": "低风险"}

# ── 风险诊断预计算 ────────────────────────────────────────────────
insights = generate_insights(row, raw)
_high_insights = [i for i in insights if i[0] == "high"]
_insight_summary = f"{len(insights)} 条诊断" + (f" · {len(_high_insights)} 条高风险" if _high_insights else " · 无高风险")

# ── AI 诊断预计算（需在 AI 区块之前）─────────────────────────────
_ai_has_result       = bool(st.session_state.get("p3_ai_sections"))
_ai_expander_summary = "已生成诊断结果" if _ai_has_result else "点击展开后生成"

# ══════════════════════════════════════════════════════════════════
# Tab 0：风险与证据
# ══════════════════════════════════════════════════════════════════
with st.container():

    # ── 风险分解 + 雷达图 ──────────────────────────────────────────
    with st.expander(f"风险分解与雷达图  {_risk_summary}", expanded=True):
        risk_items = [
            ("延期风险", row["延期风险"]),
            ("变更风险", row["变更风险"]),
            ("质量风险", row["质量风险"]),
            ("验收风险", row["验收风险"]),
            ("回款风险", row["回款风险"]),
            ("毛利风险", margin_risk),
        ]
        risk_cols = st.columns(6)
        for col, (label, score) in zip(risk_cols, risk_items):
            clr = C_HIGH if score >= 70 else (C_MID if score >= 40 else C_LOW)
            col.markdown(f"""
                <div class="metric-card" style="padding:14px 10px;">
                    <div class="metric-label" style="font-size:11px;">{label}</div>
                    <div style="color:{clr};font-size:24px;font-weight:800;
                                text-shadow:0 0 16px {clr}44;">{int(score)}</div>
                    <div class="bar-bg">
                        <div style="background:{clr};width:{score}%;height:5px;border-radius:4px;
                                    box-shadow:1px 0 8px {clr}66;"></div>
                    </div>
                </div>
            """, unsafe_allow_html=True)

        radar_labels = ["延期风险", "变更风险", "质量风险", "验收风险", "回款风险", "毛利风险"]
        radar_values = [row["延期风险"], row["变更风险"], row["质量风险"],
                        row["验收风险"], row["回款风险"], margin_risk]
        r_hex     = lvl_color.lstrip("#")
        fill_rgba = f"rgba({int(r_hex[0:2],16)},{int(r_hex[2:4],16)},{int(r_hex[4:6],16)},0.15)"

        fig_radar = go.Figure(go.Scatterpolar(
            r=radar_values + [radar_values[0]],
            theta=radar_labels + [radar_labels[0]],
            fill="toself", fillcolor=fill_rgba,
            line=dict(color=lvl_color, width=2.5),
        ))
        fig_radar.update_layout(
            polar=dict(
                bgcolor="rgba(0,0,0,0)",
                radialaxis=dict(
                    visible=True,
                    range=[0, 100],
                    gridcolor=SOFT_GRID_FAINT,
                    linecolor=SOFT_GRID_FAINT,
                    tickfont=dict(color=PLT_TEXT, size=10),
                    showline=False,
                ),
                angularaxis=dict(
                    gridcolor=SOFT_GRID_FAINT,
                    linecolor=SOFT_GRID_FAINT,
                    tickfont=dict(color=PLT_TEXT, size=12),
                    showline=False,
                ),
            ),
            paper_bgcolor="rgba(0,0,0,0)",
            font=dict(color=PLT_TEXT),
            margin=dict(t=18, b=8, l=34, r=34),
            showlegend=False, height=320,
        )
        st.markdown('<div class="chart-container">', unsafe_allow_html=True)
        st.plotly_chart(fig_radar, use_container_width=True, config=PLOTLY_CHART_CONFIG)
        st.markdown('</div>', unsafe_allow_html=True)

    with st.expander(f"风险诊断说明  {_insight_summary}", expanded=True):
        for severity, title, detail in insights:
            st.markdown(f"""
                <div class="insight-card {severity}">
                    <strong>{title}</strong>：{detail}
                </div>
            """, unsafe_allow_html=True)

    st.markdown(f'<p class="section-title">{icon_text("sparkles", "AI 深度洞察与建议", size=17, color="#a78bfa")}</p>', unsafe_allow_html=True)

    with st.expander(f"AI 诊断建议  {_ai_expander_summary}", expanded=True):
        api_key = get_llm_api_key()
        llm_model = get_llm_model()
        llm_model_label = get_llm_model_label()

        def _build_doc_context(doc_summary) -> str:
            """将文档分析结果序列化为 AI 提示词文本"""
            if doc_summary is None:
                return "（未上传需求文档）"
            lines = [
                f"- 已分析文档：{doc_summary.doc_count} 份",
                f"- 需求清晰度评分：{doc_summary.clarity_score} 分",
                f"- 模糊表述：{doc_summary.fuzzy_count} 处",
            ]
            if doc_summary.all_fuzzy:
                lines.append("- 模糊句子摘录：")
                for fz in doc_summary.all_fuzzy[:3]:
                    lines.append(f'  · 「{fz["sentence"][:60]}」（触发词：{"、".join(fz["fuzzy_words"])}）')
            if doc_summary.all_acc_points:
                lines.append(f"- 验收点（{len(doc_summary.all_acc_points)} 条）：")
                for ap, src in doc_summary.all_acc_points[:3]:
                    lines.append(f"  · {ap[:60]}")
            else:
                lines.append("- 验收点：未识别到明确验收标准")
            if doc_summary.all_risk_factors:
                lines.append("- 文档风险因素：")
                for rf in doc_summary.all_risk_factors:
                    lines.append(f"  · {rf}")
            return "\n".join(lines)

        if not api_key:
            st.markdown(f"""
                <div class="info-card">
                    <span class="info-card-icon">{icon_svg("key", size=16, color="#6681f8")}</span>
                    <span>未检测到 API Key，请在 .env 文件中配置后重启应用，即可启用 {llm_model_label}。</span>
                </div>
            """, unsafe_allow_html=True)
        else:
            if st.button("生成 AI 诊断建议", type="primary"):
                # 计算辅助指标
                _overrun_days = int(raw['实际工期']) - int(raw['预估工期'])
                _overrun_pct  = round(_overrun_days / max(int(raw['预估工期']), 1) * 100, 1)
                _payment_gap  = round((1 - float(raw['回款比例'])) * float(raw['合同金额']))

                prompt = f"""你是一名拥有 10 年以上经验的软件项目管理顾问，专注于软件外包交付风险诊断与经营改善。
你的分析必须严格基于下方提供的项目数据与证据，不得凭空推断。

═══════════════════════════════════════
【项目基本信息】
═══════════════════════════════════════
- 项目名称：{selected_name}
- 客户类型：{raw['客户类型']}
- 合同金额：¥{raw['合同金额']:,.0f}
- 预估工期：{int(raw['预估工期'])} 天　实际工期：{int(raw['实际工期'])} 天
  → 工期超耗：{_overrun_days} 天（{_overrun_pct}%）{"严重超期" if _overrun_pct > 30 else ("超期" if _overrun_pct > 10 else "正常")}
- 毛利率：{round(gross_margin_val*100,1)}%　{"低于健康线（25%）" if gross_margin_val < 0.25 else "正常"}
- 回款比例：{round(raw['回款比例']*100,1)}%　未回款金额约 ¥{_payment_gap:,.0f}
  {"回款严重不足" if raw['回款比例'] < 0.5 else ("回款偏低" if raw['回款比例'] < 0.7 else "正常")}

═══════════════════════════════════════
【五维风险评分（0-100，≥70 为高风险）】
═══════════════════════════════════════
- 综合风险分：{row['总风险分']} 分　等级：{level}　健康评分：{health_score} 分
- 延期风险：{int(row['延期风险'])} 分　{"高" if row['延期风险']>=70 else ("中" if row['延期风险']>=40 else "低")}
- 变更风险：{int(row['变更风险'])} 分　{"高" if row['变更风险']>=70 else ("中" if row['变更风险']>=40 else "低")}
- 质量风险：{int(row['质量风险'])} 分　{"高" if row['质量风险']>=70 else ("中" if row['质量风险']>=40 else "低")}
- 验收风险：{int(row['验收风险'])} 分　{"高" if row['验收风险']>=70 else ("中" if row['验收风险']>=40 else "低")}
- 回款风险：{int(row['回款风险'])} 分　{"高" if row['回款风险']>=70 else ("中" if row['回款风险']>=40 else "低")}
- 毛利风险：{int(margin_risk)} 分　{"高" if margin_risk>=70 else ("中" if margin_risk>=40 else "低")}

═══════════════════════════════════════
【结构化证据链（来自 CSV 数据）】
═══════════════════════════════════════
{format_evidence_for_prompt(st.session_state.get("p3_evidence_chain", []), max_items=20) or "（未上传任务进展数据，暂无证据）"}

═══════════════════════════════════════
【需求文档分析结果】
═══════════════════════════════════════
{_build_doc_context(st.session_state.get("p3_doc_summary"))}

═══════════════════════════════════════
【输出要求】
═══════════════════════════════════════
请严格按以下三段结构输出，不要输出其他内容：

## 风险总结
用 2-3 句话概括该项目当前最突出的风险状态，必须引用具体数字（如风险分、超期天数、回款比例等）。

## 原因分析
列出 3-5 个主要风险成因，每条格式：
- 【风险维度】具体原因描述，需结合证据链中的数据说明。
优先聚焦评分最高（最危险）的维度，成因之间要有逻辑递进关系。

## 管理建议
列出 4-6 条可操作的管理建议，每条格式：
- 【行动方向】具体建议内容，需说明"谁来做、做什么、预期效果"。
建议需覆盖以下维度（按优先级排序）：进度管控、变更管理、质量保障、回款跟进、需求澄清（如适用）。"""

                try:
                    client = create_llm_client(api_key)
                    with st.spinner("AI 正在分析中，请稍候..."):
                        response = client.chat.completions.create(
                            model=llm_model,
                            messages=[{"role": "user", "content": prompt}],
                            temperature=0.4, max_tokens=1500,
                        )
                    ai_text  = response.choices[0].message.content.strip()
                    sections = {"风险总结": "", "原因分析": "", "管理建议": ""}
                    current  = None
                    for line in ai_text.splitlines():
                        line = line.strip()
                        if "风险总结" in line:   current = "风险总结"
                        elif "原因分析" in line: current = "原因分析"
                        elif "管理建议" in line: current = "管理建议"
                        elif current and line:   sections[current] += line + "\n"
                    st.session_state["p3_ai_sections"] = sections
                except ImportError:
                    st.error("请先安装 openai 库：pip install openai")
                except Exception as e:
                    st.error(f"AI 请求失败：{e}")

        ai_sections = st.session_state.get("p3_ai_sections", {})
        AI_META = {
            "风险总结": (C_ACCENT, "clipboard-list"),
            "原因分析": (C_MID,    "search"),
            "管理建议": (C_LOW,    "sparkles"),
        }
        for title, content in ai_sections.items():
            if not content.strip():
                continue
            clr, icon = AI_META.get(title, (C_ACCENT, "circle-dot"))
            html_lines = "".join(
                f"<li style='margin-bottom:7px;padding-left:4px;'>{ln[2:]}</li>" if ln.startswith("- ")
                else f"<p style='margin:0 0 5px 0;'>{ln}</p>"
                for ln in content.strip().splitlines()
            )
            st.markdown(f"""
                <div style="background:var(--secondary-background-color);border-radius:var(--radius-md);
                            padding:18px 22px;border:1px solid rgba(128,128,128,0.12);
                            border-top:2px solid {clr};margin-bottom:14px;
                            box-shadow:var(--shadow-sm);animation:fadeInUp 0.35s ease;">
                    <div style="display:flex;align-items:center;gap:8px;margin-bottom:12px;">
                        <span>{icon_svg(icon, size=15, color=clr)}</span>
                        <span style="color:var(--text-color);font-size:14px;font-weight:700;">{title}</span>
                        <span style="background:{clr}18;color:{clr};font-size:10px;font-weight:700;
                                     padding:1px 7px;border-radius:10px;border:1px solid {clr}33;">AI</span>
                    </div>
                    <div style="color:var(--text-color);opacity:0.78;font-size:13px;line-height:1.85;">
                        <ul style="margin:0;padding-left:18px;list-style-type:disc;">{html_lines}</ul>
                    </div>
                </div>
            """, unsafe_allow_html=True)

st.markdown(f"""
    <hr style="border:none;border-top:1px solid rgba(128,128,128,0.12);margin:32px 0 24px 0;">
    <p class="section-title section-title-tight">{icon_text("folders", "详细数据查验", size=17, color="#4f6ef7")}</p>
    <div style="color:var(--text-color);opacity:0.45;font-size:12px;line-height:1.7;margin:0 0 16px 14px;">
        以下为原始数据与计算过程，供深入核查使用
    </div>
""", unsafe_allow_html=True)
tabs_detail = st.tabs(["进度与趋势图表", "变更与影响评估", "原始知识库与证据链"])

# ══════════════════════════════════════════════════════════════════
# 底部查验区：进度与趋势图表
# ══════════════════════════════════════════════════════════════════
with tabs_detail[0]:

    with st.expander(f"任务进展快照  {_ph_summary}", expanded=True):

        def _snap_card(col, icon, label, value, sub="", level_key=""):
            clr = _LEVEL_CLR.get(level_key, "#888ea8") if level_key else "#4f6ef7"
            col.markdown(
                f'<div class="metric-card" style="padding:14px 12px;">'
                f'<div style="margin-bottom:6px;display:flex;align-items:center;justify-content:center;">{icon_svg(icon, size=16, color=clr)}</div>'
                f'<div class="metric-label" style="font-size:11px;">{label}</div>'
                f'<div style="color:{clr};font-size:20px;font-weight:800;'
                f'line-height:1.2;margin:4px 0 2px;">{value}</div>'
                f'<div style="color:{clr};font-size:10px;opacity:0.8;">{sub}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )

        # 第一行：5 个快照卡
        _sc1, _sc2, _sc3, _sc4, _sc5 = st.columns(5)
        _snap_card(_sc1, "calendar-days", "当前阶段",
                   _ph.current_stage[:8] if len(_ph.current_stage) > 8 else _ph.current_stage,
                   _ph.schedule_status, _ph.schedule_status)
        _snap_card(_sc2, "refresh-cw", "最近变更数",
                   _ph.recent_change_count,
                   f"累计影响 {int(_ph.total_impact_days)} 天", _ph.change_freq_level)
        _snap_card(_sc3, "bug", "最近缺陷数",
                   _ph.recent_defect_count,
                   f"高优先级 {_ph.high_defect_count} 个", _ph.quality_pressure)
        _snap_card(_sc4, "circle-check", "验收状态",
                   _ph.acceptance_status,
                   f"{_ph.acceptance_rounds} 轮 · 争议 {_ph.acceptance_disputes} 项",
                   _ph.acceptance_status)
        _snap_card(_sc5, "coins", "回款状态",
                   _ph.payment_status,
                   f"逾期 {_ph.late_count} 笔 · 未付 {_ph.unpaid_count} 笔",
                   _ph.payment_status)

        # 第二行：进度健康分 + 5维风险等级横条
        _ph_left, _ph_right = st.columns([1, 2])
        with _ph_left:
            _sh_clr = C_HIGH if _ph.schedule_health < 40 else (C_MID if _ph.schedule_health < 70 else C_LOW)
            st.markdown(
                f'<div class="metric-card" style="padding:16px 14px;text-align:center;">'
                f'<div style="font-size:12px;color:var(--text-color);opacity:0.45;'
                f'margin-bottom:8px;">进度健康分</div>'
                f'<div style="width:70px;height:70px;border-radius:50%;margin:0 auto 8px;'
                f'background:conic-gradient({_sh_clr} {_ph.schedule_health}%,'
                f'rgba(128,128,128,0.12) {_ph.schedule_health}%);'
                f'display:flex;align-items:center;justify-content:center;position:relative;">'
                f'<div style="position:absolute;inset:7px;border-radius:50%;'
                f'background:var(--secondary-background-color);"></div>'
                f'<span style="position:relative;color:{_sh_clr};font-size:18px;'
                f'font-weight:800;z-index:1;">{_ph.schedule_health}</span></div>'
                f'<div style="font-size:11px;color:var(--text-color);opacity:0.4;">'
                f'{_ph.delayed_milestones}/{_ph.total_milestones} 里程碑延迟</div>'
                f'</div>',
                unsafe_allow_html=True,
            )
        with _ph_right:
            _dim_rows = [
                ("变更频率",    _ph.change_freq_level),
                ("质量压力",    _ph.quality_pressure),
                ("验收风险",    _ph.acceptance_risk_level),
                ("回款风险",    _ph.payment_risk_level),
            ]
            _lv_score = {"低": 25, "中": 60, "高": 90}
            _bars_html = ""
            for _dlabel, _dlv in _dim_rows:
                _dc   = _LEVEL_CLR.get(_dlv, "#888ea8")
                _dpct = _lv_score.get(_dlv, 0)
                _bars_html += (
                    f'<div style="display:flex;align-items:center;gap:8px;margin-bottom:10px;">'
                    f'<span style="color:var(--text-color);opacity:0.5;font-size:11px;'
                    f'white-space:nowrap;width:56px;">{_dlabel}</span>'
                    f'<div style="flex:1;background:rgba(128,128,128,0.12);border-radius:4px;height:5px;">'
                    f'<div style="background:{_dc};width:{_dpct}%;height:5px;border-radius:4px;'
                    f'box-shadow:1px 0 6px {_dc}66;"></div></div>'
                    f'<span style="color:{_dc};font-size:11px;font-weight:700;'
                    f'min-width:20px;text-align:right;">{_dlv}</span>'
                    f'</div>'
                )
            st.markdown(
                f'<div class="metric-card" style="padding:16px 18px;">{_bars_html}</div>',
                unsafe_allow_html=True,
            )

        # 排期明细
        if schedule is not None and "项目编号" in schedule.columns:
            _proj_sch = schedule[schedule["项目编号"] == pid]
            if not _proj_sch.empty:
                with st.expander("排期计划明细", expanded=False):
                    st.dataframe(_proj_sch.reset_index(drop=True), use_container_width=True, hide_index=True)

        # ── 里程碑甘特图 ─────────────────────────────────────────────
        st.markdown(
            '<div style="color:var(--text-color);opacity:0.45;font-size:11px;'
            'letter-spacing:0.5px;margin:16px 0 8px;">里程碑甘特图</div>',
            unsafe_allow_html=True,
        )
        if schedule is None:
            st.markdown(f"""
                <div class="info-card">
                    <span class="info-card-icon">{icon_svg("circle-info", size=16, color="#6681f8")}</span>
                    <span>未上传排期数据（schedule.csv），无法显示甘特图。</span>
                </div>
            """, unsafe_allow_html=True)
        else:
            _sch_proj = schedule[schedule["项目编号"] == pid].copy() if "项目编号" in schedule.columns else pd.DataFrame()
            if _sch_proj.empty:
                st.markdown(f"""
                    <div class="info-card">
                        <span class="info-card-icon">{icon_svg("circle-info", size=16, color="#6681f8")}</span>
                        <span>该项目暂无里程碑数据。</span>
                    </div>
                """, unsafe_allow_html=True)
            else:
                # 日期处理（重新 copy 防止 SettingWithCopyWarning）
                _sch_proj = _sch_proj.copy()
                _sch_proj["_start"] = pd.to_datetime(_sch_proj["计划日期"], errors="coerce")
                _sch_proj["_actual"] = pd.to_datetime(
                    _sch_proj["实际日期"] if "实际日期" in _sch_proj.columns else pd.Series([pd.NaT] * len(_sch_proj)),
                    errors="coerce"
                )
                # 结束日期：有实际日期用实际日期，否则计划日期+1天
                _sch_proj["_end"] = _sch_proj.apply(
                    lambda r: r["_actual"] if pd.notna(r["_actual"]) else r["_start"] + pd.Timedelta(days=1),
                    axis=1
                )
                # 对开始=结束的条目延长1天确保显示
                _same_mask = _sch_proj["_start"] == _sch_proj["_end"]
                _sch_proj.loc[_same_mask, "_end"] = _sch_proj.loc[_same_mask, "_end"] + pd.Timedelta(days=1)

                # 状态颜色
                _gantt_color_map = {
                    "已完成": C_LOW, "完成": C_LOW,
                    "进行中": C_ACCENT,
                    "待开始": "#888ea8",
                    "延迟":   C_HIGH, "延期": C_HIGH,
                }
                if "状态" not in _sch_proj.columns:
                    _sch_proj["状态"] = "待开始"

                # 延迟天数列（用于 hover）
                _sch_proj["_delay_days"] = _sch_proj.apply(
                    lambda r: max(int((r["_actual"] - r["_start"]).days), 0)
                    if pd.notna(r["_actual"]) and pd.notna(r["_start"]) else 0,
                    axis=1
                )
                _sch_proj["_负责人"] = _sch_proj["负责人"].fillna("—") if "负责人" in _sch_proj.columns else "—"
                _sch_proj["_备注"]   = _sch_proj["备注"].fillna("") if "备注" in _sch_proj.columns else ""

                fig_gantt = px.timeline(
                    _sch_proj,
                    x_start="_start", x_end="_end",
                    y="里程碑",
                    color="状态" if "状态" in _sch_proj.columns else None,
                    color_discrete_map=_gantt_color_map,
                    custom_data=["_负责人", "_delay_days", "_备注"],
                )
                fig_gantt.update_traces(
                    hovertemplate=(
                        "<b>%{y}</b><br>"
                        "计划：%{base|%Y-%m-%d}<br>"
                        "完成：%{x|%Y-%m-%d}<br>"
                        "负责人：%{customdata[0]}<br>"
                        "延迟天数：%{customdata[1]} 天<br>"
                        "备注：%{customdata[2]}<extra></extra>"
                    )
                )
                # 延迟标注
                for _, _gr in _sch_proj.iterrows():
                    if _gr["_delay_days"] > 0:
                        fig_gantt.add_annotation(
                            x=_gr["_end"], y=_gr["里程碑"],
                            text=f'+{_gr["_delay_days"]}天',
                            showarrow=False,
                            xanchor="left", xshift=6,
                            font=dict(size=10, color=C_HIGH),
                        )
                fig_gantt.update_yaxes(autorange="reversed")
                fig_gantt.update_layout(
                    plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
                    font=dict(color=PLT_TEXT),
                    height=max(180, len(_sch_proj) * 44 + 70),
                    margin=dict(t=8, b=12, l=8, r=48),
                    legend=dict(font=dict(color=PLT_TEXT), orientation="h",
                                yanchor="bottom", y=1.02, xanchor="left", x=0),
                    xaxis=_axis_style(showgrid=True, gridcolor=SOFT_GRID_FAINT, tickformat="%Y-%m-%d"),
                    yaxis=_axis_style(showgrid=False, autorange="reversed"),
                )
                st.markdown('<div class="chart-container">', unsafe_allow_html=True)
                st.plotly_chart(fig_gantt, use_container_width=True, config=PLOTLY_CHART_CONFIG)
                st.markdown('</div>', unsafe_allow_html=True)

    with st.expander("趋势预测", expanded=True):

        # ── 一、工期外推结论 ───────────────────────────────────────────
        st.markdown(
            '<div style="color:var(--text-color);font-size:12px;font-weight:700;'
            'opacity:0.6;letter-spacing:0.5px;margin-bottom:10px;">工期外推</div>',
            unsafe_allow_html=True,
        )

        _extrap_cols = st.columns(4)
        _card_style  = 'padding:14px 12px;text-align:center;'

        def _trend_card(col, label, value, sub, color):
            col.markdown(
                f'<div class="metric-card" style="{_card_style}">'
                f'<div style="font-size:11px;color:var(--text-color);opacity:0.45;margin-bottom:4px;">{label}</div>'
                f'<div style="font-size:20px;font-weight:800;color:{color};line-height:1.2;">{value}</div>'
                f'<div style="font-size:10px;color:{color};opacity:0.7;margin-top:2px;">{sub}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )

        _overrun_clr = C_HIGH if _overrun_pct >= 0.30 else (C_MID if _overrun_pct > 0 else C_LOW)
        _trend_card(_extrap_cols[0], "预估工期", f"{int(_est_days)} 天", "合同约定", C_ACCENT)
        _trend_card(_extrap_cols[1], "当前实际工期", f"{int(_actual_days)} 天",
                    f"超耗 {int(_overrun)} 天" if _overrun > 0 else "未超耗", _overrun_clr)

        if _projected_total is not None:
            _proj_clr = C_HIGH if _projected_total > _est_days * 1.3 else (C_MID if _projected_total > _est_days else C_LOW)
            _trend_card(_extrap_cols[2], "预计总工期", f"{int(_projected_total)} 天",
                        f"超预估 {int(_projected_total - _est_days)} 天" if _projected_total > _est_days else "在预算内",
                        _proj_clr)
            _remain_clr = C_HIGH if _remaining_days > 30 else (C_MID if _remaining_days > 0 else C_LOW)
            _trend_card(_extrap_cols[3], "预计还需", f"{max(_remaining_days, 0)} 天",
                        _basis_label[:20] + "…" if len(_basis_label) > 20 else _basis_label,
                        _remain_clr)
            st.markdown(
                f'<div style="font-size:11px;color:var(--text-color);opacity:0.4;'
                f'margin:4px 0 16px;padding-left:4px;">外推依据：{_basis_label}</div>',
                unsafe_allow_html=True,
            )
        else:
            _trend_card(_extrap_cols[2], "预计总工期", "—", "数据不足", "#888ea8")
            _trend_card(_extrap_cols[3], "预计还需", "—", "请上传工期数据", "#888ea8")

        st.markdown('<div style="height:8px;"></div>', unsafe_allow_html=True)

        # ── 二、时间轴趋势折线图 ──────────────────────────────────────
        st.markdown(
            '<div style="color:var(--text-color);font-size:12px;font-weight:700;'
            'opacity:0.6;letter-spacing:0.5px;margin-bottom:10px;">风险演化趋势</div>',
            unsafe_allow_html=True,
        )

        # 收集各来源带日期的事件
        _chg_proj = None
        if changes is not None and "项目编号" in changes.columns and "变更日期" in changes.columns:
            _chg_proj = changes[changes["项目编号"] == pid].copy()
            if not _chg_proj.empty:
                _chg_proj["_dt"] = pd.to_datetime(_chg_proj["变更日期"], errors="coerce")
                _chg_proj = _chg_proj.dropna(subset=["_dt"]).sort_values("_dt")
                _chg_proj["_cum"] = range(1, len(_chg_proj) + 1)
            else:
                _chg_proj = None

        # 缺陷累积曲线
        _def_proj = None
        if defects is not None and "项目编号" in defects.columns:
            _date_col = next((c for c in ["发现日期", "创建日期", "日期"] if c in defects.columns), None)
            if _date_col:
                _def_proj = defects[defects["项目编号"] == pid].copy()
                if not _def_proj.empty:
                    _def_proj["_dt"] = pd.to_datetime(_def_proj[_date_col], errors="coerce")
                    _def_proj = _def_proj.dropna(subset=["_dt"]).sort_values("_dt")
                    _def_proj["_cum"] = range(1, len(_def_proj) + 1)
                else:
                    _def_proj = None

        # 里程碑延迟累积
        _ms_delay_series = None
        if schedule is not None and "项目编号" in schedule.columns:
            _sp = schedule[schedule["项目编号"] == pid].copy()
            if not _sp.empty and "计划日期" in _sp.columns:
                _sp["_plan_dt"]   = pd.to_datetime(_sp["计划日期"], errors="coerce")
                _sp["_actual_dt"] = pd.to_datetime(_sp["实际日期"], errors="coerce") if "实际日期" in _sp.columns else pd.NaT
                _sp = _sp.dropna(subset=["_plan_dt"]).sort_values("_plan_dt")
                _sp["_delay"] = _sp.apply(
                    lambda r: max(int((r["_actual_dt"] - r["_plan_dt"]).days), 0)
                    if pd.notna(r["_actual_dt"]) and pd.notna(r["_plan_dt"]) else 0, axis=1
                )
                _sp["_cum_delay"] = _sp["_delay"].cumsum()
                if _sp["_delay"].sum() > 0:
                    _ms_delay_series = _sp[["_plan_dt", "_cum_delay", "里程碑"]].copy()

        _has_trend_data = any(x is not None for x in [_chg_proj, _def_proj, _ms_delay_series])

        if not _has_trend_data:
            st.markdown(f"""
                <div class="info-card">
                    <span class="info-card-icon">{icon_svg("circle-info", size=16, color="#6681f8")}</span>
                    <span>暂无带日期的时间序列数据（需上传 changes.csv 含变更日期、defects.csv 含发现日期 或 schedule.csv）。</span>
                </div>
            """, unsafe_allow_html=True)
        else:
            fig_trend = go.Figure()

            # 变更累积折线
            if _chg_proj is not None and not _chg_proj.empty:
                # 加首尾使折线从0开始
                _chg_x = [_chg_proj["_dt"].iloc[0] - pd.Timedelta(days=1)] + _chg_proj["_dt"].tolist()
                _chg_y = [0] + _chg_proj["_cum"].tolist()
                fig_trend.add_trace(go.Scatter(
                    x=_chg_x, y=_chg_y,
                    mode="lines+markers",
                    name="累计变更次数",
                    line=dict(color=C_MID, width=2),
                    marker=dict(size=6, color=C_MID),
                    hovertemplate="变更累计：%{y} 次<br>日期：%{x|%Y-%m-%d}<extra></extra>",
                    yaxis="y1",
                ))

            # 缺陷累积折线
            if _def_proj is not None and not _def_proj.empty:
                _def_x = [_def_proj["_dt"].iloc[0] - pd.Timedelta(days=1)] + _def_proj["_dt"].tolist()
                _def_y = [0] + _def_proj["_cum"].tolist()
                fig_trend.add_trace(go.Scatter(
                    x=_def_x, y=_def_y,
                    mode="lines+markers",
                    name="累计缺陷数",
                    line=dict(color=C_HIGH, width=2, dash="dot"),
                    marker=dict(size=6, color=C_HIGH),
                    hovertemplate="缺陷累计：%{y} 个<br>日期：%{x|%Y-%m-%d}<extra></extra>",
                    yaxis="y1",
                ))

            # 里程碑累计延迟折线（用右轴，单位：天）
            if _ms_delay_series is not None and not _ms_delay_series.empty:
                fig_trend.add_trace(go.Scatter(
                    x=_ms_delay_series["_plan_dt"],
                    y=_ms_delay_series["_cum_delay"],
                    mode="lines+markers",
                    name="累计延迟天数",
                    line=dict(color=C_ACCENT, width=2),
                    marker=dict(size=7, color=C_ACCENT, symbol="diamond"),
                    customdata=_ms_delay_series["里程碑"],
                    hovertemplate="里程碑：%{customdata}<br>累计延迟：%{y} 天<br>计划日期：%{x|%Y-%m-%d}<extra></extra>",
                    yaxis="y2",
                ))

            # 工期外推预测线（用 add_shape + add_annotation 替代 add_vline，避免 Plotly 日期轴 bug）
            if _projected_total is not None and _remaining_days is not None and _remaining_days > 0:
                _today        = pd.Timestamp.today().normalize()
                _proj_end     = _today + pd.Timedelta(days=int(_remaining_days))
                _today_str    = _today.strftime("%Y-%m-%d")
                _proj_end_str = _proj_end.strftime("%Y-%m-%d")

                # 预计完工竖线
                fig_trend.add_shape(type="line",
                    x0=_proj_end_str, x1=_proj_end_str, y0=0, y1=1,
                    xref="x", yref="paper",
                    line=dict(color=C_LOW, width=1.5, dash="dash"),
                )
                fig_trend.add_annotation(
                    x=_proj_end_str, y=1, xref="x", yref="paper",
                    text=f"预计完工 {_proj_end_str}",
                    showarrow=False, xanchor="left", yanchor="top",
                    font=dict(color=C_LOW, size=10),
                )
                # 今日竖线
                fig_trend.add_shape(type="line",
                    x0=_today_str, x1=_today_str, y0=0, y1=1,
                    xref="x", yref="paper",
                    line=dict(color="#888ea8", width=1, dash="dot"),
                )
                fig_trend.add_annotation(
                    x=_today_str, y=1, xref="x", yref="paper",
                    text="今日",
                    showarrow=False, xanchor="right", yanchor="top",
                    font=dict(color="#888ea8", size=10),
                )

            fig_trend.update_layout(
                plot_bgcolor="rgba(0,0,0,0)",
                paper_bgcolor="rgba(0,0,0,0)",
                font=dict(color=PLT_TEXT),
                height=280,
                margin=dict(t=24, b=12, l=8, r=48),
                legend=dict(
                    font=dict(color=PLT_TEXT, size=11),
                    orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0,
                ),
                hovermode="x unified",
                xaxis=_axis_style(showgrid=True, gridcolor=SOFT_GRID_FAINT, title="", tickformat="%Y-%m-%d"),
                yaxis=_axis_style(
                    showgrid=True,
                    gridcolor=SOFT_GRID_FAINT,
                    title=dict(text="累计次数 / 个", font=dict(color=PLT_TEXT, size=10)),
                    rangemode="tozero",
                ),
                yaxis2=dict(
                    title=dict(text="累计延迟天数", font=dict(color=C_ACCENT, size=10)),
                    tickfont=dict(color=C_ACCENT),
                    overlaying="y", side="right",
                    gridcolor="rgba(0,0,0,0)",
                    zeroline=False,
                    showline=False,
                    linecolor="rgba(0,0,0,0)",
                    ticks="",
                    rangemode="tozero",
                ),
            )
            st.markdown('<div class="chart-container">', unsafe_allow_html=True)
            st.plotly_chart(fig_trend, use_container_width=True, config=PLOTLY_CHART_CONFIG)
            st.markdown('</div>', unsafe_allow_html=True)

            # 趋势解读文字
            _trend_insights = []
            if _chg_proj is not None and not _chg_proj.empty and len(_chg_proj) >= 2:
                _chg_last_30 = _chg_proj[_chg_proj["_dt"] >= pd.Timestamp.today() - pd.Timedelta(days=30)]
                if len(_chg_last_30) >= 2:
                    _trend_insights.append(f"近 30 天新增变更 {len(_chg_last_30)} 次，变更持续活跃，范围蔓延风险较高。")
            if _def_proj is not None and not _def_proj.empty and len(_def_proj) >= 2:
                _def_last_30 = _def_proj[_def_proj["_dt"] >= pd.Timestamp.today() - pd.Timedelta(days=30)]
                if len(_def_last_30) >= 2:
                    _trend_insights.append(f"近 30 天新增缺陷 {len(_def_last_30)} 个，质量压力持续上升。")
            if _ms_delay_series is not None and not _ms_delay_series.empty:
                _total_ms_delay = int(_ms_delay_series["_cum_delay"].iloc[-1])
                if _total_ms_delay > 0:
                    _trend_insights.append(f"里程碑累计延迟 {_total_ms_delay} 天，趋势{'持续恶化' if _total_ms_delay > 14 else '需关注'}。")
            if _remaining_days is not None and _remaining_days > 0:
                _trend_insights.append(f"按当前速率外推，项目预计还需 {_remaining_days} 天完成（{_basis_label}）。")

            if _trend_insights:
                for _ti in _trend_insights:
                    _ti_clr = C_HIGH if "风险" in _ti or "恶化" in _ti else (C_MID if "持续" in _ti or "关注" in _ti else C_ACCENT)
                    st.markdown(
                        f'<div class="insight-card" style="border-left-color:{_ti_clr};'
                        f'background:rgba(128,128,128,0.03);padding:8px 14px;'
                        f'margin-bottom:6px;border-radius:6px;font-size:12.5px;">'
                        f'{_ti}</div>',
                        unsafe_allow_html=True,
                    )

with tabs_detail[1]:
    with st.expander(f"变更影响评估  {_ca_summary}", expanded=True):
        if _ca is None:
            if changes is None:
                st.markdown(f"""
                    <div class="info-card">
                        <span class="info-card-icon">{icon_svg("circle-info", size=16, color="#6681f8")}</span>
                        <span>变更记录（changes.csv）未加载，无法进行变更影响评估。</span>
                    </div>
                """, unsafe_allow_html=True)
            else:
                st.markdown(f"""
                    <div class="info-card" style="border-left-color:#22b573;
                         background:rgba(34,181,115,0.05);">
                        <span class="info-card-icon">{icon_svg("circle-check", size=16, color="#22b573")}</span>
                        <span>当前项目暂无变更记录，范围稳定。</span>
                    </div>
                """, unsafe_allow_html=True)
        else:
            # 四个数字卡
            _dr_clr = "#f04f5f" if _ca.delay_ratio >= 0.20 else ("#f0962a" if _ca.delay_ratio >= 0.08 else "#22b573")
            st.markdown(f"""
                <div style="display:grid;grid-template-columns:repeat(4,1fr);
                            gap:12px;margin-bottom:18px;">
                    <div class="metric-card" style="padding:14px 16px;">
                        <div class="metric-label">变更次数</div>
                        <div style="color:#f0962a;font-size:28px;font-weight:800;
                                    text-shadow:0 0 16px rgba(240,150,42,0.3);">{_ca.chg_count}</div>
                        <div style="color:var(--text-color);opacity:0.35;font-size:11px;">次</div>
                    </div>
                    <div class="metric-card" style="padding:14px 16px;">
                        <div class="metric-label">累计影响工期</div>
                        <div style="color:#f04f5f;font-size:28px;font-weight:800;
                                    text-shadow:0 0 16px rgba(240,79,95,0.3);">{int(_ca.impact_days_sum)}</div>
                        <div style="color:var(--text-color);opacity:0.35;font-size:11px;">天</div>
                    </div>
                    <div class="metric-card" style="padding:14px 16px;">
                        <div class="metric-label">累计影响成本</div>
                        <div style="color:#f04f5f;font-size:22px;font-weight:800;
                                    text-shadow:0 0 16px rgba(240,79,95,0.3);">¥{_ca.impact_cost_sum:,.0f}</div>
                        <div style="color:var(--text-color);opacity:0.35;font-size:11px;">元</div>
                    </div>
                    <div class="metric-card" style="padding:14px 16px;">
                        <div class="metric-label">工期影响比</div>
                        <div style="color:{_dr_clr};font-size:28px;font-weight:800;
                                    text-shadow:0 0 16px {_dr_clr}44;">{_ca.delay_ratio*100:.0f}%</div>
                        <div style="color:var(--text-color);opacity:0.35;font-size:11px;">占预估工期</div>
                    </div>
                </div>
            """, unsafe_allow_html=True)

            SEV_RESULT = {"high": ("是", "#f04f5f"), "medium": ("建议", "#f0962a"), "low": ("否", "#22b573")}
            SEV_ZH     = {"high": "需关注", "medium": "建议处理", "low": "正常"}

            for icon, title, lv, text in _ca.assessments:
                clr        = SEV_COLOR[lv]
                bg         = SEV_BG[lv]
                slabel     = SEV_ZH[lv]
                result_txt, result_clr = SEV_RESULT[lv]
                icon_name = {
                    "工期影响": "calendar-days",
                    "工作量影响": "briefcase",
                    "是否建议重新报价": "coins",
                    "是否建议发起变更单": "clipboard-list",
                }.get(title, "circle-info")
                st.markdown(f"""
                    <div style="background:{bg};border-radius:var(--radius-md);
                                padding:14px 18px;border:1px solid rgba(128,128,128,0.10);
                                border-left:4px solid {clr};margin-bottom:10px;
                                display:flex;align-items:flex-start;gap:14px;
                                animation:fadeInUp 0.3s ease;">
                        <div style="width:36px;height:36px;border-radius:9px;flex-shrink:0;
                                    background:linear-gradient(135deg,{clr}22,{clr}44);
                                    border:1px solid {clr}44;
                                    display:flex;align-items:center;justify-content:center;
                                    color:{clr};margin-top:2px;">{icon_svg(icon_name, size=16, color=clr)}</div>
                        <div style="flex:1;">
                            <div style="display:flex;align-items:center;gap:8px;margin-bottom:5px;">
                                <span style="color:var(--text-color);font-size:13px;
                                             font-weight:700;">{title}</span>
                                <span style="background:{clr};color:#fff;font-size:10px;
                                             font-weight:700;padding:1px 7px;
                                             border-radius:10px;">{slabel}</span>
                            </div>
                            <div style="color:var(--text-color);font-size:13px;
                                        line-height:1.75;opacity:0.8;">{text}</div>
                        </div>
                        <div style="color:{result_clr};font-size:14px;font-weight:800;
                                    white-space:nowrap;padding-top:4px;">{result_txt}</div>
                    </div>
                """, unsafe_allow_html=True)

            if changes is not None and "项目编号" in changes.columns:
                _proj_chg = changes[changes["项目编号"] == pid]
                if not _proj_chg.empty:
                    with st.expander("查看变更明细"):
                        st.dataframe(_proj_chg.reset_index(drop=True), use_container_width=True, hide_index=True)

            st.session_state["p3_change_assessment"] = {
                "chg_count":       _ca.chg_count,
                "impact_days_sum": _ca.impact_days_sum,
                "impact_cost_sum": _ca.impact_cost_sum,
                "assessments":     _ca.assessments,
            }

# ══════════════════════════════════════════════════════════════════
# 底部查验区：原始知识库与证据链
# ══════════════════════════════════════════════════════════════════
with tabs_detail[2]:

    with st.expander(f"证据链  {_ev_summary}", expanded=False):
        # ── 过滤控件 ─────────────────────────────────────────────────────
        _RISK_TYPE_OPTS = ["全部"] + sorted({ev.risk_type for ev in _evidence_chain})
        _RT_OPTS        = ["全部"] + sorted({ev.resource_type for ev in _evidence_chain})
        _flt_col1, _flt_col2, _flt_col3 = st.columns([2, 2, 3])
        with _flt_col1:
            _filter_rt  = st.selectbox("资源类型", _RT_OPTS,  key="ev_flt_rt",  label_visibility="collapsed")
        with _flt_col2:
            _filter_rlv = st.selectbox("风险类型", _RISK_TYPE_OPTS, key="ev_flt_rlv", label_visibility="collapsed")
        with _flt_col3:
            st.markdown(
                f'<div style="padding:8px 0;color:var(--text-color);opacity:0.45;font-size:12px;">'
                f'共 <b style="color:var(--text-color);opacity:0.8;">{len(_evidence_chain)}</b> 条证据 · '
                f'高风险 <b style="color:#f04f5f;">{_ev_high}</b> · '
                f'中风险 <b style="color:#f0962a;">{_ev_mid}</b> · '
                f'低风险 <b style="color:#22b573;">{sum(1 for e in _evidence_chain if e.risk_level=="低")}</b>'
                f'</div>',
                unsafe_allow_html=True,
            )

        _filtered = [
            ev for ev in _evidence_chain
            if (_filter_rt  == "全部" or ev.resource_type == _filter_rt)
            and (_filter_rlv == "全部" or ev.risk_type    == _filter_rlv)
        ]

        _RT_ICON = {
            "变更记录": "refresh-cw", "验收记录": "circle-check", "回款记录": "coins",
            "进度排期": "calendar-days", "质量缺陷": "bug", "需求文档": "file-text",
            "沟通记录": "messages-square", "历史案例": "book-open",
        }
        _LVL_CLR = {"高": "#f04f5f", "中": "#f0962a", "低": "#22b573"}
        _LVL_BG  = {"高": "rgba(240,79,95,0.04)", "中": "rgba(240,150,42,0.04)", "低": "rgba(34,181,115,0.04)"}

        if not _filtered:
            st.markdown(f"""
                <div class="info-card">
                    <span class="info-card-icon">{icon_svg("circle-info", size=16, color="#6681f8")}</span>
                    <span>当前筛选条件下无证据。请上传更多数据源或调整过滤条件。</span>
                </div>
            """, unsafe_allow_html=True)
        else:
            for _ev in _filtered:
                _lvl_clr = _LVL_CLR.get(_ev.risk_level, "#888ea8")
                _lvl_bg  = _LVL_BG.get(_ev.risk_level, "rgba(128,128,128,0.04)")
                _rt_icon = _RT_ICON.get(_ev.resource_type, "circle-info")
                st.markdown(f"""
                    <div style="background:{_lvl_bg};border-radius:var(--radius-md);
                                padding:16px 20px;border:1px solid rgba(128,128,128,0.10);
                                border-left:4px solid {_lvl_clr};margin-bottom:10px;
                                animation:fadeInUp 0.3s ease;">
                        <!-- 顶部行：风险等级 + 资源类型 + 风险类型 -->
                        <div style="display:flex;align-items:center;gap:8px;margin-bottom:10px;flex-wrap:wrap;">
                            <span style="background:{_lvl_clr};color:#fff;font-size:10px;
                                         font-weight:700;padding:2px 8px;border-radius:10px;">
                                {_ev.risk_level}风险
                            </span>
                            <span style="background:rgba(128,128,128,0.08);color:var(--text-color);
                                         opacity:0.7;font-size:11px;font-weight:600;
                                         padding:2px 8px;border-radius:10px;border:1px solid rgba(128,128,128,0.15);">
                                {icon_svg(_rt_icon, size=12, color="currentColor")} {_ev.resource_type}
                            </span>
                            <span style="background:rgba(79,110,247,0.08);color:#6681f8;
                                         font-size:11px;font-weight:600;
                                         padding:2px 8px;border-radius:10px;border:1px solid rgba(79,110,247,0.18);">
                                {_ev.risk_type}
                            </span>
                            <span style="color:var(--text-color);opacity:0.35;font-size:11px;margin-left:auto;">
                                {_ev.resource_name}
                            </span>
                        </div>
                        <!-- 四段内容 -->
                        <table style="width:100%;border-collapse:collapse;">
                            <tr>
                                <td style="width:80px;color:var(--text-color);opacity:0.4;
                                           font-size:11px;padding:3px 0;vertical-align:top;">证据来源</td>
                                <td style="font-size:12.5px;color:var(--text-color);opacity:0.75;
                                           padding:3px 0 3px 8px;">
                                    {_ev.resource_type} &nbsp;·&nbsp; <code style="font-size:11px;">{_ev.resource_name}</code>
                                </td>
                            </tr>
                            <tr>
                                <td style="color:var(--text-color);opacity:0.4;font-size:11px;
                                           padding:3px 0;vertical-align:top;">触发规则</td>
                                <td style="padding:3px 0 3px 8px;">
                                    <div style="background:rgba(128,128,128,0.06);border-radius:4px;
                                                padding:4px 10px;font-size:12px;color:var(--text-color);
                                                opacity:0.65;font-family:monospace;">
                                        {_ev.rule_name}
                                    </div>
                                </td>
                            </tr>
                            <tr>
                                <td style="color:var(--text-color);opacity:0.4;font-size:11px;
                                           padding:3px 0;vertical-align:top;">关键内容</td>
                                <td style="padding:3px 0 3px 8px;">
                                    <div style="background:rgba(79,110,247,0.04);border-radius:4px;
                                                padding:4px 10px;font-size:12px;color:var(--text-color);
                                                opacity:0.8;font-family:monospace;">
                                        {_ev.content}
                                    </div>
                                </td>
                            </tr>
                            <tr>
                                <td style="color:var(--text-color);opacity:0.4;font-size:11px;
                                           padding:3px 0;vertical-align:top;">风险解释</td>
                                <td style="font-size:13px;color:var(--text-color);opacity:0.8;
                                           line-height:1.7;padding:3px 0 3px 8px;">
                                    {_ev.risk_explanation}
                                </td>
                            </tr>
                        </table>
                    </div>
                """, unsafe_allow_html=True)

    with st.expander(f"需求文档综合分析  {_doc_header_summary}", expanded=False):

        if _doc_summary is None:
            st.markdown(f"""
                <div class="info-card" style="border-left-color:#4f6ef7;
                     background:rgba(79,110,247,0.04);">
                    <span class="info-card-icon">{icon_svg("file-text", size=16, color="#4f6ef7")}</span>
                    <span>当前项目尚无需求文档。请在「1_数据接入」→「需求文档」Tab 上传文件，
                    系统将自动完成分析。</span>
                </div>
            """, unsafe_allow_html=True)
        else:
            _ds = _doc_summary

            # ── 顶部指标卡 ────────────────────────────────────────────────
            _clarity = _ds.clarity_score
            _clr_c   = C_LOW if _clarity >= 70 else (C_MID if _clarity >= 40 else C_HIGH)
            _da, _db, _dc, _dd = st.columns(4)
            _da.metric("已分析文档", f"{_ds.doc_count} 份")
            _db.metric("功能点", f"{len(_ds.all_func_points)} 条")
            _dc.metric("模糊表述", f"{_ds.fuzzy_count} 处",
                       delta=None if _ds.fuzzy_count == 0 else f"需关注",
                       delta_color="off" if _ds.fuzzy_count == 0 else "inverse")
            _dd.metric("需求清晰度", f"{_clarity} 分")

            # 清晰度进度条
            st.markdown(
                f'<div style="margin:4px 0 18px;">'
                f'<div style="display:flex;align-items:center;gap:10px;">'
                f'<span style="color:var(--text-color);opacity:0.45;font-size:11px;width:60px;">清晰度</span>'
                f'<div style="flex:1;background:rgba(128,128,128,0.12);border-radius:4px;height:6px;">'
                f'<div style="background:{_clr_c};width:{_clarity}%;height:6px;border-radius:4px;'
                f'box-shadow:1px 0 8px {_clr_c}55;transition:width 0.4s;"></div></div>'
                f'<span style="color:{_clr_c};font-size:13px;font-weight:700;min-width:34px;">{_clarity}</span>'
                f'</div></div>',
                unsafe_allow_html=True,
            )

            # ── 模糊需求点 ────────────────────────────────────────────────
            st.markdown(
                '<div style="color:var(--text-color);font-size:13px;font-weight:700;'
                'margin:6px 0 10px;display:flex;align-items:center;gap:8px;">'
                '<span style="background:#f0962a18;color:#f0962a;font-size:10px;font-weight:700;'
                'padding:2px 8px;border-radius:10px;border:1px solid #f0962a33;">模糊需求点</span>'
                f'<span style="color:var(--text-color);opacity:0.4;font-size:12px;">'
                f'共 {_ds.fuzzy_count} 处</span></div>',
                unsafe_allow_html=True,
            )

            if not _ds.all_fuzzy:
                st.markdown(
                    f'<div class="icon-inline" style="color:#22b573;font-size:13px;padding:6px 0 14px;">'
                    f'{icon_svg("circle-check", size=14, color="#22b573")}<span>未发现模糊表述，需求描述清晰。</span></div>',
                    unsafe_allow_html=True,
                )
            else:
                _sev_clr  = {"high": "#f04f5f", "medium": "#f0962a", "low": "#22b573"}
                _sev_zh   = {"high": "高风险", "medium": "中风险", "low": "低风险"}
                for _fz in _ds.all_fuzzy:
                    _sc  = _sev_clr[_fz["severity"]]
                    _sl  = _sev_zh[_fz["severity"]]
                    _wds = " · ".join(
                        f'<span style="color:{_sc};font-weight:700;">「{w}」</span>'
                        for w in _fz["fuzzy_words"]
                    )
                    st.markdown(
                        f'<div style="background:rgba(240,150,42,0.04);border-radius:var(--radius-md);'
                        f'padding:11px 16px;border:1px solid rgba(240,150,42,0.14);'
                        f'border-left:4px solid {_sc};margin-bottom:8px;">'
                        f'<div style="display:flex;align-items:center;gap:8px;margin-bottom:5px;">'
                        f'<span style="background:{_sc};color:#fff;font-size:10px;font-weight:700;'
                        f'padding:1px 7px;border-radius:10px;">{_sl}</span>'
                        f'<span style="color:var(--text-color);opacity:0.4;font-size:11px;">'
                        f'来源：{_fz["source_file"]}</span>'
                        f'<span style="color:var(--text-color);opacity:0.35;font-size:11px;">'
                        f'· 触发词：{_wds}</span></div>'
                        f'<div style="font-size:13px;color:var(--text-color);opacity:0.78;'
                        f'line-height:1.6;font-style:italic;">'
                        f'&ldquo;{_fz["sentence"]}&rdquo;</div></div>',
                        unsafe_allow_html=True,
                    )

            # ── 验收点摘要 ────────────────────────────────────────────────
            st.markdown(
                '<div style="color:var(--text-color);font-size:13px;font-weight:700;'
                'margin:16px 0 10px;display:flex;align-items:center;gap:8px;">'
                '<span style="background:#22b57318;color:#22b573;font-size:10px;font-weight:700;'
                'padding:2px 8px;border-radius:10px;border:1px solid #22b57333;">验收点摘要</span>'
                f'<span style="color:var(--text-color);opacity:0.4;font-size:12px;">'
                f'共 {len(_ds.all_acc_points)} 条</span></div>',
                unsafe_allow_html=True,
            )

            if not _ds.all_acc_points:
                st.markdown(
                    '<div style="background:rgba(240,79,95,0.05);border-radius:var(--radius-md);'
                    'padding:11px 16px;border-left:4px solid #f04f5f;margin-bottom:10px;">'
                    f'{icon_svg("triangle-alert", size=14, color="#f04f5f")} <span style="margin-left:6px;">未从需求文档中识别到验收标准，建议补充明确的交付物和验收条件。</span></div>',
                    unsafe_allow_html=True,
                )
            else:
                for _ap, _src in _ds.all_acc_points:
                    st.markdown(
                        f'<div style="display:flex;align-items:flex-start;gap:10px;'
                        f'padding:8px 0;border-bottom:1px solid rgba(128,128,128,0.07);">'
                        f'<span style="display:inline-flex;flex-shrink:0;margin-top:1px;">{icon_svg("circle-check", size=13, color="#22b573")}</span>'
                        f'<div style="flex:1;">'
                        f'<span style="color:var(--text-color);font-size:13px;opacity:0.82;">{_ap}</span>'
                        f'<span style="color:var(--text-color);opacity:0.3;font-size:11px;'
                        f'margin-left:8px;">— {_src}</span></div></div>',
                        unsafe_allow_html=True,
                    )

            # ── 功能点列表（可折叠）──────────────────────────────────────
            with st.expander(f"功能点列表（{len(_ds.all_func_points)} 条）", expanded=False):
                if not _ds.all_func_points:
                    st.info("未识别到功能点。")
                else:
                    for _fp, _src in _ds.all_func_points:
                        st.markdown(
                            f'<div style="padding:5px 0;border-bottom:1px solid rgba(128,128,128,0.06);">'
                            f'<span style="color:#4f6ef7;font-size:12px;">▸</span> '
                            f'<span style="font-size:13px;color:var(--text-color);opacity:0.8;">{_fp}</span>'
                            f'<span style="color:var(--text-color);opacity:0.3;font-size:11px;'
                            f'margin-left:8px;">— {_src}</span></div>',
                            unsafe_allow_html=True,
                        )

            # ── 时间/工期 & 金额 ──────────────────────────────────────────
            _col_t, _col_m = st.columns(2)
            with _col_t:
                st.markdown(
                    '<div style="color:var(--text-color);opacity:0.45;font-size:11px;'
                    'letter-spacing:0.5px;margin-bottom:6px;">时间/工期提及</div>',
                    unsafe_allow_html=True,
                )
                if _ds.all_time_mentions:
                    tags = "".join(
                        f'<span style="background:rgba(79,110,247,0.08);color:#6681f8;'
                        f'font-size:12px;padding:3px 10px;border-radius:var(--radius-pill);'
                        f'border:1px solid rgba(79,110,247,0.18);margin:3px;">{t}</span>'
                        for t in _ds.all_time_mentions
                    )
                    st.markdown(
                        f'<div style="display:flex;flex-wrap:wrap;gap:4px;">{tags}</div>',
                        unsafe_allow_html=True,
                    )
                else:
                    st.markdown(
                        '<span style="color:var(--text-color);opacity:0.35;font-size:12px;">'
                        '未识别到时间/工期约定</span>',
                        unsafe_allow_html=True,
                    )
            with _col_m:
                st.markdown(
                    '<div style="color:var(--text-color);opacity:0.45;font-size:11px;'
                    'letter-spacing:0.5px;margin-bottom:6px;">金额提及</div>',
                    unsafe_allow_html=True,
                )
                if _ds.all_money_mentions:
                    tags = "".join(
                        f'<span style="background:rgba(34,181,115,0.08);color:#22b573;'
                        f'font-size:12px;padding:3px 10px;border-radius:var(--radius-pill);'
                        f'border:1px solid rgba(34,181,115,0.18);margin:3px;">{m}</span>'
                        for m in _ds.all_money_mentions
                    )
                    st.markdown(
                        f'<div style="display:flex;flex-wrap:wrap;gap:4px;">{tags}</div>',
                        unsafe_allow_html=True,
                    )
                else:
                    st.markdown(
                        '<span style="color:var(--text-color);opacity:0.35;font-size:12px;">'
                        '未识别到金额信息</span>',
                        unsafe_allow_html=True,
                    )

            # ── 风险因素 ──────────────────────────────────────────────────
            st.markdown(
                '<div style="color:var(--text-color);opacity:0.45;font-size:11px;'
                'letter-spacing:0.5px;margin:16px 0 8px;">文档风险因素</div>',
                unsafe_allow_html=True,
            )
            _rf_clr = {"高风险": "#f04f5f", "中风险": "#f0962a", "低风险": "#22b573"}
            for _rf in _ds.all_risk_factors:
                _rf_level = "高风险" if "高风险" in _rf else ("中风险" if "中风险" in _rf else "低风险")
                _rc = _rf_clr.get(_rf_level, "#888ea8")
                st.markdown(
                    f'<div style="display:flex;align-items:flex-start;gap:8px;'
                    f'padding:6px 0;border-bottom:1px solid rgba(128,128,128,0.06);">'
                    f'<span style="background:{_rc};color:#fff;font-size:10px;font-weight:700;'
                    f'padding:1px 7px;border-radius:10px;flex-shrink:0;margin-top:2px;">{_rf_level}</span>'
                    f'<span style="font-size:13px;color:var(--text-color);opacity:0.8;">'
                    f'{re.sub(r"^(高|中|低)风险：", "", _rf)}</span></div>',
                    unsafe_allow_html=True,
                )

            # 存入 session_state 供报告和 AI 提示词使用
            st.session_state["p3_doc_summary"] = _doc_summary

    with st.expander(f"相似历史案例  {_case_header_summary}", expanded=True):
        if cases is None:
            st.markdown(f"""
                <div class="info-card" style="border-left-color:#4f6ef7;
                     background:rgba(79,110,247,0.04);">
                    <span class="info-card-icon">{icon_svg("book-open", size=16, color="#4f6ef7")}</span>
                    <span>历史案例库（cases.csv）未加载。请在「1_数据接入」→「历史案例」Tab 上传后即可启用。</span>
                </div>
            """, unsafe_allow_html=True)
        elif not _similar_cases:
            st.markdown(f"""
                <div class="info-card" style="border-left-color:#22b573;
                     background:rgba(34,181,115,0.04);">
                    <span class="info-card-icon">{icon_svg("search", size=16, color="#22b573")}</span>
                    <span>在历史案例库中未找到显著相似案例（案例库可能较小或行业/阶段差异较大）。</span>
                </div>
            """, unsafe_allow_html=True)
        else:
            _case_cols = st.columns(min(len(_similar_cases), 3))
            for _ci, (_col, _cm) in enumerate(zip(_case_cols, _similar_cases)):
                with _col:
                    _score_clr = _cm.score_color
                    _reasons_html = "".join(
                        f'<div style="font-size:11px;color:var(--text-color);opacity:0.6;'
                        f'padding:2px 0;border-bottom:1px solid rgba(128,128,128,0.06);">'
                        f'{icon_svg("circle-check", size=12, color="#22b573")} <span style="margin-left:6px;">{r}</span></div>'
                        for r in _cm.match_reasons
                    )
                    st.markdown(f"""
                        <div class="metric-card" style="padding:16px 18px;min-height:420px;
                                    display:flex;flex-direction:column;">
                            <div style="display:flex;align-items:center;justify-content:space-between;
                                        margin-bottom:12px;">
                                <span style="color:var(--text-color);font-size:12px;font-weight:700;
                                             opacity:0.5;">案例 {_ci+1}</span>
                                <div style="display:flex;align-items:center;gap:6px;">
                                    <div style="width:38px;height:38px;border-radius:50%;
                                                background:conic-gradient({_score_clr} {int(_cm.score)}%,
                                                rgba(128,128,128,0.12) {int(_cm.score)}%);
                                                display:flex;align-items:center;justify-content:center;
                                                position:relative;">
                                        <div style="position:absolute;inset:4px;border-radius:50%;
                                                    background:var(--secondary-background-color);"></div>
                                        <span style="position:relative;color:{_score_clr};font-size:11px;
                                                     font-weight:800;z-index:1;">{int(_cm.score)}</span>
                                    </div>
                                    <span style="background:{_score_clr}18;color:{_score_clr};
                                                 font-size:10px;font-weight:700;padding:2px 8px;
                                                 border-radius:10px;border:1px solid {_score_clr}33;">
                                        {_cm.score_label}</span>
                                </div>
                            </div>
                            <div style="margin-bottom:10px;padding-bottom:8px;min-height:52px;
                                        border-bottom:1px solid rgba(128,128,128,0.08);">
                                {_reasons_html}
                            </div>
                            <div style="margin-bottom:10px;min-height:72px;">
                                <div style="color:var(--text-color);opacity:0.4;font-size:10px;
                                            letter-spacing:0.5px;margin-bottom:4px;">问题描述</div>
                                <div style="font-size:12px;color:var(--text-color);opacity:0.78;
                                            line-height:1.6;display:-webkit-box;-webkit-line-clamp:3;
                                            -webkit-box-orient:vertical;overflow:hidden;">
                                    {_cm.problem[:120]}{'…' if len(_cm.problem)>120 else ''}</div>
                            </div>
                            <div style="margin-bottom:10px;min-height:60px;">
                                <div style="color:var(--text-color);opacity:0.4;font-size:10px;
                                            letter-spacing:0.5px;margin-bottom:4px;">根因分析</div>
                                <div style="font-size:12px;color:var(--text-color);opacity:0.7;
                                            line-height:1.5;display:-webkit-box;-webkit-line-clamp:3;
                                            -webkit-box-orient:vertical;overflow:hidden;">
                                    {_cm.root_cause[:100]}{'…' if len(_cm.root_cause)>100 else ''}</div>
                            </div>
                            <div style="margin-bottom:10px;min-height:60px;">
                                <div style="color:var(--text-color);opacity:0.4;font-size:10px;
                                            letter-spacing:0.5px;margin-bottom:4px;">解决方案</div>
                                <div style="font-size:12px;color:#22b573;line-height:1.5;opacity:0.9;
                                            display:-webkit-box;-webkit-line-clamp:3;
                                            -webkit-box-orient:vertical;overflow:hidden;">
                                    {_cm.solution[:100]}{'…' if len(_cm.solution)>100 else ''}</div>
                            </div>
                            <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:auto;padding-top:6px;">
                                <span style="background:rgba(79,110,247,0.08);color:#6681f8;
                                             font-size:10px;padding:2px 8px;border-radius:var(--radius-pill);
                                             border:1px solid rgba(79,110,247,0.18);">{_cm.industry}</span>
                                <span style="background:rgba(128,128,128,0.06);color:var(--text-color);
                                             opacity:0.5;font-size:10px;padding:2px 8px;
                                             border-radius:var(--radius-pill);">{_cm.stage}</span>
                                <span style="background:rgba(128,128,128,0.06);color:var(--text-color);
                                             opacity:0.5;font-size:10px;padding:2px 8px;
                                             border-radius:var(--radius-pill);">{_cm.category}</span>
                            </div>
                        </div>
                    """, unsafe_allow_html=True)

    # 存入 session_state 供报告使用
    st.session_state["p3_similar_cases"] = _similar_cases

# ══════════════════════════════════════════════════════════════════
# 项目分析报告（不放入任何 tab）
# ══════════════════════════════════════════════════════════════════
st.markdown(f"""
    <div style="display:flex;align-items:flex-start;gap:16px;
                background:var(--secondary-background-color);
                border:1px solid rgba(79,110,247,0.20);
                border-left:4px solid #4f6ef7;
                border-radius:12px;padding:20px 24px;margin-bottom:8px;">
        <div style="display:flex;align-items:center;justify-content:center;line-height:1;">{icon_svg("file-stack", size=28, color="#4f6ef7")}</div>
        <div>
            <div style="font-size:14px;font-weight:700;color:var(--text-color);margin-bottom:6px;">
                需要导出完整项目报告？
            </div>
            <div style="font-size:13px;color:var(--text-color);opacity:0.65;line-height:1.8;">
                当前项目的分析结果（风险评分、证据链、AI 诊断、变更评估）已保存至会话，
                请前往第 4 页「AI 问答与报告」的<strong>「结构化报告模板」</strong>区域，
                一键生成并下载 <code>.xlsx</code> / <code>.html</code> 格式的完整报告。
            </div>
        </div>
    </div>
""", unsafe_allow_html=True)
if st.button("前往导出报告 →", type="primary"):
    st.switch_page("pages/4_AI问答与报告.py")

st.markdown("""
    <div class="footer">
        <div class="footer-inner">
            <div class="footer-left">
                <span class="footer-logo">ScopeRadar</span>
                <span class="footer-page">项目详情分析</span>
            </div>
            <div class="footer-right">
                <span class="footer-chip">Step 3 / 4</span>
            </div>
        </div>
        <div class="footer-note">基于多维量化指标的项目经营诊断系统 · 仅供内部管理参考</div>
    </div>
""", unsafe_allow_html=True)
