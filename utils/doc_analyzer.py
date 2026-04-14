"""
doc_analyzer.py
───────────────
需求文档综合分析引擎（纯规则 + 正则，不依赖向量数据库）

功能：
  1. 从文本中抽取功能点、验收点、时间/工期、金额
  2. 识别模糊需求句子（6 类模糊词）
  3. 生成结构化结果 DocAnalysis（可序列化为 dict / 存 SQLite）
  4. 提供 analyze_project_docs() 聚合同一项目多份文档的结果
"""

import re
import sqlite3
import os
from dataclasses import dataclass, field, asdict
from typing import Optional

# ── 路径 ──────────────────────────────────────────────────────────
ROOT_DIR = os.path.dirname(os.path.dirname(__file__))
DB_PATH  = os.path.join(ROOT_DIR, "db", "scoperadar.db")


# ══════════════════════════════════════════════════════════════════
#  规则常量
# ══════════════════════════════════════════════════════════════════

# 模糊词列表（可扩展）
FUZZY_WORDS = [
    "待确认", "后续补充", "暂定", "另行约定",
    "视情况而定", "口头沟通为准",
]

# 功能点触发词（行内含这些关键词 → 视为功能描述）
FUNC_TRIGGERS = [
    r"支持", r"实现", r"提供", r"完成", r"开发", r"功能",
    r"模块", r"系统", r"接口", r"页面", r"管理", r"配置",
    r"导入", r"导出", r"查询", r"展示", r"统计", r"报表",
    r"审批", r"通知", r"权限", r"登录", r"上传", r"下载",
]
FUNC_PATTERN = re.compile("|".join(FUNC_TRIGGERS))

# 验收点触发词
ACC_TRIGGERS = [
    r"验收", r"交付", r"上线", r"通过", r"满足", r"达到",
    r"符合", r"确认", r"签字", r"标准", r"测试通过",
]
ACC_PATTERN = re.compile("|".join(ACC_TRIGGERS))

# 时间/工期抽取
TIME_PATTERN = re.compile(
    r"(\d{4}[-年/]\d{1,2}[-月/]\d{1,2}日?)"           # 日期 2025-11-01
    r"|(\d+)\s*(?:个)?(?:工作)?日"                     # N 日 / N 工作日
    r"|(\d+)\s*(?:个)?(?:工作)?天"                     # N 天 / N 工作天
    r"|(\d+)\s*(?:个)?月"                              # N 个月
    r"|(\d+)\s*周"                                     # N 周
    r"|(第[一二三四五六七八九十\d]+(?:阶段|期|里程碑))"  # 第X阶段
)

# 金额抽取
MONEY_PATTERN = re.compile(
    r"(?:¥|￥|人民币|RMB)?\s*(\d[\d,，]*(?:\.\d+)?)\s*(?:元|万元|万|千元|千|百元)"
    r"|(\d[\d,，]*(?:\.\d+)?)\s*(?:元|万元|万|千元|千|百元)"
)

# 章节分隔符（遇到则重新判断上下文）
SECTION_PATTERN = re.compile(r"^[\d一二三四五六七八九十]+[\.、。\s]")

# 最短有效句子长度（字符数）
MIN_SENTENCE_LEN = 6


# ══════════════════════════════════════════════════════════════════
#  数据结构
# ══════════════════════════════════════════════════════════════════

@dataclass
class DocAnalysis:
    project_id:    str
    source_file:   str
    doc_type:      str                    # 需求文档 / 沟通记录
    full_text:     str                    # 原始全文

    # 抽取结果
    func_points:   list[str] = field(default_factory=list)   # 功能点
    acc_points:    list[str] = field(default_factory=list)   # 验收点
    time_mentions: list[str] = field(default_factory=list)   # 时间/工期
    money_mentions:list[str] = field(default_factory=list)   # 金额

    # 模糊需求
    fuzzy_sentences: list[dict] = field(default_factory=list)
    # 每条: {"sentence": str, "fuzzy_words": list[str], "severity": str}

    # 风险因素汇总
    risk_factors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        d = asdict(self)
        # 列表字段转为换行分隔字符串，方便存 SQLite
        for k in ("func_points", "acc_points", "time_mentions", "money_mentions", "risk_factors"):
            d[k] = "\n".join(d[k])
        import json
        d["fuzzy_sentences"] = json.dumps(d["fuzzy_sentences"], ensure_ascii=False)
        return d


# ══════════════════════════════════════════════════════════════════
#  核心分析函数
# ══════════════════════════════════════════════════════════════════

def _split_sentences(text: str) -> list[str]:
    """将文本拆分为句子列表（按换行 / 句号 / 分号）"""
    # 先按换行拆，再按句末标点拆
    lines = re.split(r"\n+", text)
    sentences = []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        parts = re.split(r"[。；;！!？?]", line)
        for p in parts:
            p = p.strip()
            if len(p) >= MIN_SENTENCE_LEN:
                sentences.append(p)
    return sentences


def _normalize_money(raw: str) -> str:
    """规范化金额字符串"""
    raw = raw.replace("，", "").replace(",", "")
    return raw


def analyze_text(text: str, project_id: str,
                 source_file: str, doc_type: str) -> DocAnalysis:
    """
    对单份文档文本执行全量规则分析，返回 DocAnalysis。
    """
    result = DocAnalysis(
        project_id=project_id,
        source_file=source_file,
        doc_type=doc_type,
        full_text=text,
    )

    sentences = _split_sentences(text)

    seen_func = set()
    seen_acc  = set()

    for sent in sentences:
        # ── 模糊词检测 ───────────────────────────────────────────
        hits = [w for w in FUZZY_WORDS if w in sent]
        if hits:
            severity = "high" if len(hits) >= 2 else "medium"
            result.fuzzy_sentences.append({
                "sentence":    sent,
                "fuzzy_words": hits,
                "severity":    severity,
            })

        # ── 功能点 ───────────────────────────────────────────────
        if FUNC_PATTERN.search(sent):
            key = sent[:40]   # 去重用
            if key not in seen_func and len(sent) <= 120:
                seen_func.add(key)
                result.func_points.append(sent)

        # ── 验收点 ───────────────────────────────────────────────
        if ACC_PATTERN.search(sent):
            key = sent[:40]
            if key not in seen_acc and len(sent) <= 120:
                seen_acc.add(key)
                result.acc_points.append(sent)

    # ── 时间/工期 ────────────────────────────────────────────────
    for m in TIME_PATTERN.finditer(text):
        val = m.group(0).strip()
        if val and val not in result.time_mentions:
            result.time_mentions.append(val)

    # ── 金额 ─────────────────────────────────────────────────────
    for m in MONEY_PATTERN.finditer(text):
        val = _normalize_money(m.group(0).strip())
        if val and val not in result.money_mentions:
            result.money_mentions.append(val)

    # ── 风险因素 ─────────────────────────────────────────────────
    result.risk_factors = _build_risk_factors(result)

    return result


def _build_risk_factors(r: DocAnalysis) -> list[str]:
    """根据分析结果生成风险因素描述列表"""
    factors = []
    n_fuzzy = len(r.fuzzy_sentences)
    if n_fuzzy >= 5:
        factors.append(f"高风险：文档存在 {n_fuzzy} 处模糊表述，需求不确定性极高")
    elif n_fuzzy >= 2:
        factors.append(f"中风险：文档存在 {n_fuzzy} 处模糊表述，建议书面澄清")
    elif n_fuzzy == 1:
        factors.append(f"低风险：文档存在 1 处模糊表述，建议确认")

    if len(r.func_points) == 0:
        factors.append("中风险：未识别到明确功能点，需求描述可能过于抽象")
    elif len(r.func_points) >= 15:
        factors.append(f"中风险：识别到 {len(r.func_points)} 个功能点，范围较大，需评估工期")

    if len(r.acc_points) == 0:
        factors.append("高风险：未识别到验收标准，验收争议风险高")

    if not r.time_mentions:
        factors.append("中风险：未找到明确时间/工期约定")

    if not r.money_mentions:
        factors.append("低风险：文档中未提及金额，请核实合同价款")

    # 含"另行约定"且无验收标准
    has_acc_later = any(
        "另行约定" in fs["sentence"] and ACC_PATTERN.search(fs["sentence"])
        for fs in r.fuzzy_sentences
    )
    if has_acc_later:
        factors.append("高风险：验收标准「另行约定」，存在签收纠纷隐患")

    if not factors:
        factors.append("低风险：文档结构清晰，未发现明显需求风险")

    return factors


# ══════════════════════════════════════════════════════════════════
#  项目级聚合：合并同一项目的多份文档
# ══════════════════════════════════════════════════════════════════

def analyze_project_docs(project_id: str) -> Optional["ProjectDocSummary"]:
    """
    从 SQLite 读取该项目所有需求文档，逐一分析后聚合。
    返回 ProjectDocSummary，若无文档则返回 None。
    """
    from utils.data_loader import _get_conn as _dl_conn, load_doc_content

    conn  = _dl_conn()
    cur   = conn.cursor()
    cur.execute(
        "SELECT id, filename, doc_type, content FROM doc_requirements WHERE project_id=?",
        (project_id,)
    )
    rows = cur.fetchall()
    conn.close()

    if not rows:
        return None

    analyses: list[DocAnalysis] = []
    for doc_id, filename, doc_type, content in rows:
        if not content or not content.strip():
            continue
        a = analyze_text(content, project_id, filename, doc_type or "需求文档")
        analyses.append(a)

    if not analyses:
        return None

    return ProjectDocSummary(project_id=project_id, analyses=analyses)


@dataclass
class ProjectDocSummary:
    project_id: str
    analyses:   list[DocAnalysis]

    # ── 聚合属性 ─────────────────────────────────────────────────

    @property
    def all_fuzzy(self) -> list[dict]:
        """所有模糊句子（附来源文件名）"""
        out = []
        for a in self.analyses:
            for fs in a.fuzzy_sentences:
                out.append({**fs, "source_file": a.source_file})
        return out

    @property
    def all_func_points(self) -> list[tuple[str, str]]:
        """(功能点文本, 来源文件) 列表，去重"""
        seen = set()
        out  = []
        for a in self.analyses:
            for fp in a.func_points:
                k = fp[:30]
                if k not in seen:
                    seen.add(k)
                    out.append((fp, a.source_file))
        return out

    @property
    def all_acc_points(self) -> list[tuple[str, str]]:
        """(验收点文本, 来源文件) 列表，去重"""
        seen = set()
        out  = []
        for a in self.analyses:
            for ap in a.acc_points:
                k = ap[:30]
                if k not in seen:
                    seen.add(k)
                    out.append((ap, a.source_file))
        return out

    @property
    def all_time_mentions(self) -> list[str]:
        seen = set()
        out  = []
        for a in self.analyses:
            for t in a.time_mentions:
                if t not in seen:
                    seen.add(t)
                    out.append(t)
        return out

    @property
    def all_money_mentions(self) -> list[str]:
        seen = set()
        out  = []
        for a in self.analyses:
            for m in a.money_mentions:
                if m not in seen:
                    seen.add(m)
                    out.append(m)
        return out

    @property
    def all_risk_factors(self) -> list[str]:
        """所有风险因素（去重）"""
        seen = set()
        out  = []
        for a in self.analyses:
            for rf in a.risk_factors:
                if rf not in seen:
                    seen.add(rf)
                    out.append(rf)
        return out

    @property
    def fuzzy_count(self) -> int:
        return len(self.all_fuzzy)

    @property
    def clarity_score(self) -> int:
        """
        需求清晰度评分（0-100）：
          基准 100 分，每个模糊句子 -8，无验收点 -20，无功能点 -15
        """
        score = 100
        score -= min(self.fuzzy_count * 8, 50)
        if not self.all_acc_points:
            score -= 20
        if not self.all_func_points:
            score -= 15
        return max(0, score)

    @property
    def doc_count(self) -> int:
        return len(self.analyses)
