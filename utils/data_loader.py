"""
data_loader.py
──────────────
统一数据加载模块：
  - 四类文件接入（需求文档 / 沟通记录 / 任务进展 CSV / 历史案例 CSV）
  - 所有数据均与项目编号关联
  - 文本内容存入 SQLite（db/scoperadar.db）
  - 若未上传文件，自动回退到 data/ 目录中的样本文件
"""

import os
import sqlite3
import io
import hashlib
from datetime import datetime
from typing import Optional

import pandas as pd
import streamlit as st

# ── 路径常量 ───────────────────────────────────────────────────────
ROOT_DIR    = os.path.dirname(os.path.dirname(__file__))
DATA_DIR    = os.path.join(ROOT_DIR, "data")
DOCS_DIR    = os.path.join(DATA_DIR, "sample_docs")
DB_PATH     = os.path.join(ROOT_DIR, "db", "scoperadar.db")


# ══════════════════════════════════════════════════════════════════
#  SQLite 初始化
# ══════════════════════════════════════════════════════════════════

def _get_conn() -> sqlite3.Connection:
    """返回 SQLite 连接（check_same_thread=False 供 Streamlit 使用）"""
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    return conn


def init_db():
    """建表（若不存在）"""
    conn = _get_conn()
    cur  = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS app_meta (
            meta_key   TEXT PRIMARY KEY,
            meta_value TEXT,
            updated_at TEXT DEFAULT (datetime('now','localtime'))
        )
    """)
    # 需求文档
    cur.execute("""
        CREATE TABLE IF NOT EXISTS doc_requirements (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id TEXT    NOT NULL,
            filename   TEXT    NOT NULL,
            file_hash  TEXT,
            doc_type   TEXT    DEFAULT '需求文档',
            content    TEXT,
            created_at TEXT    DEFAULT (datetime('now','localtime'))
        )
    """)
    # 沟通记录
    cur.execute("""
        CREATE TABLE IF NOT EXISTS doc_communications (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id TEXT    NOT NULL,
            filename   TEXT    NOT NULL,
            file_hash  TEXT,
            doc_type   TEXT    DEFAULT '沟通记录',
            content    TEXT,
            created_at TEXT    DEFAULT (datetime('now','localtime'))
        )
    """)
    conn.commit()
    conn.close()


# ══════════════════════════════════════════════════════════════════
#  文本提取工具
# ══════════════════════════════════════════════════════════════════

def _file_hash(data: bytes) -> str:
    return hashlib.md5(data).hexdigest()


def extract_text(filename: str, data: bytes) -> str:
    """
    根据文件扩展名提取纯文本。
    支持：.txt .md .pdf .docx
    """
    ext = os.path.splitext(filename)[-1].lower()
    if ext in (".txt", ".md"):
        for enc in ("utf-8", "gbk", "utf-16"):
            try:
                return data.decode(enc)
            except Exception:
                continue
        return data.decode("utf-8", errors="replace")

    if ext == ".pdf":
        try:
            import fitz  # PyMuPDF
            doc  = fitz.open(stream=data, filetype="pdf")
            text = "\n".join(page.get_text() for page in doc)
            doc.close()
            return text
        except ImportError:
            return "[PDF 解析需要安装 PyMuPDF: pip install pymupdf]"
        except Exception as e:
            return f"[PDF 解析失败: {e}]"

    if ext == ".docx":
        try:
            from docx import Document
            doc   = Document(io.BytesIO(data))
            paras = [p.text for p in doc.paragraphs if p.text.strip()]
            return "\n".join(paras)
        except ImportError:
            return "[DOCX 解析需要安装 python-docx: pip install python-docx]"
        except Exception as e:
            return f"[DOCX 解析失败: {e}]"

    return f"[不支持的文件格式: {ext}]"


# ══════════════════════════════════════════════════════════════════
#  文档存储到 SQLite
# ══════════════════════════════════════════════════════════════════

def upsert_doc(table: str, project_id: str, filename: str,
               data: bytes, doc_type: str) -> int:
    """
    将文档写入 SQLite。
    若同一 project_id + filename 已存在且 hash 未变，则跳过。
    返回实际插入行数（0 = 跳过，1 = 新增）。
    """
    conn  = _get_conn()
    cur   = conn.cursor()
    fhash = _file_hash(data)
    text  = extract_text(filename, data)

    cur.execute(
        f"SELECT id, file_hash FROM {table} WHERE project_id=? AND filename=?",
        (project_id, filename)
    )
    row = cur.fetchone()
    if row:
        if row[1] == fhash:          # 内容未变，跳过
            conn.close()
            return 0
        cur.execute(
            f"UPDATE {table} SET file_hash=?, content=?, created_at=? WHERE id=?",
            (fhash, text, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), row[0])
        )
    else:
        cur.execute(
            f"INSERT INTO {table}(project_id, filename, file_hash, doc_type, content) "
            f"VALUES(?,?,?,?,?)",
            (project_id, filename, fhash, doc_type, text)
        )
    conn.commit()
    conn.close()
    return 1


def load_docs(table: str, project_id: Optional[str] = None) -> pd.DataFrame:
    """从 SQLite 读取文档记录，返回 DataFrame（不含 content 列）"""
    conn  = _get_conn()
    query = f"SELECT id, project_id, filename, doc_type, created_at FROM {table}"
    params: tuple = ()
    if project_id:
        query  += " WHERE project_id=?"
        params  = (project_id,)
    df = pd.read_sql_query(query, conn, params=params)
    conn.close()
    return df


def load_doc_content(table: str, doc_id: int) -> str:
    """根据 id 读取单篇文档内容"""
    conn = _get_conn()
    cur  = conn.cursor()
    cur.execute(f"SELECT content FROM {table} WHERE id=?", (doc_id,))
    row = cur.fetchone()
    conn.close()
    return row[0] if row else ""


def delete_doc(table: str, doc_id: int):
    conn = _get_conn()
    conn.execute(f"DELETE FROM {table} WHERE id=?", (doc_id,))
    conn.commit()
    conn.close()


# ══════════════════════════════════════════════════════════════════
#  样本文档自动加载
# ══════════════════════════════════════════════════════════════════

SAMPLE_DOC_MAP = {
    # filename → (table, project_id, doc_type)
    "项目A_需求文档.txt": ("doc_requirements",    "P001", "需求文档"),
    "项目A_会议纪要.txt": ("doc_communications",  "P001", "沟通记录"),
    "项目A_聊天记录.txt": ("doc_communications",  "P001", "沟通记录"),
}


def _get_meta_value(cur: sqlite3.Cursor, key: str) -> Optional[str]:
    cur.execute("SELECT meta_value FROM app_meta WHERE meta_key=?", (key,))
    row = cur.fetchone()
    return row[0] if row else None


def _set_meta_value(cur: sqlite3.Cursor, key: str, value: str):
    cur.execute(
        """
        INSERT INTO app_meta(meta_key, meta_value, updated_at)
        VALUES(?, ?, datetime('now','localtime'))
        ON CONFLICT(meta_key) DO UPDATE SET
            meta_value=excluded.meta_value,
            updated_at=excluded.updated_at
        """,
        (key, value),
    )


def load_sample_docs():
    """将 data/sample_docs/ 中的样本文件写入 SQLite（仅在数据库首次为空时初始化一次）"""
    if not os.path.isdir(DOCS_DIR):
        return
    conn = _get_conn()
    cur = conn.cursor()

    init_key = "sample_docs_initialized"
    if _get_meta_value(cur, init_key) == "1":
        conn.close()
        return

    cur.execute("SELECT COUNT(1) FROM doc_requirements")
    req_count = cur.fetchone()[0]
    cur.execute("SELECT COUNT(1) FROM doc_communications")
    comm_count = cur.fetchone()[0]

    # 只在数据库首次为空时导入样本；若已有文档数据，则视为已初始化完成。
    if (req_count + comm_count) > 0:
        _set_meta_value(cur, init_key, "1")
        conn.commit()
        conn.close()
        return

    conn.close()
    for fname, (table, proj_id, dtype) in SAMPLE_DOC_MAP.items():
        fpath = os.path.join(DOCS_DIR, fname)
        if not os.path.exists(fpath):
            continue
        with open(fpath, "rb") as f:
            data = f.read()
        if data:
            upsert_doc(table, proj_id, fname, data, dtype)

    conn = _get_conn()
    cur = conn.cursor()
    _set_meta_value(cur, init_key, "1")
    conn.commit()
    conn.close()


# ══════════════════════════════════════════════════════════════════
#  任务进展 CSV 加载（schedule / changes / defects / acceptance / payments）
# ══════════════════════════════════════════════════════════════════

PROGRESS_CSV_META = {
    "schedule": {
        "label":      "排期计划",
        "file":       "schedule.csv",
        "icon":       "📅",
        "color":      "#4f6ef7",
        "key_fields": ["项目编号", "里程碑", "计划日期", "状态"],
    },
    "changes": {
        "label":      "变更记录",
        "file":       "changes.csv",
        "icon":       "🔄",
        "color":      "#f0962a",
        "key_fields": ["项目编号", "变更日期", "变更类型", "影响工期天数"],
    },
    "defects": {
        "label":      "缺陷记录",
        "file":       "defects.csv",
        "icon":       "🐛",
        "color":      "#f04f5f",
        "key_fields": ["项目编号", "缺陷等级", "缺陷数量", "发现日期"],
    },
    "acceptance": {
        "label":      "验收记录",
        "file":       "acceptance.csv",
        "icon":       "✅",
        "color":      "#22b573",
        "key_fields": ["项目编号", "验收轮次", "延迟天数", "验收结果"],
    },
    "payments": {
        "label":      "回款记录",
        "file":       "payments.csv",
        "icon":       "💰",
        "color":      "#a78bfa",
        "key_fields": ["项目编号", "应付日期", "金额", "付款状态"],
    },
}

CASES_CSV_META = {
    "label":      "历史案例",
    "file":       "cases.csv",
    "icon":       "📚",
    "color":      "#06b6d4",
    "key_fields": ["案例编号", "项目编号", "问题描述", "解决方案", "经验分类"],
}


def load_csv_table(key: str, uploaded_file=None) -> tuple[Optional[pd.DataFrame], str]:
    """
    加载一张 CSV 表。
    优先使用 uploaded_file；若无则读取 data/ 目录。
    返回 (DataFrame | None, source_label)
    """
    if uploaded_file is not None:
        try:
            df = pd.read_csv(uploaded_file)
            return df, "已上传"
        except Exception as e:
            st.warning(f"上传文件解析失败: {e}")

    # 确定文件名
    if key == "cases":
        fname = CASES_CSV_META["file"]
    elif key in PROGRESS_CSV_META:
        fname = PROGRESS_CSV_META[key]["file"]
    else:
        # 兜底：直接用 key 作为文件名（如 "projects" → "projects.csv"）
        fname = f"{key}.csv"

    path = os.path.join(DATA_DIR, fname)
    if os.path.exists(path):
        try:
            df = pd.read_csv(path)
            if df.empty:
                return None, "样本为空"
            return df, "data/ 目录"
        except Exception:
            return None, "解析失败"
    return None, "缺失"


# ══════════════════════════════════════════════════════════════════
#  统计摘要工具
# ══════════════════════════════════════════════════════════════════

def df_summary(df: pd.DataFrame, key_fields: list[str]) -> dict:
    """返回 DataFrame 的摘要字典：记录数、字段数、缺失值统计、关键字段状态"""
    n_rows  = len(df)
    n_cols  = len(df.columns)
    missing = df.isnull().sum()
    missing_df = missing[missing > 0].reset_index()
    missing_df.columns = ["字段", "缺失数"]
    if len(missing_df):
        missing_df["缺失率"] = (missing_df["缺失数"] / n_rows * 100).round(1).astype(str) + "%"
        missing_df["关键字段"] = missing_df["字段"].apply(
            lambda c: "⚠️ 是" if c in key_fields else "否"
        )
    missing_key_fields = [f for f in key_fields if f not in df.columns]
    return {
        "n_rows":           n_rows,
        "n_cols":           n_cols,
        "total_missing":    int(missing.sum()),
        "missing_df":       missing_df,
        "missing_key_fields": missing_key_fields,
        "columns":          list(df.columns),
    }
