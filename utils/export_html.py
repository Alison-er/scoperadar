"""
utils/export_html.py
生成带样式的独立 HTML 报告，可在浏览器直接查看/打印为 PDF
提供两个入口函数：
  build_operation_html(result, df, ...) -> str   经营诊断报告
  build_project_html(selected_name, row, raw, evidence_chain, ...) -> str   单项目报告
"""
import datetime
import html as _html

# ── 颜色常量 ────────────────────────────────────────────────────
_RED    = "#f04f5f"
_ORANGE = "#f0962a"
_GREEN  = "#22b573"
_BLUE   = "#4f6ef7"
_PURPLE = "#a78bfa"
_DARK   = "#1e2035"
_LIGHT  = "#f5f6fa"
_WHITE  = "#ffffff"
_GRAY   = "#e8eaef"
_TEXT   = "#2d3047"
_MUTED  = "#888ea8"


def _e(s) -> str:
    """HTML-escape a value."""
    return _html.escape(str(s) if s is not None else "")


def _risk_color(score) -> str:
    s = float(score)
    if s >= 70:
        return _RED
    elif s >= 40:
        return _ORANGE
    return _GREEN


def _risk_label(score) -> str:
    s = float(score)
    if s >= 70:
        return "高风险"
    elif s >= 40:
        return "中风险"
    return "低风险"


# ── 公共样式 ─────────────────────────────────────────────────────
_BASE_CSS = """
<style>
  *, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    font-family: "Microsoft YaHei", "PingFang SC", "Helvetica Neue", Arial, sans-serif;
    background: #f0f2f8;
    color: #2d3047;
    font-size: 13px;
    line-height: 1.6;
  }
  .page { max-width: 1100px; margin: 0 auto; padding: 32px 20px 60px; }

  /* ── 顶部 Hero ── */
  .hero {
    background: #1e2035;
    border-radius: 14px;
    padding: 28px 36px 22px;
    margin-bottom: 24px;
    color: #fff;
    position: relative;
    overflow: hidden;
  }
  .hero::before {
    content: "";
    position: absolute; top: 0; left: 0; right: 0; height: 3px;
    background: linear-gradient(90deg, #4f6ef7 0%, #a78bfa 50%, #22b573 100%);
  }
  .hero-title {
    font-size: 22px; font-weight: 800; letter-spacing: 0.3px;
    margin-bottom: 6px;
  }
  .hero-sub {
    font-size: 12px; color: #888ea8;
  }
  .hero-badge {
    display: inline-block;
    background: rgba(79,110,247,0.18);
    border: 1px solid rgba(79,110,247,0.30);
    border-radius: 20px;
    padding: 3px 12px;
    font-size: 11px; font-weight: 700; color: #7b8fff;
    margin-bottom: 10px;
  }

  /* ── 摘要卡片网格 ── */
  .kpi-grid { display: flex; flex-wrap: wrap; gap: 12px; margin-bottom: 22px; }
  .kpi-card {
    flex: 1; min-width: 140px;
    background: #fff;
    border-radius: 10px;
    padding: 16px 18px;
    border: 1px solid #e8eaef;
    box-shadow: 0 2px 8px rgba(0,0,0,0.04);
  }
  .kpi-label { font-size: 11px; color: #888ea8; margin-bottom: 4px; }
  .kpi-value { font-size: 20px; font-weight: 800; color: #2d3047; }
  .kpi-unit  { font-size: 12px; font-weight: 400; color: #888ea8; }

  /* ── 分节标题 ── */
  .section-title {
    font-size: 13px; font-weight: 700;
    color: #fff;
    padding: 8px 14px;
    border-radius: 8px;
    margin: 20px 0 10px;
    display: flex; align-items: center; gap: 8px;
  }

  /* ── 表格 ── */
  .data-table {
    width: 100%;
    border-collapse: collapse;
    background: #fff;
    border-radius: 10px;
    overflow: hidden;
    box-shadow: 0 2px 8px rgba(0,0,0,0.04);
    margin-bottom: 20px;
    border: 1px solid #e8eaef;
  }
  .data-table thead th {
    padding: 10px 12px;
    font-size: 11px; font-weight: 700;
    text-transform: uppercase; letter-spacing: 0.4px;
    color: #fff;
    text-align: left;
  }
  .data-table tbody td {
    padding: 9px 12px;
    font-size: 12.5px;
    border-bottom: 1px solid #f0f2f8;
    vertical-align: middle;
  }
  .data-table tbody tr:last-child td { border-bottom: none; }
  .data-table tbody tr:nth-child(even) td { background: #fafbfd; }

  /* ── 风险徽章 ── */
  .badge {
    display: inline-block;
    border-radius: 6px;
    padding: 2px 10px;
    font-size: 11px; font-weight: 700;
    color: #fff;
  }
  .score-badge {
    display: inline-block;
    border-radius: 6px;
    padding: 2px 10px;
    font-size: 12px; font-weight: 800;
    color: #fff;
    min-width: 44px; text-align: center;
  }

  /* ── 信息双列 ── */
  .info-grid {
    display: grid;
    grid-template-columns: repeat(2, 1fr);
    gap: 8px;
    margin-bottom: 20px;
  }
  .info-row {
    display: flex; align-items: center;
    background: #fff;
    border-radius: 8px;
    border: 1px solid #e8eaef;
    overflow: hidden;
  }
  .info-key {
    background: #f5f6fa;
    padding: 9px 12px;
    font-size: 11.5px; font-weight: 700;
    color: #555870;
    width: 108px; flex-shrink: 0;
  }
  .info-val {
    padding: 9px 12px;
    font-size: 12.5px;
    color: #2d3047;
  }

  /* ── AI 内容块 ── */
  .ai-block {
    background: #fff;
    border-radius: 10px;
    border: 1px solid #e8eaef;
    padding: 14px 18px;
    margin-bottom: 14px;
    line-height: 1.8;
    font-size: 12.5px;
    white-space: pre-wrap;
    box-shadow: 0 2px 8px rgba(0,0,0,0.03);
  }

  /* ── 证据链 ── */
  .ev-card {
    background: #fff;
    border-radius: 8px;
    border: 1px solid #e8eaef;
    border-left-width: 4px;
    padding: 10px 14px;
    margin-bottom: 8px;
    font-size: 12.5px;
  }
  .ev-meta {
    font-size: 11px; color: #888ea8;
    margin-bottom: 3px;
  }

  /* ── 页脚 ── */
  .footer {
    text-align: center;
    margin-top: 40px;
    padding: 16px;
    font-size: 11px;
    color: #888ea8;
    border-top: 1px solid #e8eaef;
  }

  /* ── 打印优化 ── */
  @media print {
    body { background: #fff; }
    .page { padding: 0; max-width: 100%; }
    .hero { border-radius: 0; }
    .data-table, .ev-card, .ai-block, .kpi-card { box-shadow: none; }
    .section-title { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
    .badge, .score-badge { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
    thead th { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
  }
</style>
"""


def _html_doc(title: str, body: str) -> str:
    """Wrap body in a full HTML document."""
    return (
        "<!DOCTYPE html>\n"
        "<html lang='zh-CN'>\n"
        "<head>\n"
        f"  <meta charset='utf-8'>\n"
        f"  <meta name='viewport' content='width=device-width, initial-scale=1'>\n"
        f"  <title>{_e(title)}</title>\n"
        f"  {_BASE_CSS}\n"
        "</head>\n"
        "<body>\n"
        f"<div class='page'>{body}</div>\n"
        "</body>\n"
        "</html>"
    )


def _section(title: str, color: str) -> str:
    return f"<div class='section-title' style='background:{color};'>{_e(title)}</div>\n"


def _badge(text: str, color: str) -> str:
    return f"<span class='badge' style='background:{color};'>{_e(text)}</span>"


def _score_badge(score) -> str:
    c = _risk_color(score)
    return f"<span class='score-badge' style='background:{c};'>{_e(score)}</span>"


# ════════════════════════════════════════════════════════════════
# 经营诊断 HTML
# ════════════════════════════════════════════════════════════════

def build_operation_html(
    result,
    df,
    changes=None,
    acceptance=None,
    payments=None,
    schedule=None,
    defects=None,
) -> str:
    """
    生成经营诊断 HTML 报告。
    返回完整 HTML 字符串，可直接传给 st.download_button(mime='text/html')。
    """
    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    total  = len(result)
    n_high = int((result["风险等级"] == "高风险").sum())
    n_mid  = int((result["风险等级"] == "中风险").sum())
    n_low  = int((result["风险等级"] == "低风险").sum())
    avg_sc = round(float(result["总风险分"].mean()), 1)
    avg_mg = round(float(result["毛利率"].mean()) * 100, 1) if "毛利率" in result.columns else 0

    body = ""

    # ── Hero ──────────────────────────────────────────────────────
    body += f"""
<div class='hero'>
  <div class='hero-badge'>ScopeRadar · 项目风险雷达</div>
  <div class='hero-title'>📊 项目经营诊断报告</div>
  <div class='hero-sub'>生成时间：{_e(now_str)}</div>
</div>
"""

    # ── KPI 卡片 ──────────────────────────────────────────────────
    body += "<div class='kpi-grid'>\n"
    kpis = [
        ("项目总数", total, "个"),
        ("高风险", f"{n_high} ({round(n_high/max(total,1)*100,1)}%)", ""),
        ("中风险", f"{n_mid} ({round(n_mid/max(total,1)*100,1)}%)", ""),
        ("低风险", f"{n_low} ({round(n_low/max(total,1)*100,1)}%)", ""),
        ("平均风险分", avg_sc, "分"),
        ("平均毛利率", f"{avg_mg}%", ""),
    ]
    kpi_colors = [_BLUE, _RED, _ORANGE, _GREEN, _MUTED, _MUTED]
    for (lbl, val, unit), clr in zip(kpis, kpi_colors):
        body += (
            f"<div class='kpi-card' style='border-top:3px solid {clr};'>"
            f"<div class='kpi-label'>{_e(lbl)}</div>"
            f"<div class='kpi-value' style='color:{clr};'>{_e(val)}"
            f"<span class='kpi-unit'>{_e(unit)}</span></div>"
            f"</div>\n"
        )
    body += "</div>\n"

    # ── 全部项目明细表 ─────────────────────────────────────────────
    body += _section("📋  全部项目明细", _DARK)
    body += f"<table class='data-table'>\n<thead><tr style='background:{_BLUE};'>"
    for h in ["项目名称", "风险等级", "综合分", "延期", "变更", "质量", "验收", "回款", "毛利率"]:
        body += f"<th>{_e(h)}</th>"
    body += "</tr></thead>\n<tbody>\n"

    risk_colors = {"高风险": _RED, "中风险": _ORANGE, "低风险": _GREEN}
    for _, row_data in result.iterrows():
        mg_val = round(float(row_data.get("毛利率", 0)) * 100, 1) if "毛利率" in row_data.index else "—"
        lv = str(row_data["风险等级"])
        lv_clr = risk_colors.get(lv, _MUTED)
        sc = float(row_data["总风险分"])
        sc_clr = _risk_color(sc)
        body += "<tr>"
        body += f"<td style='font-weight:600;'>{_e(row_data['项目名称'])}</td>"
        body += f"<td>{_badge(lv, lv_clr)}</td>"
        body += f"<td>{_score_badge(row_data['总风险分'])}</td>"
        for dim in ["延期风险", "变更风险", "质量风险", "验收风险", "回款风险"]:
            sv = int(row_data[dim])
            sc2 = _risk_color(sv)
            body += f"<td><span style='color:{sc2};font-weight:700;'>{sv}</span></td>"
        body += f"<td>{_e(mg_val)}{'%' if mg_val != '—' else ''}</td>"
        body += "</tr>\n"
    body += "</tbody></table>\n"

    # ── Top10 ─────────────────────────────────────────────────────
    top10 = result.nlargest(10, "总风险分")
    body += _section("🔴  综合风险 Top 10", _RED)
    body += f"<table class='data-table'>\n<thead><tr style='background:{_RED};'>"
    for h in ["排名", "项目名称", "风险等级", "综合分", "最高维度", "毛利率", "回款比例"]:
        body += f"<th>{_e(h)}</th>"
    body += "</tr></thead>\n<tbody>\n"
    dim_cols = ["延期风险", "变更风险", "质量风险", "验收风险", "回款风险"]
    for rank, (_, row_data) in enumerate(top10.iterrows(), 1):
        worst = max(dim_cols, key=lambda d: row_data[d])
        mg  = round(float(row_data.get("毛利率", 0)) * 100, 1)
        pay = round(float(row_data.get("回款比例", 0)) * 100, 1)
        lv  = str(row_data["风险等级"])
        lv_clr = risk_colors.get(lv, _MUTED)
        body += "<tr>"
        body += f"<td style='font-weight:700;color:{_RED};'>{rank}</td>"
        body += f"<td style='font-weight:600;'>{_e(row_data['项目名称'])}</td>"
        body += f"<td>{_badge(lv, lv_clr)}</td>"
        body += f"<td>{_score_badge(row_data['总风险分'])}</td>"
        body += f"<td style='color:{_ORANGE};font-weight:600;'>{_e(worst)}</td>"
        body += f"<td>{mg}%</td>"
        body += f"<td>{pay}%</td>"
        body += "</tr>\n"
    body += "</tbody></table>\n"

    # ── 五维均值 ──────────────────────────────────────────────────
    body += _section("📊  五维风险均值", _PURPLE)
    body += f"<table class='data-table'>\n<thead><tr style='background:{_PURPLE};'>"
    for h in ["风险维度", "均值（分）", "评级"]:
        body += f"<th>{_e(h)}</th>"
    body += "</tr></thead>\n<tbody>\n"
    for dim in dim_cols:
        val = round(float(result[dim].mean()), 1)
        lv  = _risk_label(val)
        lv_clr = _risk_color(val)
        body += "<tr>"
        body += f"<td style='font-weight:600;'>{_e(dim)}</td>"
        body += f"<td style='font-weight:700;color:{lv_clr};'>{val}</td>"
        body += f"<td>{_badge(lv, lv_clr)}</td>"
        body += "</tr>\n"
    body += "</tbody></table>\n"

    # ── 明细数据（变更/验收/回款）────────────────────────────────
    for label, df_src, headers_list, bg_color in [
        ("变更记录", changes,
         ["项目编号", "变更日期", "变更类型", "影响工期天数", "影响成本", "变更说明"],
         _ORANGE),
        ("验收记录", acceptance,
         ["项目编号", "验收日期", "验收结果", "争议内容", "延迟天数"],
         _PURPLE),
        ("回款记录", payments,
         ["项目编号", "应付日期", "实付日期", "金额", "状态"],
         _GREEN),
    ]:
        if df_src is None or df_src.empty:
            continue
        actual_headers = [c for c in headers_list if c in df_src.columns]
        body += _section(f"📋  {label}", bg_color)
        body += f"<table class='data-table'>\n<thead><tr style='background:{bg_color};'>"
        for h in actual_headers:
            body += f"<th>{_e(h)}</th>"
        body += "</tr></thead>\n<tbody>\n"
        for _, row_d in df_src.iterrows():
            body += "<tr>"
            for c in actual_headers:
                body += f"<td>{_e(row_d.get(c, ''))}</td>"
            body += "</tr>\n"
        body += "</tbody></table>\n"

    # ── 免责说明 ───────────────────────────────────────────────────
    body += f"""
<div class='footer'>
  ScopeRadar 项目风险雷达系统 · 自动生成报告 · 仅供内部管理参考<br>
  数据以实际上传 CSV 为准 · 生成时间：{_e(now_str)}
</div>
"""
    return _html_doc("项目经营诊断报告", body)


# ════════════════════════════════════════════════════════════════
# 单项目 HTML
# ════════════════════════════════════════════════════════════════

def build_project_html(
    selected_name: str,
    row,            # pd.Series 风险评分行
    raw,            # pd.Series 原始数据行
    evidence_chain: list = None,
    health_dims: dict = None,
    ai_sections: dict = None,
    change_assessment=None,
) -> str:
    """
    生成单项目 HTML 报告。
    返回完整 HTML 字符串。
    """
    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    ev  = evidence_chain or []
    ai  = ai_sections or {}
    hd  = health_dims or {}

    body = ""

    # ── Hero ──────────────────────────────────────────────────────
    total_score = row["总风险分"]
    hero_clr = _risk_color(total_score)
    body += f"""
<div class='hero'>
  <div class='hero-badge'>ScopeRadar · 单项目分析报告</div>
  <div class='hero-title'>🔍 {_e(selected_name)}</div>
  <div class='hero-sub'>
    综合风险分：<span style='color:{_e(hero_clr)};font-weight:800;font-size:16px;'>
    {_e(total_score)}</span>
    &nbsp;&nbsp;{_badge(_risk_label(total_score), hero_clr)}
    &nbsp;&nbsp;&nbsp;生成时间：{_e(now_str)}
  </div>
</div>
"""

    # ── 基本信息 ──────────────────────────────────────────────────
    body += _section("📋  基本信息", _DARK)
    info_items = [
        ("项目名称",  selected_name),
        ("客户类型",  str(raw.get("客户类型", "—"))),
        ("合同金额",  f"¥{float(raw.get('合同金额', 0)):,.0f}"),
        ("当前阶段",  str(raw.get("当前阶段", "—"))),
        ("项目经理",  str(raw.get("项目经理", "—"))),
        ("预估工期",  f"{int(raw.get('预估工期', 0))} 天"),
        ("实际工期",  f"{int(raw.get('实际工期', 0))} 天"),
        ("毛利率",    f"{round(float(raw.get('毛利率', 0))*100, 1)}%"),
        ("回款比例",  f"{round(float(raw.get('回款比例', 0))*100, 1)}%"),
    ]
    body += "<div class='info-grid'>\n"
    for k, v in info_items:
        body += (
            f"<div class='info-row'>"
            f"<div class='info-key'>{_e(k)}</div>"
            f"<div class='info-val'>{_e(v)}</div>"
            f"</div>\n"
        )
    body += "</div>\n"

    # ── 风险评分 ──────────────────────────────────────────────────
    body += _section("⚠️  五维风险评分（0-100，≥70 高风险）", _RED)
    risk_items = [
        ("综合风险分", row["总风险分"]),
        ("延期风险",   int(row["延期风险"])),
        ("变更风险",   int(row["变更风险"])),
        ("质量风险",   int(row["质量风险"])),
        ("验收风险",   int(row["验收风险"])),
        ("回款风险",   int(row["回款风险"])),
    ]
    body += f"<table class='data-table'>\n<thead><tr style='background:{_RED};'>"
    for h in ["风险维度", "得分", "等级", "建议"]:
        body += f"<th>{_e(h)}</th>"
    body += "</tr></thead>\n<tbody>\n"
    for dim_name, score in risk_items:
        lv  = _risk_label(score)
        clr = _risk_color(score)
        note = "需立即关注" if float(score) >= 70 else ("建议跟踪" if float(score) >= 40 else "状态正常")
        body += "<tr>"
        body += f"<td style='font-weight:600;'>{_e(dim_name)}</td>"
        body += f"<td>{_score_badge(score)}</td>"
        body += f"<td>{_badge(lv, clr)}</td>"
        body += f"<td style='color:{clr};font-weight:600;'>{_e(note)}</td>"
        body += "</tr>\n"
    body += "</tbody></table>\n"

    # ── 六维健康分 ────────────────────────────────────────────────
    if hd:
        body += _section("💚  六维健康评分", _GREEN)
        body += f"<table class='data-table'>\n<thead><tr style='background:{_GREEN};'>"
        for h in ["健康维度", "得分", "等级"]:
            body += f"<th>{_e(h)}</th>"
        body += "</tr></thead>\n<tbody>\n"
        for dim_name, score in hd.items():
            lv  = "良好" if score >= 70 else ("一般" if score >= 40 else "较差")
            clr = _risk_color(score)
            body += "<tr>"
            body += f"<td style='font-weight:600;'>{_e(dim_name)}</td>"
            body += f"<td>{_score_badge(round(score, 1))}</td>"
            body += f"<td>{_badge(lv, clr)}</td>"
            body += "</tr>\n"
        body += "</tbody></table>\n"

    # ── 证据链 ────────────────────────────────────────────────────
    if ev:
        ev_high = sum(1 for e in ev if e.risk_level == "高")
        ev_mid  = sum(1 for e in ev if e.risk_level == "中")
        body += _section(f"🔗  证据链明细（共 {len(ev)} 条 · 高风险 {ev_high} · 中风险 {ev_mid}）", _BLUE)
        lv_bg = {"高": _RED, "中": _ORANGE, "低": _GREEN}
        for e in ev:
            clr = lv_bg.get(e.risk_level, _MUTED)
            body += (
                f"<div class='ev-card' style='border-left-color:{clr};'>"
                f"<div class='ev-meta'>"
                f"{_badge(e.risk_level + '风险', clr)}&nbsp;"
                f"<span style='color:{_MUTED};'>{_e(e.resource_type)} · {_e(e.resource_name)} · {_e(e.rule_name)}</span>"
                f"</div>"
                f"<div style='color:{_TEXT};'>{_e(e.content)}</div>"
                f"</div>\n"
            )

    # ── AI 诊断建议 ───────────────────────────────────────────────
    ai_meta_color = {
        "风险总结": _BLUE,
        "原因分析": _ORANGE,
        "管理建议": _GREEN,
    }
    if ai:
        body += _section("🤖  AI 诊断建议", _PURPLE)
        for title, content in ai.items():
            if not content.strip():
                continue
            clr = ai_meta_color.get(title, _BLUE)
            body += f"<div class='section-title' style='background:{clr};font-size:12px;margin:10px 0 6px;'>{_e(title)}</div>\n"
            body += f"<div class='ai-block'>{_e(content.strip())}</div>\n"
    else:
        body += _section("🤖  AI 诊断建议", _PURPLE)
        body += (
            f"<div class='ai-block' style='color:{_MUTED};font-style:italic;'>"
            "暂无 AI 诊断结果，请在「项目详情分析」页面点击「生成 AI 诊断建议」后再下载报告。"
            "</div>\n"
        )

    # ── 页脚 ───────────────────────────────────────────────────────
    body += f"""
<div class='footer'>
  ScopeRadar 项目风险雷达系统 · 自动生成报告 · 仅供内部管理参考<br>
  项目：{_e(selected_name)} · 生成时间：{_e(now_str)}
</div>
"""
    return _html_doc(f"项目分析报告 · {selected_name}", body)
