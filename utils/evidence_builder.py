"""
evidence_builder.py
───────────────────
统一证据链构建引擎

将四类分析结果统一为 EvidenceItem 列表：
  ① 变更记录（changes.csv）
  ② 验收记录（acceptance.csv）
  ③ 回款记录（payments.csv）
  ④ 进度排期（schedule.csv → ProgressHealth）
  ⑤ 质量缺陷（defects.csv → ProgressHealth）
  ⑥ 需求文档（ProjectDocSummary → DocAnalysis）
  ⑦ 历史案例（CaseMatch）

对外接口：
  build_evidence_chain(...) -> list[EvidenceItem]
  format_evidence_for_prompt(items, max_items=20) -> str
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional
import pandas as pd


# ══════════════════════════════════════════════════════════════════
#  风险等级常量
# ══════════════════════════════════════════════════════════════════

RISK_LEVEL_HIGH = "高"
RISK_LEVEL_MID  = "中"
RISK_LEVEL_LOW  = "低"

# 资源类型
RT_CHANGE   = "变更记录"
RT_ACCEPT   = "验收记录"
RT_PAYMENT  = "回款记录"
RT_SCHEDULE = "进度排期"
RT_DEFECT   = "质量缺陷"
RT_DOC      = "需求文档"
RT_COMM     = "沟通记录"
RT_CASE     = "历史案例"

# 风险类型
RISK_DELAY  = "延期风险"
RISK_CHANGE = "变更风险"
RISK_QUAL   = "质量风险"
RISK_ACCEPT = "验收风险"
RISK_PAY    = "回款风险"
RISK_REQ    = "需求风险"
RISK_CASE   = "案例参考"


# ══════════════════════════════════════════════════════════════════
#  数据结构
# ══════════════════════════════════════════════════════════════════

@dataclass
class EvidenceItem:
    project_id:    str
    resource_type: str   # RT_* 常量
    resource_name: str   # CSV 文件名 / 文档名 / 案例编号
    rule_name:     str   # 触发规则的描述
    content:       str   # 关键数据内容（原始数值或原文）
    risk_type:     str   # RISK_* 常量
    risk_level:    str   # "高" / "中" / "低"

    @property
    def severity(self) -> str:
        """兼容旧 severity 字段（high/medium/low）"""
        return {"高": "high", "中": "medium", "低": "low"}.get(self.risk_level, "low")

    @property
    def risk_explanation(self) -> str:
        """根据 risk_type + content 生成人类可读的风险解释"""
        _EXPLAIN = {
            RT_CHANGE:   f"需求频繁变更会压缩缓冲工期、增加测试回归成本，直接抬高延期与超成本风险。",
            RT_ACCEPT:   f"验收轮次多或存在争议项意味着交付质量与客户预期存在落差，签收延迟将影响回款节点。",
            RT_PAYMENT:  f"逾期或未付款项表明客户付款意愿或能力存在问题，需尽快跟进催款流程。",
            RT_SCHEDULE: f"里程碑延迟说明项目实际进度滞后于计划，需评估后续阶段资源是否充足。",
            RT_DEFECT:   f"高优先级缺陷集中意味着系统核心功能存在稳定性隐患，影响验收通过率。",
            RT_DOC:      f"需求文档存在模糊表述，在验收阶段可能引发争议，建议在立项阶段书面澄清。",
            RT_COMM:     f"沟通记录中发现风险信号，建议正式记录并与客户确认，留存书面证据。",
            RT_CASE:     f"历史案例表明同类项目曾出现类似问题，可借鉴其解决方案规避重蹈覆辙。",
        }
        return _EXPLAIN.get(self.resource_type, self.content)


# ══════════════════════════════════════════════════════════════════
#  各来源构建函数
# ══════════════════════════════════════════════════════════════════

def _from_changes(
    project_id: str,
    changes: Optional[pd.DataFrame],
) -> list[EvidenceItem]:
    items: list[EvidenceItem] = []
    if changes is None or "项目编号" not in changes.columns:
        return items
    pc = changes[changes["项目编号"] == project_id]
    if pc.empty:
        return items

    n = len(pc)
    days = float(pc["影响工期天数"].sum()) if "影响工期天数" in pc.columns else 0.0
    cost = float(pc["影响成本"].sum())    if "影响成本"   in pc.columns else 0.0
    lvl  = RISK_LEVEL_HIGH if n >= 5 else (RISK_LEVEL_MID if n >= 2 else RISK_LEVEL_LOW)

    items.append(EvidenceItem(
        project_id    = project_id,
        resource_type = RT_CHANGE,
        resource_name = "changes.csv",
        rule_name     = f"变更次数 {n} 次（≥5 高风险，≥2 中风险）",
        content       = f"变更 {n} 次，累计影响工期 {int(days)} 天，累计影响成本 ¥{cost:,.0f}",
        risk_type     = RISK_CHANGE,
        risk_level    = lvl,
    ))

    if "变更类型" in pc.columns:
        type_dist = pc["变更类型"].value_counts().to_dict()
        type_str  = "、".join(f"{k}×{v}" for k, v in type_dist.items())
        items.append(EvidenceItem(
            project_id    = project_id,
            resource_type = RT_CHANGE,
            resource_name = "changes.csv",
            rule_name     = "变更类型分布（多类型并发加剧范围蔓延风险）",
            content       = f"变更类型：{type_str}",
            risk_type     = RISK_CHANGE,
            risk_level    = RISK_LEVEL_MID,
        ))

    return items


def _from_acceptance(
    project_id: str,
    acceptance: Optional[pd.DataFrame],
) -> list[EvidenceItem]:
    items: list[EvidenceItem] = []
    if acceptance is None or "项目编号" not in acceptance.columns:
        return items
    pa = acceptance[acceptance["项目编号"] == project_id]
    if pa.empty:
        return items

    rounds   = len(pa)
    failed   = int(pa["验收结果"].apply(
        lambda x: str(x).lower() in {"failed", "未通过", "fail", "不通过"}
    ).sum()) if "验收结果" in pa.columns else 0
    disputed = int(pa["争议项数"].sum())    if "争议项数" in pa.columns else 0
    delay    = float(pa["延迟天数"].sum())  if "延迟天数" in pa.columns else 0.0
    lvl      = (RISK_LEVEL_HIGH if (failed > 1 or disputed > 4)
                else RISK_LEVEL_MID if (failed > 0 or disputed > 1)
                else RISK_LEVEL_LOW)

    items.append(EvidenceItem(
        project_id    = project_id,
        resource_type = RT_ACCEPT,
        resource_name = "acceptance.csv",
        rule_name     = "验收失败次数或争议项数超阈值",
        content       = (f"验收 {rounds} 轮，失败 {failed} 次，"
                         f"争议项 {disputed} 条，累计延迟 {int(delay)} 天"),
        risk_type     = RISK_ACCEPT,
        risk_level    = lvl,
    ))
    return items


def _from_payments(
    project_id: str,
    payments: Optional[pd.DataFrame],
) -> list[EvidenceItem]:
    items: list[EvidenceItem] = []
    if payments is None or "项目编号" not in payments.columns:
        return items
    pp = payments[payments["项目编号"] == project_id]
    if pp.empty:
        return items

    n        = len(pp)
    amount   = float(pp["金额"].sum())   if "金额"   in pp.columns else 0.0
    late_set = {"late", "逾期", "overdue"}
    unpaid_set = {"unpaid", "未付", "未支付"}
    paid_set   = {"paid",   "已付", "已支付"}
    if "付款状态" in pp.columns:
        statuses = pp["付款状态"].str.lower()
        late     = int(statuses.apply(lambda x: x in late_set).sum())
        unpaid   = int(statuses.apply(lambda x: x in unpaid_set).sum())
        paid     = int(statuses.apply(lambda x: x in paid_set).sum())
    else:
        late = unpaid = paid = 0

    lvl = (RISK_LEVEL_HIGH if (late >= 2 or unpaid >= 2)
           else RISK_LEVEL_MID if (late >= 1 or unpaid >= 1)
           else RISK_LEVEL_LOW)

    items.append(EvidenceItem(
        project_id    = project_id,
        resource_type = RT_PAYMENT,
        resource_name = "payments.csv",
        rule_name     = "逾期/未付款项超阈值",
        content       = (f"付款 {n} 笔（已付 {paid} / 逾期 {late} / 未付 {unpaid}），"
                         f"累计金额 ¥{amount:,.0f}"),
        risk_type     = RISK_PAY,
        risk_level    = lvl,
    ))
    return items


def _from_schedule(
    project_id: str,
    schedule: Optional[pd.DataFrame],
) -> list[EvidenceItem]:
    items: list[EvidenceItem] = []
    if schedule is None or "项目编号" not in schedule.columns:
        return items
    ps = schedule[schedule["项目编号"] == project_id]
    if ps.empty:
        return items

    total   = len(ps)
    delayed = 0
    if "计划日期" in ps.columns and "实际日期" in ps.columns:
        try:
            s2 = ps.copy()
            s2["_plan"] = pd.to_datetime(s2["计划日期"], errors="coerce")
            s2["_act"]  = pd.to_datetime(s2["实际日期"],  errors="coerce")
            delayed = int((s2["_act"] > s2["_plan"]).sum())
        except Exception:
            pass

    ratio = delayed / max(total, 1)
    lvl   = (RISK_LEVEL_HIGH if ratio >= 0.5
             else RISK_LEVEL_MID if ratio >= 0.2
             else RISK_LEVEL_LOW)
    health = max(0, int(100 - ratio * 100)) if ratio >= 0.5 else (
             int(100 - ratio * 60) if ratio >= 0.2 else 100)

    items.append(EvidenceItem(
        project_id    = project_id,
        resource_type = RT_SCHEDULE,
        resource_name = "schedule.csv",
        rule_name     = f"延迟里程碑占比 {ratio*100:.0f}%（≥50% 高风险，≥20% 中风险）",
        content       = (f"总里程碑 {total} 个，已延迟 {delayed} 个，"
                         f"进度健康分 {health}"),
        risk_type     = RISK_DELAY,
        risk_level    = lvl,
    ))
    return items


def _from_defects(
    project_id: str,
    defects: Optional[pd.DataFrame],
) -> list[EvidenceItem]:
    items: list[EvidenceItem] = []
    if defects is None or "项目编号" not in defects.columns:
        return items
    pd_ = defects[defects["项目编号"] == project_id]
    if pd_.empty:
        return items

    if "缺陷数量" in pd_.columns:
        total = int(pd_["缺陷数量"].sum())
    else:
        total = len(pd_)

    high_cnt = med_cnt = 0
    if "缺陷等级" in pd_.columns:
        gc = (pd_.groupby("缺陷等级")["缺陷数量"].sum()
              if "缺陷数量" in pd_.columns
              else pd_["缺陷等级"].value_counts())
        high_cnt = int(gc.get("高", gc.get("high", gc.get("H", 0))))
        med_cnt  = int(gc.get("中", gc.get("medium", gc.get("M", 0))))

    lvl = (RISK_LEVEL_HIGH if (total >= 20 or high_cnt >= 5)
           else RISK_LEVEL_MID if (total >= 8 or high_cnt >= 2)
           else RISK_LEVEL_LOW)

    items.append(EvidenceItem(
        project_id    = project_id,
        resource_type = RT_DEFECT,
        resource_name = "defects.csv",
        rule_name     = "缺陷总量或高优先级缺陷超阈值",
        content       = (f"缺陷总数 {total} 个，"
                         f"高优先级 {high_cnt} 个，中优先级 {med_cnt} 个"),
        risk_type     = RISK_QUAL,
        risk_level    = lvl,
    ))
    return items


def _from_doc_summary(
    project_id: str,
    doc_summary,           # Optional[ProjectDocSummary]
) -> list[EvidenceItem]:
    items: list[EvidenceItem] = []
    if doc_summary is None:
        return items

    _SEV = {"high": RISK_LEVEL_HIGH, "medium": RISK_LEVEL_MID, "low": RISK_LEVEL_LOW}

    # 每条模糊句子 → 一条证据
    for fz in doc_summary.all_fuzzy:
        sev = fz.get("severity", "medium")
        items.append(EvidenceItem(
            project_id    = project_id,
            resource_type = RT_DOC,
            resource_name = fz.get("source_file", "需求文档"),
            rule_name     = f"模糊需求：{'、'.join(fz['fuzzy_words'])}",
            content       = fz["sentence"][:120],
            risk_type     = RISK_REQ,
            risk_level    = _SEV.get(sev, RISK_LEVEL_MID),
        ))

    # 无验收标准 → 一条高风险证据
    if not doc_summary.all_acc_points:
        items.append(EvidenceItem(
            project_id    = project_id,
            resource_type = RT_DOC,
            resource_name = "需求文档（综合）",
            rule_name     = "无验收标准（验收争议高发根因）",
            content       = "未从文档中识别到任何验收点或验收条件",
            risk_type     = RISK_REQ,
            risk_level    = RISK_LEVEL_HIGH,
        ))

    # 文档风险因素 → 每条一条证据
    _rf_map = {"高风险": RISK_LEVEL_HIGH, "中风险": RISK_LEVEL_MID, "低风险": RISK_LEVEL_LOW}
    for rf in doc_summary.all_risk_factors:
        rf_lvl = (RISK_LEVEL_HIGH if "高风险" in rf
                  else RISK_LEVEL_MID if "中风险" in rf
                  else RISK_LEVEL_LOW)
        import re as _re
        cleaned = _re.sub(r"^(高|中|低)风险：", "", rf)
        items.append(EvidenceItem(
            project_id    = project_id,
            resource_type = RT_DOC,
            resource_name = "需求文档（综合）",
            rule_name     = "文档风险因素分析",
            content       = cleaned,
            risk_type     = RISK_REQ,
            risk_level    = rf_lvl,
        ))

    return items


def _from_similar_cases(
    project_id: str,
    similar_cases: list,   # list[CaseMatch]
) -> list[EvidenceItem]:
    items: list[EvidenceItem] = []
    if not similar_cases:
        return items
    for cm in similar_cases:
        lvl = (RISK_LEVEL_HIGH if cm.score >= 70
               else RISK_LEVEL_MID if cm.score >= 40
               else RISK_LEVEL_LOW)
        reasons_str = "；".join(cm.match_reasons)
        items.append(EvidenceItem(
            project_id    = project_id,
            resource_type = RT_CASE,
            resource_name = cm.case_id,
            rule_name     = f"相似度 {cm.score:.0f} 分（{cm.score_label}）：{reasons_str}",
            content       = (f"问题：{cm.problem[:80]}{'…' if len(cm.problem)>80 else ''}；"
                             f"根因：{cm.root_cause[:60]}{'…' if len(cm.root_cause)>60 else ''}；"
                             f"方案：{cm.solution[:80]}{'…' if len(cm.solution)>80 else ''}"),
            risk_type     = RISK_CASE,
            risk_level    = lvl,
        ))
    return items


# ══════════════════════════════════════════════════════════════════
#  主入口
# ══════════════════════════════════════════════════════════════════

def build_evidence_chain(
    project_id:    str,
    project_row,                           # pd.Series（原始 df 行）
    result_row=None,                       # pd.Series（风险评分行，可选）
    schedule:      Optional[pd.DataFrame] = None,
    changes:       Optional[pd.DataFrame] = None,
    defects:       Optional[pd.DataFrame] = None,
    acceptance:    Optional[pd.DataFrame] = None,
    payments:      Optional[pd.DataFrame] = None,
    doc_summary=None,                      # Optional[ProjectDocSummary]
    similar_cases: list = [],
) -> list[EvidenceItem]:
    """
    聚合所有来源，返回统一的 EvidenceItem 列表。
    列表按 risk_level（高→中→低）优先排序，同级按 resource_type 排序。
    """
    chain: list[EvidenceItem] = []

    chain.extend(_from_changes(project_id, changes))
    chain.extend(_from_acceptance(project_id, acceptance))
    chain.extend(_from_payments(project_id, payments))
    chain.extend(_from_schedule(project_id, schedule))
    chain.extend(_from_defects(project_id, defects))
    chain.extend(_from_doc_summary(project_id, doc_summary))
    chain.extend(_from_similar_cases(project_id, similar_cases))

    # 排序：高 > 中 > 低
    _order = {RISK_LEVEL_HIGH: 0, RISK_LEVEL_MID: 1, RISK_LEVEL_LOW: 2}
    chain.sort(key=lambda e: _order.get(e.risk_level, 3))
    return chain


# ══════════════════════════════════════════════════════════════════
#  格式化辅助：供 AI Prompt 使用
# ══════════════════════════════════════════════════════════════════

def format_evidence_for_prompt(
    items:     list[EvidenceItem],
    max_items: int = 20,
) -> str:
    """将证据链序列化为 AI 提示词段落"""
    if not items:
        return "（暂无结构化证据）"
    lines = []
    for ev in items[:max_items]:
        lines.append(
            f"[{ev.resource_type}/{ev.resource_name}] "
            f"风险类型：{ev.risk_type} | 等级：{ev.risk_level}\n"
            f"  规则：{ev.rule_name}\n"
            f"  内容：{ev.content}"
        )
    return "\n\n".join(lines)
