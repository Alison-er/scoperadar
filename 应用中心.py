import sys
import os
import streamlit as st

sys.path.insert(0, os.path.dirname(__file__))
from utils.icons import icon_svg
from utils.llm_config import get_llm_model_label
from utils.styles import inject_css, render_sidebar_console

llm_model_label = get_llm_model_label()

st.set_page_config(
    page_title="应用中心 · 项目风险雷达",
    layout="wide",
    initial_sidebar_state="expanded",
)

inject_css()
render_sidebar_console()

# ── Hero ─────────────────────────────────────────────────────────
st.markdown("""
    <div class="hero">
        <div class="hero-scan"></div>
        <div class="hero-glow-left"></div>
        <div style="display:flex;align-items:baseline;gap:14px;margin-bottom:10px;">
            <div style="font-size:36px;font-weight:900;letter-spacing:2px;
                        background:linear-gradient(135deg,#4f6ef7 0%,#a78bfa 100%);
                        -webkit-background-clip:text;-webkit-text-fill-color:transparent;
                        background-clip:text;line-height:1.1;">界碑</div>
            <div style="width:2px;height:28px;background:linear-gradient(180deg,#4f6ef7,#a78bfa);
                        border-radius:2px;flex-shrink:0;align-self:center;"></div>
            <div style="font-size:30px;font-weight:800;letter-spacing:3px;
                        background:linear-gradient(135deg,#6681f8 0%,#c4b5fd 100%);
                        -webkit-background-clip:text;-webkit-text-fill-color:transparent;
                        background-clip:text;line-height:1.1;font-family:'Inter','Helvetica Neue',sans-serif;">
                ScopeRadar
            </div>
        </div>
        <div class="hero-title">项目风险雷达 <span class="hero-title-sep">·</span> 管理面板</div>
        <div class="hero-subtitle">
            基于多维指标的项目健康度实时监控与 AI 诊断平台<br>
            覆盖延期 · 变更 · 质量 · 验收 · 回款五大风险维度，驱动精准决策
        </div>
        <div class="hero-tags">
            <span>延期分析</span><span>变更追踪</span><span>质量监控</span>
            <span>验收预警</span><span>回款管理</span><span>AI 诊断</span>
            <span>报告导出</span>
        </div>
    </div>
""", unsafe_allow_html=True)

# ── CTA 按钮 ──────────────────────────────────────────────────────
st.markdown("""
    <div style="display:flex;justify-content:center;gap:14px;margin:8px 0 36px 0;">
        <a href="/数据连接" target="_self"
           style="display:inline-flex;align-items:center;gap:8px;
                  background:linear-gradient(135deg,#4f6ef7,#a78bfa);
                  color:#fff;font-size:15px;font-weight:700;
                  padding:12px 36px;border-radius:10px;
                  text-decoration:none;letter-spacing:0.5px;
                  box-shadow:0 4px 18px rgba(79,110,247,0.35);
                  transition:opacity 0.2s;"
           onmouseover="this.style.opacity='0.88'"
           onmouseout="this.style.opacity='1'">
            连接数据，开始使用 →
        </a>
    </div>
""", unsafe_allow_html=True)

# ── 功能模块 2×2 卡片 ─────────────────────────────────────────────
st.markdown('<p class="section-title">功能模块</p>', unsafe_allow_html=True)

pages_info = [
    ("folder-open", "#4f6ef7", "数据连接",
     "上传 CSV 文件或自动加载默认数据，支持 5 类项目表。系统完成风险评分后为后续分析做好准备。",
     ["项目主表", "变更记录", "缺陷记录", "验收 / 回款"]),
    ("bar-chart", "#a78bfa", "经营看板",
     "全项目风险全貌：6 维健康评分、气泡分布图、Top 5 风险排行、变更与验收异常分布。",
     ["健康评分", "风险排行", "毛利分析", "变更分布"]),
    ("search", "#22b573", "项目详情分析",
     "选择任意项目，查看六维雷达图、证据来源链、变更影响评估，并生成 AI 诊断建议。",
     ["雷达图", "证据链", "变更评估", "AI 诊断"]),
    ("bot", "#f0962a", "AI 问答与报告",
     "自然语言提问，支持排名 / 分布 / 原因 / 报告四类路由。一键生成三类结构化报告并下载。",
     ["自然问答", "智能分类", "报告模板", "一键下载"]),
]

def render_module_card(col, icon, color, title, desc, tags):
    tags_html = "".join(
        f'<span style="'
        f'background:rgba(128,128,128,0.10);'
        f'color:var(--text-color);'
        f'font-size:11px;font-weight:600;'
        f'padding:4px 10px;'
        f'border-radius:6px;'
        f'border:1px solid rgba(128,128,128,0.20);'
        f'margin-right:5px;margin-bottom:5px;'
        f'display:inline-block;'
        f'letter-spacing:0.2px;'
        f'box-shadow:0 1px 3px rgba(0,0,0,0.06);'
        f'">{t}</span>'
        for t in tags
    )
    col.markdown(f"""
        <div class="metric-card" style="text-align:left;padding:24px 22px;
                    min-height:200px;display:flex;flex-direction:column;position:relative;
                    overflow:hidden;">
            <div style="display:flex;align-items:center;gap:12px;margin-bottom:14px;">
                <div style="width:46px;height:46px;border-radius:13px;
                            background:linear-gradient(135deg,{color}22,{color}44);
                            border:1px solid {color}55;
                            display:flex;align-items:center;justify-content:center;
                            color:{color};flex-shrink:0;">{icon_svg(icon, size=22, color=color)}</div>
                <div style="color:{color};font-size:15px;font-weight:700;
                            letter-spacing:0.3px;">{title}</div>
            </div>
            <div style="color:var(--text-color);opacity:0.60;font-size:13px;
                        line-height:1.8;flex:1;">{desc}</div>
            <div style="display:flex;flex-wrap:wrap;gap:4px;margin-top:16px;">{tags_html}</div>
            <div style="position:absolute;bottom:0;left:0;right:0;height:3px;
                        border-radius:0 0 var(--radius-lg) var(--radius-lg);
                        background:linear-gradient(90deg,{color},transparent);
                        opacity:0.5;"></div>
        </div>
    """, unsafe_allow_html=True)

# 第一行
row1 = st.columns(2, gap="medium")
render_module_card(row1[0], *pages_info[0])
render_module_card(row1[1], *pages_info[1])

st.markdown("<div style='height:16px'></div>", unsafe_allow_html=True)

# 第二行
row2 = st.columns(2, gap="medium")
render_module_card(row2[0], *pages_info[2])
render_module_card(row2[1], *pages_info[3])

# ── 技术架构（弱化页脚区）────────────────────────────────────────
st.markdown("<div style='height:36px'></div>", unsafe_allow_html=True)
tech_stack_html = "".join([
    f'<span class="icon-inline" style="gap:6px;">{icon_svg("zap", size=12, color="#6681f8")}<span>Streamlit</span></span>',
    f'<span class="icon-inline" style="gap:6px;">{icon_svg("table", size=12, color="#6681f8")}<span>Pandas</span></span>',
    f'<span class="icon-inline" style="gap:6px;">{icon_svg("chart-line", size=12, color="#6681f8")}<span>Plotly</span></span>',
    f'<span class="icon-inline" style="gap:6px;">{icon_svg("bot", size=12, color="#6681f8")}<span>{llm_model_label}</span></span>',
    f'<span class="icon-inline" style="gap:6px;">{icon_svg("lock", size=12, color="#6681f8")}<span>本地运行，可选启用云端 AI</span></span>',
])
st.markdown(f"""
    <div style="border-top:1px solid rgba(128,128,128,0.12);padding-top:20px;margin-bottom:8px;">
        <div style="font-size:11px;color:var(--text-color);opacity:0.38;
                    font-weight:600;letter-spacing:1px;text-transform:uppercase;
                    margin-bottom:14px;">技术架构</div>
        <div style="display:flex;gap:16px 24px;flex-wrap:wrap;align-items:center;
                    font-size:11.5px;color:var(--text-color);opacity:0.40;">
            {tech_stack_html}
        </div>
    </div>
""", unsafe_allow_html=True)

# ── Footer ────────────────────────────────────────────────────────
st.markdown(f"""
    <div class="footer">
        <div class="footer-inner">
            <div class="footer-left">
                <span class="footer-logo">ScopeRadar</span>
                <span class="footer-page">应用中心</span>
            </div>
            <div class="footer-right">
                <span class="footer-chip">v2.0</span>
                <span class="footer-chip">AI · {llm_model_label}</span>
            </div>
        </div>
        <div class="footer-note">基于多维量化指标的项目经营诊断系统 · 仅供内部管理参考</div>
    </div>
""", unsafe_allow_html=True)
