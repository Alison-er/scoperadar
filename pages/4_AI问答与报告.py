import sys
import os
import datetime
import streamlit as st

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from utils.icons import icon_svg
from utils.risk import COLOR_MAP, C_HIGH, C_MID, C_LOW, C_ACCENT, generate_insights
from utils.styles import inject_css, render_sidebar_console
from utils.case_matcher import classify_case_question, find_similar_cases, format_cases_for_prompt
from utils.evidence_builder import build_evidence_chain, format_evidence_for_prompt
from utils.export_excel import build_operation_excel, build_project_excel
from utils.export_html import build_operation_html, build_project_html
from utils.llm_config import create_llm_client, get_llm_api_key, get_llm_model, get_llm_model_label

st.set_page_config(page_title="AI问答与报告 · 项目风险雷达", layout="wide", initial_sidebar_state="expanded")
inject_css()
render_sidebar_console()

# ── 页面专属增强 CSS ──────────────────────────────────────────────
st.markdown("""
<style>
/* ── AI 问答页专属科技感样式 ── */

/* Hero 增强：扫描线动画 */
@keyframes scanline {
    0%   { transform: translateY(-100%); opacity: 0; }
    10%  { opacity: 0.06; }
    90%  { opacity: 0.06; }
    100% { transform: translateY(500%); opacity: 0; }
}
@keyframes pulse-ring {
    0%   { transform: scale(0.92); opacity: 0.6; }
    50%  { transform: scale(1.06); opacity: 0.15; }
    100% { transform: scale(0.92); opacity: 0.6; }
}
@keyframes blink {
    0%, 100% { opacity: 1; }
    50%       { opacity: 0; }
}
@keyframes shimmer {
    0%   { background-position: -200% center; }
    100% { background-position: 200% center; }
}
@keyframes fadeInUp {
    from { opacity: 0; transform: translateY(12px); }
    to   { opacity: 1; transform: translateY(0); }
}

.ai-hero {
    background: var(--secondary-background-color);
    border-radius: 18px;
    padding: 36px 44px 28px 44px;
    margin-bottom: 24px;
    border: 1px solid rgba(79,110,247,0.20);
    box-shadow: 0 0 0 1px rgba(79,110,247,0.06), 0 4px 24px rgba(0,0,0,0.10);
    position: relative;
    overflow: hidden;
}
.ai-hero::before {
    content: "";
    position: absolute; top: 0; left: 0; right: 0; height: 2px;
    background: linear-gradient(90deg, transparent, #4f6ef7 40%, #a78bfa 60%, transparent);
}
.ai-hero::after {
    content: "";
    position: absolute; top: -20%; left: -10%;
    width: 340px; height: 340px;
    background: radial-gradient(circle, rgba(79,110,247,0.08) 0%, transparent 65%);
    border-radius: 50%;
    pointer-events: none;
}
.ai-hero-scan {
    position: absolute; top: 0; left: 0; right: 0; bottom: 0;
    background: linear-gradient(180deg, transparent 0%, rgba(79,110,247,0.04) 50%, transparent 100%);
    animation: scanline 4s ease-in-out infinite;
    pointer-events: none;
}
.ai-hero-badge {
    display: inline-flex; align-items: center; gap: 6px;
    background: rgba(79,110,247,0.12);
    border: 1px solid rgba(79,110,247,0.25);
    border-radius: 20px;
    padding: 4px 12px;
    font-size: 11px; font-weight: 700;
    color: #6681f8;
    letter-spacing: 0.5px;
    margin-bottom: 12px;
}
.ai-hero-badge::before {
    content: ""; display: inline-block;
    width: 6px; height: 6px; border-radius: 50%;
    background: #4f6ef7;
    animation: pulse-ring 1.8s ease-in-out infinite;
}
.ai-hero-title {
    font-size: 28px; font-weight: 800;
    color: var(--text-color);
    letter-spacing: 0.3px;
    margin-bottom: 8px;
    text-shadow: 0 1px 0 rgba(255,255,255,0.04);
}
.ai-hero-sub {
    font-size: 13px;
    color: var(--text-color);
    opacity: 0.55;
    line-height: 1.7;
}
.ai-hero-stats {
    display: flex; gap: 24px; margin-top: 20px; flex-wrap: wrap;
}
.ai-hero-stat {
    display: flex; align-items: center; gap: 8px;
}
.ai-hero-stat-dot {
    width: 8px; height: 8px; border-radius: 50%;
}
.ai-hero-stat-text {
    font-size: 12px; color: var(--text-color); opacity: 0.55;
}
.ai-hero-stat-val {
    font-size: 13px; font-weight: 700; color: var(--text-color);
}

/* ── 输入区科技感 ── */
.ask-container {
    background: var(--secondary-background-color);
    border-radius: 16px;
    padding: 24px 28px 20px 28px;
    border: 1px solid rgba(79,110,247,0.15);
    box-shadow: 0 2px 16px rgba(0,0,0,0.06), inset 0 1px 0 rgba(255,255,255,0.04);
    margin-bottom: 16px;
    position: relative;
    overflow: hidden;
}
.ask-container::before {
    content: "";
    position: absolute; top: 0; left: 0; right: 0; height: 1px;
    background: linear-gradient(90deg, transparent, rgba(79,110,247,0.4), transparent);
}
.ask-label {
    font-size: 12px; font-weight: 700;
    color: #6681f8;
    letter-spacing: 1px;
    text-transform: uppercase;
    margin-bottom: 12px;
    display: flex; align-items: center; gap: 6px;
}
.ask-label::before {
    content: "";
    display: inline-block; width: 4px; height: 14px;
    background: linear-gradient(180deg, #4f6ef7, #a78bfa);
    border-radius: 2px;
}

/* ── 快捷按钮 ── */
.example-chip {
    display: inline-flex; align-items: center; gap: 5px;
    background: rgba(79,110,247,0.08);
    border: 1px solid rgba(79,110,247,0.18);
    border-radius: 20px;
    padding: 4px 12px;
    font-size: 12px;
    color: var(--text-color);
    cursor: pointer;
    transition: all .18s;
    white-space: nowrap;
}
.example-chip:hover {
    background: rgba(79,110,247,0.18);
    border-color: rgba(79,110,247,0.40);
    transform: translateY(-1px);
}

/* ── 问题类型卡片 ── */
.qtype-card {
    background: var(--secondary-background-color);
    border-radius: 14px;
    padding: 18px 16px;
    border: 1px solid rgba(128,128,128,0.12);
    transition: all .2s;
    position: relative; overflow: hidden;
    min-height: 160px;
    display: flex; flex-direction: column;
}
.qtype-card::before {
    content: "";
    position: absolute; top: 0; left: 0; right: 0; height: 3px;
    border-radius: 14px 14px 0 0;
}
.qtype-card:hover {
    transform: translateY(-3px);
    box-shadow: 0 8px 24px rgba(0,0,0,0.10);
}
.qtype-icon {
    font-size: 22px; margin-bottom: 10px;
}
.qtype-badge {
    display: inline-block;
    font-size: 10px; font-weight: 800;
    padding: 2px 8px; border-radius: 10px;
    color: #fff; letter-spacing: 0.5px;
    margin-bottom: 8px;
}
.qtype-examples {
    font-size: 11.5px;
    color: var(--text-color);
    opacity: 0.5;
    line-height: 1.7;
    flex: 1;
}

/* ── 回答卡片科技感 ── */
.answer-card {
    background: var(--secondary-background-color);
    border-radius: 14px;
    padding: 22px 26px;
    border: 1px solid rgba(128,128,128,0.12);
    margin-top: 20px;
    position: relative;
    overflow: hidden;
    animation: fadeInUp 0.35s ease;
    box-shadow: 0 4px 20px rgba(0,0,0,0.07);
}
.answer-card::before {
    content: "";
    position: absolute; top: 0; left: 0; right: 0; height: 2px;
}
.answer-meta {
    display: flex; flex-wrap: wrap; align-items: center;
    gap: 10px; margin-bottom: 16px;
    padding-bottom: 14px;
    border-bottom: 1px solid rgba(128,128,128,0.10);
}
.answer-tag {
    display: inline-flex; align-items: center; gap: 4px;
    font-size: 11px; font-weight: 700;
    padding: 3px 10px; border-radius: 20px;
    color: #fff;
}
.answer-scope {
    font-size: 12px;
    color: var(--text-color); opacity: 0.5;
    display: flex; align-items: center; gap: 4px;
}
.answer-body {
    color: var(--text-color);
    font-size: 13.5px;
    line-height: 1.9;
    opacity: 0.85;
}
.answer-body li {
    margin-bottom: 6px;
    padding-left: 4px;
}

/* ── 识别标签 ── */
.classify-bar {
    margin-top: 16px; padding: 12px 18px;
    border-radius: 10px;
    background: var(--secondary-background-color);
    border: 1px solid rgba(128,128,128,0.12);
    display: flex; align-items: center; gap: 12px; flex-wrap: wrap;
    font-size: 13px; color: var(--text-color);
}
.classify-bar .q-text { opacity: 0.65; }
.classify-q-badge {
    font-size: 11px; font-weight: 700;
    padding: 2px 10px; border-radius: 12px; color: #fff;
}

/* ── 报告模板区 ── */
.rpt-header {
    background: var(--secondary-background-color);
    border-radius: 14px;
    padding: 20px 24px;
    border: 1px solid rgba(128,128,128,0.12);
    margin-bottom: 16px;
    position: relative; overflow: hidden;
}
.rpt-header::before {
    content: "";
    position: absolute; top: 0; left: 0; right: 0; height: 2px;
    background: linear-gradient(90deg, #4f6ef7, #a78bfa, #22b573);
}
.rpt-card {
    background: var(--secondary-background-color);
    border-radius: 14px;
    padding: 20px 18px;
    border: 1px solid rgba(128,128,128,0.12);
    margin-bottom: 10px;
    transition: all .2s;
    position: relative; overflow: hidden;
}
.rpt-card:hover {
    transform: translateY(-2px);
    box-shadow: 0 6px 20px rgba(0,0,0,0.08);
}
.rpt-card-stripe {
    position: absolute; top: 0; left: 0; bottom: 0;
    width: 4px; border-radius: 14px 0 0 14px;
}
.rpt-card-title {
    font-size: 13.5px; font-weight: 700;
    color: var(--text-color);
    margin-bottom: 6px;
    padding-left: 8px;
}
.rpt-card-desc {
    font-size: 12px;
    color: var(--text-color); opacity: 0.5;
    line-height: 1.65;
    padding-left: 8px;
}

@media (min-width: 1200px) {
    .rpt-card {
        min-height: 220px;
        display: flex;
        flex-direction: column;
    }
    .rpt-card-desc {
        flex: 1;
    }
}

/* ── 章节标题增强 ── */
.section-title-ai {
    display: flex; align-items: center; gap: 10px;
    margin: var(--section-space-top) 0 var(--section-space-bottom) 0;
    font-size: 16px; font-weight: 800;
    color: var(--text-color);
    letter-spacing: .3px;
    line-height: 1.2;
}
.section-title-ai::before {
    content: "";
    display: block; width: 4px; height: 18px;
    background: linear-gradient(180deg, #4f6ef7, #a78bfa);
    border-radius: 999px;
    flex-shrink: 0;
}
.section-title-ai .stag {
    font-size: 10.5px; font-weight: 800;
    padding: 3px 9px; border-radius: 10px;
    background: rgba(79,110,247,0.10);
    color: #6681f8;
    letter-spacing: 0.5px;
    text-transform: uppercase;
    border: 1px solid rgba(79,110,247,0.14);
}

/* ── 光标闪烁效果 ── */
.cursor-blink::after {
    content: "|";
    animation: blink 1s step-end infinite;
    color: #4f6ef7;
}
</style>
""", unsafe_allow_html=True)

# ── 数据守卫 ──────────────────────────────────────────────────────
if "result" not in st.session_state or "df" not in st.session_state:
    st.markdown(f"""
        <div class="info-card" style="border-left-color:#f0962a;background:rgba(240,150,42,0.05);">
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
cases      = st.session_state.get("cases")
api_key    = get_llm_api_key()
llm_model  = get_llm_model()
llm_model_label = get_llm_model_label()

total_projects = len(result)
n_high = int((result["风险等级"] == "高风险").sum())
avg_score = round(float(result["总风险分"].mean()), 1)

# ── Hero 区 ──────────────────────────────────────────────────────
st.markdown(f"""
<div class="ai-hero">
    <div class="ai-hero-scan"></div>
    <div class="ai-hero-badge">智能引擎 · {llm_model_label}</div>
    <div class="ai-hero-title">智能问答 &amp; 报告中心</div>
    <div class="ai-hero-sub">
        自然语言提问 · 智能分类路由 · 数据直答 + 大模型深度分析<br>
        支持排名查询、分布统计、风险原因溯源、一键生成结构化报告
    </div>
    <div class="ai-hero-stats">
        <div class="ai-hero-stat">
            <div class="ai-hero-stat-dot" style="background:#4f6ef7;"></div>
            <span class="ai-hero-stat-text">监控项目&nbsp;</span>
            <span class="ai-hero-stat-val">{total_projects} 个</span>
        </div>
        <div class="ai-hero-stat">
            <div class="ai-hero-stat-dot" style="background:#f04f5f;"></div>
            <span class="ai-hero-stat-text">高风险&nbsp;</span>
            <span class="ai-hero-stat-val">{n_high} 个</span>
        </div>
        <div class="ai-hero-stat">
            <div class="ai-hero-stat-dot" style="background:#f0962a;"></div>
            <span class="ai-hero-stat-text">平均风险分&nbsp;</span>
            <span class="ai-hero-stat-val">{avg_score}</span>
        </div>
        <div class="ai-hero-stat">
            <div class="ai-hero-stat-dot" style="background:{"#22b573" if api_key else "#888ea8"};"></div>
            <span class="ai-hero-stat-text">AI 状态&nbsp;</span>
            <span class="ai-hero-stat-val" style="color:{"#22b573" if api_key else "#888ea8"};">
                {"已就绪" if api_key else "未配置"}
            </span>
        </div>
    </div>
</div>
""", unsafe_allow_html=True)


# ════════════════════════════════════════════════════════════════
# 工具函数
# ════════════════════════════════════════════════════════════════

def classify_question(q: str) -> str:
    q = q.strip()
    rank_kw   = ["最", "哪些", "排名", "Top", "top", "前几", "最高", "最低",
                 "最多", "最少", "可能延期", "可能亏损", "风险最"]
    dist_kw   = ["分布", "频繁", "多少个", "占比", "哪类", "哪种", "统计",
                 "比例", "客户", "变更最", "类型"]
    reason_kw = ["为什么", "原因", "怎么", "如何", "分析", "解释", "说明",
                 "风险高", "风险低", "问题在"]
    report_kw = ["报告", "总结", "生成", "输出", "汇总", "本月", "诊断报告",
                 "经营报告", "导出"]
    for kw in report_kw:
        if kw in q: return "report"
    for kw in reason_kw:
        if kw in q: return "reason"
    for kw in dist_kw:
        if kw in q: return "distribution"
    for kw in rank_kw:
        if kw in q: return "ranking"
    return "reason"


def call_llm(prompt: str, spinner_text: str = "AI 正在分析中...") -> str:
    if not api_key:
        return ""
    client = create_llm_client(api_key)
    with st.spinner(spinner_text):
        resp = client.chat.completions.create(
            model=llm_model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.5, max_tokens=1500,
        )
    return resp.choices[0].message.content.strip()


def render_answer_card(q_type_label: str, q_type_color: str,
                       data_scope: str, evidence_summary: str, answer: str):
    html_answer = ""
    for line in answer.strip().splitlines():
        line = line.strip()
        if not line:
            html_answer += "<br>"
        elif line.startswith("- ") or line.startswith("• "):
            html_answer += f"<li style='margin-bottom:6px;'>{line[2:]}</li>"
        elif line.startswith("##"):
            html_answer += (f"<div style='font-weight:700;margin:12px 0 5px 0;"
                            f"color:var(--text-color);font-size:13px;'>"
                            f"{line.lstrip('#').strip()}</div>")
        else:
            html_answer += f"<p style='margin:0 0 6px 0;'>{line}</p>"

    evidence_html = (
        f'<span class="answer-scope">{icon_svg("link", size=12, color="currentColor")}&nbsp;{evidence_summary}</span>'
        if evidence_summary else ""
    )

    st.markdown(f"""
        <div class="answer-card" style="border-top:2px solid {q_type_color};">
            <div class="answer-meta">
                <span class="answer-tag" style="background:{q_type_color};">{q_type_label}</span>
                <span class="answer-scope">{icon_svg("bar-chart", size=12, color="currentColor")}&nbsp;{data_scope}</span>
                {evidence_html}
            </div>
            <div class="answer-body">
                <ul style="margin:0;padding-left:20px;list-style-type:none;">
                    {html_answer}
                </ul>
            </div>
        </div>
    """, unsafe_allow_html=True)


# ════════════════════════════════════════════════════════════════
# 各类问题处理函数
# ════════════════════════════════════════════════════════════════

def handle_ranking(question: str):
    q = question
    answer_lines = []
    data_scope   = f"全部 {len(result)} 个项目"
    evidence     = "projects.csv 风险评分"

    if any(k in q for k in ["延期", "工期", "排期"]):
        top = result.nlargest(5, "延期风险")[["项目名称", "延期风险", "总风险分", "风险等级"]]
        answer_lines.append("**延期风险 Top 5**")
        for _, r in top.iterrows():
            answer_lines.append(f"- {r['项目名称']}：延期风险 {int(r['延期风险'])} 分，"
                                 f"总风险 {r['总风险分']}（{r['风险等级']}）")
    elif any(k in q for k in ["亏损", "毛利", "利润", "赚钱"]):
        r2 = result.copy()
        r2["毛利风险分"] = ((1 - r2["毛利率"].clip(0, 1)) * 100).round(1)
        top = r2.nlargest(5, "毛利风险分")[["项目名称", "毛利率", "毛利风险分"]]
        answer_lines.append("**毛利率最低 Top 5**")
        for _, r in top.iterrows():
            answer_lines.append(f"- {r['项目名称']}：毛利率 {round(r['毛利率']*100,1)}%，"
                                 f"毛利风险 {r['毛利风险分']} 分")
    elif any(k in q for k in ["变更", "需求"]):
        top = result.nlargest(5, "变更风险")[["项目名称", "变更风险", "变更次数"]]
        answer_lines.append("**变更风险 Top 5**")
        for _, r in top.iterrows():
            answer_lines.append(f"- {r['项目名称']}：变更风险 {int(r['变更风险'])} 分，"
                                 f"变更次数 {int(r['变更次数'])} 次")
    elif any(k in q for k in ["回款", "付款", "欠款"]):
        top = result.nlargest(5, "回款风险")[["项目名称", "回款风险", "回款比例"]]
        answer_lines.append("**回款风险 Top 5**")
        for _, r in top.iterrows():
            answer_lines.append(f"- {r['项目名称']}：回款风险 {int(r['回款风险'])} 分，"
                                 f"已回款 {round(r['回款比例']*100,1)}%")
    else:
        top = result.nlargest(5, "总风险分")[["项目名称", "总风险分", "风险等级"]]
        answer_lines.append("**综合风险 Top 5**")
        for _, r in top.iterrows():
            answer_lines.append(f"- {r['项目名称']}：总风险分 {r['总风险分']}（{r['风险等级']}）")

    render_answer_card("排名类", C_HIGH, data_scope, evidence, "\n".join(answer_lines))


def handle_distribution(question: str):
    q = question
    answer_lines = []
    data_scope   = ""
    evidence     = ""

    if any(k in q for k in ["客户", "变更最", "哪类客户"]):
        if changes is not None and "项目编号" in changes.columns:
            merged = changes.merge(df[["项目编号", "客户类型"]], on="项目编号", how="left")
            grp = merged.groupby("客户类型").size().sort_values(ascending=False).reset_index()
            grp.columns = ["客户类型", "变更次数"]
            data_scope = f"changes.csv（{len(changes)} 条）"
            evidence   = "按客户类型分组"
            answer_lines.append("**各客户类型变更频率：**")
            for _, r in grp.iterrows():
                answer_lines.append(f"- {r['客户类型']}：{r['变更次数']} 次")
        else:
            answer_lines.append("changes.csv 未加载，无法统计客户变更分布。")
    elif any(k in q for k in ["风险等级", "高风险", "分布", "占比"]):
        grp = result["风险等级"].value_counts()
        total = len(result)
        data_scope = f"全部 {total} 个项目"
        evidence   = "风险等级字段"
        answer_lines.append("**项目风险等级分布：**")
        for lv, cnt in grp.items():
            answer_lines.append(f"- {lv}：{cnt} 个（{round(cnt/total*100,1)}%）")
    elif any(k in q for k in ["验收", "争议"]):
        if acceptance is not None:
            if "验收结果" in acceptance.columns:
                grp = acceptance["验收结果"].value_counts()
                data_scope = f"acceptance.csv（{len(acceptance)} 条）"
                evidence   = "验收结果字段"
                answer_lines.append("**验收结果分布：**")
                for res, cnt in grp.items():
                    answer_lines.append(f"- {res}：{cnt} 次")
            if "争议项数" in acceptance.columns:
                answer_lines.append(f"- 累计争议项：{int(acceptance['争议项数'].sum())} 条")
        else:
            answer_lines.append("acceptance.csv 未加载。")
    elif any(k in q for k in ["回款", "付款状态", "逾期"]):
        if payments is not None and "付款状态" in payments.columns:
            grp = payments["付款状态"].value_counts()
            data_scope = f"payments.csv（{len(payments)} 条）"
            evidence   = "付款状态字段"
            answer_lines.append("**回款状态分布：**")
            for s, cnt in grp.items():
                answer_lines.append(f"- {s}：{cnt} 笔")
        else:
            answer_lines.append("payments.csv 未加载。")
    else:
        if "当前阶段" in df.columns:
            grp = df["当前阶段"].value_counts()
            data_scope = f"projects.csv（{len(df)} 个项目）"
            evidence   = "当前阶段字段"
            answer_lines.append("**项目当前阶段分布：**")
            for s, cnt in grp.items():
                answer_lines.append(f"- {s}：{cnt} 个")
        else:
            answer_lines.append("未识别到分布类数据字段，请细化问题。")

    render_answer_card("分布类", C_ACCENT, data_scope, evidence, "\n".join(answer_lines))


def handle_reason(question: str):
    target_name = None
    for name in result["项目名称"].tolist():
        if name in question:
            target_name = name
            break

    if target_name is None:
        if not api_key:
            st.info(f"原因类问题需要 AI 分析，请先在 .env 中配置 {llm_model_label} 的 API Key。")
            return
        try:
            answer = call_llm(
                f"你是一名软件外包项目管理专家，熟悉交付风险、合同管理与客户关系。\n"
                f"用户问：{question}\n\n"
                f"【当前项目组合概况】\n"
                f"- 项目总数：{len(result)} 个\n"
                f"- 高风险：{(result['风险等级']=='高风险').sum()} 个"
                f"（占比 {round((result['风险等级']=='高风险').sum()/max(len(result),1)*100,1)}%）\n"
                f"- 中风险：{(result['风险等级']=='中风险').sum()} 个\n"
                f"- 平均总风险分：{round(result['总风险分'].mean(),1)} 分\n"
                f"- 平均健康评分：{round(result['健康评分'].mean(),1) if '健康评分' in result.columns else '—'} 分\n\n"
                f"请结合上述数据，用 3-5 条分析回答用户问题。\n"
                f"每条格式：- 【关键点】具体分析内容，需引用数字依据。"
            )
            render_answer_card("原因类", C_MID,
                               f"全部 {len(result)} 个项目（宏观层面）",
                               "projects.csv 综合统计", answer)
        except Exception as e:
            st.error(f"AI 请求失败：{e}")
        return

    r   = result[result["项目名称"] == target_name].iloc[0]
    raw = df[df["项目名称"] == target_name].iloc[0]
    pid = str(raw.get("项目编号", ""))

    # ── 优先使用 page 3 已缓存的证据链 ──────────────────────────
    _cached_chain = st.session_state.get("p3_evidence_chain")
    if (_cached_chain and
            st.session_state.get("p3_project") == target_name and
            _cached_chain):
        ev_chain = _cached_chain
    else:
        # 现场构建（不含 doc_summary 和 similar_cases）
        ev_chain = build_evidence_chain(
            project_id  = pid,
            project_row = raw,
            result_row  = r,
            schedule    = st.session_state.get("schedule"),
            changes     = changes,
            defects     = st.session_state.get("defects"),
            acceptance  = acceptance,
            payments    = payments,
        )

    evidence_text = format_evidence_for_prompt(ev_chain, max_items=15)
    evidence_summary = f"总风险分 {r['总风险分']}（{r['风险等级']}）；共 {len(ev_chain)} 条证据"

    if not api_key:
        st.info(f"原因类问题需要 AI 分析，请先在 .env 中配置 {llm_model_label} 的 API Key。")
        return

    insights = generate_insights(r, raw)
    insight_text = "\n".join(f"- {t}：{d}" for _, t, d in insights)

    prompt = f"""你是一名拥有 10 年经验的软件外包项目管理顾问，专注交付风险诊断。
用户问题：「{question}」

═══════════════════════════════════════
【项目数据】
═══════════════════════════════════════
- 项目名称：{target_name}
- 客户类型：{raw.get('客户类型', '—')}
- 合同金额：¥{float(raw.get('合同金额', 0)):,.0f}
- 预估工期：{int(raw.get('预估工期', 0))} 天　实际工期：{int(raw.get('实际工期', 0))} 天
  → 超耗：{int(raw.get('实际工期',0)) - int(raw.get('预估工期',0))} 天
- 毛利率：{round(float(raw.get('毛利率', 0))*100, 1)}%
- 回款比例：{round(float(raw.get('回款比例', 0))*100, 1)}%
- 综合风险分：{r['总风险分']}（{r['风险等级']}）
- 延期 {int(r['延期风险'])} · 变更 {int(r['变更风险'])} · 质量 {int(r['质量风险'])} · 验收 {int(r['验收风险'])} · 回款 {int(r['回款风险'])}

═══════════════════════════════════════
【结构化证据链】
═══════════════════════════════════════
{evidence_text or "（无结构化证据，请上传任务进展数据）"}

═══════════════════════════════════════
【系统规则诊断】
═══════════════════════════════════════
{insight_text or "（无诊断结论）"}

═══════════════════════════════════════
【回答要求】
═══════════════════════════════════════
请先从证据链中找出与用户问题最相关的 2-3 条关键证据，再进行原因分析。
输出格式（严格遵守）：
1. 先输出一句"核心判断"（1 句话，含具体数字）
2. 再列出 3-5 条原因，每条格式：- 【维度名称】原因描述（引用数字/证据）"""

    try:
        answer = call_llm(prompt)
        render_answer_card("原因类", C_MID,
                           f"项目：{target_name}",
                           evidence_summary,
                           answer)
    except Exception as e:
        st.error(f"AI 请求失败：{e}")


def handle_report(question: str):
    """
    生成结构化诊断报告（6章节）：
    项目概况 / 需求文档风险 / 沟通记录风险 / 任务进展风险 / 相似案例参考 / 管理建议
    """
    now       = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    total     = len(result)
    n_high    = int((result["风险等级"] == "高风险").sum())
    n_mid     = int((result["风险等级"] == "中风险").sum())
    n_low     = int((result["风险等级"] == "低风险").sum())
    avg_score = round(float(result["总风险分"].mean()), 1)
    avg_mg    = round(float(result["毛利率"].mean()) * 100, 1) if "毛利率" in result.columns else "N/A"
    top_high  = result[result["风险等级"] == "高风险"].nlargest(5, "总风险分")

    # ── 证据链（来自 page 3 缓存，或现场构建）──────────────────────
    _rpt_ev_chain = st.session_state.get("p3_evidence_chain", [])

    # 按风险类型分组证据
    _doc_ev_text   = format_evidence_for_prompt(
        [e for e in _rpt_ev_chain if e.resource_type == "需求文档"], max_items=8)
    _comm_ev_text  = format_evidence_for_prompt(
        [e for e in _rpt_ev_chain if e.resource_type == "沟通记录"], max_items=6)
    _prog_ev_text  = format_evidence_for_prompt(
        [e for e in _rpt_ev_chain if e.resource_type in ("进度排期", "质量缺陷", "变更记录")], max_items=8)
    _case_ev_items = [e for e in _rpt_ev_chain if e.resource_type == "历史案例"]
    _high_ev_text  = format_evidence_for_prompt(
        [e for e in _rpt_ev_chain if e.risk_level == "高"], max_items=10)

    # ── 各章节 AI 内容 ────────────────────────────────────────────
    sec_doc = sec_comm = sec_prog = sec_cases = sec_suggest = ""

    if api_key:
        # 一、需求文档风险
        try:
            sec_doc = call_llm(
                f"你是一名软件外包项目管理专家，专注需求管理与范围控制。\n\n"
                f"【需求文档风险证据】\n"
                f"{_doc_ev_text or '（未上传需求文档，无直接证据）'}\n\n"
                f"任务：\n"
                f"1. 若有证据，提取其中最关键的 2-3 个需求风险点，说明可能导致的交付后果。\n"
                f"2. 若无文档证据，基于软件外包行业经验，指出缺乏需求文档的典型风险。\n"
                f"每条格式：- 【风险点】描述（含潜在影响）",
                "AI 正在分析需求文档风险..."
            )
        except Exception:
            sec_doc = "（AI 分析失败）"

        # 二、沟通记录风险
        try:
            sec_comm = call_llm(
                f"你是一名软件外包项目管理专家，专注客户沟通与合同管理。\n\n"
                f"【沟通记录风险证据】\n"
                f"{_comm_ev_text or '（无沟通记录数据）'}\n\n"
                f"【关联变更/验收证据（间接反映沟通质量）】\n"
                f"{format_evidence_for_prompt([e for e in _rpt_ev_chain if e.resource_type in ('变更记录','验收记录')], max_items=4) or '（无）'}\n\n"
                f"任务：识别 2-3 个沟通管理风险，说明其对项目交付的影响。\n"
                f"每条格式：- 【风险点】描述（结合变更/验收数据推断沟通问题）",
                "AI 正在分析沟通记录风险..."
            )
        except Exception:
            sec_comm = "（AI 分析失败）"

        # 三、任务进展风险
        try:
            sec_prog = call_llm(
                f"你是一名软件外包项目管理专家，专注进度、质量与变更管控。\n\n"
                f"【任务进展风险证据（进度/质量/变更）】\n"
                f"{_prog_ev_text or '（未上传任务进展数据）'}\n\n"
                f"任务：从延期、变更蔓延、质量压力三个维度各分析 1-2 个关键风险，共 3-5 条。\n"
                f"每条格式：- 【维度·风险点】描述（引用证据中的具体数值）\n"
                f"若某维度无证据，请注明「暂无数据，建议上传对应 CSV」。",
                "AI 正在分析任务进展风险..."
            )
        except Exception:
            sec_prog = "（AI 分析失败）"

        # 四、管理建议
        try:
            _top_high_names = "、".join(top_high["项目名称"].tolist()) if not top_high.empty else "无"
            sec_suggest = call_llm(
                f"你是一名软件外包公司的运营顾问，需要为管理层提供可操作的改善建议。\n\n"
                f"【当前项目组合状况】\n"
                f"- 项目总数：{total}，高风险：{n_high}（{round(n_high/max(total,1)*100,1)}%），"
                f"中风险：{n_mid}，低风险：{n_low}\n"
                f"- 平均综合风险分：{avg_score} / 100\n"
                f"- 平均毛利率：{avg_mg}%\n"
                f"- 最高风险项目：{_top_high_names}\n\n"
                f"【高风险证据摘要（最严重的问题）】\n"
                f"{_high_ev_text or '（无高风险证据）'}\n\n"
                f"任务：给出 5-6 条具体可操作的管理建议，必须覆盖以下四个维度：\n"
                f"① 需求管理与范围控制　② 进度管控与预警\n"
                f"③ 质量保障与验收管理　④ 回款跟进与合同管理\n"
                f"每条格式：- 【维度】行动建议（说明责任人、具体行动、预期效果）",
                "AI 正在生成管理建议..."
            )
        except Exception:
            sec_suggest = "（AI 分析失败）"
    else:
        sec_doc  = f"（未配置 {llm_model_label} API Key，跳过 AI 分析）"
        sec_comm = f"（未配置 {llm_model_label} API Key，跳过 AI 分析）"
        sec_prog = f"（未配置 {llm_model_label} API Key，跳过 AI 分析）"
        sec_suggest = f"（未配置 {llm_model_label} API Key，跳过 AI 建议）"

    # ── 相似案例参考章节（纯数据，无需 AI）────────────────────────
    if _case_ev_items:
        case_lines = []
        for ev in _case_ev_items:
            case_lines.append(f"**{ev.resource_name}**（{ev.rule_name}）\n\n{ev.content}")
        sec_cases = "\n\n".join(case_lines)
    else:
        sec_cases = "（暂无相似历史案例，请在单项目分析页加载 cases.csv 并查看案例匹配结果）"

    # ── 构建 Markdown 报告正文 ─────────────────────────────────────
    high_proj_md = "\n".join(
        f"- **{r['项目名称']}**：总风险分 {r['总风险分']}（{r['风险等级']}）"
        f" | 延期 {int(r['延期风险'])} · 变更 {int(r['变更风险'])} · "
        f"质量 {int(r['质量风险'])} · 验收 {int(r['验收风险'])} · 回款 {int(r['回款风险'])}"
        for _, r in top_high.iterrows()
    ) or "_当期无高风险项目。_"

    doc_ev_md = ""
    if [e for e in _rpt_ev_chain if e.resource_type == "需求文档"]:
        for ev in [e for e in _rpt_ev_chain if e.resource_type == "需求文档"][:5]:
            doc_ev_md += f"\n> **{ev.rule_name}**（{ev.risk_level}风险）：{ev.content}\n"
    else:
        doc_ev_md = "\n_（无需求文档证据，建议在单项目分析页上传需求文档）_\n"

    comm_ev_md = ""
    comm_items = [e for e in _rpt_ev_chain if e.resource_type == "沟通记录"]
    if comm_items:
        for ev in comm_items[:4]:
            comm_ev_md += f"\n> **{ev.rule_name}**（{ev.risk_level}风险）：{ev.content}\n"
    else:
        comm_ev_md = "\n_（无沟通记录数据，AI 分析基于变更/验收行为推断）_\n"

    prog_ev_md = ""
    prog_items = [e for e in _rpt_ev_chain if e.resource_type in ("进度排期", "质量缺陷", "变更记录")]
    if prog_items:
        for ev in prog_items[:5]:
            prog_ev_md += f"\n> **[{ev.resource_type}] {ev.rule_name}**（{ev.risk_level}风险）：{ev.content}\n"
    else:
        prog_ev_md = "\n_（无进度/质量数据）_\n"

    report_md = f"""# 项目风险综合诊断报告

> 生成时间：{now}

---

## 一、项目概况

| 指标 | 数值 |
|------|------|
| 监控项目总数 | {total} 个 |
| 高风险项目 | {n_high} 个（{round(n_high/total*100,1) if total else 0}%）|
| 中风险项目 | {n_mid} 个（{round(n_mid/total*100,1) if total else 0}%）|
| 低风险项目 | {n_low} 个（{round(n_low/total*100,1) if total else 0}%）|
| 平均综合风险分 | {avg_score} 分 |
| 平均毛利率 | {avg_mg}% |

**高风险项目列表：**

{high_proj_md}

---

## 二、需求文档风险

**证据摘录：**
{doc_ev_md}

**AI 分析：**

{sec_doc}

---

## 三、沟通记录风险

**证据摘录：**
{comm_ev_md}

**AI 分析：**

{sec_comm}

---

## 四、任务进展风险

**证据摘录：**
{prog_ev_md}

**AI 分析：**

{sec_prog}

---

## 五、相似案例参考

{sec_cases}

---

## 六、管理建议

{sec_suggest}

---

> 本报告由「项目风险雷达」系统自动生成，生成时间：{now}
"""

    # 摘要显示在答案卡中
    answer_preview = (
        f"## 项目概况\n"
        f"监控 {total} 个项目，高风险 {n_high} 个，平均风险分 {avg_score}。\n\n"
        f"## 需求文档风险\n{sec_doc[:200]}{'…' if len(sec_doc)>200 else ''}\n\n"
        f"## 任务进展风险\n{sec_prog[:200]}{'…' if len(sec_prog)>200 else ''}\n\n"
        f"## 管理建议\n{sec_suggest[:300]}{'…' if len(sec_suggest)>300 else ''}\n\n"
        f"如需下载完整的结构化诊断报告、需求澄清单或变更评估报告，请直接滚动至本页面下方的「结构化报告模板」区域一键生成并下载。"
    )

    render_answer_card("报告类", C_LOW, f"全部 {total} 个项目",
                       f"高风险 {n_high} 个，平均风险分 {avg_score}，共 6 章节", answer_preview)


def handle_case_query(question: str):
    """处理「有没有类似项目」类案例检索问题"""
    if cases is None or cases.empty:
        render_answer_card(
            "案例类", "#a78bfa",
            "历史案例库",
            "cases.csv 未加载",
            "历史案例库尚未加载。请在「1_数据接入」→「历史案例」Tab 上传 cases.csv 后重试。",
        )
        return

    # 尝试识别用户问题中是否提及某个项目名
    target_row = None
    for name in result["项目名称"].tolist():
        if name in question:
            target_row = df[df["项目名称"] == name].iloc[0]
            break
    # 若未匹配到项目名，默认使用风险最高的项目
    if target_row is None:
        top_pid = result.nlargest(1, "总风险分").iloc[0]
        target_row = df[df["项目名称"] == top_pid["项目名称"]].iloc[0]

    similar = find_similar_cases(target_row, cases, top_n=3)
    proj_name = str(target_row.get("项目名称", "当前项目"))

    if not similar:
        render_answer_card(
            "案例类", "#a78bfa",
            f"项目：{proj_name}",
            f"cases.csv（{len(cases)} 条）",
            f"在 {len(cases)} 条历史案例中未找到与「{proj_name}」显著相似的案例（行业/阶段/风险等级差异较大）。",
        )
        return

    # 渲染数据直答卡
    case_text_lines = [f"在历史案例库中找到 {len(similar)} 条相似案例（对比项目：{proj_name}）：\n"]
    for i, cm in enumerate(similar, 1):
        reasons_str = "、".join(cm.match_reasons)
        case_text_lines.append(
            f"- **案例{i}（{cm.case_id}）**  相似度 {cm.score:.0f} 分 · {cm.score_label}\n"
            f"  匹配原因：{reasons_str}\n"
            f"  问题：{cm.problem[:80]}{'…' if len(cm.problem)>80 else ''}\n"
            f"  根因：{cm.root_cause[:80]}{'…' if len(cm.root_cause)>80 else ''}\n"
            f"  方案：{cm.solution[:80]}{'…' if len(cm.solution)>80 else ''}"
        )
    data_answer = "\n".join(case_text_lines)

    # 若有 API Key，调用 LLM 进行综合总结
    if api_key:
        cases_ctx = format_cases_for_prompt(similar)

        # 附加当前项目的证据链中非案例类条目，增强上下文
        _proj_chain = st.session_state.get("p3_evidence_chain", [])
        _proj_ev_text = format_evidence_for_prompt(
            [e for e in _proj_chain if e.risk_type != "案例参考"],
            max_items=8,
        )

        llm_prompt = (
            f"你是一名拥有 10 年经验的软件外包项目管理顾问，擅长从历史案例中提炼可迁移的经验教训。\n"
            f"用户问题：「{question}」\n\n"
            f"【当前项目信息】\n"
            f"- 项目：{proj_name}\n"
            f"- 客户类型：{target_row.get('客户类型','—')}\n"
            f"- 当前阶段：{target_row.get('当前阶段','—')}\n"
            f"- 风险等级：{target_row.get('风险等级','—')}\n\n"
            f"【当前项目证据链（当前问题的风险来源）】\n"
            f"{_proj_ev_text or '（无证据数据）'}\n\n"
            f"【相似历史案例（可参考的经验教训）】\n"
            f"{cases_ctx}\n\n"
            f"任务：\n"
            f"1. 先用 1-2 句话点明当前项目与历史案例最关键的相似点\n"
            f"2. 再给出 3-5 条具体可操作建议，每条格式：\n"
            f"   - 【行动方向】建议内容（说明来自哪个历史案例的经验，以及预期效果）\n"
            f"注意：建议必须结合当前项目的证据数据，不得脱离实际泛泛而谈。"
        )
        try:
            ai_summary = call_llm(llm_prompt, "AI 正在综合分析历史案例...")
            full_answer = data_answer + f"\n\n**AI 综合分析：**\n{ai_summary}"
        except Exception:
            full_answer = data_answer
    else:
        full_answer = data_answer

    render_answer_card(
        "案例类", "#a78bfa",
        f"项目：{proj_name}",
        f"cases.csv（{len(cases)} 条），Top {len(similar)} 匹配",
        full_answer,
    )


# ════════════════════════════════════════════════════════════════
# 问题输入区
# ════════════════════════════════════════════════════════════════

TYPE_META = {
    "ranking":      ("排名类",  C_HIGH,   "哪些项目最可能延期？\n哪些项目可能亏损？\n变更风险最高的项目"),
    "distribution": ("分布类",  C_ACCENT, "哪些客户变更最频繁？\n风险等级分布如何？\n回款状态分布"),
    "reason":       ("原因类",  C_MID,    "为什么项目A风险高？\n项目B延期的原因是什么？"),
    "case":         ("案例类",  "#a78bfa","有没有类似项目的案例？\n过去遇到类似问题怎么处理？\n参考历史案例"),
    "report":       ("报告类",  C_LOW,    "给我生成本月项目经营诊断报告"),
}

# ── 问题类型说明卡 ────────────────────────────────────────────────
st.markdown('<div class="section-title-ai">支持的问题类型 <span class="stag">5 TYPES</span></div>', unsafe_allow_html=True)

type_icons = {"ranking": "trophy", "distribution": "bar-chart", "reason": "search", "case": "book-open", "report": "file-pen"}
type_cols = st.columns(5)
for col, (t_key, (t_label, t_clr, t_example)) in zip(type_cols, TYPE_META.items()):
    lines_html = "".join(f"<div>{ln}</div>" for ln in t_example.split("\n"))
    col.markdown(f"""
        <div class="qtype-card" style="border-top:3px solid {t_clr};height:180px;">
            <div class="qtype-icon">{icon_svg(type_icons[t_key], size=22, color=t_clr)}</div>
            <div class="qtype-badge" style="background:{t_clr};">{t_label}</div>
            <div class="qtype-examples">{lines_html}</div>
        </div>
    """, unsafe_allow_html=True)

st.markdown('<div class="section-title-ai">智能提问 <span class="stag">QUERY</span></div>', unsafe_allow_html=True)

# 示例问题快捷填入
def _set_question_input(value: str):
    st.session_state["p4_question_input"] = value


example_questions = [
    "哪些项目最可能延期？",
    "哪些项目可能亏损？",
    "哪些客户变更最频繁？",
    "有没有类似项目的历史案例？",
    "为什么项目A风险高？",
    "给我生成本月项目经营诊断报告",
]

st.markdown("<div style='color:var(--text-color);opacity:0.45;font-size:12px;margin-bottom:10px;letter-spacing:0.5px;'>示例问题（点击快速填入）</div>", unsafe_allow_html=True)
_eq_row1 = example_questions[:3]
_eq_row2 = example_questions[3:]
_btn_cols1 = st.columns(3)
for i, (col, eq) in enumerate(zip(_btn_cols1, _eq_row1)):
    col.button(
        eq,
        key=f"example_r0_{i}",
        use_container_width=True,
        on_click=_set_question_input,
        args=(eq,),
    )
_btn_cols2 = st.columns(3)
for i, (col, eq) in enumerate(zip(_btn_cols2, _eq_row2)):
    col.button(
        eq,
        key=f"example_r1_{i}",
        use_container_width=True,
        on_click=_set_question_input,
        args=(eq,),
    )

st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)

question = st.text_input(
    "输入你的问题",
    placeholder="输入任意自然语言问题，例如：哪些项目最可能延期？/ 为什么项目A风险高？",
    key="p4_question_input",
    label_visibility="collapsed",
)

col_ask, col_clear = st.columns([6, 1])
with col_ask:
    ask_btn = st.button("提问", type="primary", use_container_width=True)
with col_clear:
    st.button("清空", use_container_width=True, on_click=_set_question_input, args=("",))

# ── 处理提问 ──────────────────────────────────────────────────────
if ask_btn and question.strip():
    question = question.strip()

    # 案例检索优先路由（在通用分类之前）
    if classify_case_question(question):
        q_type  = "case"
        t_label = "案例类"
        t_clr   = "#a78bfa"
    else:
        q_type = classify_question(question)
        t_label, t_clr, _ = TYPE_META[q_type]

    st.markdown(f"""
        <div class="classify-bar">
            <span style="color:var(--text-color);opacity:0.4;font-size:11px;">识别为</span>
            <span class="classify-q-badge" style="background:{t_clr};">{t_label}</span>
            <span class="q-text">「{question}」</span>
        </div>
    """, unsafe_allow_html=True)

    if q_type == "case":
        handle_case_query(question)
    elif q_type == "ranking":
        handle_ranking(question)
    elif q_type == "distribution":
        handle_distribution(question)
    elif q_type == "reason":
        if not api_key:
            st.warning(f"原因类问题需要调用 AI，请在 .env 文件中配置 {llm_model_label} API Key。")
        else:
            try:
                handle_reason(question)
            except Exception as e:
                st.error(f"AI 请求失败：{e}")
    elif q_type == "report":
        handle_report(question)

elif ask_btn:
    st.warning("请输入问题后再提问。")


# ════════════════════════════════════════════════════════════════
# 报告模板区
# ════════════════════════════════════════════════════════════════
from utils.reports import (
    build_clarification_report,
    build_operation_report,
    build_change_impact_report,
)

REPORTS_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "reports")

st.markdown('<div class="section-title-ai">结构化报告模板 <span class="stag">REPORTS</span></div>', unsafe_allow_html=True)

# 描述块
st.markdown("""
    <div class="rpt-header">
        <div style="color:var(--text-color);font-size:13px;font-weight:600;margin-bottom:6px;">
            一键生成 · 自动保存 · 可直接下载
        </div>
        <div style="color:var(--text-color);opacity:0.5;font-size:12.5px;line-height:1.8;">
            系统从当前数据、风险评分、证据链与 AI 建议中自动组合生成标准化报告，
            保存至 <code>reports/</code> 目录并提供浏览器下载。
        </div>
    </div>
""", unsafe_allow_html=True)

# 项目选择
rpt_project = st.session_state.get("p3_project")
stale_rpt_project = None
if rpt_project:
    result_names = set(result["项目名称"].astype(str).tolist()) if "项目名称" in result.columns else set()
    df_names = set(df["项目名称"].astype(str).tolist()) if "项目名称" in df.columns else set()
    if rpt_project not in result_names or rpt_project not in df_names:
        stale_rpt_project = rpt_project
        st.session_state.pop("p3_project", None)
        rpt_project = None

TEMPLATE_INFO = [
    ("clipboard-list", "需求澄清确认单",          "#4f6ef7", "clarification",
     "基于文档证据链和模糊表述，生成标准化需求澄清确认单，含待确认清单与签字区。"),
    ("bar-chart", "项目经营诊断报告",        "#22b573", "operation",
     "全项目视角，汇总风险等级分布、高风险项目列表、变更/验收/回款异常及 AI 管理建议。"),
    ("refresh-cw", "变更影响与管理建议报告",  "#f0962a", "change",
     "聚焦当前项目的变更记录，输出五项影响评估结论和处理决策确认表。"),
]

# ── 保存 + 下载辅助 ───────────────────────────────────────────────
def _save_and_download(md_text: str, filename: str, btn_label: str,
                       excel_bytes: bytes = None, html_str: str = None):
    save_path = os.path.join(REPORTS_DIR, filename)
    try:
        os.makedirs(REPORTS_DIR, exist_ok=True)
        with open(save_path, "w", encoding="utf-8") as fh:
            fh.write(md_text)
        saved_ok = True
    except Exception as e:
        saved_ok = False
        st.warning(f"文件保存失败（{e}），但仍可直接下载。")

    with st.expander(f"预览：{filename}", expanded=True):
        st.markdown(md_text, unsafe_allow_html=False)

    base_name = filename.rsplit(".", 1)[0]
    # key 用 btn_label 而非带时间戳的 filename，避免每次渲染 key 变化导致按钮消失
    _key = btn_label.replace(" ", "_")
    n_cols = 3 if (excel_bytes and html_str) else (2 if (excel_bytes or html_str) else 1)
    dl_cols = st.columns(n_cols)
    dl_idx = 0

    dl_cols[dl_idx].download_button(
        label=f"{btn_label}（.md）",
        data=md_text.encode("utf-8"),
        file_name=filename,
        mime="text/markdown",
        key=f"dl_md_{_key}",
        use_container_width=True,
    )
    dl_idx += 1

    if excel_bytes:
        dl_cols[dl_idx].download_button(
            label=f"{btn_label}（.xlsx）",
            data=excel_bytes,
            file_name=f"{base_name}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            key=f"dl_xlsx_{_key}",
            use_container_width=True,
        )
        dl_idx += 1

    if html_str:
        dl_cols[dl_idx].download_button(
            label=f"{btn_label}（.html）",
            data=html_str.encode("utf-8"),
            file_name=f"{base_name}.html",
            mime="text/html",
            key=f"dl_html_{_key}",
            use_container_width=True,
        )

    if saved_ok:
        st.caption(f"已保存至 reports/{filename}")


if not rpt_project:
    if stale_rpt_project:
        st.warning(f"当前目标项目「{stale_rpt_project}」已不在本次加载的数据集中，请前往「3_项目详情分析」重新选择项目。")
    else:
        st.warning("请先前往「3_项目详情分析」选择项目并生成分析，再在此处导出报告。")
    btn_c1, btn_c2, btn_c3 = st.columns(3)
    for col, (icon, label, _clr, tpl_key, desc) in zip([btn_c1, btn_c2, btn_c3], TEMPLATE_INFO):
        col.markdown(f"""
            <div class="rpt-card">
                <div class="rpt-card-stripe" style="background:#b8bec9;"></div>
                <div class="rpt-card-title"><span class="icon-inline">{icon_svg(icon, size=16, color="#b8bec9")}<span>{label}</span></span></div>
                <div class="rpt-card-desc">{desc}</div>
            </div>
        """, unsafe_allow_html=True)
        col.button(f"生成报告", key=f"gen_{tpl_key}", use_container_width=True, disabled=True)
        col.caption("请先前往第 3 页选择项目")
else:
    st.markdown(f"<div style='margin-bottom:15px;font-size:14px;color:var(--text-color);'>当前目标项目：<strong>{rpt_project}</strong></div>", unsafe_allow_html=True)

    rpt_row = result[result["项目名称"] == rpt_project].iloc[0]
    rpt_raw = df[df["项目名称"] == rpt_project].iloc[0]
    rpt_pid = rpt_raw.get("项目编号", "")

    rpt_proj_changes = None
    if changes is not None and "项目编号" in changes.columns:
        rpt_proj_changes = changes[changes["项目编号"] == rpt_pid]
        if rpt_proj_changes.empty:
            rpt_proj_changes = None

    rpt_assessment = None
    if (st.session_state.get("p3_project") == rpt_project
            and "p3_change_assessment" in st.session_state):
        rpt_assessment = st.session_state["p3_change_assessment"]

    rpt_ai_text = ""
    if (st.session_state.get("p3_project") == rpt_project
            and st.session_state.get("p3_ai_sections")):
        secs = st.session_state["p3_ai_sections"]
        rpt_ai_text = "\n\n".join(
            f"**{k}**\n{v.strip()}" for k, v in secs.items() if v.strip()
        )

    FUZZY_WORDS = ["待确认", "后续补充", "暂定", "另行约定"]
    DOCS_DIR    = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "sample_docs")
    rpt_evidence_list = []
    if os.path.isdir(DOCS_DIR):
        proj_short = rpt_project.replace("项目", "").strip()
        for fname in os.listdir(DOCS_DIR):
            if not (fname.endswith(".txt") or fname.endswith(".md")):
                continue
            if rpt_project not in fname and proj_short not in fname:
                continue
            try:
                with open(os.path.join(DOCS_DIR, fname), encoding="utf-8") as fh:
                    for line in fh:
                        line = line.strip()
                        hits = [w for w in FUZZY_WORDS if w in line]
                        if hits:
                            rpt_evidence_list.append({
                                "source":      f"文档：{fname}",
                                "rule":        f"模糊表述：{' / '.join(hits)}",
                                "field":       f'"{line}"',
                                "explanation": f"存在模糊表述「{'、'.join(hits)}」，建议明确约定。",
                                "severity":    "medium",
                            })
            except Exception:
                pass

    # ── 三列报告卡片 + 按钮 ───────────────────────────────────────────
    btn_c1, btn_c2, btn_c3 = st.columns(3)
    for col, (icon, label, clr, tpl_key, desc) in zip([btn_c1, btn_c2, btn_c3], TEMPLATE_INFO):
        col.markdown(f"""
            <div class="rpt-card">
                <div class="rpt-card-stripe" style="background:{clr};"></div>
                <div class="rpt-card-title"><span class="icon-inline">{icon_svg(icon, size=16, color=clr)}<span>{label}</span></span></div>
                <div class="rpt-card-desc">{desc}</div>
            </div>
        """, unsafe_allow_html=True)
        if col.button(f"生成报告", key=f"gen_{tpl_key}", use_container_width=True):
            st.session_state[f"rpt_trigger_{tpl_key}"] = True

    # 需求澄清确认单
    if st.session_state.get("rpt_trigger_clarification"):
        st.session_state["rpt_trigger_clarification"] = False
        st.markdown('<div class="section-title-ai">需求澄清确认单 <span class="stag">OUTPUT</span></div>', unsafe_allow_html=True)
        md_text, filename = build_clarification_report(
            rpt_project, rpt_row, rpt_raw, rpt_evidence_list, rpt_ai_text,
        )
        try:
            _clar_excel = build_project_excel(
                rpt_project, rpt_row, rpt_raw,
                evidence_chain=st.session_state.get("p3_evidence_chain"),
                ai_sections=st.session_state.get("p3_ai_sections"),
                change_assessment=st.session_state.get("p3_change_assessment"),
            )
        except Exception as _ex:
            _clar_excel = None
            st.warning(f"xlsx 生成失败：{_ex}")
        try:
            _clar_html = build_project_html(
                rpt_project, rpt_row, rpt_raw,
                evidence_chain=st.session_state.get("p3_evidence_chain"),
                ai_sections=st.session_state.get("p3_ai_sections"),
                change_assessment=st.session_state.get("p3_change_assessment"),
            )
        except Exception as _ex:
            _clar_html = None
            st.warning(f"html 生成失败：{_ex}")
        _save_and_download(md_text, filename, "需求澄清确认单",
                           excel_bytes=_clar_excel, html_str=_clar_html)

    # 项目经营诊断报告
    if st.session_state.get("rpt_trigger_operation"):
        st.session_state["rpt_trigger_operation"] = False
        st.markdown('<div class="section-title-ai">项目经营诊断报告 <span class="stag">OUTPUT</span></div>', unsafe_allow_html=True)

        op_reason = op_suggestion = ""
        n_high_op    = int((result["风险等级"] == "高风险").sum())
        avg_score_op = round(float(result["总风险分"].mean()), 1)
        avg_mg_op    = round(float(result["毛利率"].mean()) * 100, 1) if "毛利率" in result.columns else "N/A"

        _op_ev_chain = st.session_state.get("p3_evidence_chain", [])
        _op_doc_text = format_evidence_for_prompt(
            [e for e in _op_ev_chain if e.resource_type == "需求文档"], max_items=6)
        _op_high_text = format_evidence_for_prompt(
            [e for e in _op_ev_chain if e.risk_level == "高"], max_items=8)

        if api_key:
            try:
                top_high_op = result[result["风险等级"] == "高风险"].nlargest(5, "总风险分")
                if n_high_op > 0:
                    high_names = "、".join(top_high_op["项目名称"].tolist())
                    op_reason = call_llm(
                        f"你是项目管理顾问。高风险项目：{high_names}，"
                        f"平均风险分：{avg_score_op}，平均毛利率：{avg_mg_op}%。\n"
                        + (f"【需求文档风险证据】\n{_op_doc_text}\n\n" if _op_doc_text else "")
                        + f"请用3-5条分析需求文档与任务进展方面的主要风险成因，每条以'- '开头，"
                          f"需涵盖需求/沟通/进度三个维度。",
                        "AI 正在生成风险原因..."
                    )
                op_suggestion = call_llm(
                    f"你是项目管理顾问。当期：总项目 {len(result)}，高风险 {n_high_op}，"
                    f"平均风险分 {avg_score_op}，平均毛利率 {avg_mg_op}%。\n"
                    + (f"【高风险证据】\n{_op_high_text}\n\n" if _op_high_text else "")
                    + f"请给出4-6条经营管理建议，每条以'- '开头，"
                      f"需涵盖需求管理、进度管控、质量保障、回款跟进四个方面。",
                    "AI 正在生成管理建议..."
                )
            except Exception as e:
                op_reason = f"（AI 请求失败：{e}）"

        md_text, filename = build_operation_report(
            result, df, changes, acceptance, payments, op_reason, op_suggestion,
            evidence_chain=st.session_state.get("p3_evidence_chain", []),
            schedule=st.session_state.get("schedule"),
            defects=st.session_state.get("defects"),
            cases=cases,
        )
        try:
            _op_excel = build_operation_excel(
                result, df,
                changes=changes, acceptance=acceptance, payments=payments,
                schedule=st.session_state.get("schedule"),
            )
        except Exception as _ex:
            _op_excel = None
            st.warning(f"Excel 生成失败：{_ex}")
        try:
            _op_html = build_operation_html(
                result, df,
                changes=changes, acceptance=acceptance, payments=payments,
                schedule=st.session_state.get("schedule"),
            )
        except Exception as _ex:
            _op_html = None
            st.warning(f"HTML 生成失败：{_ex}")
        _save_and_download(md_text, filename, "项目经营诊断报告",
                           excel_bytes=_op_excel, html_str=_op_html)

    # 变更影响与管理建议报告
    if st.session_state.get("rpt_trigger_change"):
        st.session_state["rpt_trigger_change"] = False
        st.markdown('<div class="section-title-ai">变更影响与管理建议报告 <span class="stag">OUTPUT</span></div>', unsafe_allow_html=True)

        if rpt_assessment is None and rpt_proj_changes is not None:
            pc  = rpt_proj_changes
            est = float(rpt_raw.get("预估工期", 1))
            imp_days = float(pc["影响工期天数"].sum()) if "影响工期天数" in pc.columns else 0
            imp_cost = float(pc["影响成本"].sum()) if "影响成本" in pc.columns else 0
            dr = imp_days / max(est, 1)
            rpt_assessment = {
                "chg_count":       len(pc),
                "impact_days_sum": imp_days,
                "impact_cost_sum": imp_cost,
                "assessments": [
                    ("calendar-days", "工期影响",
                     "high" if dr >= 0.20 else ("medium" if dr >= 0.08 else "low"),
                     f"累计影响工期 {int(imp_days)} 天，占预估工期 {dr*100:.0f}%。"),
                    ("briefcase", "工作量影响",
                     "high" if (len(pc) >= 6 or imp_cost >= 20000) else ("medium" if (len(pc) >= 3 or imp_cost >= 8000) else "low"),
                     f"变更 {len(pc)} 次，累计增加成本 ¥{imp_cost:,.0f}。"),
                    ("coins", "是否建议重新报价",
                     "high" if (imp_cost >= 15000 or imp_cost / max(float(rpt_raw.get("合同金额", 1)), 1) >= 0.10) else "low",
                     "已超过重新报价阈值。" if (imp_cost >= 15000 or imp_cost / max(float(rpt_raw.get("合同金额", 1)), 1) >= 0.10)
                     else "未超过重新报价阈值。"),
                    ("clipboard-list", "是否建议发起变更单",
                     "medium" if (len(pc) >= 3 or imp_days >= 5 or imp_cost >= 5000) else "low",
                     "建议正式记录并发起变更单。" if (len(pc) >= 3 or imp_days >= 5 or imp_cost >= 5000)
                     else "当前变更规模较小。"),
                ],
            }

        md_text, filename = build_change_impact_report(
            rpt_project, rpt_raw, rpt_proj_changes, rpt_assessment, rpt_ai_text,
        )
        try:
            _chg_excel = build_project_excel(
                rpt_project, rpt_row, rpt_raw,
                evidence_chain=st.session_state.get("p3_evidence_chain"),
                ai_sections=st.session_state.get("p3_ai_sections"),
                change_assessment=rpt_assessment,
            )
        except Exception as _ex:
            _chg_excel = None
            st.warning(f"xlsx 生成失败：{_ex}")
        try:
            _chg_html = build_project_html(
                rpt_project, rpt_row, rpt_raw,
                evidence_chain=st.session_state.get("p3_evidence_chain"),
                ai_sections=st.session_state.get("p3_ai_sections"),
                change_assessment=rpt_assessment,
            )
        except Exception as _ex:
            _chg_html = None
            st.warning(f"html 生成失败：{_ex}")
        _save_and_download(md_text, filename, "变更影响与管理建议报告",
                           excel_bytes=_chg_excel, html_str=_chg_html)
st.markdown(f"""
    <div class="footer">
        <div class="footer-inner">
            <div class="footer-left">
                <span class="footer-logo">ScopeRadar</span>
                <span class="footer-page">AI 问答与报告</span>
            </div>
            <div class="footer-right">
                <span class="footer-chip">Step 4 / 4</span>
                <span class="footer-chip">AI · {llm_model_label}</span>
            </div>
        </div>
        <div class="footer-note">基于多维量化指标的项目经营诊断系统 · 仅供内部管理参考</div>
    </div>
""", unsafe_allow_html=True)
