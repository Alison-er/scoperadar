import sys
import os
import io
import pandas as pd
import streamlit as st

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from utils.icons import icon_svg, icon_text
from utils.risk import calc_risk
from utils.styles import inject_css, render_sidebar_console
from utils.data_loader import (
    init_db, load_sample_docs, upsert_doc, load_docs, load_doc_content,
    delete_doc, load_csv_table, df_summary,
    PROGRESS_CSV_META, CASES_CSV_META,
)

st.set_page_config(page_title="数据连接 · 项目风险雷达", layout="wide",
                   initial_sidebar_state="expanded")
inject_css()

PROGRESS_ICON_KEYS = {
    "schedule": "calendar-days",
    "changes": "refresh-cw",
    "defects": "bug",
    "acceptance": "circle-check",
    "payments": "coins",
}

# ── 初始化 SQLite & 样本文档 ──────────────────────────────────────
init_db()
load_sample_docs()

# ══════════════════════════════════════════════════════════════════
#  Hero
# ══════════════════════════════════════════════════════════════════
st.markdown(f"""
    <div class="hero">
        <div class="hero-scan"></div>
        <div class="hero-glow-left"></div>
        <div class="hero-title"><span class="hero-title-icon">{icon_svg("folder-open", size=24, color="#6681f8")}</span> 数据接入</div>
        <div class="hero-subtitle">
            四类数据统一接入：需求文档 · 沟通记录 · 任务进展 · 历史案例<br>
            所有数据与项目编号关联 · 文档存入 SQLite · CSV 自动回退 data/ 目录
        </div>
        <div class="hero-tags">
            <span>需求文档</span><span>沟通记录</span><span>任务进展</span>
            <span>历史案例</span><span>项目主表</span>
        </div>
    </div>
""", unsafe_allow_html=True)

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")


# ══════════════════════════════════════════════════════════════════
#  共用渲染函数
# ══════════════════════════════════════════════════════════════════

def _render_fields(columns: list, color: str = "#4f6ef7"):
    """渲染字段标签列"""
    tags = "".join(
        f'<span style="background:rgba(79,110,247,0.08);color:{color};'
        f'font-size:11px;padding:2px 9px;border-radius:var(--radius-pill);'
        f'border:1px solid {color}28;">{c}</span>'
        for c in columns
    )
    st.markdown(
        f'<div style="margin:12px 0 6px;color:var(--text-color);opacity:0.45;'
        f'font-size:11px;letter-spacing:0.5px;">字段列表</div>'
        f'<div style="display:flex;flex-wrap:wrap;gap:5px;margin-bottom:14px;">{tags}</div>',
        unsafe_allow_html=True,
    )


def _render_missing(summary: dict, key_fields: list):
    """渲染缺失值统计表"""
    missing_df = summary["missing_df"]
    if len(missing_df) > 0:
        st.markdown(
            '<div style="color:var(--text-color);opacity:0.45;font-size:11px;'
            'letter-spacing:0.5px;margin-bottom:6px;">缺失值统计</div>',
            unsafe_allow_html=True,
        )
        st.dataframe(missing_df, use_container_width=True, hide_index=True)
    else:
        st.markdown(
            '<div style="color:#22b573;font-size:13px;padding:6px 0;'
            'display:flex;align-items:center;gap:6px;">'
            f'<span>{icon_svg("circle-check", size=16, color="#22b573")}</span><span>无缺失值，数据完整</span></div>',
            unsafe_allow_html=True,
        )


def _check_table(df_t, label: str, key_fields: list,
                 issues: list, oks: list, file: str = ""):
    """向 issues / oks 列表追加检查结果"""
    if df_t is None:
        issues.append(f'{icon_svg("circle-x", size=14, color="#f04f5f")} <strong>{label}</strong>（{file}）文件缺失')
        return
    for field in key_fields:
        if field not in df_t.columns:
            issues.append(f'{icon_svg("circle-x", size=14, color="#f04f5f")} <strong>{label}</strong> 缺少关键字段：<code>{field}</code>')
        elif df_t[field].isnull().any():
            n = int(df_t[field].isnull().sum())
            issues.append(f'{icon_svg("triangle-alert", size=14, color="#f0962a")} <strong>{label}</strong> 关键字段 <code>{field}</code> 存在 {n} 个空值')
    if not any(label in i for i in issues):
        oks.append(f'{icon_svg("circle-check", size=14, color="#22b573")} <strong>{label}</strong>：{len(df_t)} 条记录，关键字段完整')


def _read_uploaded_progress_csv(uploaded_file):
    """读取批量上传的任务进展 CSV。"""
    try:
        df_t = pd.read_csv(io.BytesIO(uploaded_file.getvalue()))
    except Exception as e:
        return None, f"文件「{uploaded_file.name}」解析失败：{e}"
    if df_t.empty:
        return None, f"文件「{uploaded_file.name}」为空，无法自动识别。"
    return df_t, None


def _infer_progress_table(df_t: pd.DataFrame):
    """根据表头自动识别任务进展表类型。"""
    columns = {str(col).strip() for col in df_t.columns}
    if "项目名称" in columns and "合同金额" in columns:
        return None, {"reason": "project_table"}
    if "案例编号" in columns and "经验分类" in columns:
        return None, {"reason": "cases_table"}

    candidates = []

    for key, meta in PROGRESS_CSV_META.items():
        matched_fields = [field for field in meta["key_fields"] if field in columns]
        specific_hits = sum(field != "项目编号" for field in matched_fields)
        total_hits = len(matched_fields)
        if total_hits >= 2 and specific_hits >= 1:
            candidates.append({
                "key": key,
                "matched_fields": matched_fields,
                "specific_hits": specific_hits,
                "total_hits": total_hits,
            })

    if not candidates:
        return None, {"reason": "unmatched"}

    candidates.sort(
        key=lambda item: (item["specific_hits"], item["total_hits"]),
        reverse=True,
    )
    best = candidates[0]
    top_candidates = [
        item for item in candidates
        if item["specific_hits"] == best["specific_hits"]
        and item["total_hits"] == best["total_hits"]
    ]
    if len(top_candidates) > 1:
        return None, {
            "reason": "ambiguous",
            "keys": [item["key"] for item in top_candidates],
        }

    return best["key"], {
        "reason": "matched",
        "matched_fields": best["matched_fields"],
    }


def _render_doc_tab(table: str, title: str, doc_type: str,
                    accepted_types: list, icon: str, color: str,
                    hint: str, df_proj: pd.DataFrame):
    """
    渲染文档类 Tab（需求文档 / 沟通记录）：
      - 项目编号选择
      - 文件上传 → 提取文本 → 存 SQLite
      - 已入库文件列表（含删除、预览）
      - 按项目统计（记录数 / 内容总字符数 / 缺失统计）
    """
    st.markdown(f'<p class="section-title">{icon_text(icon, title, size=17, color=color)}</p>', unsafe_allow_html=True)
    st.markdown(
        f'<div style="color:var(--text-color);opacity:0.55;font-size:12.5px;'
        f'margin-bottom:16px;line-height:1.8;">{hint}</div>',
        unsafe_allow_html=True,
    )

    # 项目下拉（显示"编号 · 名称"，存储时用编号）
    if "项目编号" in df_proj.columns:
        if "项目名称" in df_proj.columns:
            _proj_options = (
                df_proj[["项目编号", "项目名称"]]
                .dropna(subset=["项目编号"])
                .drop_duplicates("项目编号")
                .apply(lambda r: f"{r['项目编号']} · {r['项目名称']}", axis=1)
                .tolist()
            )
        else:
            _proj_options = df_proj["项目编号"].dropna().unique().tolist()
    else:
        _proj_options = []

    sel_proj_label = st.selectbox(
        "关联项目", ["（请选择）"] + _proj_options,
        key=f"sel_proj_{table}"
    )
    # 从"P001 · 智慧工厂MES系统"中提取编号部分
    sel_proj = sel_proj_label.split(" · ")[0] if sel_proj_label != "（请选择）" else "（请选择）"

    uploader_version_key = f"upload_version_{table}"
    upload_notice_key = f"upload_notice_{table}"
    if uploader_version_key not in st.session_state:
        st.session_state[uploader_version_key] = 0

    upload_container = st.container()
    docs_container = st.container()

    # 已入库列表
    df_docs = load_docs(table)
    with docs_container:
        if df_docs.empty:
            st.info(
                f"数据库中暂无{title}。样本文档仅会在数据库首次为空时初始化一次；"
                f"如样本已被删除，系统不会自动补回，请重新上传文件。"
            )
        else:
            # 统计卡
            col_a, col_b, col_c = st.columns(3)
            col_a.metric("入库文件总数", len(df_docs))
            col_b.metric("已关联项目数", df_docs["project_id"].nunique())
            col_c.metric("文档类型数", df_docs["doc_type"].nunique())

            # 按项目筛选
            proj_filter = st.selectbox(
                "按项目筛选",
                ["全部"] + sorted(df_docs["project_id"].unique().tolist()),
                key=f"filter_{table}",
            )
            view_docs = df_docs if proj_filter == "全部" else df_docs[df_docs["project_id"] == proj_filter]

            st.markdown(
                f'<div style="color:var(--text-color);opacity:0.45;font-size:11px;'
                f'letter-spacing:0.5px;margin:10px 0 6px;">已入库文件（{len(view_docs)} 条）</div>',
                unsafe_allow_html=True,
            )

            for _, row in view_docs.iterrows():
                exp_label = (f"[{row['project_id']}]  {row['filename']}"
                             f"  ·  {row['created_at'][:10]}")
                with st.expander(exp_label, expanded=False):
                    ic1, ic2 = st.columns([4, 1])
                    with ic2:
                        if st.button("删除", key=f"del_{table}_{row['id']}"):
                            delete_doc(table, int(row["id"]))
                            # 重置 uploader，避免 Streamlit 保留已选文件并在 rerun 时重新入库。
                            st.session_state[uploader_version_key] += 1
                            st.session_state[upload_notice_key] = {
                                "level": "success",
                                "text": f"已删除文件：{row['filename']}",
                            }
                            st.rerun()
                    with ic1:
                        content = load_doc_content(table, int(row["id"]))
                        char_count = len(content) if content else 0
                        st.markdown(
                            f'<span style="font-size:12px;color:var(--text-color);opacity:0.5;">'
                            f'项目编号：{row["project_id"]} · '
                            f'类型：{row["doc_type"]} · '
                            f'字符数：{char_count:,}</span>',
                            unsafe_allow_html=True,
                        )
                        if content:
                            preview = content[:800] + ("…（内容已截断）" if len(content) > 800 else "")
                            st.text_area("内容预览", preview, height=160,
                                         key=f"preview_{table}_{row['id']}",
                                         disabled=True)
                        else:
                            st.warning("文件内容为空或解析失败。")

            # 按项目的统计表
            st.markdown(
                '<div style="color:var(--text-color);opacity:0.45;font-size:11px;'
                'letter-spacing:0.5px;margin:16px 0 6px;">按项目汇总</div>',
                unsafe_allow_html=True,
            )
            summary_df = (
                df_docs.groupby("project_id")
                .agg(文件数=("id", "count"), 最近上传=("created_at", "max"))
                .reset_index()
                .rename(columns={"project_id": "项目编号"})
            )
            st.dataframe(summary_df, use_container_width=True, hide_index=True)

    with upload_container:
        upload_notice = st.session_state.pop(upload_notice_key, None)
        if upload_notice:
            notice_level = upload_notice.get("level", "info")
            notice_text = upload_notice.get("text", "")
            if notice_text:
                getattr(st, notice_level, st.info)(notice_text)

        with st.form(key=f"upload_form_{table}_{st.session_state[uploader_version_key]}", clear_on_submit=True):
            uploaded_files = st.file_uploader(
                f"上传{title}文件（可多选）",
                type=accepted_types,
                accept_multiple_files=True,
                key=f"upload_{table}_{st.session_state[uploader_version_key]}",
            )
            submit_upload = st.form_submit_button("入库所选文件", use_container_width=True)

        if submit_upload:
            if sel_proj == "（请选择）":
                st.warning("请先选择关联的项目，再上传文件。")
            elif not uploaded_files:
                st.warning("请先选择至少一个文件，再执行入库。")
            else:
                saved = 0
                for uf in uploaded_files:
                    data = uf.getvalue()
                    n = upsert_doc(table, sel_proj, uf.name, data, doc_type)
                    saved += n
                if saved:
                    st.session_state[upload_notice_key] = {
                        "level": "success",
                        "text": f"成功入库 {saved} 份文件（已关联项目 {sel_proj_label}）",
                    }
                else:
                    st.session_state[upload_notice_key] = {
                        "level": "info",
                        "text": "所选文件与数据库已有记录一致，无需更新。",
                    }
                # 上传完成后重置 uploader，避免后续其他交互重复处理同一批文件。
                st.session_state[uploader_version_key] += 1
                st.rerun()

        st.markdown("---")


# ══════════════════════════════════════════════════════════════════
#  加载项目主表（Tab 0 需要，但其他 Tab 也依赖 df_proj）
#  放在 Tab 外部以便全局可用
# ══════════════════════════════════════════════════════════════════
proj_meta = {
    "label":      "项目主表",
    "file":       "projects.csv",
    "icon":       "folders",
    "color":      "#4f6ef7",
    "key_fields": ["项目编号", "项目名称", "合同金额", "预估工期", "实际工期", "回款比例"],
}

# 这里先调用一次 load_csv_table，后续在 Tab 0 内展示详情
_up_proj_key = "upload_projects"

# ── Tab 布局 ──────────────────────────────────────────────────────
TAB_NAMES = ["项目主表与任务进展", "需求文档", "沟通记录", "历史案例", "数据完整性"]
tabs = st.tabs(TAB_NAMES)


# ══════════════════════════════════════════════════════════════════
#  Tab 0：项目主表 & 任务进展
# ══════════════════════════════════════════════════════════════════
with tabs[0]:
    st.markdown('<p class="section-title">项目主表（必需）</p>', unsafe_allow_html=True)

    up_proj = st.file_uploader(
        "上传 projects.csv（不上传则自动读取 data/ 目录）",
        type=["csv"], key=_up_proj_key,
    )
    df_proj, src_proj = load_csv_table("projects", up_proj)

    if df_proj is None:
        st.error("项目主表（projects.csv）缺失，请上传文件或在 data/ 目录中放置该文件。")
    else:
        # 风险计算 & 写入 session_state
        result = pd.concat([df_proj, df_proj.apply(calc_risk, axis=1)], axis=1)
        st.session_state["df"]     = df_proj
        st.session_state["result"] = result

        # 摘要
        s = df_summary(df_proj, proj_meta["key_fields"])
        c1, c2, c3 = st.columns(3)
        c1.metric("记录数", s["n_rows"])
        c2.metric("字段数", s["n_cols"])
        c3.metric("缺失值", s["total_missing"])
        _render_fields(df_proj.columns.tolist(), proj_meta["color"])
        _render_missing(s, proj_meta["key_fields"])

        with st.expander("数据预览（前 5 行）"):
            st.dataframe(df_proj.head(5), use_container_width=True, hide_index=True)

    # ── 任务进展 5 张 CSV ────────────────────────────────────────
    st.markdown('<p class="section-title">任务进展（5 张 CSV）</p>', unsafe_allow_html=True)
    st.markdown(
        '<div style="color:var(--text-color);opacity:0.55;font-size:12.5px;'
        'margin-bottom:16px;line-height:1.8;">'
        '对应 <code style="background:rgba(79,110,247,0.08);color:#6681f8;'
        'padding:1px 6px;border-radius:4px;font-size:11px;">'
        'schedule / changes / defects / acceptance / payments</code>，'
        '不上传则自动读取 <code style="background:rgba(79,110,247,0.08);color:#6681f8;'
        'padding:1px 6px;border-radius:4px;font-size:11px;">data/</code> 目录同名文件。'
        '</div>',
        unsafe_allow_html=True,
    )

    # 合并上传：一个 uploader 支持多文件，按文件名模糊匹配对应表
    bulk_uploads = st.file_uploader(
        "批量上传任务进展数据（支持多选）",
        type=["csv"],
        accept_multiple_files=True,
        key="upload_progress_bulk",
    )

    uploaded_progress_tables = {}
    progress_upload_notes = []
    progress_upload_warnings = []

    for uploaded_file in bulk_uploads or []:
        df_uploaded, parse_error = _read_uploaded_progress_csv(uploaded_file)
        if parse_error:
            progress_upload_warnings.append(parse_error)
            continue

        matched_key, match_info = _infer_progress_table(df_uploaded)
        if matched_key is None:
            sample_cols = " / ".join(str(col).strip() for col in list(df_uploaded.columns)[:6]) or "无"
            if match_info["reason"] == "project_table":
                progress_upload_warnings.append(
                    f"文件「{uploaded_file.name}」识别为项目主表，请在上方“项目主表（必需）”区域单独上传。"
                )
            elif match_info["reason"] == "cases_table":
                progress_upload_warnings.append(
                    f"文件「{uploaded_file.name}」识别为历史案例，请在“历史案例”页签单独上传。"
                )
            elif match_info["reason"] == "ambiguous":
                labels = "、".join(PROGRESS_CSV_META[key]["label"] for key in match_info["keys"])
                progress_upload_warnings.append(
                    f"文件「{uploaded_file.name}」同时匹配 {labels}，未自动导入。当前字段：{sample_cols}"
                )
            else:
                progress_upload_warnings.append(
                    f"文件「{uploaded_file.name}」未能根据表头识别为任务进展表，未自动导入。当前字段：{sample_cols}"
                )
            continue

        if matched_key in uploaded_progress_tables:
            kept_name = uploaded_progress_tables[matched_key]["name"]
            label = PROGRESS_CSV_META[matched_key]["label"]
            progress_upload_warnings.append(
                f"文件「{uploaded_file.name}」与「{kept_name}」都识别为 {label}，已保留先上传的文件。"
            )
            continue

        uploaded_progress_tables[matched_key] = {
            "df": df_uploaded,
            "name": uploaded_file.name,
        }
        progress_upload_notes.append(
            f"{uploaded_file.name} → {PROGRESS_CSV_META[matched_key]['label']}"
        )

    if progress_upload_notes:
        st.success("已按表头自动识别：" + "；".join(progress_upload_notes))
    if progress_upload_warnings:
        st.warning("以下文件未被自动采用：" + "；".join(progress_upload_warnings))

    # 加载各表：优先使用按表头识别的上传文件，未上传到的表再回退 data/ 目录
    prog_tables: dict = {}
    prog_table_sources: dict = {}
    for key, meta in PROGRESS_CSV_META.items():
        uploaded_entry = uploaded_progress_tables.get(key)
        if uploaded_entry is not None:
            df_t = uploaded_entry["df"]
            src = "已上传"
            source_detail = f"来源：已按表头识别上传文件「{uploaded_entry['name']}」"
        else:
            df_t, src = load_csv_table(key)
            source_detail = f"来源：{src}"
        prog_tables[key] = (df_t, src)
        prog_table_sources[key] = source_detail
        st.session_state[key] = df_t

    # 概览卡片（保持 5 列）
    ov_cols = st.columns(5)
    for col, (key, meta) in zip(ov_cols, PROGRESS_CSV_META.items()):
        df_t, src = prog_tables[key]
        loaded = df_t is not None
        clr    = meta["color"] if loaded else "#888ea8"
        bg_clr = f"{meta['color']}11" if loaded else "rgba(128,128,128,0.05)"
        label  = f"{len(df_t)} 条" if loaded else "未加载"
        badge_txt = src if loaded else "缺失"
        icon_name = PROGRESS_ICON_KEYS[key]
        status_icon = icon_svg("circle-check" if loaded else "circle-x", size=12, color=clr)
        col.markdown(
            f'<div style="background:{bg_clr};border:1px solid {clr}28;'
            f'border-radius:var(--radius-lg);padding:16px;border-left:4px solid {clr};'
            f'transition:var(--trans-mid);">'
            f'<div style="display:flex;justify-content:space-between;'
            f'align-items:flex-start;margin-bottom:10px;">'
            f'<span style="display:inline-flex;align-items:center;justify-content:center;color:{clr};">'
            f'{icon_svg(icon_name, size=20, color=clr)}</span>'
            f'<span class="{"status-ok" if loaded else "status-miss"} status-badge">'
            f'{status_icon}<span>{badge_txt}</span></span></div>'
            f'<div style="font-size:13px;font-weight:700;color:var(--text-color);'
            f'margin-bottom:4px;">{meta["label"]}</div>'
            f'<div style="font-size:22px;font-weight:800;color:{clr};'
            f'margin-bottom:2px;">{label}</div>'
            f'<div style="font-size:11px;color:var(--text-color);opacity:0.4;">'
            f'{meta["file"]}</div></div>',
            unsafe_allow_html=True,
        )

    st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)

    # 详情：内嵌 Tabs 替代纵向 Expander
    detail_tab_names = [meta["label"] for meta in PROGRESS_CSV_META.values()]
    detail_tabs = st.tabs(detail_tab_names)

    for tab, (key, meta) in zip(detail_tabs, PROGRESS_CSV_META.items()):
        with tab:
            df_t, src = prog_tables[key]
            if df_t is None:
                st.warning(f"未找到 {meta['file']}，请上传或在 data/ 目录中放置。")
                continue
            st.caption(prog_table_sources[key])
            s = df_summary(df_t, meta["key_fields"])
            d1, d2, d3 = st.columns(3)
            d1.metric("记录数", s["n_rows"])
            d2.metric("字段数", s["n_cols"])
            d3.metric("缺失值", s["total_missing"])
            _render_fields(s["columns"], meta["color"])
            _render_missing(s, meta["key_fields"])
            with st.expander("数据预览（前 5 行）"):
                st.dataframe(df_t.head(5), use_container_width=True, hide_index=True)

    # 存 session_state（兼容其他页面旧键名）
    st.session_state["changes"]    = prog_tables.get("changes",    (None,))[0]
    st.session_state["defects"]    = prog_tables.get("defects",    (None,))[0]
    st.session_state["acceptance"] = prog_tables.get("acceptance", (None,))[0]
    st.session_state["payments"]   = prog_tables.get("payments",   (None,))[0]


# ══════════════════════════════════════════════════════════════════
#  Tab 1：需求文档
# ══════════════════════════════════════════════════════════════════
with tabs[1]:
    _df_proj = st.session_state.get("df", pd.DataFrame())
    _render_doc_tab(
        table="doc_requirements",
        title="需求文档",
        doc_type="需求文档",
        accepted_types=["txt", "md", "pdf", "docx"],
        icon="file-text",
        color="#4f6ef7",
        hint="支持 .txt · .md · .pdf · .docx，内容将与所选项目编号关联后存入 SQLite 数据库",
        df_proj=_df_proj,
    )


# ══════════════════════════════════════════════════════════════════
#  Tab 2：沟通记录
# ══════════════════════════════════════════════════════════════════
with tabs[2]:
    _df_proj = st.session_state.get("df", pd.DataFrame())
    _render_doc_tab(
        table="doc_communications",
        title="沟通记录",
        doc_type="沟通记录",
        accepted_types=["txt", "md"],
        icon="messages-square",
        color="#22b573",
        hint="支持 .txt · .md（会议纪要、聊天记录截图文本、邮件往来等）",
        df_proj=_df_proj,
    )


# ══════════════════════════════════════════════════════════════════
#  Tab 3：历史案例
# ══════════════════════════════════════════════════════════════════
with tabs[3]:
    st.markdown(f'<p class="section-title">{icon_text("book-open", "历史案例（cases.csv）", size=17, color="#06b6d4")}</p>',
                unsafe_allow_html=True)
    st.markdown(
        '<div style="color:var(--text-color);opacity:0.55;font-size:12.5px;'
        'margin-bottom:16px;line-height:1.8;">'
        '字段建议：案例编号 · 项目编号 · 问题描述 · 解决方案 · 经验分类 · 风险等级 等；'
        '不上传则自动读取 <code style="background:rgba(6,182,212,0.08);color:#06b6d4;'
        'padding:1px 6px;border-radius:4px;font-size:11px;">data/cases.csv</code>。</div>',
        unsafe_allow_html=True,
    )

    up_cases = st.file_uploader(
        "上传 cases.csv", type=["csv"], key="upload_cases",
    )
    df_cases, src_cases = load_csv_table("cases", up_cases)
    st.session_state["cases"] = df_cases

    if df_cases is None:
        st.info("暂无历史案例数据，请上传 cases.csv 或在 data/ 目录中放置该文件。")
    else:
        meta_c = CASES_CSV_META
        s = df_summary(df_cases, meta_c["key_fields"])
        c1, c2, c3 = st.columns(3)
        c1.metric("案例总数", s["n_rows"])
        c2.metric("字段数",   s["n_cols"])
        c3.metric("缺失值",   s["total_missing"])
        _render_fields(s["columns"], meta_c["color"])
        _render_missing(s, meta_c["key_fields"])

        # 按项目编号筛选
        if "项目编号" in df_cases.columns:
            proj_ids_c = ["全部"] + sorted(df_cases["项目编号"].dropna().unique().tolist())
            sel_c = st.selectbox("按项目编号筛选", proj_ids_c, key="filter_cases")
            view_c = df_cases if sel_c == "全部" else df_cases[df_cases["项目编号"] == sel_c]
        else:
            view_c = df_cases

        st.dataframe(view_c, use_container_width=True, hide_index=True)

        # 经验分类分布
        if "经验分类" in df_cases.columns:
            st.markdown(
                '<div style="color:var(--text-color);opacity:0.45;font-size:11px;'
                'letter-spacing:0.5px;margin:14px 0 6px;">经验分类分布</div>',
                unsafe_allow_html=True,
            )
            cat_df = (df_cases["经验分类"].value_counts().reset_index()
                      .rename(columns={"经验分类": "分类", "count": "数量"}))
            st.dataframe(cat_df, use_container_width=True, hide_index=True)


# ══════════════════════════════════════════════════════════════════
#  Tab 4：数据完整性
# ══════════════════════════════════════════════════════════════════
with tabs[4]:
    st.markdown(f'<p class="section-title">{icon_text("search", "数据完整性摘要", size=17, color="#22b573")}</p>', unsafe_allow_html=True)

    issues: list = []
    oks:    list = []

    # 项目主表
    _check_table(
        st.session_state.get("df"),
        "项目主表", proj_meta["key_fields"], issues, oks,
        file="projects.csv",
    )

    # 任务进展
    for key, meta in PROGRESS_CSV_META.items():
        _check_table(
            st.session_state.get(key),
            meta["label"], meta["key_fields"], issues, oks,
            file=meta["file"],
        )

    # 历史案例
    _check_table(
        st.session_state.get("cases"),
        CASES_CSV_META["label"], CASES_CSV_META["key_fields"], issues, oks,
        file=CASES_CSV_META["file"],
    )

    # 文档（SQLite）
    for tbl, lbl in [("doc_requirements", "需求文档"), ("doc_communications", "沟通记录")]:
        df_d = load_docs(tbl)
        if df_d.empty:
            issues.append(f'{icon_svg("triangle-alert", size=14, color="#f0962a")} <strong>{lbl}</strong>：数据库中暂无记录，请在对应页签上传文件')
        else:
            oks.append(f'{icon_svg("circle-check", size=14, color="#22b573")} <strong>{lbl}</strong>：{len(df_d)} 份文档已入库')

    border     = "#f04f5f" if issues else "#22b573"
    bg         = "rgba(240,79,95,0.05)" if issues else "rgba(34,181,115,0.05)"
    header_clr = border
    header_icon = icon_svg("triangle-alert", size=16, color=header_clr) if issues else icon_svg("circle-check", size=16, color=header_clr)
    header     = (f"{header_icon}<span>发现以下数据问题，建议修复后重新上传</span>"
                  if issues else f"{header_icon}<span>所有数据表完整，关键字段无缺失</span>")

    items_html = "".join(
        f"<li style='margin-bottom:7px;'>{i}</li>" for i in (issues + oks)
    )
    st.markdown(
        f'<div style="background:{bg};border-radius:var(--radius-lg);'
        f'padding:20px 24px;border:1px solid rgba(128,128,128,0.12);'
        f'border-left:4px solid {border};margin-bottom:20px;animation:fadeInUp 0.35s ease;">'
        f'<div class="icon-inline" style="color:{header_clr};font-size:14px;font-weight:700;margin-bottom:12px;">'
        f'{header}</div>'
        f'<ul style="margin:0;padding-left:18px;color:var(--text-color);'
        f'font-size:13px;line-height:2.0;opacity:0.85;">{items_html}</ul></div>',
        unsafe_allow_html=True,
    )


# 侧栏状态舱依赖本页写入的 session_state，放在数据加载逻辑之后再渲染
render_sidebar_console()


# ══════════════════════════════════════════════════════════════════
#  底部引导
# ══════════════════════════════════════════════════════════════════
st.markdown(f"""
    <div class="guide-block">
        <div style="display:flex;align-items:center;gap:12px;font-size:13px;">
            <span>{icon_svg("circle-check", size=18, color="#22b573")}</span>
            <span>数据已就绪，请前往
                <strong style="color:#6681f8;">「2_经营看板」</strong>、
                <strong style="color:#22b573;">「3_项目详情分析」</strong> 或
                <strong style="color:#f0962a;">「4_AI问答与报告」</strong>
            继续查看。</span>
        </div>
    </div>
""", unsafe_allow_html=True)

st.markdown("""
    <div class="footer">
        <div class="footer-inner">
            <div class="footer-left">
                <span class="footer-logo">ScopeRadar</span>
                <span class="footer-page">数据接入</span>
            </div>
            <div class="footer-right">
                <span class="footer-chip">Step 1 / 4</span>
            </div>
        </div>
        <div class="footer-note">基于多维量化指标的项目经营诊断系统 · 仅供内部管理参考</div>
    </div>
""", unsafe_allow_html=True)
