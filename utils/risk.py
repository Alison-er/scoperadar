import datetime
import pandas as pd

# ── 风险颜色常量 ──────────────────────────────────────────────────
C_HIGH   = "#f04f5f"
C_MID    = "#f0962a"
C_LOW    = "#22b573"
C_ACCENT = "#4f6ef7"
COLOR_MAP = {"高风险": C_HIGH, "中风险": C_MID, "低风险": C_LOW}


def calc_risk(row):
    """计算单行的5维风险分 + 总风险分 + 风险等级"""
    if row["实际工期"] > row["预估工期"]:
        overrun_ratio = (row["实际工期"] - row["预估工期"]) / row["预估工期"]
        delay_risk = min(int(overrun_ratio / 0.1) * 20, 100)
    else:
        delay_risk = 0
    change_risk     = min(row["变更次数"] * 10, 100)
    quality_risk    = min(int(row["缺陷数量"] / 5) * 10, 100)
    acceptance_risk = min(int(row["验收延迟天数"] / 3) * 10, 100)
    payment_risk    = min((1 - row["回款比例"]) * 100, 100) if row["回款比例"] < 1 else 0
    total = (delay_risk + change_risk + quality_risk + acceptance_risk + payment_risk) / 5
    level = "高风险" if total >= 70 else ("中风险" if total >= 40 else "低风险")
    return pd.Series({
        "延期风险": delay_risk, "变更风险": change_risk, "质量风险": quality_risk,
        "验收风险": acceptance_risk, "回款风险": payment_risk,
        "总风险分": round(total, 1), "风险等级": level,
    })


def generate_insights(row, raw):
    """根据风险分生成规则化诊断说明，返回 list of (severity, title, detail)"""
    insights = []

    d = row["延期风险"]
    if d == 0:
        insights.append(("low", "延期风险低", "实际工期未超出预估工期，项目进度整体可控。"))
    elif d <= 40:
        over_days = int(raw["实际工期"] - raw["预估工期"])
        insights.append(("medium", "延期风险中等", f"实际工期超出预估 {over_days} 天，超出比例在可接受范围内，建议持续跟进进度。"))
    else:
        over_days = int(raw["实际工期"] - raw["预估工期"])
        pct = round((raw["实际工期"] - raw["预估工期"]) / raw["预估工期"] * 100, 1)
        insights.append(("high", "延期风险高", f"实际工期超出预估 {over_days} 天（超出 {pct}%），项目严重滞后，需立即评估原因并调整计划。"))

    count = int(raw["变更次数"])
    c = row["变更风险"]
    if c == 0:
        insights.append(("low", "变更风险低", "项目无需求变更记录，范围稳定，执行风险可控。"))
    elif c <= 40:
        insights.append(("medium", "变更风险中等", f"累计发生 {count} 次需求变更，可能对工期和成本产生一定影响，建议加强变更管控。"))
    else:
        insights.append(("high", "变更风险高", f"累计发生 {count} 次需求变更，频繁变更导致范围蔓延，建议冻结需求并重新评估交付边界。"))

    bugs = int(raw["缺陷数量"])
    q = row["质量风险"]
    if q == 0:
        insights.append(("low", "质量风险低", "缺陷数量极少，产品质量表现良好。"))
    elif q <= 40:
        insights.append(("medium", "质量风险中等", f"共记录 {bugs} 个缺陷，质量存在一定隐患，建议在验收前完成全量回归测试。"))
    else:
        insights.append(("high", "质量风险高", f"共记录 {bugs} 个缺陷，缺陷密度偏高，存在质量交付风险，建议暂缓验收并组织专项测试。"))

    delay_days = int(raw["验收延迟天数"])
    a = row["验收风险"]
    if a == 0:
        insights.append(("low", "验收风险低", "验收未出现延误，客户验收配合度良好。"))
    elif a <= 40:
        insights.append(("medium", "验收风险中等", f"验收延迟 {delay_days} 天，可能影响回款节奏，建议主动跟进客户验收进度。"))
    else:
        insights.append(("high", "验收风险高", f"验收已延迟 {delay_days} 天，严重影响项目关闭和资金回收，需升级沟通机制并明确验收时限。"))

    paid_pct = round(raw["回款比例"] * 100, 1)
    p = row["回款风险"]
    if p == 0:
        insights.append(("low", "回款风险低", f"回款比例达 {paid_pct}%，资金回收状况良好。"))
    elif p <= 40:
        insights.append(("medium", "回款风险中等", f"当前回款比例为 {paid_pct}%，仍有部分款项待收，建议按合同节点跟进付款计划。"))
    else:
        insights.append(("high", "回款风险高", f"当前回款比例仅 {paid_pct}%，资金回收风险较大，建议法务介入并启动催款流程。"))

    return insights


def build_report(selected_name, row, raw, insights, ai_sections):
    """生成文本格式的风险诊断报告"""
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    sep = "=" * 50
    lines = [
        sep, "  项目风险诊断报告", f"  生成时间：{now}", sep, "",
        "【一、基本信息】",
        f"  项目名称：{selected_name}",
        f"  客户类型：{raw['客户类型']}",
        f"  合同金额：¥{raw['合同金额']:,.0f}",
        f"  预估工期：{int(raw['预估工期'])} 天",
        f"  实际工期：{int(raw['实际工期'])} 天",
        f"  需求变更：{int(raw['变更次数'])} 次",
        f"  缺陷数量：{int(raw['缺陷数量'])} 个",
        f"  验收延迟：{int(raw['验收延迟天数'])} 天",
        f"  回款比例：{round(raw['回款比例'] * 100, 1)}%", "",
        "【二、风险评分】",
        f"  延期风险：{int(row['延期风险'])} 分",
        f"  变更风险：{int(row['变更风险'])} 分",
        f"  质量风险：{int(row['质量风险'])} 分",
        f"  验收风险：{int(row['验收风险'])} 分",
        f"  回款风险：{int(row['回款风险'])} 分",
        f"  综合总分：{row['总风险分']} 分  【{row['风险等级']}】", "",
        "【三、规则化诊断说明】",
    ]
    for _, title, detail in insights:
        lines.append(f"  · {title}：{detail}")
    lines += ["", "【四、AI 诊断建议】"]
    if ai_sections:
        for section_title, content in ai_sections.items():
            if content.strip():
                lines.append(f"  ▶ {section_title}")
                for l in content.strip().splitlines():
                    lines.append(f"    {l}")
                lines.append("")
    else:
        lines.append("  （本次未生成 AI 诊断建议，请点击「生成 AI 诊断建议」后再导出）")
    lines += ["", sep]
    return "\n".join(lines)
