"""
progress_analyzer.py
─────────────────────
任务进展综合分析引擎

输入：5 张 CSV（schedule / changes / defects / acceptance / payments）+ 项目编号
输出：
  - ProgressHealth  单项目5维健康快照（用于项目详情页）
  - PortfolioStats  全局统计（用于经营驾驶舱）
  - ChangeAssessment 变更影响评估（用于项目详情页）
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional
import pandas as pd


# ══════════════════════════════════════════════════════════════════
#  辅助常量
# ══════════════════════════════════════════════════════════════════

# 逾期付款状态值
LATE_STATUSES  = {"late", "逾期", "overdue"}
# 未付款状态值
UNPAID_STATUSES = {"unpaid", "未付", "未支付"}
# 验收失败状态值
FAIL_STATUSES  = {"failed", "未通过", "fail", "不通过"}


# ══════════════════════════════════════════════════════════════════
#  单项目进度快照
# ══════════════════════════════════════════════════════════════════

@dataclass
class ProgressHealth:
    project_id: str

    # ── 进度健康度 ──────────────────────────────────────────────
    current_stage:     str  = "—"           # 当前最近里程碑阶段
    schedule_status:   str  = "—"           # 进行中 / 已完成 / 待开始 / 延迟
    delayed_milestones: int = 0             # 已延迟里程碑数
    total_milestones:   int = 0             # 总里程碑数
    schedule_health:   int  = 100           # 0-100 进度健康分

    # ── 变更频率 ────────────────────────────────────────────────
    recent_change_count:  int = 0           # 最近变更次数（全部）
    change_type_summary:  dict = field(default_factory=dict)   # {类型: 次数}
    total_impact_days:    float = 0.0       # 累计影响工期
    total_impact_cost:    float = 0.0       # 累计影响成本
    change_freq_level:    str = "低"        # 低 / 中 / 高

    # ── 质量压力 ────────────────────────────────────────────────
    recent_defect_count:  int = 0           # 最近缺陷数
    high_defect_count:    int = 0           # 高优先级缺陷数
    medium_defect_count:  int = 0           # 中优先级缺陷数
    quality_pressure:     str = "低"        # 低 / 中 / 高

    # ── 验收争议风险 ────────────────────────────────────────────
    acceptance_rounds:    int = 0           # 验收轮次
    acceptance_failed:    int = 0           # 未通过次数
    acceptance_disputes:  int = 0          # 累计争议项数
    acceptance_delay_days: float = 0.0     # 累计验收延迟
    acceptance_status:    str = "—"        # 通过 / 未通过 / 进行中 / 待验收
    acceptance_risk_level: str = "低"      # 低 / 中 / 高

    # ── 回款安全风险 ────────────────────────────────────────────
    payment_records:      int = 0           # 付款记录数
    paid_count:           int = 0           # 已付笔数
    late_count:           int = 0           # 逾期笔数
    unpaid_count:         int = 0           # 未付笔数
    total_amount:         float = 0.0       # 付款总金额
    payment_status:       str = "—"        # 良好 / 逾期 / 严重逾期
    payment_risk_level:   str = "低"        # 低 / 中 / 高


def build_progress_health(
    project_id: str,
    schedule:   Optional[pd.DataFrame],
    changes:    Optional[pd.DataFrame],
    defects:    Optional[pd.DataFrame],
    acceptance: Optional[pd.DataFrame],
    payments:   Optional[pd.DataFrame],
) -> ProgressHealth:
    """按项目编号关联5张表，计算单项目进度快照。"""
    h = ProgressHealth(project_id=project_id)

    def _proj(df: Optional[pd.DataFrame]) -> Optional[pd.DataFrame]:
        if df is None or "项目编号" not in df.columns:
            return None
        sub = df[df["项目编号"] == project_id]
        return sub if not sub.empty else None

    # ── 进度健康度 ──────────────────────────────────────────────
    s = _proj(schedule)
    if s is not None:
        h.total_milestones = len(s)
        # 最近阶段：取状态为"进行中"的，或最后一行
        ongoing = s[s["状态"].str.contains("进行中|进行", na=False)] if "状态" in s.columns else pd.DataFrame()
        if not ongoing.empty:
            h.current_stage   = str(ongoing.iloc[-1].get("里程碑", "—"))
            h.schedule_status = "进行中"
        else:
            completed = s[s["状态"].str.contains("完成|已完成", na=False)] if "状态" in s.columns else pd.DataFrame()
            if not completed.empty:
                h.current_stage   = str(completed.iloc[-1].get("里程碑", "—"))
                h.schedule_status = "已完成"
            else:
                h.current_stage   = str(s.iloc[0].get("里程碑", "—"))
                h.schedule_status = "待开始"

        # 延迟里程碑：实际日期 > 计划日期（且不为空）
        if "计划日期" in s.columns and "实际日期" in s.columns:
            try:
                s2 = s.copy()
                s2["计划日期_dt"]  = pd.to_datetime(s2["计划日期"],  errors="coerce")
                s2["实际日期_dt"]  = pd.to_datetime(s2["实际日期"],  errors="coerce")
                delayed = s2[s2["实际日期_dt"] > s2["计划日期_dt"]]
                h.delayed_milestones = len(delayed)
            except Exception:
                pass

        delay_ratio = h.delayed_milestones / max(h.total_milestones, 1)
        if delay_ratio >= 0.5:
            h.schedule_health = max(0, int(100 - delay_ratio * 100))
        elif delay_ratio >= 0.2:
            h.schedule_health = int(100 - delay_ratio * 60)
        else:
            h.schedule_health = 100

    # ── 变更频率 ────────────────────────────────────────────────
    c = _proj(changes)
    if c is not None:
        h.recent_change_count = len(c)
        if "变更类型" in c.columns:
            h.change_type_summary = c["变更类型"].value_counts().to_dict()
        if "影响工期天数" in c.columns:
            h.total_impact_days = float(c["影响工期天数"].sum())
        if "影响成本" in c.columns:
            h.total_impact_cost = float(c["影响成本"].sum())

        if h.recent_change_count >= 6:
            h.change_freq_level = "高"
        elif h.recent_change_count >= 3:
            h.change_freq_level = "中"
        else:
            h.change_freq_level = "低"

    # ── 质量压力 ────────────────────────────────────────────────
    d = _proj(defects)
    if d is not None:
        if "缺陷数量" in d.columns:
            h.recent_defect_count = int(d["缺陷数量"].sum())
        elif len(d) > 0:
            h.recent_defect_count = len(d)

        if "缺陷等级" in d.columns:
            grade_counts = d.groupby("缺陷等级")["缺陷数量"].sum() if "缺陷数量" in d.columns else d["缺陷等级"].value_counts()
            h.high_defect_count   = int(grade_counts.get("高", grade_counts.get("high", grade_counts.get("H", 0))))
            h.medium_defect_count = int(grade_counts.get("中", grade_counts.get("medium", grade_counts.get("M", 0))))

        if h.recent_defect_count >= 20 or h.high_defect_count >= 5:
            h.quality_pressure = "高"
        elif h.recent_defect_count >= 8 or h.high_defect_count >= 2:
            h.quality_pressure = "中"
        else:
            h.quality_pressure = "低"

    # ── 验收争议风险 ────────────────────────────────────────────
    a = _proj(acceptance)
    if a is not None:
        h.acceptance_rounds = len(a)
        if "验收结果" in a.columns:
            h.acceptance_failed = int(a["验收结果"].apply(lambda x: str(x).lower() in FAIL_STATUSES).sum())
            last_result = str(a.iloc[-1]["验收结果"]).lower()
            if last_result in FAIL_STATUSES:
                h.acceptance_status = "未通过"
            elif last_result in {"passed", "通过", "pass"}:
                h.acceptance_status = "已通过"
            else:
                h.acceptance_status = "进行中"
        if "争议项数" in a.columns:
            h.acceptance_disputes  = int(a["争议项数"].sum())
        if "延迟天数" in a.columns:
            h.acceptance_delay_days = float(a["延迟天数"].sum())

        if h.acceptance_failed > 1 or h.acceptance_disputes > 4:
            h.acceptance_risk_level = "高"
        elif h.acceptance_failed > 0 or h.acceptance_disputes > 1:
            h.acceptance_risk_level = "中"
        else:
            h.acceptance_risk_level = "低"
    else:
        h.acceptance_status = "待验收"

    # ── 回款安全风险 ────────────────────────────────────────────
    p = _proj(payments)
    if p is not None:
        h.payment_records = len(p)
        if "金额" in p.columns:
            h.total_amount = float(p["金额"].sum())
        if "付款状态" in p.columns:
            statuses = p["付款状态"].str.lower()
            h.paid_count   = int(statuses.apply(lambda x: x in {"paid", "已付", "已支付"}).sum())
            h.late_count   = int(statuses.apply(lambda x: x in LATE_STATUSES).sum())
            h.unpaid_count = int(statuses.apply(lambda x: x in UNPAID_STATUSES).sum())

        if h.late_count >= 2 or h.unpaid_count >= 2:
            h.payment_risk_level = "高"
            h.payment_status     = "严重逾期"
        elif h.late_count >= 1 or h.unpaid_count >= 1:
            h.payment_risk_level = "中"
            h.payment_status     = "存在逾期"
        else:
            h.payment_risk_level = "低"
            h.payment_status     = "良好"

    return h


# ══════════════════════════════════════════════════════════════════
#  变更影响评估
# ══════════════════════════════════════════════════════════════════

@dataclass
class ChangeAssessment:
    chg_count:          int
    impact_days_sum:    float
    impact_cost_sum:    float
    estimated_days:     float
    contract_amount:    float

    # 五项评估结果：(icon, title, level, text)
    assessments: list = field(default_factory=list)

    @property
    def delay_ratio(self) -> float:
        return self.impact_days_sum / max(self.estimated_days, 1)


def build_change_assessment(
    project_id:      str,
    changes:         Optional[pd.DataFrame],
    estimated_days:  float,
    contract_amount: float,
    has_new_req:     bool = False,
    has_modify:      bool = False,
) -> Optional[ChangeAssessment]:
    """根据变更记录生成变更影响评估，若无记录返回 None。"""
    if changes is None or "项目编号" not in changes.columns:
        return None
    proj_chg = changes[changes["项目编号"] == project_id]
    if proj_chg.empty:
        return None

    chg_count       = len(proj_chg)
    impact_days_sum = float(proj_chg["影响工期天数"].sum()) if "影响工期天数" in proj_chg.columns else 0.0
    impact_cost_sum = float(proj_chg["影响成本"].sum())    if "影响成本"     in proj_chg.columns else 0.0

    if "变更类型" in proj_chg.columns:
        has_new_req = (proj_chg["变更类型"] == "需求新增").any()
        has_modify  = (proj_chg["变更类型"] == "需求修改").any()

    ca = ChangeAssessment(
        chg_count=chg_count,
        impact_days_sum=impact_days_sum,
        impact_cost_sum=impact_cost_sum,
        estimated_days=estimated_days,
        contract_amount=contract_amount,
    )
    dr = ca.delay_ratio

    # ① 工期影响
    if dr >= 0.20:
        lv   = "high"
        text = f"累计影响工期 {int(impact_days_sum)} 天（占预估工期 {dr*100:.0f}%），工期压力严重，需重新排期。"
    elif dr >= 0.08:
        lv   = "medium"
        text = f"累计影响工期 {int(impact_days_sum)} 天（占预估工期 {dr*100:.0f}%），建议关注缓冲空间。"
    else:
        lv   = "low"
        text = f"累计影响工期 {int(impact_days_sum)} 天（占预估工期 {dr*100:.0f}%），工期影响较小。"
    ca.assessments.append(("📅", "工期影响", lv, text))

    # ② 工作量影响
    if chg_count >= 6 or impact_cost_sum >= 20000:
        lv   = "high"
        text = f"变更 {chg_count} 次，累计增加成本 ¥{impact_cost_sum:,.0f}，原始估算已严重偏离。"
    elif chg_count >= 3 or impact_cost_sum >= 8000:
        lv   = "medium"
        text = f"变更 {chg_count} 次，累计增加成本 ¥{impact_cost_sum:,.0f}，建议重新评估剩余投入。"
    else:
        lv   = "low"
        text = f"变更 {chg_count} 次，累计增加成本 ¥{impact_cost_sum:,.0f}，工作量影响在可控范围内。"
    ca.assessments.append(("💼", "工作量影响", lv, text))

    # ③ 测试影响
    if has_new_req and chg_count >= 3:
        lv   = "high"
        text = "存在需求新增类变更且变更次数较多，需全量回归测试，测试工期与资源需重新评估。"
    elif has_new_req or has_modify or chg_count >= 3:
        lv   = "medium"
        text = "变更涉及功能新增或修改，需对受影响模块进行回归测试，建议预留额外测试时间。"
    else:
        lv   = "low"
        text = "变更类型对测试覆盖影响较小，按原有测试计划执行即可。"
    ca.assessments.append(("🧪", "测试影响", lv, text))

    # ④ 是否建议重新报价
    cost_ratio = impact_cost_sum / max(contract_amount, 1)
    if impact_cost_sum >= 15000 or cost_ratio >= 0.10:
        lv   = "high"
        text = (f"变更累计成本 ¥{impact_cost_sum:,.0f}（占合同 {cost_ratio*100:.1f}%），"
                "已超过阈值（10% 或 ¥15,000），强烈建议启动补充报价。")
    else:
        lv   = "low"
        text = f"变更累计成本 ¥{impact_cost_sum:,.0f}（占合同 {cost_ratio*100:.1f}%），未超过重新报价阈值。"
    ca.assessments.append(("💲", "是否建议重新报价", lv, text))

    # ⑤ 是否建议发起变更单
    if chg_count >= 3 or impact_days_sum >= 5 or impact_cost_sum >= 5000:
        lv   = "medium"
        text = "变更次数、影响工期或成本已达条件，建议正式记录并要求客户签署变更确认单。"
    else:
        lv   = "low"
        text = "当前变更规模较小，可通过邮件确认留存记录。"
    ca.assessments.append(("📋", "是否建议发起变更单", lv, text))

    return ca


# ══════════════════════════════════════════════════════════════════
#  全局统计（经营驾驶舱）
# ══════════════════════════════════════════════════════════════════

@dataclass
class PortfolioStats:
    # 延期风险 Top5：list of {项目名称, 延期风险, 延期天数}
    delay_top5:        list = field(default_factory=list)
    # 回款风险 Top5：list of {项目名称, 回款风险, 逾期笔数}
    payment_top5:      list = field(default_factory=list)
    # 变更频次分布：{项目名称: 变更次数}
    change_freq:       dict = field(default_factory=dict)
    # 变更类型分布：{变更类型: 次数}
    change_type_dist:  dict = field(default_factory=dict)
    # 验收争议分布：{项目名称: 争议项数}
    dispute_dist:      dict = field(default_factory=dict)
    # 验收结果分布：{结果: 次数}
    acceptance_result_dist: dict = field(default_factory=dict)
    # 回款状态分布：{状态: 笔数}
    payment_status_dist:    dict = field(default_factory=dict)
    # 质量压力汇总：{项目编号: 总缺陷数}
    defect_summary:    dict = field(default_factory=dict)


def build_portfolio_stats(
    result:     pd.DataFrame,          # 含风险分的主表
    schedule:   Optional[pd.DataFrame],
    changes:    Optional[pd.DataFrame],
    defects:    Optional[pd.DataFrame],
    acceptance: Optional[pd.DataFrame],
    payments:   Optional[pd.DataFrame],
) -> PortfolioStats:
    """聚合全局统计数据，供经营驾驶舱使用。"""
    stats = PortfolioStats()

    # ── 延期风险 Top5 ────────────────────────────────────────────
    if "延期风险" in result.columns:
        top5 = result.nlargest(5, "延期风险")[["项目名称", "延期风险", "实际工期", "预估工期"]].copy()
        top5["延期天数"] = (top5["实际工期"] - top5["预估工期"]).clip(lower=0).astype(int)
        stats.delay_top5 = top5[["项目名称", "延期风险", "延期天数"]].to_dict("records")

    # ── 回款风险 Top5 ────────────────────────────────────────────
    if "回款风险" in result.columns:
        top5p = result.nlargest(5, "回款风险")[["项目名称", "项目编号", "回款风险"]].copy()
        # 附加逾期笔数
        if payments is not None and "项目编号" in payments.columns and "付款状态" in payments.columns:
            late_cnt = (
                payments[payments["付款状态"].str.lower().isin(LATE_STATUSES | UNPAID_STATUSES)]
                .groupby("项目编号")
                .size()
                .reset_index(name="逾期笔数")
            )
            top5p = top5p.merge(late_cnt, on="项目编号", how="left")
            top5p["逾期笔数"] = top5p["逾期笔数"].fillna(0).astype(int)
        else:
            top5p["逾期笔数"] = 0
        stats.payment_top5 = top5p[["项目名称", "回款风险", "逾期笔数"]].to_dict("records")

    # ── 变更频次分布 ─────────────────────────────────────────────
    if changes is not None and "项目编号" in changes.columns:
        freq = changes.groupby("项目编号").size().reset_index(name="变更次数")
        freq = freq.merge(result[["项目编号", "项目名称"]], on="项目编号", how="left")
        freq["项目名称"] = freq["项目名称"].fillna(freq["项目编号"])
        stats.change_freq = dict(zip(freq["项目名称"], freq["变更次数"]))

        if "变更类型" in changes.columns:
            stats.change_type_dist = changes["变更类型"].value_counts().to_dict()

    # ── 验收争议分布 ─────────────────────────────────────────────
    if acceptance is not None and "项目编号" in acceptance.columns:
        acc_m = acceptance.merge(result[["项目编号", "项目名称"]], on="项目编号", how="left")
        acc_m["项目名称"] = acc_m["项目名称"].fillna(acc_m["项目编号"])
        if "争议项数" in acceptance.columns:
            disp = acc_m.groupby("项目名称")["争议项数"].sum()
            stats.dispute_dist = disp.to_dict()
        if "验收结果" in acceptance.columns:
            stats.acceptance_result_dist = acceptance["验收结果"].value_counts().to_dict()

    # ── 回款状态分布 ─────────────────────────────────────────────
    if payments is not None and "付款状态" in payments.columns:
        stats.payment_status_dist = payments["付款状态"].value_counts().to_dict()

    # ── 质量压力（缺陷汇总） ──────────────────────────────────────
    if defects is not None and "项目编号" in defects.columns:
        if "缺陷数量" in defects.columns:
            dsum = defects.groupby("项目编号")["缺陷数量"].sum()
        else:
            dsum = defects.groupby("项目编号").size()
        # 附项目名称
        name_map = dict(zip(result["项目编号"], result["项目名称"]))
        stats.defect_summary = {name_map.get(k, k): int(v) for k, v in dsum.items()}

    return stats
