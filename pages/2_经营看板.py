import html
import re
import sys
import os
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from utils.icons import icon_svg
from utils.risk import COLOR_MAP, C_HIGH, C_MID, C_LOW, C_ACCENT
from utils.styles import inject_css, render_sidebar_console, metric_card, PLT_TEXT, PLT_GRID
from utils.progress_analyzer import build_portfolio_stats

st.set_page_config(page_title="经营看板 · 项目风险雷达", layout="wide",
                   initial_sidebar_state="expanded")
inject_css()
render_sidebar_console()

PLOTLY_CHART_CONFIG = {
    "displayModeBar": False,
    "displaylogo": False,
}
SOFT_GRID = "rgba(108, 118, 148, 0.08)"
SOFT_GRID_FAINT = "rgba(108, 118, 148, 0.05)"

st.markdown("""
    <style>
        .metric-card {
            transition: transform 0.3s ease, box-shadow 0.3s ease, border-color 0.3s ease;
            will-change: transform;
        }
        .metric-card:hover {
            transform: translateY(-2px);
            box-shadow: 0 18px 34px rgba(84, 94, 132, 0.10);
        }
    </style>
""", unsafe_allow_html=True)


def _axis_style(showgrid=False, gridcolor=SOFT_GRID, **overrides):
    axis = dict(
        showgrid=showgrid,
        gridcolor=gridcolor if showgrid else "rgba(0,0,0,0)",
        zeroline=False,
        showline=False,
        linecolor="rgba(0,0,0,0)",
        ticks="",
        tickfont=dict(color=PLT_TEXT),
    )
    axis.update(overrides)
    return axis

st.markdown(f"""
    <div class="hero">
        <div class="hero-scan"></div>
        <div class="hero-glow-left"></div>
        <div class="hero-title"><span class="hero-title-icon">{icon_svg("bar-chart", size=24, color="#a78bfa")}</span> 经营驾驶舱</div>
        <div class="hero-subtitle">
            全项目经营健康度实时监控 · 六维健康评分 · 任务进展综合分析 · 多维 Top 排行
        </div>
        <div class="hero-tags">
            <span>健康评分</span><span>延期 Top5</span><span>回款 Top5</span>
            <span>变更分布</span><span>验收争议</span>
        </div>
    </div>
""", unsafe_allow_html=True)

# ── 数据守卫 ──────────────────────────────────────────────────────
if "result" not in st.session_state:
    st.markdown(f"""
        <div class="info-card" style="border-left-color:#f0962a;
             background:rgba(240,150,42,0.05);">
            <span class="info-card-icon">{icon_svg("triangle-alert", size=16, color="#f0962a")}</span>
            <span>请先前往「1_数据接入」页面上传或加载数据。</span>
        </div>
    """, unsafe_allow_html=True)
    st.stop()

result     = st.session_state["result"].copy()
changes    = st.session_state.get("changes")
acceptance = st.session_state.get("acceptance")
defects    = st.session_state.get("defects")
payments   = st.session_state.get("payments")
schedule   = st.session_state.get("schedule")

# ── 健康评分计算 ──────────────────────────────────────────────────
def _inv(risk_score, max_score=100):
    return round(max(0, max_score - risk_score), 1)

result["需求清晰度"] = 70.0
result["范围稳定度"] = result["变更风险"].apply(_inv)
result["排期合理度"] = result["延期风险"].apply(_inv)
result["验收可控度"] = result["验收风险"].apply(_inv)
result["回款安全度"] = result["回款风险"].apply(_inv)

def calc_cost_deviation(row):
    margin_score   = min(max(row["毛利率"] / 0.30, 0), 1) * 50
    schedule_ratio = row["实际工期"] / max(row["预估工期"], 1)
    schedule_score = max(0, 1 - (schedule_ratio - 1)) * 50
    return round(min(margin_score + schedule_score, 100), 1)

result["成本工时偏差"] = result.apply(calc_cost_deviation, axis=1)
HEALTH_DIMS = ["需求清晰度", "范围稳定度", "排期合理度", "成本工时偏差", "验收可控度", "回款安全度"]
result["健康评分"] = result[HEALTH_DIMS].mean(axis=1).round(1)
result["毛利风险分"] = ((1 - result["毛利率"].clip(0, 1)) * 100).round(1)

# ── 全局进展统计 ──────────────────────────────────────────────────
stats = build_portfolio_stats(result, schedule, changes, defects, acceptance, payments)

# ══════════════════════════════════════════════════════════════════
#  核心指标卡片
# ══════════════════════════════════════════════════════════════════
total_projects  = len(result)
high_risk_count = int((result["风险等级"] == "高风险").sum())
avg_health      = round(result["健康评分"].mean(), 1)
avg_margin      = round(result["毛利率"].mean() * 100, 1)
total_changes   = sum(stats.change_freq.values()) if stats.change_freq else 0
total_disputes  = sum(stats.dispute_dist.values()) if stats.dispute_dist else 0

# ══════════════════════════════════════════════════════════════════
#  全局风险预警
# ══════════════════════════════════════════════════════════════════
_alerts_high = []
_alerts_mid  = []

# 规则1：高风险项目占比 ≥ 30%
if total_projects > 0 and high_risk_count / total_projects >= 0.3:
    _alerts_high.append(
        f"高风险项目集中：{high_risk_count}/{total_projects} 个项目处于高风险状态"
        f"（占比 {high_risk_count/total_projects*100:.0f}%）"
    )

# 规则2：平均健康分 < 40
if avg_health < 40:
    _alerts_high.append(f"整体健康度异常：平均健康分仅 {avg_health} 分（低于警戒线 40 分）")
elif avg_health < 60:
    _alerts_mid.append(f"整体健康度偏低：平均健康分 {avg_health} 分，建议关注")

# 规则3：列出具体高风险项目（最多 5 条）
_high_risk_rows = result[result["风险等级"] == "高风险"].nlargest(5, "总风险分")
for _, _r in _high_risk_rows.iterrows():
    _alerts_high.append(
        f"【{_r['项目名称']}】总风险分 {_r['总风险分']} 分 · "
        f"延期 {int(_r['延期风险'])} · 变更 {int(_r['变更风险'])} · "
        f"回款 {int(_r['回款风险'])}"
    )

# 规则4：中风险项目数 ≥ 总数 50%
_mid_risk_count = int((result["风险等级"] == "中风险").sum())
if total_projects > 0 and _mid_risk_count / total_projects >= 0.5:
    _alerts_mid.append(
        f"中风险项目偏多：{_mid_risk_count}/{total_projects} 个项目处于中风险状态"
    )

_has_alert = bool(_alerts_high or _alerts_mid)
_exp_label = (
    "风险预警  发现高风险预警，请及时处理" if _alerts_high
    else ("风险提示  存在中风险项目，建议关注" if _alerts_mid
          else "风险预警  当前无预警，所有项目状态正常")
)

# ── AI 核心洞察摘要 ──────────────────────────────────────────────
def _to_float(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _top_risk_dimensions(row):
    dim_labels = [
        ("延期风险", "延期"),
        ("变更风险", "变更"),
        ("回款风险", "回款"),
        ("验收风险", "验收"),
    ]
    dims = []
    for col, label in dim_labels:
        if col in row.index:
            score = _to_float(row[col])
            if score > 0:
                dims.append((score, label))
    return sorted(dims, key=lambda x: x[0], reverse=True)[:2]


def _pick_priority_project(rows):
    best_row = None
    best_dims = []
    best_pressure = None
    for _, row in rows.iterrows():
        dims = _top_risk_dimensions(row)
        top_dim_score = dims[0][0] if dims else 0
        total_score = _to_float(row.get("总风险分"))
        health_score = _to_float(row.get("健康评分"), 60)
        pressure_score = total_score * 1.15 + top_dim_score + max(0, 60 - health_score) * 0.35
        if best_pressure is None or pressure_score > best_pressure:
            best_row = row
            best_dims = dims
            best_pressure = pressure_score
    return best_row, best_dims


def _join_labels(labels):
    labels = [label for label in labels if label]
    if not labels:
        return "关键"
    if len(labels) == 1:
        return labels[0]
    return f"{labels[0]}与{labels[1]}"


def _format_dim_scores(dim_scores):
    parts = [f"{label}{int(round(score))}分" for score, label in dim_scores if score > 0]
    return "、".join(parts[:2])


def _format_basis_clauses(clauses):
    clauses = [c for c in clauses if c]
    if not clauses:
        return ""
    if len(clauses) == 1:
        return clauses[0]
    return "，且".join([clauses[0], *clauses[1:]])


def _render_summary_text(text):
    safe_text = html.escape(str(text))
    safe_text = re.sub(
        r"【[^】]+】",
        lambda m: f'<span class="ai-summary-project">{m.group(0)}</span>',
        safe_text,
    )
    safe_text = safe_text.replace("高风险", '<span class="ai-summary-high">高风险</span>')
    safe_text = safe_text.replace("中风险", '<span class="ai-summary-mid">中风险</span>')
    return safe_text


_mid_risk_rows = result[result["风险等级"] == "中风险"].nlargest(5, "总风险分")
_priority_high_project, _priority_high_dims = _pick_priority_project(_high_risk_rows)
_priority_mid_project, _priority_mid_dims = _pick_priority_project(_mid_risk_rows)

if _alerts_high:
    if _priority_high_project is not None:
        _project_name = str(_priority_high_project.get("项目名称", "重点项目"))
        _dim_phrase = _join_labels([label for _, label in _priority_high_dims])
        _total_risk = int(round(_to_float(_priority_high_project.get("总风险分"))))
        _dim_scores_text = _format_dim_scores(_priority_high_dims)

        ai_summary_main = (
            f"AI 诊断发现：当前最需要优先干预的是【{_project_name}】，其{_dim_phrase}维度的高风险"
            "已对整体经营稳定性形成明显压力。"
        )
        ai_summary_basis = (
            f"依据：系统监测到该项目总风险分 {_total_risk} 分"
            f"{f'，{_dim_scores_text}抬升最明显' if _dim_scores_text else ''}，建议优先安排管理层介入。"
        )
    else:
        _high_clauses = []
        if total_projects > 0 and high_risk_count / total_projects >= 0.3:
            _high_clauses.append(f"高风险项目占比达 {high_risk_count / total_projects * 100:.0f}%")
        if avg_health < 40:
            _high_clauses.append(f"平均健康分仅 {avg_health} 分")

        ai_summary_main = "AI 诊断发现：当前经营盘面已出现整体性高风险聚集，组合层面的稳定性正在承压。"
        ai_summary_basis = (
            f"依据：系统监测到{_format_basis_clauses(_high_clauses) or '组合层面高风险信号已被触发'}，"
            "建议优先组织组合级风险处置。"
        )
elif _alerts_mid:
    if _priority_mid_project is not None:
        _project_name = str(_priority_mid_project.get("项目名称", "重点项目"))
        _dim_phrase = _join_labels([label for _, label in _priority_mid_dims])
        _total_risk = int(round(_to_float(_priority_mid_project.get("总风险分"))))
        _dim_scores_text = _format_dim_scores(_priority_mid_dims)
        _mid_basis_clauses = [f"该项目总风险分 {_total_risk} 分"]
        if _dim_scores_text:
            _mid_basis_clauses.append(f"{_dim_scores_text}处于抬升区间")

        ai_summary_main = (
            f"AI 诊断提示：当前项目群总体可控，但【{_project_name}】的{_dim_phrase}中风险信号"
            "已值得提前处置。"
        )
        ai_summary_basis = (
            f"依据：系统识别到{_format_basis_clauses(_mid_basis_clauses)}，建议持续跟踪并提前预警。"
        )
    else:
        _mid_clauses = []
        if total_projects > 0 and _mid_risk_count / total_projects >= 0.5:
            _mid_clauses.append(f"中风险项目占比达 {_mid_risk_count / total_projects * 100:.0f}%")
        if avg_health < 60:
            _mid_clauses.append(f"平均健康分 {avg_health} 分")

        ai_summary_main = "AI 诊断提示：当前项目群总体可控，但已出现值得提前处置的中风险信号。"
        ai_summary_basis = (
            f"依据：系统识别到{_format_basis_clauses(_mid_clauses) or '经营健康度开始波动'}，"
            "建议持续跟踪并提前预警。"
        )
else:
    ai_summary_main = "AI 诊断：当前全盘经营健康，未发现明显隐患。"
    ai_summary_basis = "依据：高风险与中风险预警均未触发，整体运行状态稳定。"

st.markdown('<p class="section-title">核心指标</p>', unsafe_allow_html=True)
row1_c1, row1_c2, row1_c3 = st.columns(3)
metric_card(row1_c1, icon_svg("folder", size=18), "项目总数", total_projects)
metric_card(row1_c2, icon_svg("triangle-alert", size=18), "高风险项目", high_risk_count, "danger")
metric_card(row1_c3, icon_svg("heart", size=18), "平均健康分", avg_health, "success")

st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)

row2_c1, row2_c2, row2_c3 = st.columns(3)
metric_card(row2_c1, icon_svg("trending-up", size=18), "平均毛利率", f"{avg_margin}%", "warning")
metric_card(row2_c2, icon_svg("refresh-cw", size=18), "累计变更次", total_changes, "warning")
metric_card(row2_c3, icon_svg("triangle-alert", size=18), "验收争议项", total_disputes, "danger")

st.markdown("<div style='height:16px'></div>", unsafe_allow_html=True)

st.markdown("""
    <style>
        .ai-summary-strip {
            width: 100%;
            margin: 8px 0 30px 0;
            padding: 14px 16px 14px 14px;
            box-sizing: border-box;
            border-radius: 14px;
            background: linear-gradient(90deg, rgba(167,139,250,0.12) 0%, rgba(167,139,250,0.03) 100%);
            border: 1px solid rgba(167,139,250,0.28);
            border-left: 4px solid #a78bfa;
            box-shadow: 0 6px 16px rgba(167,139,250,0.05);
        }
        .ai-summary-head {
            display: flex;
            align-items: center;
            gap: 8px;
            margin-bottom: 6px;
        }
        .ai-summary-icon {
            font-size: 15px;
            line-height: 1;
            animation: aiSummaryPulse 2.8s ease-in-out infinite;
            transform-origin: center;
        }
        .ai-summary-title {
            font-size: 12px;
            font-weight: 700;
            letter-spacing: 0.2px;
            color: #5f56d3;
        }
        .ai-summary-main {
            color: var(--text-color);
            font-size: 14px;
            font-weight: 700;
            line-height: 1.65;
            margin-bottom: 3px;
        }
        .ai-summary-basis {
            color: var(--text-color);
            opacity: 0.72;
            font-size: 12.5px;
            line-height: 1.7;
        }
        .ai-summary-project {
            color: #5f56d3;
            font-weight: 700;
        }
        .ai-summary-high {
            color: #d14343;
            font-weight: 700;
        }
        .ai-summary-mid {
            color: #d08a18;
            font-weight: 700;
        }
        @keyframes aiSummaryPulse {
            0%, 100% { transform: scale(1); opacity: 0.84; }
            50% { transform: scale(1.08); opacity: 1; }
        }
        @media (max-width: 640px) {
            .ai-summary-strip {
                padding: 12px 14px 13px 12px;
                margin-bottom: 26px;
            }
            .ai-summary-main {
                font-size: 13.5px;
            }
            .ai-summary-basis {
                font-size: 12px;
            }
        }
    </style>
""", unsafe_allow_html=True)
st.markdown(f"""
    <div class="ai-summary-strip">
        <div class="ai-summary-head">
            <span class="ai-summary-icon">{icon_svg("bot", size=15, color="#5f56d3")}</span>
            <span class="ai-summary-title">AI 核心洞察摘要</span>
        </div>
        <div class="ai-summary-main">{_render_summary_text(ai_summary_main)}</div>
        <div class="ai-summary-basis">{_render_summary_text(ai_summary_basis)}</div>
    </div>
""", unsafe_allow_html=True)

with st.expander(_exp_label, expanded=_has_alert):
    if not _has_alert:
        st.markdown(f"""
            <div style="display:flex;align-items:center;gap:10px;padding:10px 4px;">
                <span>{icon_svg("circle-check", size=20, color="#22b573")}</span>
                <span style="color:#22b573;font-size:13px;font-weight:600;">
                    所有项目风险评分均在正常范围内，无需特别关注。
                </span>
            </div>
        """, unsafe_allow_html=True)
    else:
        if _alerts_high:
            _items_html = "".join(
                f'<div style="display:flex;align-items:flex-start;gap:10px;'
                f'padding:8px 0;border-bottom:1px solid rgba(240,79,95,0.12);">'
                f'<span style="background:#f04f5f;color:#fff;font-size:10px;font-weight:700;'
                f'padding:2px 7px;border-radius:10px;white-space:nowrap;flex-shrink:0;'
                f'margin-top:1px;">高风险</span>'
                f'<span style="color:var(--text-color);font-size:13px;opacity:0.85;'
                f'line-height:1.6;">{a}</span></div>'
                for a in _alerts_high
            )
            st.markdown(f"""
                <div style="background:rgba(240,79,95,0.05);border-radius:var(--radius-md);
                            padding:14px 18px;border:1px solid rgba(240,79,95,0.18);
                            border-left:4px solid #f04f5f;margin-bottom:12px;">
                    <div style="color:#f04f5f;font-size:12px;font-weight:700;
                                letter-spacing:0.5px;margin-bottom:10px;">
                        {icon_svg("triangle-alert", size=14, color="#f04f5f")} 高风险预警（{len(_alerts_high)} 条）
                    </div>
                    {_items_html}
                </div>
            """, unsafe_allow_html=True)

        if _alerts_mid:
            _items_html_m = "".join(
                f'<div style="display:flex;align-items:flex-start;gap:10px;'
                f'padding:8px 0;border-bottom:1px solid rgba(240,150,42,0.12);">'
                f'<span style="background:#f0962a;color:#fff;font-size:10px;font-weight:700;'
                f'padding:2px 7px;border-radius:10px;white-space:nowrap;flex-shrink:0;'
                f'margin-top:1px;">中风险</span>'
                f'<span style="color:var(--text-color);font-size:13px;opacity:0.85;'
                f'line-height:1.6;">{a}</span></div>'
                for a in _alerts_mid
            )
            st.markdown(f"""
                <div style="background:rgba(240,150,42,0.05);border-radius:var(--radius-md);
                            padding:14px 18px;border:1px solid rgba(240,150,42,0.18);
                            border-left:4px solid #f0962a;">
                    <div style="color:#f0962a;font-size:12px;font-weight:700;
                                letter-spacing:0.5px;margin-bottom:10px;">
                        {icon_svg("circle-dot", size=14, color="#f0962a")} 中风险提示（{len(_alerts_mid)} 条）
                    </div>
                    {_items_html_m}
                </div>
            """, unsafe_allow_html=True)

# ══════════════════════════════════════════════════════════════════
#  六维健康评分雷达
# ══════════════════════════════════════════════════════════════════
st.markdown('<p class="section-title">经营健康评分 <span class="section-stag">六维</span></p>',
            unsafe_allow_html=True)

DIM_META = {
    "需求清晰度": "需求文档完备度（默认 70 分）",
    "范围稳定度": "变更频率反向映射",
    "排期合理度": "工期超耗程度反向映射",
    "成本工时偏差": "毛利率 + 工时超耗综合",
    "验收可控度": "验收延迟程度反向映射",
    "回款安全度": "回款比例反向映射",
}
DIM_ICONS = {
    "需求清晰度": "notebook-text",
    "范围稳定度": "refresh-cw",
    "排期合理度": "calendar-days",
    "成本工时偏差": "chart-line",
    "验收可控度": "circle-check",
    "回款安全度": "coins",
}

def _health_dim_status(score):
    if score < 40:
        return "需关注", C_HIGH
    if score < 70:
        return "可控区间", C_MID
    return "状态稳健", C_LOW


health_dim_scores = {dim: round(result[dim].mean(), 1) for dim in HEALTH_DIMS}
RADAR_SHORT_LABELS = {
    "需求清晰度": "需求",
    "范围稳定度": "范围",
    "排期合理度": "排期",
    "成本工时偏差": "成本",
    "验收可控度": "验收",
    "回款安全度": "回款",
}

radar_values = [health_dim_scores[dim] for dim in HEALTH_DIMS]
radar_theta_labels = [RADAR_SHORT_LABELS[dim] for dim in HEALTH_DIMS]
radar_theta = radar_theta_labels + [radar_theta_labels[0]]
radar_r = radar_values + [radar_values[0]]
radar_full_labels = HEALTH_DIMS + [HEALTH_DIMS[0]]
radar_tips = [DIM_META[dim] for dim in HEALTH_DIMS] + [DIM_META[HEALTH_DIMS[0]]]
target_baseline = [75] * len(HEALTH_DIMS)
target_r = target_baseline + [target_baseline[0]]
zone_outer = [100] * len(radar_theta)
zone_mid = [70] * len(radar_theta)
zone_inner = [40] * len(radar_theta)
radar_avg_score = round(sum(radar_values) / len(radar_values), 1)
strongest_dim = max(health_dim_scores, key=health_dim_scores.get)
weakest_dim = min(health_dim_scores, key=health_dim_scores.get)

st.markdown("""
    <style>
        .health-radar-side {
            padding: 18px 18px 8px 18px;
            border-radius: 18px;
            border: 1px solid rgba(167,139,250,0.18);
            background: linear-gradient(180deg, rgba(167,139,250,0.06) 0%, rgba(167,139,250,0.015) 100%);
            box-shadow: 0 18px 36px rgba(167,139,250,0.06);
        }
        .health-view-enter {
            animation: healthViewEnter 0.42s cubic-bezier(0.22, 1, 0.36, 1) both;
        }
        .health-card-grid-shell {
            display: grid;
            grid-template-columns: repeat(3, minmax(0, 1fr));
            gap: 16px;
            margin-top: 6px;
        }
        .health-dim-card {
            border-radius: 18px;
            border: 1px solid rgba(167,139,250,0.14);
            background: linear-gradient(180deg, rgba(255,255,255,0.52) 0%, rgba(255,255,255,0.16) 100%);
            box-shadow:
                inset 0 0 0 1px rgba(255,255,255,0.14),
                0 18px 38px rgba(104, 80, 208, 0.06);
            padding: 18px 16px 16px 16px;
            text-align: center;
        }
        .health-dim-icon {
            font-size: 18px;
            margin-bottom: 8px;
        }
        .health-dim-label {
            color: var(--text-color);
            font-size: 12px;
            font-weight: 700;
            opacity: 0.78;
            margin-bottom: 10px;
        }
        .health-dim-ring {
            width: 84px;
            height: 84px;
            border-radius: 50%;
            margin: 0 auto 12px auto;
            display: flex;
            align-items: center;
            justify-content: center;
            position: relative;
            box-shadow: inset 0 0 0 1px rgba(255,255,255,0.12);
        }
        .health-dim-ring::after {
            content: "";
            position: absolute;
            inset: 12px;
            border-radius: 50%;
            background: linear-gradient(180deg, rgba(255,255,255,0.15), rgba(255,255,255,0.04)), var(--secondary-background-color);
            border: 1px solid rgba(128,128,128,0.08);
        }
        .health-dim-ring-value {
            position: relative;
            z-index: 1;
            color: var(--text-color);
            font-size: 24px;
            font-weight: 800;
            letter-spacing: -0.4px;
        }
        .health-dim-pill {
            display: inline-flex;
            align-items: center;
            gap: 6px;
            padding: 5px 10px;
            border-radius: 999px;
            font-size: 10.5px;
            font-weight: 700;
            letter-spacing: 0.2px;
            margin-bottom: 9px;
        }
        .health-dim-pill-dot {
            width: 6px;
            height: 6px;
            border-radius: 50%;
        }
        .health-dim-tip {
            color: var(--text-color);
            opacity: 0.42;
            font-size: 10.5px;
            line-height: 1.55;
        }
        .radar-display-shell {
            position: relative;
            overflow: hidden;
            border-radius: 24px;
            border: 1px solid rgba(167,139,250,0.16);
            background:
                radial-gradient(circle at 50% 46%, rgba(167,139,250,0.09) 0%, rgba(167,139,250,0.03) 34%, rgba(167,139,250,0.00) 68%),
                linear-gradient(180deg, rgba(255,255,255,0.42) 0%, rgba(255,255,255,0.10) 100%);
            box-shadow:
                inset 0 0 0 1px rgba(255,255,255,0.12),
                0 26px 54px rgba(104, 80, 208, 0.08);
        }
        .radar-shell-header {
            position: relative;
            z-index: 3;
            display: flex;
            align-items: center;
            gap: 10px;
            padding: 14px 18px 0 18px;
        }
        .radar-shell-eyebrow {
            display: inline-flex;
            align-items: center;
            gap: 8px;
            color: #7c6cf2;
            font-size: 11px;
            font-weight: 800;
            letter-spacing: 1.8px;
            text-transform: uppercase;
            line-height: 1;
        }
        .radar-shell-meta {
            color: var(--text-color);
            opacity: 0.42;
            font-size: 11px;
            font-weight: 600;
            letter-spacing: 0.2px;
            text-transform: none;
        }
        .radar-live-dot {
            width: 8px;
            height: 8px;
            border-radius: 50%;
            background: #8f7cff;
            box-shadow: 0 0 0 0 rgba(143,124,255,0.45);
            animation: radarLivePulse 2.2s ease-out infinite;
        }
        .radar-ambient-core,
        .radar-sweep,
        .radar-orbit-ring {
            position: absolute;
            pointer-events: none;
        }
        .radar-ambient-core {
            inset: 15% 12% 8% 12%;
            border-radius: 50%;
            background: radial-gradient(circle,
                rgba(167,139,250,0.15) 0%,
                rgba(167,139,250,0.08) 22%,
                rgba(167,139,250,0.04) 42%,
                rgba(167,139,250,0.00) 72%);
            filter: blur(3px);
            z-index: 0;
            animation: radarCorePulse 5.5s ease-in-out infinite;
        }
        .radar-sweep {
            inset: 16% 14% 10% 14%;
            border-radius: 50%;
            z-index: 1;
            opacity: 0.75;
            background: conic-gradient(
                from 0deg,
                rgba(167,139,250,0.00) 0deg,
                rgba(167,139,250,0.00) 300deg,
                rgba(167,139,250,0.05) 334deg,
                rgba(167,139,250,0.15) 348deg,
                rgba(255,255,255,0.30) 356deg,
                rgba(167,139,250,0.00) 360deg
            );
            mix-blend-mode: screen;
            animation: radarSweepSpin 11s linear infinite;
        }
        .radar-orbit-ring {
            border-radius: 50%;
            border: 1px solid rgba(167,139,250,0.12);
            z-index: 0;
        }
        .radar-orbit-ring-a {
            inset: 18% 16% 12% 16%;
            animation: radarOrbitFloat 7.5s ease-in-out infinite;
        }
        .radar-orbit-ring-b {
            inset: 23% 21% 17% 21%;
            border-color: rgba(167,139,250,0.08);
            animation: radarOrbitFloat 9s ease-in-out infinite reverse;
        }
        .radar-plot-stage {
            position: relative;
            z-index: 2;
            padding: 0 8px 12px 8px;
        }
        @keyframes radarCorePulse {
            0%, 100% { transform: scale(0.98); opacity: 0.68; }
            50% { transform: scale(1.02); opacity: 1; }
        }
        @keyframes radarSweepSpin {
            from { transform: rotate(0deg); }
            to { transform: rotate(360deg); }
        }
        @keyframes radarOrbitFloat {
            0%, 100% { transform: scale(1); opacity: 0.72; }
            50% { transform: scale(1.025); opacity: 1; }
        }
        @keyframes radarLivePulse {
            0% { box-shadow: 0 0 0 0 rgba(143,124,255,0.42); }
            70% { box-shadow: 0 0 0 10px rgba(143,124,255,0.00); }
            100% { box-shadow: 0 0 0 0 rgba(143,124,255,0.00); }
        }
        @keyframes healthViewEnter {
            from {
                opacity: 0;
                transform: translateY(10px) scale(0.988);
            }
            to {
                opacity: 1;
                transform: translateY(0) scale(1);
            }
        }
        .health-radar-eyebrow {
            color: #7c6cf2;
            font-size: 11px;
            font-weight: 700;
            letter-spacing: 1.2px;
            text-transform: uppercase;
            margin-bottom: 8px;
        }
        .health-radar-score {
            color: var(--text-color);
            font-size: 34px;
            font-weight: 800;
            letter-spacing: -1px;
            line-height: 1;
        }
        .health-radar-caption {
            color: var(--text-color);
            opacity: 0.48;
            font-size: 12px;
            line-height: 1.6;
            margin-top: 6px;
        }
        .health-radar-brief {
            color: var(--text-color);
            font-size: 12.5px;
            line-height: 1.7;
            margin: 14px 0 12px 0;
            padding-top: 12px;
            border-top: 1px solid rgba(90, 102, 132, 0.10);
        }
        .health-radar-brief strong {
            font-weight: 700;
        }
        .health-radar-item {
            display: flex;
            align-items: flex-start;
            justify-content: space-between;
            gap: 12px;
            padding: 11px 0;
            border-bottom: 1px solid rgba(90, 102, 132, 0.08);
        }
        .health-radar-item:last-child {
            border-bottom: none;
        }
        .health-radar-name {
            color: var(--text-color);
            font-size: 13px;
            font-weight: 700;
            line-height: 1.5;
        }
        .health-radar-tip {
            color: var(--text-color);
            opacity: 0.46;
            font-size: 11px;
            line-height: 1.55;
            margin-top: 2px;
        }
        .health-radar-value {
            text-align: right;
            flex-shrink: 0;
        }
        .health-radar-num {
            color: var(--text-color);
            font-size: 18px;
            font-weight: 800;
            line-height: 1;
            margin-bottom: 5px;
        }
        @media (max-width: 900px) {
            .health-card-grid-shell {
                grid-template-columns: repeat(2, minmax(0, 1fr));
            }
            .radar-shell-header {
                padding-top: 12px;
            }
            .health-radar-side {
                margin-top: 10px;
            }
        }
        @media (max-width: 640px) {
            .health-card-grid-shell {
                grid-template-columns: 1fr;
            }
        }
    </style>
""", unsafe_allow_html=True)

if "health_view_mode" not in st.session_state:
    st.session_state["health_view_mode"] = "radar"

toggle_col1, toggle_col2, _toggle_spacer = st.columns([1.15, 1.15, 4.7])
with toggle_col1:
    if st.button(
        "全息雷达",
        key="health_view_mode_radar",
        use_container_width=True,
        type="primary" if st.session_state["health_view_mode"] == "radar" else "secondary",
    ):
        if st.session_state["health_view_mode"] != "radar":
            st.session_state["health_view_mode"] = "radar"
            st.rerun()
with toggle_col2:
    if st.button(
        "六维卡片",
        key="health_view_mode_cards",
        use_container_width=True,
        type="primary" if st.session_state["health_view_mode"] == "cards" else "secondary",
    ):
        if st.session_state["health_view_mode"] != "cards":
            st.session_state["health_view_mode"] = "cards"
            st.rerun()

health_view_mode = st.session_state["health_view_mode"]

if health_view_mode == "radar":
    radar_col, meta_col = st.columns([2.55, 0.95], gap="large")

    with radar_col:
        st.markdown("""
            <div class="chart-container radar-display-shell health-view-enter">
                <div class="radar-shell-header">
                    <div class="radar-shell-eyebrow">
                        <span class="radar-live-dot"></span>
                        ScopeRadar Holo Scan
                        <span class="radar-shell-meta">六维经营健康总览</span>
                    </div>
                </div>
                <div class="radar-plot-stage">
                    <div class="radar-ambient-core"></div>
                    <div class="radar-sweep"></div>
                    <div class="radar-orbit-ring radar-orbit-ring-a"></div>
                    <div class="radar-orbit-ring radar-orbit-ring-b"></div>
        """, unsafe_allow_html=True)
        fig_health_radar = go.Figure()
        fig_health_radar.add_trace(go.Scatterpolar(
            r=zone_outer,
            theta=radar_theta,
            mode="lines",
            fill="toself",
            fillcolor="rgba(34, 181, 115, 0.045)",
            line=dict(color="rgba(0,0,0,0)", width=0),
            hoverinfo="skip",
            showlegend=False,
        ))
        fig_health_radar.add_trace(go.Scatterpolar(
            r=zone_mid,
            theta=radar_theta,
            mode="lines",
            fill="toself",
            fillcolor="rgba(240, 150, 42, 0.045)",
            line=dict(color="rgba(0,0,0,0)", width=0),
            hoverinfo="skip",
            showlegend=False,
        ))
        fig_health_radar.add_trace(go.Scatterpolar(
            r=zone_inner,
            theta=radar_theta,
            mode="lines",
            fill="toself",
            fillcolor="rgba(240, 79, 95, 0.04)",
            line=dict(color="rgba(0,0,0,0)", width=0),
            hoverinfo="skip",
            showlegend=False,
        ))
        fig_health_radar.add_trace(go.Scatterpolar(
            r=target_r,
            theta=radar_theta,
            mode="lines",
            line=dict(color="rgba(255,255,255,0.55)", width=1.4, dash="dash"),
            hoverinfo="skip",
            showlegend=False,
        ))
        fig_health_radar.add_trace(go.Scatterpolar(
            r=radar_r,
            theta=radar_theta,
            mode="lines",
            line=dict(color="rgba(167, 139, 250, 0.18)", width=16),
            hoverinfo="skip",
            showlegend=False,
        ))
        fig_health_radar.add_trace(go.Scatterpolar(
            r=radar_r,
            theta=radar_theta,
            mode="markers",
            marker=dict(
                size=18,
                color="rgba(167, 139, 250, 0.18)",
                line=dict(color="rgba(0,0,0,0)", width=0),
            ),
            hoverinfo="skip",
            showlegend=False,
        ))
        fig_health_radar.add_trace(go.Scatterpolar(
            r=radar_r,
            theta=radar_theta,
            mode="lines+markers",
            fill="toself",
            fillcolor="rgba(167, 139, 250, 0.24)",
            line=dict(color="#9e86ff", width=4),
            marker=dict(
                size=9,
                color="#b29cff",
                line=dict(color="rgba(255,255,255,0.94)", width=1.8),
            ),
            customdata=list(zip(radar_full_labels, radar_tips)),
            hovertemplate="<b>%{customdata[0]}</b><br>平均健康分: %{r:.1f}<br>%{customdata[1]}<extra></extra>",
            name="六维健康评分",
        ))
        fig_health_radar.update_layout(
            height=520,
            showlegend=False,
            dragmode=False,
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            margin=dict(t=30, b=22, l=24, r=24),
            font=dict(color=PLT_TEXT),
            hoverlabel=dict(
                bgcolor="rgba(18, 24, 38, 0.90)",
                bordercolor="rgba(167,139,250,0.45)",
                font=dict(color="#f7f7fb", size=12),
            ),
            transition=dict(duration=520, easing="cubic-in-out"),
            annotations=[
                dict(
                    x=0.5,
                    y=0.50,
                    xref="paper",
                    yref="paper",
                    text=(
                        f"<span style='font-size:38px;font-weight:800;color:#2c2559;'>{radar_avg_score:.1f}</span>"
                        "<br><span style='font-size:11px;letter-spacing:2.2px;color:rgba(94,84,218,0.76);"
                        "font-weight:700;'>PORTFOLIO HEALTH</span>"
                    ),
                    showarrow=False,
                    align="center",
                ),
            ],
            polar=dict(
                bgcolor="rgba(0,0,0,0)",
                domain=dict(x=[0.03, 0.97], y=[0.04, 0.96]),
                radialaxis=dict(
                    visible=True,
                    range=[0, 100],
                    tickvals=[20, 40, 60, 80, 100],
                    tickfont=dict(color="rgba(94, 104, 128, 0.34)", size=10),
                    gridcolor="rgba(108, 118, 148, 0.08)",
                    linecolor="rgba(108, 118, 148, 0.10)",
                    angle=8,
                    ticks="",
                    showline=False,
                ),
                angularaxis=dict(
                    rotation=90,
                    direction="clockwise",
                    gridcolor="rgba(108, 118, 148, 0.06)",
                    linecolor="rgba(108, 118, 148, 0.10)",
                    tickfont=dict(color=PLT_TEXT, size=13),
                ),
            ),
        )
        st.plotly_chart(
            fig_health_radar,
            use_container_width=True,
            config={**PLOTLY_CHART_CONFIG, "scrollZoom": False, "doubleClick": False, "showTips": False},
        )
        st.markdown('</div></div>', unsafe_allow_html=True)

    with meta_col:
        _radar_items_html = ""
        for dim in HEALTH_DIMS:
            score = health_dim_scores[dim]
            status_text, status_color = _health_dim_status(score)
            _radar_items_html += (
                '<div class="health-radar-item">'
                '<div>'
                f'<div class="health-radar-name">{html.escape(dim)}</div>'
                f'<div class="health-radar-tip">{html.escape(DIM_META[dim])}</div>'
                '</div>'
                '<div class="health-radar-value">'
                f'<div class="health-radar-num">{score:.1f}</div>'
                f'<div style="display:inline-flex;align-items:center;gap:6px;'
                f'padding:4px 9px;border-radius:999px;'
                f'background:{status_color}12;border:1px solid {status_color}20;'
                f'color:{status_color};font-size:10px;font-weight:700;white-space:nowrap;">'
                f'<span style="width:6px;height:6px;border-radius:50%;background:{status_color};"></span>'
                f'{status_text}'
                '</div>'
                '</div>'
                '</div>'
            )

        _radar_side_html = (
            '<div class="health-radar-side health-view-enter">'
            '<div class="health-radar-eyebrow">Radar Snapshot</div>'
            f'<div class="health-radar-score">{radar_avg_score:.1f}</div>'
            '<div class="health-radar-caption">六维平均健康分</div>'
            '<div class="health-radar-brief">'
            f'最稳健维度：<strong>{html.escape(strongest_dim)}</strong><br>'
            f'最需关注维度：<strong>{html.escape(weakest_dim)}</strong>'
            '</div>'
            f'{_radar_items_html}'
            '</div>'
        )
        st.markdown(_radar_side_html, unsafe_allow_html=True)
else:
    _cards_html = ""
    for dim in HEALTH_DIMS:
        score = health_dim_scores[dim]
        score_int = int(score)
        status_text, status_color = _health_dim_status(score)
        icon = DIM_ICONS[dim]
        _cards_html += (
            '<div class="health-dim-card">'
            f'<div class="health-dim-icon">{icon_svg(icon, size=18, color=status_color)}</div>'
            f'<div class="health-dim-label">{html.escape(dim)}</div>'
            f'<div class="health-dim-ring" style="background:conic-gradient(from -90deg, {status_color} {score_int}%, rgba(128,128,128,0.12) {score_int}%);">'
            f'<div class="health-dim-ring-value">{score_int}</div>'
            '</div>'
            f'<div class="health-dim-pill" style="background:{status_color}12;border:1px solid {status_color}28;color:{status_color};">'
            f'<span class="health-dim-pill-dot" style="background:{status_color};box-shadow:0 0 0 4px {status_color}16;"></span>'
            f'{status_text}'
            '</div>'
            f'<div class="health-dim-tip">{html.escape(DIM_META[dim])}</div>'
            '</div>'
        )
    st.markdown(
        f'<div class="health-card-grid-shell health-view-enter">{_cards_html}</div>',
        unsafe_allow_html=True,
    )

st.markdown("<div style='height:30px'></div>", unsafe_allow_html=True)

# ══════════════════════════════════════════════════════════════════
#  健康分 vs 毛利率气泡图
# ══════════════════════════════════════════════════════════════════
st.markdown('<p class="section-title">健康分 vs 毛利率分布</p>', unsafe_allow_html=True)

fig_bubble = px.scatter(
    result,
    x="健康评分", y="毛利率",
    size="合同金额",
    color="风险等级",
    color_discrete_map=COLOR_MAP,
    hover_name="项目名称",
    size_max=50,
    custom_data=["项目名称", "风险等级", "总风险分"],
)
fig_bubble.update_traces(
    hovertemplate="<b>%{customdata[0]}</b><br>健康分: %{x}<br>"
                  "毛利率: %{y:.1%}<br>风险等级: %{customdata[1]}<extra></extra>"
)
fig_bubble.update_yaxes(tickformat=".0%", zeroline=False, showline=False, ticks="")
fig_bubble.update_layout(
    plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
    font=dict(color=PLT_TEXT),
    xaxis=_axis_style(showgrid=True, gridcolor=SOFT_GRID, range=[0, 105]),
    yaxis=_axis_style(showgrid=True, gridcolor=SOFT_GRID),
    legend=dict(font=dict(color=PLT_TEXT)),
    margin=dict(t=16, b=28, l=28, r=12), height=320,
)
st.markdown('<div class="chart-container">', unsafe_allow_html=True)
st.plotly_chart(fig_bubble, use_container_width=True, config=PLOTLY_CHART_CONFIG)
st.markdown('</div>', unsafe_allow_html=True)

# ══════════════════════════════════════════════════════════════════
#  Top 5 风险排行（延期 / 毛利 / 回款）
# ══════════════════════════════════════════════════════════════════
st.markdown('<p class="section-title">多维 Top 5 风险排行</p>', unsafe_allow_html=True)

def top5_bar(df, col, title, color):
    top = df.nlargest(5, col)[["项目名称", col]].reset_index(drop=True)
    display_values = top[col].map(lambda v: f"{float(v):.1f}".rstrip("0").rstrip("."))
    fig = go.Figure(go.Bar(
        x=top[col], y=top["项目名称"],
        orientation="h",
        marker=dict(color=color, line_width=0, opacity=0.85),
        text=display_values, textposition="outside",
        customdata=display_values,
        textfont=dict(size=11, color=PLT_TEXT),
        hovertemplate="<b>%{y}</b><br>" + title + ": %{customdata}<extra></extra>",
    ))
    fig.update_layout(
        title=dict(text=title, font=dict(size=13, color=PLT_TEXT)),
        plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
        xaxis=_axis_style(showgrid=True, gridcolor=SOFT_GRID_FAINT, range=[0, 115]),
        yaxis=_axis_style(showgrid=False, autorange="reversed"),
        font=dict(color=PLT_TEXT),
        margin=dict(t=34, b=8, l=10, r=28), height=260,
    )
    return fig

col_t1, col_t2, col_t3 = st.columns(3)
with col_t1:
    st.markdown('<div class="chart-container">', unsafe_allow_html=True)
    st.plotly_chart(top5_bar(result, "延期风险", "延期风险 Top 5", C_HIGH),
                    use_container_width=True, config=PLOTLY_CHART_CONFIG)
    st.markdown('</div>', unsafe_allow_html=True)
    if stats.delay_top5:
        st.markdown(
            '<div style="color:var(--text-color);opacity:0.45;font-size:11px;'
            'letter-spacing:0.5px;margin:8px 0 6px;">延期天数明细</div>',
            unsafe_allow_html=True,
        )
        _delay_df = pd.DataFrame(stats.delay_top5)
        _delay_df.columns = ["项目名称", "延期风险分", "延期天数"]
        st.dataframe(_delay_df, use_container_width=True, hide_index=True, height=180)
with col_t2:
    st.markdown('<div class="chart-container">', unsafe_allow_html=True)
    st.plotly_chart(top5_bar(result, "毛利风险分", "毛利风险 Top 5", C_MID),
                    use_container_width=True, config=PLOTLY_CHART_CONFIG)
    st.markdown('</div>', unsafe_allow_html=True)
    st.markdown(
        '<div style="color:var(--text-color);opacity:0.45;font-size:11px;'
        'letter-spacing:0.5px;margin:8px 0 6px;">毛利风险明细</div>',
        unsafe_allow_html=True,
    )
    _margin_df = (
        result.nlargest(5, "毛利风险分")[["项目名称", "毛利率", "毛利风险分"]]
        .reset_index(drop=True)
        .assign(毛利率=lambda df: df["毛利率"].map(lambda v: f"{v*100:.1f}%"))
    )
    st.dataframe(_margin_df, use_container_width=True, hide_index=True, height=180)
with col_t3:
    st.markdown('<div class="chart-container">', unsafe_allow_html=True)
    st.plotly_chart(top5_bar(result, "回款风险", "回款风险 Top 5", "#a78bfa"),
                    use_container_width=True, config=PLOTLY_CHART_CONFIG)
    st.markdown('</div>', unsafe_allow_html=True)
    if stats.payment_top5:
        st.markdown(
            '<div style="color:var(--text-color);opacity:0.45;font-size:11px;'
            'letter-spacing:0.5px;margin:8px 0 6px;">回款逾期明细</div>',
            unsafe_allow_html=True,
        )
        _pay_df = pd.DataFrame(stats.payment_top5)
        _pay_df.columns = ["项目名称", "回款风险分", "逾期/未付笔数"]
        st.dataframe(_pay_df, use_container_width=True, hide_index=True, height=180)

# ══════════════════════════════════════════════════════════════════
#  任务进展综合分析：变更 / 验收 / 回款 / 缺陷
# ══════════════════════════════════════════════════════════════════
st.markdown('<p class="section-title">任务进展综合分析</p>', unsafe_allow_html=True)

prog_tab1, prog_tab2, prog_tab3 = st.tabs(["变更分析", "验收与回款", "质量监控"])

with prog_tab1:
    tl, tr = st.columns(2)
    with tl:
        if stats.change_freq:
            _cf_df = pd.DataFrame(
                list(stats.change_freq.items()), columns=["项目", "变更次数"]
            ).sort_values("变更次数", ascending=False)
            fig_cf = go.Figure(go.Bar(
                x=_cf_df["项目"], y=_cf_df["变更次数"],
                marker=dict(color=C_ACCENT, line_width=0, opacity=0.85),
                text=_cf_df["变更次数"], textposition="outside",
                textfont=dict(size=11, color=PLT_TEXT),
                hovertemplate="<b>%{x}</b><br>变更次数: %{y}<extra></extra>",
            ))
            fig_cf.update_layout(
                title=dict(text="各项目变更频次", font=dict(size=13, color=PLT_TEXT)),
                plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
                xaxis=_axis_style(showgrid=False, tickangle=-30),
                yaxis=_axis_style(showgrid=True, gridcolor=SOFT_GRID_FAINT),
                font=dict(color=PLT_TEXT),
                margin=dict(t=34, b=28, l=16, r=12), height=280,
            )
            st.markdown('<div class="chart-container">', unsafe_allow_html=True)
            st.plotly_chart(fig_cf, use_container_width=True, config=PLOTLY_CHART_CONFIG)
            st.markdown('</div>', unsafe_allow_html=True)
        else:
            st.markdown(f"""
                <div class="info-card">
                    <span class="info-card-icon">{icon_svg("circle-info", size=16, color="#6681f8")}</span>
                    <span>变更记录（changes.csv）未加载，无法显示变更频次分布。</span>
                </div>
            """, unsafe_allow_html=True)
    with tr:
        if stats.change_type_dist:
            _ct_df = pd.DataFrame(
                list(stats.change_type_dist.items()), columns=["变更类型", "次数"]
            )
            fig_ct = px.pie(
                _ct_df, names="变更类型", values="次数",
                color_discrete_sequence=[C_ACCENT, C_MID, C_LOW, "#a78bfa", C_HIGH],
                title="变更类型分布",
            )
            fig_ct.update_traces(
                textposition="outside",
                textfont=dict(color=PLT_TEXT),
                hovertemplate="<b>%{label}</b><br>次数: %{value}<br>占比: %{percent}<extra></extra>",
            )
            fig_ct.update_layout(
                plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
                font=dict(color=PLT_TEXT),
                legend=dict(font=dict(color=PLT_TEXT)),
                title=dict(font=dict(size=13, color=PLT_TEXT)),
                margin=dict(t=34, b=8, l=8, r=8), height=280,
            )
            st.markdown('<div class="chart-container">', unsafe_allow_html=True)
            st.plotly_chart(fig_ct, use_container_width=True, config=PLOTLY_CHART_CONFIG)
            st.markdown('</div>', unsafe_allow_html=True)
        else:
            st.markdown(f"""
                <div class="info-card">
                    <span class="info-card-icon">{icon_svg("circle-info", size=16, color="#6681f8")}</span>
                    <span>变更类型数据不可用。</span>
                </div>
            """, unsafe_allow_html=True)

with prog_tab2:
    tl, tr = st.columns(2)
    with tl:
        if stats.dispute_dist:
            _disp_df = pd.DataFrame(
                list(stats.dispute_dist.items()), columns=["项目", "争议项数"]
            ).sort_values("争议项数", ascending=False)
            fig_disp = go.Figure(go.Bar(
                x=_disp_df["项目"], y=_disp_df["争议项数"],
                marker=dict(color=C_MID, line_width=0, opacity=0.85),
                text=_disp_df["争议项数"], textposition="outside",
                textfont=dict(size=11, color=PLT_TEXT),
                hovertemplate="<b>%{x}</b><br>争议项数: %{y}<extra></extra>",
            ))
            fig_disp.update_layout(
                title=dict(text="各项目验收争议项数", font=dict(size=13, color=PLT_TEXT)),
                plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
                xaxis=_axis_style(showgrid=False, tickangle=-30),
                yaxis=_axis_style(showgrid=True, gridcolor=SOFT_GRID_FAINT),
                font=dict(color=PLT_TEXT),
                margin=dict(t=34, b=42, l=16, r=12), height=280,
            )
            st.markdown('<div class="chart-container">', unsafe_allow_html=True)
            st.plotly_chart(fig_disp, use_container_width=True, config=PLOTLY_CHART_CONFIG)
            st.markdown('</div>', unsafe_allow_html=True)
        else:
            st.markdown(f"""
                <div class="info-card">
                    <span class="info-card-icon">{icon_svg("circle-info", size=16, color="#6681f8")}</span>
                    <span>验收记录（acceptance.csv）未加载，无法显示验收争议分布。</span>
                </div>
            """, unsafe_allow_html=True)
    with tr:
        if stats.payment_status_dist:
            _ps_df = pd.DataFrame(
                list(stats.payment_status_dist.items()), columns=["状态", "笔数"]
            )
            _status_colors = {
                "paid": C_LOW, "已付": C_LOW, "已支付": C_LOW,
                "late": C_MID, "逾期": C_MID,
                "unpaid": C_HIGH, "未付": C_HIGH, "未支付": C_HIGH,
            }
            fig_ps = px.pie(
                _ps_df, names="状态", values="笔数",
                color="状态", color_discrete_map=_status_colors,
                title="回款状态分布",
            )
            fig_ps.update_traces(
                textposition="outside",
                textfont=dict(color=PLT_TEXT),
                hovertemplate="<b>%{label}</b><br>笔数: %{value}<br>占比: %{percent}<extra></extra>",
            )
            fig_ps.update_layout(
                plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
                font=dict(color=PLT_TEXT),
                legend=dict(font=dict(color=PLT_TEXT)),
                title=dict(font=dict(size=13, color=PLT_TEXT)),
                margin=dict(t=34, b=8, l=8, r=8), height=280,
            )
            st.markdown('<div class="chart-container">', unsafe_allow_html=True)
            st.plotly_chart(fig_ps, use_container_width=True, config=PLOTLY_CHART_CONFIG)
            st.markdown('</div>', unsafe_allow_html=True)
        else:
            st.markdown(f"""
                <div class="info-card">
                    <span class="info-card-icon">{icon_svg("circle-info", size=16, color="#6681f8")}</span>
                    <span>回款记录（payments.csv）未加载，无法显示回款状态分布。</span>
                </div>
            """, unsafe_allow_html=True)

with prog_tab3:
    if stats.defect_summary:
        _def_df = pd.DataFrame(
            list(stats.defect_summary.items()), columns=["项目", "总缺陷数"]
        ).sort_values("总缺陷数", ascending=False)
        fig_def = go.Figure(go.Bar(
            x=_def_df["项目"], y=_def_df["总缺陷数"],
            marker=dict(color=C_HIGH, line_width=0, opacity=0.80),
            text=_def_df["总缺陷数"], textposition="outside",
            textfont=dict(size=11, color=PLT_TEXT),
            hovertemplate="<b>%{x}</b><br>总缺陷数: %{y}<extra></extra>",
        ))
        fig_def.update_layout(
            title=dict(text="各项目总缺陷数", font=dict(size=13, color=PLT_TEXT)),
            plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
            xaxis=_axis_style(showgrid=False, tickangle=-30),
            yaxis=_axis_style(showgrid=True, gridcolor=SOFT_GRID_FAINT),
            font=dict(color=PLT_TEXT),
            margin=dict(t=34, b=42, l=16, r=12), height=300,
        )
        st.markdown('<div class="chart-container">', unsafe_allow_html=True)
        st.plotly_chart(fig_def, use_container_width=True, config=PLOTLY_CHART_CONFIG)
        st.markdown('</div>', unsafe_allow_html=True)
    else:
        st.markdown(f"""
            <div class="info-card">
                <span class="info-card-icon">{icon_svg("circle-info", size=16, color="#6681f8")}</span>
                <span>缺陷记录（defects.csv）未加载，无法显示质量压力分布。</span>
            </div>
        """, unsafe_allow_html=True)

st.markdown("""
    <div class="footer">
        <div class="footer-inner">
            <div class="footer-left">
                <span class="footer-logo">ScopeRadar</span>
                <span class="footer-page">经营看板</span>
            </div>
            <div class="footer-right">
                <span class="footer-chip">Step 2 / 4</span>
            </div>
        </div>
        <div class="footer-note">基于多维量化指标的项目经营诊断系统 · 仅供内部管理参考</div>
    </div>
""", unsafe_allow_html=True)
