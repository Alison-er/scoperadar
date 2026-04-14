"""
utils/export_excel.py
生成带格式的 Excel 报告（.xlsx）
提供两个入口函数：
  build_operation_excel(result, df, ...) -> bytes   经营诊断报告（多Sheet）
  build_project_excel(selected_name, row, raw, evidence_chain, ...) -> bytes   单项目报告
"""
import io
import datetime

import openpyxl
from openpyxl.styles import (
    Font, PatternFill, Alignment, Border, Side, GradientFill
)
from openpyxl.utils import get_column_letter
from openpyxl.chart import BarChart, RadarChart, Reference

# ── 颜色常量 ────────────────────────────────────────────────────
_RED    = "F04F5F"
_ORANGE = "F0962A"
_GREEN  = "22B573"
_BLUE   = "4F6EF7"
_PURPLE = "A78BFA"
_DARK   = "1E2035"
_LIGHT  = "F5F6FA"
_WHITE  = "FFFFFF"
_GRAY   = "E8EAEF"

# ── 样式工厂 ────────────────────────────────────────────────────
def _font(bold=False, size=11, color="000000", italic=False):
    return Font(bold=bold, size=size, color=color, italic=italic,
                name="Microsoft YaHei")

def _fill(hex_color):
    return PatternFill("solid", fgColor=hex_color)

def _border(style="thin", color="D0D3DC"):
    s = Side(style=style, color=color)
    return Border(left=s, right=s, top=s, bottom=s)

def _align(h="center", v="center", wrap=False):
    return Alignment(horizontal=h, vertical=v, wrap_text=wrap)


def _risk_fill(score):
    """根据分数返回对应填充色"""
    if score >= 70:
        return _fill(_RED)
    elif score >= 40:
        return _fill(_ORANGE)
    return _fill(_GREEN)


def _risk_font(score):
    return _font(bold=True, color=_WHITE)


def _header_row(ws, row_idx, headers, col_widths=None,
                bg=_BLUE, fg=_WHITE, height=22):
    """写一行表头"""
    ws.row_dimensions[row_idx].height = height
    for ci, h in enumerate(headers, 1):
        cell = ws.cell(row=row_idx, column=ci, value=h)
        cell.font      = _font(bold=True, size=10, color=fg)
        cell.fill      = _fill(bg)
        cell.alignment = _align(wrap=True)
        cell.border    = _border()
    if col_widths:
        for ci, w in enumerate(col_widths, 1):
            ws.column_dimensions[get_column_letter(ci)].width = w


def _data_row(ws, row_idx, values, odd=True):
    """写一行数据（奇偶交替底色）"""
    bg = "F9FAFB" if odd else _WHITE
    for ci, v in enumerate(values, 1):
        cell = ws.cell(row=row_idx, column=ci, value=v)
        cell.font      = _font(size=10)
        cell.fill      = _fill(bg)
        cell.alignment = _align(h="left", wrap=True)
        cell.border    = _border()


def _title_block(ws, title, subtitle="", start_row=1):
    """写顶部标题块，返回下一可用行号"""
    ws.merge_cells(start_row=start_row, start_column=1,
                   end_row=start_row, end_column=8)
    c = ws.cell(row=start_row, column=1, value=title)
    c.font      = _font(bold=True, size=15, color=_WHITE)
    c.fill      = _fill(_DARK)
    c.alignment = _align()
    ws.row_dimensions[start_row].height = 32

    if subtitle:
        ws.merge_cells(start_row=start_row+1, start_column=1,
                       end_row=start_row+1, end_column=8)
        sc = ws.cell(row=start_row+1, column=1, value=subtitle)
        sc.font      = _font(size=9, color="888EA8", italic=True)
        sc.fill      = _fill(_DARK)
        sc.alignment = _align()
        ws.row_dimensions[start_row+1].height = 18
        return start_row + 3
    return start_row + 2


def _section_header(ws, row_idx, text, col_span=8, bg=_BLUE):
    """写分节标题"""
    ws.merge_cells(start_row=row_idx, start_column=1,
                   end_row=row_idx, end_column=col_span)
    c = ws.cell(row=row_idx, column=1, value=text)
    c.font      = _font(bold=True, size=11, color=_WHITE)
    c.fill      = _fill(bg)
    c.alignment = _align(h="left")
    c.border    = _border()
    ws.row_dimensions[row_idx].height = 20
    return row_idx + 1


# ════════════════════════════════════════════════════════════════
# 经营诊断 Excel（多 Sheet）
# ════════════════════════════════════════════════════════════════

def build_operation_excel(
    result,
    df,
    changes=None,
    acceptance=None,
    payments=None,
    schedule=None,
    defects=None,
) -> bytes:
    """
    生成经营诊断 Excel，包含 4 个 Sheet：
      Sheet1 项目风险总览
      Sheet2 风险排行 Top10
      Sheet3 变更 & 验收 & 回款明细
      Sheet4 说明
    返回 bytes 可直接传给 st.download_button
    """
    wb = openpyxl.Workbook()
    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")

    # ── Sheet1：项目风险总览 ─────────────────────────────────────
    ws1 = wb.active
    ws1.title = "项目风险总览"
    ws1.sheet_view.showGridLines = False

    r = _title_block(ws1, "项目经营诊断报告 · 风险总览",
                     f"生成时间：{now_str}")

    # 概况卡片
    total  = len(result)
    n_high = int((result["风险等级"] == "高风险").sum())
    n_mid  = int((result["风险等级"] == "中风险").sum())
    n_low  = int((result["风险等级"] == "低风险").sum())
    avg_sc = round(float(result["总风险分"].mean()), 1)
    avg_mg = round(float(result["毛利率"].mean()) * 100, 1) if "毛利率" in result.columns else 0

    summary_kv = [
        ("项目总数", f"{total} 个"),
        ("高风险项目", f"{n_high} 个（{round(n_high/max(total,1)*100,1)}%）"),
        ("中风险项目", f"{n_mid} 个（{round(n_mid/max(total,1)*100,1)}%）"),
        ("低风险项目", f"{n_low} 个（{round(n_low/max(total,1)*100,1)}%）"),
        ("平均综合风险分", f"{avg_sc} 分"),
        ("平均毛利率", f"{avg_mg}%"),
    ]
    r = _section_header(ws1, r, "📊  当期概况", col_span=4, bg=_DARK)
    for k, v in summary_kv:
        ws1.cell(row=r, column=1, value=k).font = _font(bold=True, size=10)
        ws1.cell(row=r, column=1).fill = _fill(_LIGHT)
        ws1.cell(row=r, column=1).border = _border()
        ws1.cell(row=r, column=2, value=v).font = _font(size=10)
        ws1.cell(row=r, column=2).fill = _fill(_WHITE)
        ws1.cell(row=r, column=2).border = _border()
        r += 1
    r += 1

    # 所有项目明细表
    r = _section_header(ws1, r, "📋  全部项目明细", col_span=9, bg=_DARK)
    headers = ["项目名称", "风险等级", "总风险分", "延期风险", "变更风险",
               "质量风险", "验收风险", "回款风险", "毛利率"]
    widths  = [22, 10, 10, 10, 10, 10, 10, 10, 10]
    _header_row(ws1, r, headers, widths)
    r += 1

    risk_col_map = {"高风险": (_RED, _WHITE), "中风险": (_ORANGE, _WHITE),
                    "低风险": (_GREEN, _WHITE)}

    for odd_i, (_, row_data) in enumerate(result.iterrows()):
        mg_val = round(float(row_data.get("毛利率", 0)) * 100, 1) if "毛利率" in row_data.index else "—"
        vals = [
            str(row_data["项目名称"]),
            str(row_data["风险等级"]),
            row_data["总风险分"],
            int(row_data["延期风险"]),
            int(row_data["变更风险"]),
            int(row_data["质量风险"]),
            int(row_data["验收风险"]),
            int(row_data["回款风险"]),
            f"{mg_val}%",
        ]
        _data_row(ws1, r, vals, odd=(odd_i % 2 == 0))

        # 风险等级列染色
        lv = str(row_data["风险等级"])
        if lv in risk_col_map:
            bg_c, fg_c = risk_col_map[lv]
            c = ws1.cell(row=r, column=2)
            c.fill = _fill(bg_c)
            c.font = _font(bold=True, color=fg_c, size=10)
            c.alignment = _align()

        # 总风险分列染色
        sc = row_data["总风险分"]
        c2 = ws1.cell(row=r, column=3)
        c2.fill = _risk_fill(sc)
        c2.font = _risk_font(sc)
        c2.alignment = _align()
        r += 1

    ws1.freeze_panes = "A5"

    # ── Sheet2：风险排行 Top10 ───────────────────────────────────
    ws2 = wb.create_sheet("风险排行 Top10")
    ws2.sheet_view.showGridLines = False
    r2 = _title_block(ws2, "风险排行 Top10", f"生成时间：{now_str}")

    top10 = result.nlargest(10, "总风险分")
    r2 = _section_header(ws2, r2, "🔴  综合风险 Top10", col_span=7, bg=_RED)
    h2 = ["排名", "项目名称", "风险等级", "总风险分", "最高维度", "毛利率", "回款比例"]
    w2 = [6, 22, 10, 10, 14, 10, 10]
    _header_row(ws2, r2, h2, w2, bg=_RED)
    r2 += 1
    dim_cols = ["延期风险", "变更风险", "质量风险", "验收风险", "回款风险"]
    for rank, (_, row_data) in enumerate(top10.iterrows(), 1):
        worst = max(dim_cols, key=lambda d: row_data[d])
        mg = round(float(row_data.get("毛利率", 0)) * 100, 1)
        pay = round(float(row_data.get("回款比例", 0)) * 100, 1)
        _data_row(ws2, r2, [rank, str(row_data["项目名称"]),
                             str(row_data["风险等级"]), row_data["总风险分"],
                             worst, f"{mg}%", f"{pay}%"],
                  odd=(rank % 2 == 1))
        r2 += 1

    r2 += 1
    # 五维平均分
    r2 = _section_header(ws2, r2, "📊  五维风险均值", col_span=3, bg=_PURPLE)
    _header_row(ws2, r2, ["风险维度", "均值（分）", "评级"], [16, 12, 10],
                bg=_PURPLE)
    r2 += 1
    for dim in dim_cols:
        val = round(float(result[dim].mean()), 1)
        lv  = "高风险" if val >= 70 else ("中风险" if val >= 40 else "低风险")
        _data_row(ws2, r2, [dim, val, lv], odd=(r2 % 2 == 0))
        c_lv = ws2.cell(row=r2, column=3)
        bg_c = _RED if val >= 70 else (_ORANGE if val >= 40 else _GREEN)
        c_lv.fill = _fill(bg_c)
        c_lv.font = _font(bold=True, color=_WHITE, size=10)
        c_lv.alignment = _align()
        r2 += 1

    # 柱状图：五维均值
    chart = BarChart()
    chart.type = "col"
    chart.title = "五维风险均值"
    chart.y_axis.title = "分值"
    chart.x_axis.title = "风险维度"
    chart.height = 12
    chart.width  = 18
    dim_start = r2 - 5
    data_ref  = Reference(ws2, min_col=2, min_row=dim_start - 6,
                          max_row=dim_start - 1)
    cats_ref  = Reference(ws2, min_col=1, min_row=dim_start - 5,
                          max_row=dim_start - 1)
    chart.add_data(data_ref, titles_from_data=False)
    chart.set_categories(cats_ref)
    chart.series[0].graphicalProperties.solidFill = _BLUE
    ws2.add_chart(chart, f"E{dim_start - 5}")

    # ── Sheet3：明细数据 ─────────────────────────────────────────
    ws3 = wb.create_sheet("进展明细")
    ws3.sheet_view.showGridLines = False
    r3 = _title_block(ws3, "任务进展明细数据", f"生成时间：{now_str}")

    for label, df_src, headers_list, widths_list, bg_color in [
        ("变更记录", changes,
         ["项目编号", "变更日期", "变更类型", "影响工期天数", "影响成本", "变更说明"],
         [14, 14, 14, 14, 14, 30], _ORANGE),
        ("验收记录", acceptance,
         ["项目编号", "验收日期", "验收结果", "争议内容", "延迟天数"],
         [14, 14, 12, 30, 12], _PURPLE),
        ("回款记录", payments,
         ["项目编号", "应付日期", "实付日期", "金额", "状态"],
         [14, 14, 14, 14, 12], _GREEN),
    ]:
        if df_src is None or df_src.empty:
            continue
        r3 = _section_header(ws3, r3, f"📋  {label}", col_span=6, bg=bg_color)
        actual_headers = [c for c in headers_list if c in df_src.columns]
        actual_widths  = widths_list[:len(actual_headers)]
        _header_row(ws3, r3, actual_headers, actual_widths, bg=bg_color)
        r3 += 1
        for odd_i, (_, row_d) in enumerate(df_src.iterrows()):
            _data_row(ws3, r3, [str(row_d.get(c, "")) for c in actual_headers],
                      odd=(odd_i % 2 == 0))
            r3 += 1
        r3 += 1

    # ── Sheet4：说明 ─────────────────────────────────────────────
    ws4 = wb.create_sheet("说明")
    ws4.sheet_view.showGridLines = False
    _title_block(ws4, "报告说明", f"生成时间：{now_str}")
    notes = [
        ("报告来源", "ScopeRadar 项目风险雷达系统"),
        ("数据时间", now_str),
        ("风险分级", "≥70 分 = 高风险 | 40-70 分 = 中风险 | <40 分 = 低风险"),
        ("延期风险", "基于（实际工期-预估工期）/ 预估工期计算"),
        ("变更风险", "基于变更次数 × 10 计算，上限 100"),
        ("质量风险", "基于缺陷数量计算，上限 100"),
        ("验收风险", "基于验收延迟天数计算，上限 100"),
        ("回款风险", "基于（1-回款比例）× 100 计算"),
        ("综合风险分", "五维均值"),
        ("免责声明", "本报告仅供内部管理参考，数据以实际上传 CSV 为准"),
    ]
    r4 = 4
    for k, v in notes:
        ws4.cell(row=r4, column=1, value=k).font = _font(bold=True, size=10)
        ws4.cell(row=r4, column=1).fill = _fill(_LIGHT)
        ws4.cell(row=r4, column=1).border = _border()
        c = ws4.cell(row=r4, column=2, value=v)
        c.font = _font(size=10)
        c.fill = _fill(_WHITE)
        c.border = _border()
        ws4.column_dimensions["A"].width = 18
        ws4.column_dimensions["B"].width = 50
        r4 += 1

    # ── 输出 bytes ───────────────────────────────────────────────
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.read()


# ════════════════════════════════════════════════════════════════
# 单项目分析 Excel
# ════════════════════════════════════════════════════════════════

def build_project_excel(
    selected_name: str,
    row,            # pd.Series 风险评分行
    raw,            # pd.Series 原始数据行
    evidence_chain: list = None,
    health_dims: dict = None,
    ai_sections: dict = None,
    change_assessment: dict = None,
) -> bytes:
    """
    生成单项目 Excel，包含 3 个 Sheet：
      Sheet1 项目概览 & 风险
      Sheet2 证据链明细
      Sheet3 AI 诊断建议
    """
    wb = openpyxl.Workbook()
    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    ev = evidence_chain or []
    ai = ai_sections or {}
    hd = health_dims or {}

    # ── Sheet1：项目概览 ────────────────────────────────────────
    ws1 = wb.active
    ws1.title = "项目概览"
    ws1.sheet_view.showGridLines = False

    r = _title_block(ws1, f"项目分析报告 · {selected_name}", f"生成时间：{now_str}")

    # 基本信息
    r = _section_header(ws1, r, "📋  基本信息", col_span=4, bg=_DARK)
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
    ws1.column_dimensions["A"].width = 14
    ws1.column_dimensions["B"].width = 20
    ws1.column_dimensions["C"].width = 14
    ws1.column_dimensions["D"].width = 20
    for i, (k, v) in enumerate(info_items):
        col = 1 if i % 2 == 0 else 3
        row_i = r + i // 2
        ws1.cell(row=row_i, column=col, value=k).font = _font(bold=True, size=10)
        ws1.cell(row=row_i, column=col).fill   = _fill(_LIGHT)
        ws1.cell(row=row_i, column=col).border = _border()
        ws1.cell(row=row_i, column=col+1, value=v).font = _font(size=10)
        ws1.cell(row=row_i, column=col+1).fill   = _fill(_WHITE)
        ws1.cell(row=row_i, column=col+1).border = _border()
    r += (len(info_items) + 1) // 2 + 1

    # 风险评分
    r = _section_header(ws1, r, "⚠️  风险评分（0-100，≥70 高风险）", col_span=4, bg=_RED)
    risk_items = [
        ("综合风险分", row["总风险分"]),
        ("延期风险",   int(row["延期风险"])),
        ("变更风险",   int(row["变更风险"])),
        ("质量风险",   int(row["质量风险"])),
        ("验收风险",   int(row["验收风险"])),
        ("回款风险",   int(row["回款风险"])),
    ]
    _header_row(ws1, r, ["风险维度", "得分", "等级", "说明"], [14, 8, 10, 20],
                bg=_RED)
    r += 1
    for dim_name, score in risk_items:
        lv = "高风险" if score >= 70 else ("中风险" if score >= 40 else "低风险")
        note = ("需立即关注" if score >= 70 else
                ("建议跟踪" if score >= 40 else "状态正常"))
        _data_row(ws1, r, [dim_name, score, lv, note], odd=(r % 2 == 0))
        c_sc = ws1.cell(row=r, column=2)
        c_sc.fill = _risk_fill(score)
        c_sc.font = _risk_font(score)
        c_sc.alignment = _align()
        c_lv = ws1.cell(row=r, column=3)
        c_lv.fill = _risk_fill(score)
        c_lv.font = _risk_font(score)
        c_lv.alignment = _align()
        r += 1

    # 六维健康分
    if hd:
        r += 1
        r = _section_header(ws1, r, "💚  六维健康评分", col_span=4, bg=_GREEN)
        _header_row(ws1, r, ["健康维度", "得分", "等级", "说明"], [14, 8, 10, 20],
                    bg=_GREEN)
        r += 1
        for dim_name, score in hd.items():
            lv = "良好" if score >= 70 else ("一般" if score >= 40 else "较差")
            _data_row(ws1, r, [dim_name, round(score, 1), lv, ""], odd=(r % 2 == 0))
            c_sc = ws1.cell(row=r, column=2)
            c_sc.fill = _risk_fill(score)
            c_sc.font = _risk_font(score)
            c_sc.alignment = _align()
            r += 1

    ws1.freeze_panes = "A4"

    # ── Sheet2：证据链 ───────────────────────────────────────────
    ws2 = wb.create_sheet("证据链明细")
    ws2.sheet_view.showGridLines = False
    r2 = _title_block(ws2, f"证据链明细 · {selected_name}", f"生成时间：{now_str}")

    r2 = _section_header(ws2, r2, f"🔗  共 {len(ev)} 条证据", col_span=6, bg=_BLUE)
    ev_headers = ["风险等级", "资源类型", "资源名称", "触发规则", "关键内容", "风险类型"]
    ev_widths  = [10, 12, 16, 22, 36, 12]
    _header_row(ws2, r2, ev_headers, ev_widths)
    r2 += 1

    lv_bg = {"高": _RED, "中": _ORANGE, "低": _GREEN}
    for odd_i, e in enumerate(ev):
        _data_row(ws2, r2, [
            e.risk_level, e.resource_type, e.resource_name,
            e.rule_name, e.content, e.risk_type,
        ], odd=(odd_i % 2 == 0))
        bg_c = lv_bg.get(e.risk_level, "888EA8")
        c_lv = ws2.cell(row=r2, column=1)
        c_lv.fill = _fill(bg_c)
        c_lv.font = _font(bold=True, color=_WHITE, size=10)
        c_lv.alignment = _align()
        r2 += 1

    ws2.freeze_panes = "A4"

    # ── Sheet3：AI 诊断建议 ──────────────────────────────────────
    ws3 = wb.create_sheet("AI 诊断建议")
    ws3.sheet_view.showGridLines = False
    r3 = _title_block(ws3, f"AI 诊断建议 · {selected_name}", f"生成时间：{now_str}")

    ai_meta = {
        "风险总结": (_BLUE,   "📋"),
        "原因分析": (_ORANGE, "🔍"),
        "管理建议": (_GREEN,  "💡"),
    }
    ws3.column_dimensions["A"].width = 60

    if not ai:
        c = ws3.cell(row=r3, column=1,
                     value="暂无 AI 诊断结果，请在「项目详情分析」页面点击「生成 AI 诊断建议」后再下载报告。")
        c.font = _font(size=10, italic=True, color="888EA8")
    else:
        for title, content in ai.items():
            if not content.strip():
                continue
            bg_c, _ = ai_meta.get(title, (_BLUE, ""))
            r3 = _section_header(ws3, r3, title, col_span=1, bg=bg_c)
            for line in content.strip().splitlines():
                line = line.strip().lstrip("- ").strip()
                if not line:
                    continue
                c = ws3.cell(row=r3, column=1, value=line)
                c.font = _font(size=10)
                c.fill = _fill(_WHITE)
                c.border = _border()
                c.alignment = _align(h="left", wrap=True)
                ws3.row_dimensions[r3].height = 36
                r3 += 1
            r3 += 1

    ws3.freeze_panes = "A3"

    # ── 输出 bytes ───────────────────────────────────────────────
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.read()
