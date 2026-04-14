import os
from html import escape
from textwrap import dedent

import streamlit as st

from utils.llm_config import get_llm_api_key, get_llm_model_label

# 图表颜色常量（供所有页面使用）
PLT_TEXT = "#888ea8"
PLT_GRID = "rgba(128,128,128,0.15)"


def inject_css():
    """注入全局 CSS 样式，依赖 Streamlit 原生 CSS 变量，随主题自动切换"""
    st.markdown("""
<style>
/* ══════════════════════════════════════════════════════
   0. CSS 变量 & 字体
══════════════════════════════════════════════════════ */
:root {
  --radar-blue:   #4f6ef7;
  --radar-purple: #a78bfa;
  --radar-green:  #22b573;
  --radar-red:    #f04f5f;
  --radar-orange: #f0962a;
  --radius-xl:    18px;
  --radius-lg:    14px;
  --radius-md:    10px;
  --radius-sm:    6px;
  --radius-pill:  20px;
  --shadow-sm:    0 2px 8px rgba(0,0,0,0.06);
  --shadow-md:    0 8px 24px rgba(0,0,0,0.10);
  --shadow-blue:  0 0 0 1px rgba(79,110,247,0.06), 0 4px 24px rgba(0,0,0,0.10);
  --trans-fast:   all 0.15s ease;
  --trans-mid:    all 0.25s ease;
  --section-space-top: 28px;
  --section-space-bottom: 14px;
  --control-height: 42px;
}

html, body, .stApp {
  font-family: 'Inter', 'PingFang SC', 'Helvetica Neue', 'Microsoft YaHei', sans-serif;
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
}
html, body {
  scrollbar-gutter: stable;
}
body {
  overflow-y: scroll;
}
.stApp {
  background-color: var(--background-color) !important;
  color: var(--text-color) !important;
}

/* ══════════════════════════════════════════════════════
   1. 关键帧动画
══════════════════════════════════════════════════════ */
@keyframes fadeInUp {
  from { opacity: 0; transform: translateY(14px); }
  to   { opacity: 1; transform: translateY(0); }
}
@keyframes fadeIn {
  from { opacity: 0; }
  to   { opacity: 1; }
}
@keyframes slideDown {
  from { opacity: 0; transform: translateY(-8px); }
  to   { opacity: 1; transform: translateY(0); }
}
@keyframes scanline {
  0%   { transform: translateY(-100%); opacity: 0; }
  10%  { opacity: 0.05; }
  90%  { opacity: 0.05; }
  100% { transform: translateY(600%); opacity: 0; }
}
@keyframes shimmer {
  0%   { background-position: -300% center; }
  100% { background-position: 300% center; }
}
@keyframes pulse-dot {
  0%, 100% { transform: scale(1);   opacity: 0.8; }
  50%      { transform: scale(1.6); opacity: 0.25; }
}
@keyframes blink-cursor {
  0%, 100% { opacity: 1; }
  50%      { opacity: 0; }
}
@keyframes float-slow {
  0%, 100% { transform: translateY(0); }
  50%      { transform: translateY(-5px); }
}

/* ══════════════════════════════════════════════════════
   2. Hero 区域
══════════════════════════════════════════════════════ */
.hero {
  background-color: var(--secondary-background-color);
  border-radius: var(--radius-xl);
  padding: 36px 44px 28px 44px;
  margin-bottom: 20px;
  border: 1px solid rgba(79,110,247,0.14);
  box-shadow: var(--shadow-blue);
  position: relative;
  overflow: hidden;
  animation: fadeIn 0.4s ease;
}
/* 顶部蓝紫渐变亮线 */
.hero::before {
  content: "";
  position: absolute; top: 0; left: 0; right: 0; height: 2px;
  background: linear-gradient(90deg, transparent 5%, #4f6ef7 35%, #a78bfa 65%, transparent 95%);
}
/* 右上角蓝色光晕 */
.hero::after {
  content: "";
  position: absolute; top: -60px; right: -60px;
  width: 280px; height: 280px;
  background: radial-gradient(circle, rgba(79,110,247,0.09) 0%, transparent 68%);
  border-radius: 50%;
  pointer-events: none;
}
/* 扫描线子元素 */
.hero-scan {
  position: absolute; top: 0; left: 0; right: 0; bottom: 0;
  background: linear-gradient(180deg,
    transparent 0%,
    rgba(79,110,247,0.03) 50%,
    transparent 100%);
  animation: scanline 5s ease-in-out infinite;
  pointer-events: none;
}
/* 左下角紫色光晕 */
.hero-glow-left {
  position: absolute; bottom: -40px; left: -40px;
  width: 200px; height: 200px;
  background: radial-gradient(circle, rgba(167,139,250,0.06) 0%, transparent 65%);
  border-radius: 50%;
  pointer-events: none;
}

.hero-title {
  font-size: 26px; font-weight: 800;
  color: var(--text-color);
  letter-spacing: 0.4px;
  margin-bottom: 6px;
  display: flex;
  align-items: center;
  gap: 10px;
}
.hero-title .hero-title-icon,
.hero-title .hero-title-sep {
  background: linear-gradient(135deg, #4f6ef7, #a78bfa);
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
  background-clip: text;
}
.hero-title .hero-title-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  line-height: 1;
  flex-shrink: 0;
}
.hero-title .hero-title-icon .svg-icon {
  width: 24px;
  height: 24px;
}
.svg-icon {
  display: inline-block;
  vertical-align: middle;
  flex-shrink: 0;
}
.icon-inline {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  vertical-align: middle;
  line-height: 1.2;
}
.metric-icon,
.info-card-icon,
.qtype-icon,
.ai-summary-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  line-height: 1;
  flex-shrink: 0;
}
.hero-subtitle {
  font-size: 13px;
  color: var(--text-color);
  opacity: 0.55;
  margin-bottom: 16px;
  line-height: 1.75;
}
.hero-tags span {
  display: inline-block;
  background: rgba(79,110,247,0.08);
  color: #6681f8;
  font-size: 11px; padding: 3px 10px;
  border-radius: var(--radius-pill);
  margin-right: 6px; margin-bottom: 4px;
  border: 1px solid rgba(79,110,247,0.18);
  font-weight: 600;
  letter-spacing: 0.3px;
  transition: var(--trans-fast);
}
.hero-tags span:hover {
  background: rgba(79,110,247,0.16);
  border-color: rgba(79,110,247,0.35);
  transform: translateY(-1px);
}

/* ══════════════════════════════════════════════════════
   3. 指标卡片
══════════════════════════════════════════════════════ */
.metric-card {
  background-color: var(--secondary-background-color);
  border-radius: var(--radius-lg);
  padding: 22px 20px;
  border: 1px solid rgba(128,128,128,0.12);
  text-align: center;
  box-shadow: var(--shadow-sm);
  transition: transform 0.3s ease, box-shadow 0.3s ease, border-color 0.3s ease;
  position: relative;
  overflow: hidden;
  animation: fadeInUp 0.35s ease both;
  will-change: transform;
}
.metric-card:hover {
  transform: translateY(-2px);
  box-shadow: 0 18px 34px rgba(84, 94, 132, 0.10);
  border-color: rgba(79,110,247,0.22);
}
.metric-card::before {
  content: "";
  position: absolute; top: 0; left: 0; right: 0;
  height: 36px;
  background: linear-gradient(180deg, rgba(79,110,247,0.025), transparent);
  pointer-events: none;
}
.metric-label {
  color: var(--text-color);
  opacity: 0.5;
  font-size: 12px;
  margin-bottom: 10px;
  letter-spacing: 0.3px;
  font-weight: 500;
}
.metric-value {
  color: var(--text-color);
  font-size: 32px;
  font-weight: 800;
  line-height: 1.1;
  letter-spacing: -0.5px;
}
.metric-value.danger  { color: #f04f5f; text-shadow: 0 0 18px rgba(240,79,95,0.28); }
.metric-value.warning { color: #f0962a; text-shadow: 0 0 18px rgba(240,150,42,0.28); }
.metric-value.success { color: #22b573; text-shadow: 0 0 18px rgba(34,181,115,0.28); }
.metric-icon {
  font-size: 18px;
  margin-bottom: 8px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 38px; height: 38px;
  background: rgba(79,110,247,0.08);
  border-radius: 10px;
  color: #6681f8;
}

/* ══════════════════════════════════════════════════════
   4. 章节标题
══════════════════════════════════════════════════════ */
.section-title {
  color: var(--text-color);
  font-size: 16px; font-weight: 800;
  margin: var(--section-space-top) 0 var(--section-space-bottom) 0;
  padding-left: 16px;
  position: relative;
  letter-spacing: 0.3px;
  display: flex;
  align-items: center;
  gap: 10px;
  line-height: 1.2;
}
.section-title::before {
  content: "";
  position: absolute; left: 0; top: 1px; bottom: 1px;
  width: 4px; border-radius: 999px;
  background: linear-gradient(180deg, #4f6ef7 0%, #a78bfa 100%);
}
.section-title-tight {
  margin: 0 0 8px 0 !important;
}
/* 可选：右侧小芯片标签（Python 端 HTML 内使用） */
.section-stag {
  font-size: 10.5px; font-weight: 800;
  padding: 3px 9px; border-radius: 10px;
  background: rgba(79,110,247,0.10);
  color: #6681f8;
  letter-spacing: 0.5px;
  text-transform: uppercase;
  border: 1px solid rgba(79,110,247,0.14);
}

/* ══════════════════════════════════════════════════════
   5. 诊断/洞察卡片
══════════════════════════════════════════════════════ */
.insight-card {
  background-color: var(--secondary-background-color);
  border-radius: var(--radius-md);
  padding: 14px 20px 14px 18px;
  border: 1px solid rgba(128,128,128,0.12);
  border-left: 4px solid var(--radar-blue);
  margin-bottom: 10px;
  color: var(--text-color);
  opacity: 0.9;
  font-size: 13.5px; line-height: 1.8;
  box-shadow: var(--shadow-sm);
  animation: fadeInUp 0.3s ease both;
  transition: var(--trans-mid);
  position: relative;
}
.insight-card:hover {
  box-shadow: var(--shadow-md);
  transform: translateX(3px);
}
.insight-card strong { color: var(--text-color); opacity: 1; }
.insight-card.high   { border-left-color: #f04f5f; background: rgba(240,79,95,0.04); }
.insight-card.medium { border-left-color: #f0962a; background: rgba(240,150,42,0.04); }
.insight-card.low    { border-left-color: #22b573; background: rgba(34,181,115,0.04); }
.insight-card.high::after {
  content: "!";
  position: absolute; top: 10px; right: 12px;
  width: 18px; height: 18px;
  background: rgba(240,79,95,0.12);
  color: #f04f5f;
  border-radius: 50%;
  font-size: 11px; font-weight: 800;
  display: flex; align-items: center; justify-content: center;
  line-height: 1;
}

/* ══════════════════════════════════════════════════════
   6. 风险标签
══════════════════════════════════════════════════════ */
.risk-badge {
  display: inline-block; padding: 3px 10px;
  border-radius: var(--radius-pill);
  font-size: 12px; font-weight: 700;
  letter-spacing: 0.3px;
}
.badge-high   { background: rgba(240,79,95,0.12);  color: #f04f5f; border: 1px solid rgba(240,79,95,0.3); }
.badge-medium { background: rgba(240,150,42,0.12); color: #f0962a; border: 1px solid rgba(240,150,42,0.3); }
.badge-low    { background: rgba(34,181,115,0.12); color: #22b573; border: 1px solid rgba(34,181,115,0.3); }

/* ══════════════════════════════════════════════════════
   7. 数据可视化容器
══════════════════════════════════════════════════════ */
.chart-container {
  border: 1px solid rgba(79,110,247,0.10);
  border-radius: var(--radius-lg);
  padding: 4px;
  overflow: hidden;
  background: var(--secondary-background-color);
  box-shadow: var(--shadow-sm);
  transition: var(--trans-mid);
  margin-bottom: 8px;
}
.chart-container:hover {
  border-color: rgba(79,110,247,0.22);
  box-shadow: var(--shadow-md);
}

/* ══════════════════════════════════════════════════════
   8. 进度条
══════════════════════════════════════════════════════ */
.bar-bg {
  background: rgba(128,128,128,0.12);
  border-radius: 6px;
  height: 5px;
  margin-top: 10px;
  overflow: visible;
  position: relative;
}

/* ══════════════════════════════════════════════════════
   9. 状态徽标 & 芯片
══════════════════════════════════════════════════════ */
.status-badge {
  display: inline-flex; align-items: center; gap: 5px;
  font-size: 11px; font-weight: 700;
  padding: 2px 9px; border-radius: var(--radius-pill);
}
.status-ok   { background: rgba(34,181,115,0.12); color: #22b573; border: 1px solid rgba(34,181,115,0.25); }
.status-miss { background: rgba(240,79,95,0.12);  color: #f04f5f; border: 1px solid rgba(240,79,95,0.25); }
.status-warn { background: rgba(240,150,42,0.12); color: #f0962a; border: 1px solid rgba(240,150,42,0.25); }

/* ══════════════════════════════════════════════════════
   10. 信息提示卡 & 引导块
══════════════════════════════════════════════════════ */
.info-card {
  display: flex; align-items: flex-start; gap: 12px;
  background: rgba(79,110,247,0.05);
  border: 1px solid rgba(79,110,247,0.14);
  border-left: 4px solid #4f6ef7;
  border-radius: var(--radius-md);
  padding: 13px 16px;
  font-size: 13px;
  color: var(--text-color);
  margin: 8px 0;
  animation: slideDown 0.3s ease;
}
.guide-block {
  padding: 14px 20px;
  border-radius: var(--radius-md);
  background: linear-gradient(90deg, rgba(79,110,247,0.06), transparent 80%);
  border: 1px solid rgba(79,110,247,0.14);
  border-left: 4px solid #4f6ef7;
  font-size: 13px;
  color: var(--text-color);
  margin: 20px 0;
  animation: fadeIn 0.4s ease;
}

/* ══════════════════════════════════════════════════════
   11. shimmer 流光线 & footer
══════════════════════════════════════════════════════ */
.shimmer-line {
  height: 2px;
  background: linear-gradient(90deg,
    #4f6ef7 0%, #a78bfa 25%, #22b573 50%, #4f6ef7 75%, #a78bfa 100%);
  background-size: 300% auto;
  animation: shimmer 3s linear infinite;
  border-radius: 2px;
  margin-bottom: 16px;
}

.footer {
  margin-top: 64px;
  padding: 24px 0 16px 0;
  position: relative;
}
.footer::before {
  content: "";
  position: absolute; top: 0; left: 0; right: 0; height: 1px;
  background: linear-gradient(90deg, transparent, rgba(79,110,247,0.25) 30%,
              rgba(167,139,250,0.25) 70%, transparent);
}
.footer-inner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
  color: var(--text-color);
}
.footer-left {
  display: flex;
  align-items: center;
  gap: 10px;
}
.footer-logo {
  font-size: 13px;
  font-weight: 800;
  background: linear-gradient(135deg, #4f6ef7, #a78bfa);
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
  background-clip: text;
  letter-spacing: 0.3px;
}
.footer-page {
  font-size: 11px;
  color: var(--text-color);
  opacity: 0.45;
  display: flex;
  align-items: center;
  gap: 5px;
}
.footer-page::before {
  content: "·";
  opacity: 0.4;
}
.footer-right {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}
.footer-chip {
  display: inline-flex;
  align-items: center;
  background: rgba(79,110,247,0.07);
  color: #6681f8;
  font-size: 10px; font-weight: 700;
  padding: 3px 9px; border-radius: var(--radius-pill);
  border: 1px solid rgba(79,110,247,0.14);
  letter-spacing: 0.3px;
}
.footer-note {
  width: 100%;
  font-size: 11px;
  color: var(--text-color);
  opacity: 0.3;
  text-align: center;
  padding-top: 8px;
  border-top: 1px solid rgba(128,128,128,0.07);
  margin-top: 8px;
}

/* ══════════════════════════════════════════════════════
   12. Streamlit 原生组件覆写
══════════════════════════════════════════════════════ */

/* selectbox */
[data-baseweb="select"] > div:first-child {
  border-radius: var(--radius-md) !important;
  border-color: rgba(79,110,247,0.18) !important;
  background-color: var(--secondary-background-color) !important;
  transition: var(--trans-fast) !important;
}
[data-baseweb="select"] > div:first-child:focus-within {
  border-color: rgba(79,110,247,0.55) !important;
  box-shadow: 0 0 0 3px rgba(79,110,247,0.12) !important;
}

/* text_input */
[data-baseweb="input"] {
  border-radius: var(--radius-md) !important;
  border-color: rgba(128,128,128,0.18) !important;
  background-color: var(--secondary-background-color) !important;
  transition: var(--trans-fast) !important;
}
[data-baseweb="input"]:focus-within {
  border-color: rgba(79,110,247,0.55) !important;
  box-shadow: 0 0 0 3px rgba(79,110,247,0.12) !important;
}

/* primary button */
.stButton > button,
.stDownloadButton > button {
  min-height: var(--control-height) !important;
  padding: 0 16px !important;
  border-radius: var(--radius-md) !important;
  font-size: 13px !important;
  font-weight: 700 !important;
  letter-spacing: 0.2px !important;
  transition: transform 0.22s ease, box-shadow 0.22s ease,
              border-color 0.22s ease, background-color 0.22s ease !important;
}
.stButton > button:focus-visible,
.stDownloadButton > button:focus-visible {
  outline: none !important;
  box-shadow: 0 0 0 3px rgba(79,110,247,0.12) !important;
}
.stButton > button[kind="primary"] {
  background: linear-gradient(135deg, #4f6ef7 0%, #6681f8 100%) !important;
  border: none !important;
  box-shadow: 0 8px 18px rgba(79,110,247,0.24) !important;
}
.stButton > button[kind="primary"]:hover {
  background: linear-gradient(135deg, #5b79f8 0%, #7b94f9 100%) !important;
  box-shadow: 0 12px 24px rgba(79,110,247,0.30) !important;
  transform: translateY(-1px) !important;
}
.stButton > button[kind="primary"]:active {
  transform: translateY(0) !important;
}

/* secondary button */
.stButton > button[kind="secondary"],
.stButton > button[kind="secondaryFormSubmit"] {
  border-color: rgba(79,110,247,0.22) !important;
  color: #6681f8 !important;
  background: rgba(79,110,247,0.05) !important;
  box-shadow: inset 0 1px 0 rgba(255,255,255,0.05), 0 2px 10px rgba(79,110,247,0.04) !important;
}
.stButton > button[kind="secondary"]:hover,
.stButton > button[kind="secondaryFormSubmit"]:hover {
  background: rgba(79,110,247,0.10) !important;
  border-color: rgba(79,110,247,0.32) !important;
  box-shadow: inset 0 1px 0 rgba(255,255,255,0.06), 0 8px 18px rgba(79,110,247,0.08) !important;
  transform: translateY(-1px) !important;
}

/* tertiary / text button */
.stButton > button[kind="tertiary"] {
  color: var(--text-color) !important;
  opacity: 0.72;
  border: 1px solid rgba(128,128,128,0.12) !important;
  background: rgba(255,255,255,0.02) !important;
}
.stButton > button[kind="tertiary"]:hover {
  opacity: 1;
  border-color: rgba(79,110,247,0.18) !important;
  background: rgba(79,110,247,0.04) !important;
}

/* download button */
.stDownloadButton > button {
  border-color: rgba(34,181,115,0.28) !important;
  color: #22b573 !important;
  background: rgba(34,181,115,0.07) !important;
  box-shadow: inset 0 1px 0 rgba(255,255,255,0.04), 0 4px 12px rgba(34,181,115,0.08) !important;
}
.stDownloadButton > button:hover {
  background: rgba(34,181,115,0.15) !important;
  border-color: rgba(34,181,115,0.45) !important;
  transform: translateY(-1px) !important;
  box-shadow: 0 10px 20px rgba(34,181,115,0.16) !important;
}

/* expander */
[data-testid="stExpander"] {
  margin: 12px 0 18px 0 !important;
}
[data-testid="stExpander"] > details {
  border-radius: var(--radius-md) !important;
  overflow: hidden !important;
  box-shadow: var(--shadow-sm);
}
[data-testid="stExpander"] > details > summary {
  border-radius: var(--radius-md) !important;
  font-weight: 700 !important;
  font-size: 13.5px !important;
  line-height: 1.4 !important;
  padding: 13px 16px !important;
  background: linear-gradient(180deg, rgba(79,110,247,0.025), rgba(79,110,247,0.01)) !important;
  border: 1px solid rgba(128,128,128,0.12) !important;
  transition: var(--trans-fast) !important;
}
[data-testid="stExpander"] > details > summary:hover {
  border-color: rgba(79,110,247,0.25) !important;
  background: rgba(79,110,247,0.04) !important;
}
[data-testid="stExpander"] > details[open] > summary {
  border-color: rgba(79,110,247,0.20) !important;
  background: linear-gradient(180deg, rgba(79,110,247,0.04), rgba(79,110,247,0.015)) !important;
  border-bottom-left-radius: 0 !important;
  border-bottom-right-radius: 0 !important;
}
[data-testid="stExpander"] > details > div[data-testid="stExpanderDetails"] {
  border: 1px solid rgba(128,128,128,0.10) !important;
  border-top: none !important;
  border-radius: 0 0 var(--radius-md) var(--radius-md) !important;
  background: var(--secondary-background-color) !important;
  padding: 10px 8px 8px 8px !important;
  box-shadow: inset 0 1px 0 rgba(79,110,247,0.04);
}

/* st.metric */
[data-testid="stMetric"] {
  background: var(--secondary-background-color);
  border-radius: var(--radius-lg) !important;
  padding: 16px 18px !important;
  border: 1px solid rgba(128,128,128,0.12);
  box-shadow: var(--shadow-sm);
  transition: var(--trans-mid);
}
[data-testid="stMetric"]:hover {
  border-color: rgba(79,110,247,0.20) !important;
  box-shadow: var(--shadow-md) !important;
}
[data-testid="stMetricValue"] {
  font-weight: 800 !important;
  font-size: 26px !important;
}
[data-testid="stMetricLabel"] {
  opacity: 0.5;
  font-size: 12px !important;
  letter-spacing: 0.3px;
}

/* dataframe */
[data-testid="stDataFrame"] {
  border-radius: var(--radius-md) !important;
  overflow: hidden !important;
  border: 1px solid rgba(79,110,247,0.09) !important;
}

/* alert / info */
[data-testid="stAlert"] {
  border-radius: var(--radius-md) !important;
}

/* 侧边栏 */
[data-testid="stSidebar"] {
  border-right: 1px solid rgba(79,110,247,0.09) !important;
}
[data-testid="stSidebarNavItems"] a {
  border-radius: var(--radius-md) !important;
  transition: var(--trans-fast) !important;
  transform-origin: left center !important;
  will-change: transform, background-color !important;
}
[data-testid="stSidebarNavItems"] a:hover {
  background: rgba(79,110,247,0.08) !important;
  transform: scale(1.03) !important;
}
[data-testid="stSidebarNavItems"] [aria-selected="true"] {
  background: rgba(79,110,247,0.13) !important;
  font-weight: 700 !important;
}
.sidebar-console-wrap {
  margin-top: 22px;
  padding-top: 16px;
  border-top: 1px solid rgba(128,128,128,0.08);
}
.sidebar-console {
  background: transparent;
  border: none;
  border-radius: 0;
  padding: 0;
  box-shadow: none;
  position: relative;
  overflow: visible;
}
.sidebar-console-kicker {
  color: var(--text-color);
  opacity: 0.38;
  font-size: 10.5px;
  font-weight: 700;
  letter-spacing: 1px;
  margin-bottom: 8px;
}
.sidebar-console-items {
  display: flex;
  flex-direction: column;
}
.sidebar-console-item {
  padding: 7px 0 6px 0;
  border-bottom: 1px solid rgba(128,128,128,0.06);
}
.sidebar-console-item:last-child {
  border-bottom: none;
}
.sidebar-console-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 10px;
  align-items: center;
}
.sidebar-console-label {
  color: var(--text-color);
  opacity: 0.52;
  font-size: 11.5px;
  line-height: 1.4;
}
.sidebar-console-status {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 3px 6px;
  border-radius: 999px;
  font-size: 9.8px;
  font-weight: 800;
  letter-spacing: 0.3px;
  line-height: 1;
  white-space: nowrap;
}
.sidebar-console-status-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  flex-shrink: 0;
}
.sidebar-console-sub {
  margin-top: 5px;
  color: var(--text-color);
  opacity: 0.32;
  font-size: 10.8px;
  line-height: 1.45;
  letter-spacing: 0.2px;
}
.sidebar-console-node {
  margin-top: 10px;
  padding-top: 9px;
  border-top: 1px solid rgba(128,128,128,0.06);
  color: var(--text-color);
  opacity: 0.26;
  font-size: 9.5px;
  font-weight: 700;
  letter-spacing: 0.8px;
}

/* 文件上传器 */
[data-testid="stFileUploader"] {
  border-radius: var(--radius-lg) !important;
}
[data-testid="stFileUploaderDropzone"] {
  border: 1.5px dashed rgba(79,110,247,0.28) !important;
  border-radius: var(--radius-lg) !important;
  background: rgba(79,110,247,0.02) !important;
  transition: var(--trans-mid) !important;
}
[data-testid="stFileUploaderDropzone"]:hover {
  border-color: rgba(79,110,247,0.48) !important;
  background: rgba(79,110,247,0.05) !important;
}
/* 仅替换 Upload 文案，其它布局保持 Streamlit 默认 */
[data-testid="stFileUploaderDropzoneInstructions"] {
  display: none !important;
}
[data-testid="stFileUploaderDropzone"] [data-testid="stBaseButton-secondary"] {
  font-size: 0 !important;
  white-space: nowrap !important;
}
[data-testid="stFileUploaderDropzone"] [data-testid="stBaseButton-secondary"] * {
  font-size: 0 !important;
  line-height: 0 !important;
}
[data-testid="stFileUploaderDropzone"] [data-testid="stBaseButton-secondary"]::before {
  content: "上传文件";
  font-size: 14px !important;
  font-weight: 700;
  line-height: 1;
  color: inherit;
  white-space: nowrap;
}

/* 滚动条 */
::-webkit-scrollbar { width: 5px; height: 5px; }
::-webkit-scrollbar-track { background: transparent; }
::-webkit-scrollbar-thumb {
  background: rgba(79,110,247,0.22);
  border-radius: 10px;
}
::-webkit-scrollbar-thumb:hover {
  background: rgba(79,110,247,0.42);
}

/* spinner */
[data-testid="stSpinner"] > div {
  border-top-color: #4f6ef7 !important;
}

/* toast / success */
[data-testid="stToast"] {
  border-radius: var(--radius-md) !important;
  border: 1px solid rgba(34,181,115,0.25) !important;
}
</style>
""", unsafe_allow_html=True)


def metric_card(col, icon, label, value, style=""):
    """在指定列渲染一个指标卡片"""
    icon_color = {
        "danger": "#f04f5f",
        "warning": "#f0962a",
        "success": "#22b573",
    }.get(style, "#6681f8")
    col.markdown(f"""
        <div class="metric-card">
            <div class="metric-icon" style="color:{icon_color};background:{icon_color}14;border:1px solid {icon_color}22;">{icon}</div>
            <div class="metric-label">{label}</div>
            <div class="metric-value {style}">{value}</div>
        </div>
    """, unsafe_allow_html=True)


def render_sidebar_console():
    """在侧栏渲染运行状态舱。"""

    has_data = ("result" in st.session_state) or ("df" in st.session_state)
    project_name = st.session_state.get("p3_project")
    llm_model_label = get_llm_model_label()
    ai_ready = bool(get_llm_api_key())
    report_ready = bool(has_data and project_name)

    status_items = [
        {
            "label": "数据链路",
            "state": "已连接" if has_data else "未连接",
            "color": "#22b573" if has_data else "#f04f5f",
            "sub": "" if has_data else "尚未加载项目数据",
        },
        {
            "label": "目标项目",
            "state": "已锁定" if project_name else "未选择",
            "color": "#4f6ef7" if project_name else "#f0962a",
            "sub": "" if project_name else "当前未锁定分析对象",
        },
        {
            "label": "AI 引擎",
            "state": "已就绪" if ai_ready else "未配置",
            "color": "#22b573" if ai_ready else "#888ea8",
            "sub": llm_model_label if ai_ready else "未检测到 API Key",
        },
        {
            "label": "报告管线",
            "state": "可导出" if report_ready else "待激活",
            "color": "#22b573" if report_ready else "#6681f8",
            "sub": "" if report_ready else "待选定项目后激活",
        },
    ]

    items_html = "".join(
        dedent(f"""
        <div class="sidebar-console-item">
            <div class="sidebar-console-row">
                <div class="sidebar-console-label">{escape(item["label"])}</div>
                <div class="sidebar-console-status"
                     style="background:{item["color"]}10;border:1px solid {item["color"]}22;color:{item["color"]};">
                    <span class="sidebar-console-status-dot"
                          style="background:{item["color"]};box-shadow:0 0 0 3px {item["color"]}14;"></span>
                    {escape(item["state"])}
                </div>
            </div>
            {f'<div class="sidebar-console-sub">{escape(item["sub"])}</div>' if item["sub"] else ""}
        </div>
        """).strip()
        for item in status_items
    )

    st.sidebar.markdown(
        dedent(f"""
        <div class="sidebar-console-wrap">
            <div class="sidebar-console">
                <div class="sidebar-console-kicker">系统状态</div>
                <div class="sidebar-console-items">{items_html}</div>
                <div class="sidebar-console-node">ScopeRadar · 内部节点</div>
            </div>
        </div>
        """).strip(),
        unsafe_allow_html=True,
    )
