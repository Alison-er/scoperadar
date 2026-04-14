"""
case_matcher.py
───────────────
历史案例相似度匹配引擎（纯规则 + 加权评分，不依赖向量数据库）

评分维度（满分 100）：
  - 客户行业一致          30 分
  - 风险等级一致          20 分
  - 发生阶段一致          20 分
  - 问题描述关键词重叠     30 分（关键词重叠率 × 30）

对外接口：
  find_similar_cases(project_row, cases_df, top_n=3) -> list[CaseMatch]
  classify_case_question(q) -> bool   （判断问题是否属于案例检索类）
"""

from __future__ import annotations
import re
from dataclasses import dataclass, field
from typing import Optional
import pandas as pd


# ══════════════════════════════════════════════════════════════════
#  评分权重
# ══════════════════════════════════════════════════════════════════

W_INDUSTRY  = 30   # 客户行业
W_RISK      = 20   # 风险等级
W_STAGE     = 20   # 发生阶段
W_KEYWORD   = 30   # 问题描述关键词

# 触发"案例检索"的关键词
CASE_QUERY_KW = [
    "类似项目", "类似问题", "类似案例", "历史案例", "过去哪些",
    "有没有", "有没有类似", "以前遇到", "之前遇到", "参考案例",
    "有过", "同类", "相似", "案例", "经验",
]

# 停用词（中文常见虚词，不参与关键词匹配）
STOP_WORDS = {
    "的", "了", "在", "是", "有", "和", "与", "或", "但", "也", "都",
    "不", "很", "就", "这", "那", "被", "把", "对", "到", "从", "中",
    "问题", "项目", "客户", "导致", "出现", "发生", "进行", "需要",
}

# 风险等级规范化映射
_RISK_NORM = {
    "高": "高", "高风险": "高", "high": "高",
    "中": "中", "中风险": "中", "medium": "中", "mid": "中",
    "低": "低", "低风险": "低", "low": "低",
}

# 阶段关键词：用于模糊匹配发生阶段
_STAGE_GROUPS = {
    "开发": ["开发", "编码", "实现", "implementation", "development"],
    "测试": ["测试", "test", "qa", "联调"],
    "验收": ["验收", "上线", "acceptance", "交付"],
    "需求": ["需求", "立项", "调研", "requirement"],
    "回款": ["回款", "付款", "结算", "payment", "收款"],
    "设计": ["设计", "design", "原型"],
}


def _normalize_risk(s: str) -> str:
    return _RISK_NORM.get(str(s).strip().lower(), str(s).strip())


def _normalize_stage(s: str) -> str:
    """将阶段文本规范到组名（找不到则原样返回）"""
    s_l = str(s).lower()
    for group, kws in _STAGE_GROUPS.items():
        if any(kw in s_l for kw in kws):
            return group
    return str(s).strip()


def _extract_keywords(text: str) -> set[str]:
    """从文本中提取有效词（2字以上，去除停用词）"""
    if not text or not str(text).strip():
        return set()
    tokens = re.findall(r"[\u4e00-\u9fff]{2,8}|[a-zA-Z]{3,}", str(text))
    return {t for t in tokens if t not in STOP_WORDS}


def _keyword_overlap(kw_a: set[str], kw_b: set[str]) -> float:
    """Jaccard 相似度：|A∩B| / |A∪B|"""
    if not kw_a or not kw_b:
        return 0.0
    inter = kw_a & kw_b
    union = kw_a | kw_b
    return len(inter) / len(union)


# ══════════════════════════════════════════════════════════════════
#  结果数据结构
# ══════════════════════════════════════════════════════════════════

@dataclass
class CaseMatch:
    case_id:         str
    project_id:      str
    industry:        str
    risk_level:      str
    stage:           str
    problem:         str
    root_cause:      str
    solution:        str
    category:        str
    score:           float              # 综合相似分（0-100）
    score_breakdown: dict = field(default_factory=dict)
    # {维度: 得分}  便于前端展示匹配原因

    @property
    def score_label(self) -> str:
        if self.score >= 70:
            return "高度相似"
        if self.score >= 40:
            return "部分相似"
        return "较低相关"

    @property
    def score_color(self) -> str:
        if self.score >= 70:
            return "#22b573"
        if self.score >= 40:
            return "#f0962a"
        return "#888ea8"

    @property
    def match_reasons(self) -> list[str]:
        """生成人类可读的匹配原因列表"""
        reasons = []
        bd = self.score_breakdown
        if bd.get("industry", 0) > 0:
            reasons.append(f"客户行业相同（{self.industry}）")
        if bd.get("risk", 0) > 0:
            reasons.append(f"风险等级一致（{self.risk_level}）")
        if bd.get("stage", 0) > 0:
            reasons.append(f"发生阶段吻合（{self.stage}）")
        if bd.get("keyword", 0) > 0:
            kw_score = bd["keyword"]
            reasons.append(f"问题描述关键词重叠（相似度 {kw_score/W_KEYWORD*100:.0f}%）")
        return reasons if reasons else ["综合相关性匹配"]


# ══════════════════════════════════════════════════════════════════
#  核心匹配函数
# ══════════════════════════════════════════════════════════════════

def score_case(project_row: pd.Series, case_row: pd.Series) -> tuple[float, dict]:
    """
    计算 project_row 与 case_row 的相似分。
    project_row 需包含：客户类型 / 当前阶段 / 客户风险等级 / 项目名称
    case_row    需包含：客户行业 / 发生阶段 / 风险等级 / 问题描述
    返回 (总分, 分项字典)
    """
    breakdown = {"industry": 0, "risk": 0, "stage": 0, "keyword": 0}

    # ① 客户行业
    proj_industry = str(project_row.get("客户类型", "")).strip()
    case_industry = str(case_row.get("客户行业", "")).strip()
    if proj_industry and case_industry and proj_industry == case_industry:
        breakdown["industry"] = W_INDUSTRY

    # ② 风险等级
    proj_risk = _normalize_risk(str(project_row.get("客户风险等级", "")))
    case_risk = _normalize_risk(str(case_row.get("风险等级", "")))
    if proj_risk and case_risk and proj_risk == case_risk:
        breakdown["risk"] = W_RISK

    # ③ 发生阶段（与当前阶段比较）
    proj_stage = _normalize_stage(str(project_row.get("当前阶段", "")))
    case_stage = _normalize_stage(str(case_row.get("发生阶段", "")))
    if proj_stage and case_stage and proj_stage == case_stage:
        breakdown["stage"] = W_STAGE

    # ④ 问题描述关键词
    # 从 项目名称 + 已知风险维度 组合一个"项目问题描述"
    proj_desc_parts = [
        str(project_row.get("项目名称", "")),
        str(project_row.get("当前阶段", "")),
        str(project_row.get("客户类型", "")),
    ]
    proj_kw = _extract_keywords(" ".join(proj_desc_parts))
    case_kw = _extract_keywords(str(case_row.get("问题描述", "")))
    overlap  = _keyword_overlap(proj_kw, case_kw)
    breakdown["keyword"] = round(overlap * W_KEYWORD, 1)

    total = sum(breakdown.values())
    return round(total, 1), breakdown


def find_similar_cases(
    project_row: pd.Series,
    cases_df:    pd.DataFrame,
    top_n:       int = 3,
    min_score:   float = 0.0,
) -> list[CaseMatch]:
    """
    对 cases_df 中每条记录评分，返回分数最高的 top_n 条。
    project_row: projects 主表某行（含客户类型、当前阶段等）
    """
    if cases_df is None or cases_df.empty:
        return []

    matches: list[CaseMatch] = []
    for _, case_row in cases_df.iterrows():
        sc, bd = score_case(project_row, case_row)
        if sc < min_score:
            continue
        matches.append(CaseMatch(
            case_id    = str(case_row.get("案例编号", "—")),
            project_id = str(case_row.get("项目编号", "—")),
            industry   = str(case_row.get("客户行业", "—")),
            risk_level = str(case_row.get("风险等级", "—")),
            stage      = str(case_row.get("发生阶段", "—")),
            problem    = str(case_row.get("问题描述", "—")),
            root_cause = str(case_row.get("根因分析", "—")),
            solution   = str(case_row.get("解决方案", "—")),
            category   = str(case_row.get("经验分类", "—")),
            score      = sc,
            score_breakdown = bd,
        ))

    matches.sort(key=lambda m: m.score, reverse=True)
    return matches[:top_n]


# ══════════════════════════════════════════════════════════════════
#  问题分类：判断是否为案例检索类问题
# ══════════════════════════════════════════════════════════════════

def classify_case_question(question: str) -> bool:
    """如果问题匹配案例检索关键词，返回 True"""
    q = question.strip()
    return any(kw in q for kw in CASE_QUERY_KW)


# ══════════════════════════════════════════════════════════════════
#  格式化辅助：生成供 AI 使用的案例上下文文本
# ══════════════════════════════════════════════════════════════════

def format_cases_for_prompt(matches: list[CaseMatch]) -> str:
    """将相似案例格式化为 AI 提示词中的上下文段落"""
    if not matches:
        return "（暂无相似历史案例）"
    lines = []
    for i, m in enumerate(matches, 1):
        lines.append(
            f"案例{i}（{m.case_id}，相似度 {m.score:.0f} 分）：\n"
            f"  行业：{m.industry} · 阶段：{m.stage} · 风险：{m.risk_level}\n"
            f"  问题：{m.problem}\n"
            f"  根因：{m.root_cause}\n"
            f"  方案：{m.solution}"
        )
    return "\n\n".join(lines)
