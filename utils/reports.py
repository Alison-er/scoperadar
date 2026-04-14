"""
utils/reports.py
生成三类报告的纯函数，返回 (markdown_text, filename)。
所有函数签名：
    build_clarification_report(selected_name, row, raw, evidence_list, ai_text) -> (str, str)
    build_operation_report(result, df, changes, acceptance, payments, ai_reason, ai_suggestion,
                           evidence_chain, schedule, defects, cases) -> (str, str)
    build_change_impact_report(selected_name, raw, proj_changes, assessment) -> (str, str)
"""
import datetime

_SEP_MD  = "\n\n---\n\n"
_NOW     = lambda: datetime.datetime.now().strftime("%Y-%m-%d %H:%M")


# ════════════════════════════════════════════════════════════════
# 1. 需求澄清确认单
# ════════════════════════════════════════════════════════════════

def build_clarification_report(
    selected_name: str,
    row,          # pd.Series  风险评分行
    raw,          # pd.Series  原始数据行
    evidence_list: list,   # 来自页面3的 evidence_list
    ai_text: str = "",     # 可选：AI 补充建议
) -> tuple[str, str]:
    now      = _NOW()
    margin   = float(raw.get("毛利率", 0))
    paid_pct = round(float(raw.get("回款比例", 0)) * 100, 1)

    doc_evidences  = [e for e in evidence_list if e.get("source", "").startswith("文档")]
    struct_evs     = [e for e in evidence_list if not e.get("source", "").startswith("文档")]

    confirm_items = []
    for e in doc_evidences:
        field = e.get("field", "").strip('"')
        confirm_items.append(f"- [ ] {field}")
    if not confirm_items:
        confirm_items = ["- [ ] （暂无文档证据，请手动补充待确认事项）"]

    struct_summary_lines = []
    for e in struct_evs:
        struct_summary_lines.append(
            f"| {e.get('source','')} | {e.get('rule','')} | {e.get('field','')} |"
        )

    md = f"""# 需求澄清确认单

> 生成时间：{now}

## 一、项目基本信息

| 字段 | 内容 |
|------|------|
| 项目名称 | {selected_name} |
| 客户类型 | {raw.get('客户类型','—')} |
| 合同金额 | ¥{float(raw.get('合同金额',0)):,.0f} |
| 项目阶段 | {raw.get('当前阶段','—')} |
| 项目经理 | {raw.get('项目经理','—')} |
| 预估工期 | {int(raw.get('预估工期',0))} 天 |
| 实际工期 | {int(raw.get('实际工期',0))} 天 |
| 毛利率 | {round(margin*100,1)}% |
| 回款比例 | {paid_pct}% |

## 二、需求清晰度评估

| 评估维度 | 当前状态 | 风险分 |
|----------|---------|--------|
| 需求清晰度 | 基于文档扫描评估 | {70} 分（默认）|
| 范围稳定度 | 变更次数 {int(raw.get('变更次数',0))} 次 | {int(row.get('变更风险',0))} 分 |
| 验收可控度 | 验收延迟 {int(raw.get('验收延迟天数',0))} 天 | {int(row.get('验收风险',0))} 分 |

## 三、模糊表述摘录

以下内容来自项目文档自动扫描，命中模糊关键词（待确认 / 后续补充 / 暂定 / 另行约定）：

"""
    if doc_evidences:
        for e in doc_evidences:
            md += f"> **来源**：{e.get('source','')}  \n"
            md += f"> **原文**：{e.get('field','')}  \n"
            md += f"> **说明**：{e.get('explanation','')}  \n\n"
    else:
        md += "_暂未发现文档证据，如有会议纪要/需求文档，请放入 `data/sample_docs/` 目录后重新生成。_\n\n"

    md += f"""## 四、结构化风险证据

| 来源 | 触发规则 | 关键数据 |
|------|---------|---------|
"""
    if struct_summary_lines:
        md += "\n".join(struct_summary_lines) + "\n"
    else:
        md += "| — | 暂无结构化证据 | — |\n"

    md += f"""
## 五、待确认事项清单

请客户/需求方在以下各项确认后签字：

{chr(10).join(confirm_items)}

- [ ] 验收标准已明确，无「另行约定」
- [ ] 合同范围已冻结，后续变更需走正式变更流程
- [ ] 付款节点已与合同条款对齐

## 六、AI 补充建议

"""
    if ai_text.strip():
        md += ai_text.strip() + "\n"
    else:
        md += "_（未生成 AI 建议，可在单项目分析页面生成后重新导出）_\n"

    md += f"""
## 七、确认签字

| 角色 | 姓名 | 签字 | 日期 |
|------|------|------|------|
| 项目经理 | {raw.get('项目经理','　　')} | | |
| 客户代表 | | | |
| 需求负责人 | | | |

> 本确认单由「项目风险雷达」系统自动生成，生成时间：{now}
"""

    filename = f"{selected_name}_需求澄清确认单_{datetime.datetime.now().strftime('%Y%m%d')}.md"
    return md, filename


# ════════════════════════════════════════════════════════════════
# 2. 项目经营诊断报告
# ════════════════════════════════════════════════════════════════

def build_operation_report(
    result,        # pd.DataFrame  含风险评分
    df,            # pd.DataFrame  原始数据
    changes=None,
    acceptance=None,
    payments=None,
    ai_reason: str = "",
    ai_suggestion: str = "",
    evidence_chain: list = None,   # list[EvidenceItem]，来自 build_evidence_chain
    schedule=None,
    defects=None,
    cases=None,
) -> tuple[str, str]:
    now   = _NOW()
    total = len(result)
    n_high = int((result["风险等级"] == "高风险").sum())
    n_mid  = int((result["风险等级"] == "中风险").sum())
    n_low  = int((result["风险等级"] == "低风险").sum())
    avg_score = round(float(result["总风险分"].mean()), 1)
    avg_mg    = round(float(result["毛利率"].mean()) * 100, 1) if "毛利率" in result.columns else "N/A"

    dim_avgs = {
        "延期风险": round(float(result["延期风险"].mean()), 1),
        "变更风险": round(float(result["变更风险"].mean()), 1),
        "质量风险": round(float(result["质量风险"].mean()), 1),
        "验收风险": round(float(result["验收风险"].mean()), 1),
        "回款风险": round(float(result["回款风险"].mean()), 1),
    }
    worst_dim = max(dim_avgs, key=dim_avgs.get)

    high_rows = result[result["风险等级"] == "高风险"].nlargest(10, "总风险分")

    # ── 各类证据摘录 ────────────────────────────────────────────
    ev = evidence_chain or []

    def _ev_section(items, max_n=5):
        if not items:
            return "_（无相关证据）_\n"
        lines = []
        for e in items[:max_n]:
            lines.append(f"- **[{e.resource_type}] {e.rule_name}**（{e.risk_level}风险）：{e.content}")
        return "\n".join(lines) + "\n"

    doc_ev_md  = _ev_section([e for e in ev if e.resource_type == "需求文档"])
    comm_ev_md = _ev_section([e for e in ev if e.resource_type == "沟通记录"])
    prog_ev_md = _ev_section([e for e in ev if e.resource_type in ("进度排期", "质量缺陷", "变更记录")])
    case_items = [e for e in ev if e.resource_type == "历史案例"]

    # ── 项目概况 ────────────────────────────────────────────────
    md = f"""# 项目经营诊断报告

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
| 最高风险维度 | {worst_dim}（均值 {dim_avgs[worst_dim]} 分）|

**高风险项目详情：**

"""
    if len(high_rows) > 0:
        md += "| 项目名称 | 总风险分 | 延期 | 变更 | 质量 | 验收 | 回款 | 毛利率 |\n"
        md += "|---------|---------|------|------|------|------|------|-------|\n"
        for _, r in high_rows.iterrows():
            mg = round(float(r.get("毛利率", 0)) * 100, 1) if "毛利率" in r.index else "—"
            md += (f"| {r['项目名称']} | **{r['总风险分']}** "
                   f"| {int(r['延期风险'])} | {int(r['变更风险'])} "
                   f"| {int(r['质量风险'])} | {int(r['验收风险'])} "
                   f"| {int(r['回款风险'])} | {mg}% |\n")
    else:
        md += "_当期无高风险项目，整体运营状态良好。_\n"

    # 风险维度均值
    md += f"\n**风险维度均值：**\n\n| 风险维度 | 均值（分）| 评级 |\n|---------|-----------|------|\n"
    for dim, val in dim_avgs.items():
        level_str = "🔴 高" if val >= 70 else ("🟡 中" if val >= 40 else "🟢 低")
        md += f"| {dim} | {val} | {level_str} |\n"

    # ── 二、需求文档风险 ─────────────────────────────────────────
    md += f"""
---

## 二、需求文档风险

**证据摘录：**

{doc_ev_md}
**AI 分析：**

{ai_reason if ai_reason.strip() else "_（未配置 AI 或无需求文档数据）_"}

"""

    # ── 三、沟通记录风险 ─────────────────────────────────────────
    md += f"""---

## 三、沟通记录风险

**证据摘录：**

{comm_ev_md}
_（沟通记录风险基于变更/验收行为间接推断）_

"""

    # ── 四、任务进展风险 ─────────────────────────────────────────
    md += f"""---

## 四、任务进展风险

**证据摘录：**

{prog_ev_md}"""

    # 变更统计
    if changes is not None and "项目编号" in changes.columns:
        total_chg = len(changes)
        total_impact_days = int(changes["影响工期天数"].sum()) if "影响工期天数" in changes.columns else 0
        total_impact_cost = float(changes["影响成本"].sum()) if "影响成本" in changes.columns else 0
        md += f"""
**变更统计：**

| 统计项 | 数值 |
|--------|------|
| 全项目变更总次数 | {total_chg} 次 |
| 累计影响工期 | {total_impact_days} 天 |
| 累计影响成本 | ¥{total_impact_cost:,.0f} |
"""
        if "变更类型" in changes.columns:
            type_dist = changes["变更类型"].value_counts()
            md += "\n**变更类型分布：**\n\n"
            for t, cnt in type_dist.items():
                md += f"- {t}：{cnt} 次\n"

    # 验收/回款异常
    acc_issues = 0
    pay_issues = 0
    if acceptance is not None and "验收结果" in acceptance.columns:
        acc_issues = int((acceptance["验收结果"] == "failed").sum())
    if payments is not None and "付款状态" in payments.columns:
        pay_issues = int((payments["付款状态"] == "late").sum())

    md += f"""
**验收与回款异常：**

| 类型 | 异常数量 |
|------|---------|
| 验收失败次数 | {acc_issues} 次 |
| 逾期付款笔数 | {pay_issues} 笔 |

"""

    # ── 五、相似案例参考 ─────────────────────────────────────────
    md += "---\n\n## 五、相似案例参考\n\n"
    if case_items:
        for ev_c in case_items:
            md += f"**{ev_c.resource_name}**（{ev_c.rule_name}）\n\n{ev_c.content}\n\n"
    else:
        md += "_（暂无相似历史案例证据，请在单项目分析页查看案例匹配结果）_\n\n"

    # ── 六、管理建议 ─────────────────────────────────────────────
    md += "---\n\n## 六、管理建议\n\n"
    if ai_suggestion.strip():
        md += ai_suggestion.strip() + "\n"
    else:
        md += "_（未生成 AI 建议）_\n"

    md += f"\n---\n> 本报告由「项目风险雷达」系统自动生成，生成时间：{now}\n"

    filename = f"项目经营诊断报告_{datetime.datetime.now().strftime('%Y%m%d')}.md"
    return md, filename


# ════════════════════════════════════════════════════════════════
# 3. 变更影响与管理建议报告
# ════════════════════════════════════════════════════════════════

def build_change_impact_report(
    selected_name: str,
    raw,                    # pd.Series 原始数据行
    proj_changes,           # pd.DataFrame 当前项目变更记录（可为 None）
    assessment: dict,       # p3_change_assessment session 值（可为 None）
    ai_text: str = "",
) -> tuple[str, str]:
    now = _NOW()

    est_days = float(raw.get("预估工期", 1))
    contract_amount = float(raw.get("合同金额", 1))

    SEV_ZH = {"high": "需关注", "medium": "建议处理", "low": "正常"}

    md = f"""# 变更影响与管理建议报告

> 项目名称：**{selected_name}**
> 生成时间：{now}

## 一、项目基本信息

| 字段 | 内容 |
|------|------|
| 项目名称 | {selected_name} |
| 客户类型 | {raw.get('客户类型','—')} |
| 合同金额 | ¥{contract_amount:,.0f} |
| 项目经理 | {raw.get('项目经理','—')} |
| 预估工期 | {int(est_days)} 天 |
| 实际工期 | {int(raw.get('实际工期',0))} 天 |
| 当前阶段 | {raw.get('当前阶段','—')} |

## 二、变更汇总

"""
    if assessment:
        chg_count       = assessment.get("chg_count", 0)
        impact_days_sum = assessment.get("impact_days_sum", 0)
        impact_cost_sum = assessment.get("impact_cost_sum", 0)
        delay_ratio     = impact_days_sum / max(est_days, 1)
        cost_ratio      = impact_cost_sum / max(contract_amount, 1) * 100

        md += f"""| 统计项 | 数值 |
|--------|------|
| 变更总次数 | {chg_count} 次 |
| 累计影响工期 | {int(impact_days_sum)} 天（占预估工期 {delay_ratio*100:.1f}%）|
| 累计影响成本 | ¥{impact_cost_sum:,.0f}（占合同金额 {cost_ratio:.1f}%）|

## 三、变更影响评估结论

| 评估维度 | 结论 | 说明 |
|---------|------|------|
"""
        assessments = assessment.get("assessments", [])
        for _, title, lv, text in assessments:
            lv_zh = SEV_ZH.get(lv, lv)
            md += f"| {title} | **{lv_zh}** | {text} |\n"
    else:
        md += "_当前项目无变更记录，或 changes.csv 未加载。_\n\n## 三、变更影响评估结论\n\n_无数据。_\n"

    md += "\n## 四、变更明细\n\n"
    if proj_changes is not None and not proj_changes.empty:
        cols = [c for c in ["变更日期", "变更类型", "影响工期天数", "影响成本", "变更说明"]
                if c in proj_changes.columns]
        header = " | ".join(cols)
        sep_row = " | ".join(["---"] * len(cols))
        md += f"| {header} |\n| {sep_row} |\n"
        for _, r in proj_changes[cols].iterrows():
            row_vals = " | ".join(str(r[c]) for c in cols)
            md += f"| {row_vals} |\n"
    else:
        md += "_无变更明细数据。_\n"

    md += "\n## 五、AI 管理建议\n\n"
    if ai_text.strip():
        md += ai_text.strip() + "\n"
    else:
        md += "_（未生成 AI 建议，可在单项目分析页面生成后重新导出）_\n"

    md += f"""
## 六、处理决策确认

| 事项 | 决策（请勾选） | 责任人 | 完成日期 |
|------|--------------|--------|---------|
| 是否发起正式变更单 | ☐ 是　☐ 否 | | |
| 是否启动补充报价 | ☐ 是　☐ 否 | | |
| 是否调整项目排期 | ☐ 是　☐ 否 | | |
| 是否增加测试资源 | ☐ 是　☐ 否 | | |

## 七、签字确认

| 角色 | 姓名 | 签字 | 日期 |
|------|------|------|------|
| 项目经理 | {raw.get('项目经理','　　')} | | |
| 技术负责人 | | | |
| 客户代表 | | | |

> 本报告由「项目风险雷达」系统自动生成，生成时间：{now}
"""

    filename = f"{selected_name}_变更影响与管理建议_{datetime.datetime.now().strftime('%Y%m%d')}.md"
    return md, filename
