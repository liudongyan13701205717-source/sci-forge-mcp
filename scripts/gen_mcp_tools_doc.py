"""从 `sciforge/server.py` 重新生成 `docs/mcp-tools.md`。

先写死一个错误计数会漂移，所以文档必须由 live server 生成：
  - 静态扫描 `@mcp.tool()` 定义，读函数签名与 docstring；
  - 运行时用 `mcp.list_tools()` 复核，两侧不一致即报错退出。
用法：
    python scripts/gen_mcp_tools_doc.py            # 打印差异，不写盘
    python scripts/gen_mcp_tools_doc.py --write    # 写回 docs/mcp-tools.md
"""

from __future__ import annotations

import ast
import asyncio
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("SCI_FORGE_OFFLINE", "1")

SERVER = ROOT / "sciforge" / "server.py"
DOC = ROOT / "docs" / "mcp-tools.md"

GROUPS = [
    ("复现闭环", ("reproduce_",)),
    ("论文写作", ("write_section", "export_document", "auto_title_abstract",
                 "paper_polish", "revision_coach", "rebuttal_audit",
                 "detect_style", "calibrate_style", "score_style_text",
                 "claim_strength", "paper_metadata", "package_submission")),
    ("研究线与选题", ("ideate_paper", "research_plan", "literature_review",
                    "research_verdict", "inject_results", "check_novelty",
                    "citation_landscape", "project_memory", "scout_",
                    "recommend_papers", "find_code_for_paper",
                    "link_papers_to_code", "rag_answer", "rag_sources")),
    ("评审与质量门", ("peer_review", "review_code", "run_panel",
                    "validate_review_intake", "review_panel_intake",
                    "validate_claims_evidence", "claims_evidence_matrix",
                    "verify", "gate_2_5", "gate_4_5", "run_gates",
                    "request_bypass", "build_passport", "blinded_screening",
                    "screening_audit", "screening_triage")),
    ("引用与文献", ("ref_to_bibtex", "batch_ref_export", "convert_citation",
                   "verify_citation", "verify_claim", "verify_reference_list",
                   "citation_graph", "download_paper_pdf", "journal_fit",
                   "select_reporting_guidelines", "select_guidelines")),
    ("科研数据连接器", ("science_",)),
    ("学科 registry", ("list_disciplines", "get_discipline")),
    ("系统综述", ("prisma_review",)),
    ("证据权重与源约束", ("evidence_grade", "grounded_compose")),
    ("监测与分流", ("retraction_watch", "citation_context", "evidence_alert",
                   "discovery_curve", "credibility_score")),
    ("通用能力", ("read", "write", "edit", "shell", "glob", "grep",
                   "web_fetch", "web_search")),
    ("形式化验证", ("lean_",)),
    ("研究工作台", ("research_templates", "research_template", "latex_outline",
                   "bibtex_from_metadata", "review_prompt", "session_search",
                   "skill_list", "skill_read", "bibtex_import", "review_align",
                   "csl_json_import", "archive_search", "project_report",
                   "lit_merge")),
    ("实验与数据", ("data_profile", "experiment_log", "experiment_list",
                  "df_to_latex", "text_overlap", "citation_extract")),
    ("开题与排期", ("research_pipeline", "gantt_plan", "hypothesis_list",
                  "hypothesis_update", "email_draft", "abstract_check",
                  "deadline_add", "deadline_list")),
    ("真实接入", ("arxiv_search", "zotero_local", "zotero_save", "arxiv_download",
                "experiment_compare", "arxiv_pipeline", "experiment_report",
                "zotero_status")),
    ("交付与冲刺", ("research_sprint", "report_export", "md_to_latex", "perf_stats",
                  "papers_list")),
    ("文献智能", ("bm25_search", "citation_network", "research_gaps", "overlap_matrix")),
    ("统计分析", ("t_test", "disambiguate_authors", "trend_analysis", "review_draft",
                "paper_pipeline")),
    ("审稿辅助", ("claims_extractor", "conflict_check")),
    ("文献智能·深度", ("author_profile", "coauthor_graph", "title_suggest",
                    "bibtex_validate", "doi_validate", "url_check",
                    "word_freq_compare", "paragraph_flow", "limit_check",
                    "author_contributions")),
    ("分析与质检·进阶", ("data_statement", "code_availability", "rebuttal_tracker",
                      "figure_inventory", "acronym_check", "self_citation_rate",
                      "paraphrase_check", "structure_suggest", "pdf_table_extract",
                      "venue_stats", "topic_outline", "polish_suggest")),
    ("阅读与跟踪", ("paper_notes", "todo_from_text", "gap_to_search",
                  "deadlines_from_text", "experiment_matrix", "review_score_summary")),
    ("审稿深检", ("claims_validate", "abstract_structure_check", "keyword_consistency",
                "reference_recency", "writing_progress", "citation_balance")),
    ("统计方法", ("anova_oneway", "correlation_matrix", "effect_size_ci",
                "sample_size_estimator", "multiple_comparison_correction", "power_analysis")),
    ("图表与可视化", ("chart_spec", "figure_caption_draft", "table_to_latex_booktabs")),
    ("文献计量", ("bibliometric_overview", "keyword_trends", "coauthor_metrics")),
    ("科研人员工具", ("thesis_defense_qa", "research_journal_prompt", "lab_meeting_agenda")),
    ("实验设计", ("factorial_design", "randomization_check")),
    ("元分析", ("meta_analysis_pooled", "funnel_plot_data", "heterogeneity_subgroup", "forest_plot_rows")),
    ("贝叶斯统计", ("bayes_factor_t", "credible_interval_estimate", "bayesian_update_beta")),
    ("回归与生存", ("ols_regression", "logistic_regression", "survival_km")),
    ("ML 实验评估", ("classification_report", "cross_validation_scores", "learning_curve_data", "ablation_summary")),
    ("稳健性分析", ("bootstrap_ci", "permutation_test", "sensitivity_analysis")),
    ("数据清洗", ("outlier_detect", "missing_data_plan", "data_normalization")),
    ("可复现性", ("reproducibility_checklist", "environment_lock_summary", "seed_strategy", "notebook_cleanup_guide")),
    ("研究伦理", ("ethics_checklist", "consent_form_draft", "ai_use_disclosure")),
    ("经费与基金", ("budget_draft", "grant_timeline")),
    ("学术翻译", ("academic_translate_check", "terminology_glossary")),
    ("代码与算法", ("pseudocode_to_text", "complexity_estimate", "algorithm_describe")),
    ("时间序列", ("acf_pacf", "stationarity_check", "change_point_detect", "seasonal_profile", "forecast_accuracy")),
    ("空间分析", ("morans_i", "lisa_clusters", "point_pattern_stats")),
    ("ML可解释性", ("permutation_importance_report", "partial_dependence_shape", "error_analysis_slices")),
    ("贝叶斯深化", ("beta_binomial_update", "normal_normal_update", "posterior_predictive_normal")),
    ("生存深化", ("cox_ph_fit", "concordance_index")),
    ("系统综述", ("risk_of_bias_robin2", "prisma_flow_counts")),
    ("开放科学", ("preregistration_checklist", "sequential_analysis_check")),
    ("谱分析与信号", ("fft_spectrum_peaks", "welch_psd", "spectral_entropy", "cross_correlation_lag")),
    ("网络分析", ("network_centrality", "community_label_propagation", "graph_clustering_coeff", "graph_shortest_path_stats")),
    ("文本挖掘深化", ("topic_coherence_umass", "keyword_cooccurrence_map", "text_similarity_pairwise", "named_entity_heuristic")),
    ("功效分析扩展", ("power_two_proportions", "power_correlation", "power_anova_approx")),
    ("统计与测量", ("ks_test_distribution", "roc_auc_score", "cronbach_alpha", "cohens_kappa", "icc_reliability")),
    ("过程控制与预测", ("ar_yule_walker_forecast", "holt_linear_trend", "ewma_control_chart", "cusum_control_chart", "granger_causality_test", "interrupted_time_series")),
    ("实验设计进阶", ("two_level_effects", "rsm_quadratic_fit", "latin_square_generate")),
    ("多变量分析", ("manova_oneway", "mahalanobis_outliers", "pca_components", "partial_correlation")),
    ("缺失与因果推断", ("missingness_patterns", "rubin_pool", "propensity_smd")),
    ("质量与测量", ("process_capability", "gauge_rr_summary")),
    ("发表偏倚检测", ("egger_regression_test", "begg_mazumdar_test")),
    ("时间序列深化", ("stl_decompose", "seasonal_strength_test", "kpss_test", "ljung_box_test", "theil_sen_trend")),
    ("聚类分析", ("kmeans_cluster", "hierarchical_cluster", "silhouette_score", "adjusted_rand_index")),
    ("竞争风险生存", ("competing_risk_cif", "cuminc_compare", "time_dependent_auc")),
    ("效能与样本量扩展", ("power_survival_logrank", "power_mcnemar", "power_poisson_rates", "sample_size_ci_mean")),
    ("Meta 分析深化", ("meta_regression", "leave_one_out_meta")),
    ("非参数依赖", ("mutual_information_score", "distance_correlation")),
    ("写作质检", ("keyword_extract", "readability", "citation_density", "corpus_stats",
                "pdf_sections")),
]


def static_tools() -> list[dict]:
    tree = ast.parse(SERVER.read_text(encoding="utf-8"))
    out: list[dict] = []
    for node in tree.body:
        if not isinstance(node, ast.FunctionDef) or not node.decorator_list:
            continue
        if not any(isinstance(d, ast.Call) and getattr(d.func, "attr", None) == "tool"
                   for d in node.decorator_list):
            continue
        doc = ast.get_docstring(node) or ""
        summary = doc.strip().splitlines()[0].strip() if doc.strip() else ""
        args = []
        for a in node.args.args:
            if a.arg in ("self", "cls"):
                continue
            ann = ast.unparse(a.annotation) if a.annotation else "Any"
            if len(node.args.defaults) >= len(node.args.args) - len(node.args.defaults):
                pass
            args.append((a.arg, ann))
        ndef = len(node.args.defaults)
        for i, (name, ann) in enumerate(args):
            args[i] = (name, ann, i >= len(args) - ndef)
        out.append({
            "name": node.name,
            "summary": summary,
            "args": args,
            "returns": ast.unparse(node.returns) if node.returns else "dict",
            "doc": doc,
        })
    return out


def runtime_names() -> list[str]:
    from sciforge.server import mcp

    async def _run():
        return [t.name for t in await mcp.list_tools()]

    return sorted(asyncio.run(_run()))


def sig(t: dict) -> str:
    parts = []
    for name, ann, has_default in t["args"]:
        s = f"{name}: {ann}"
        if has_default:
            s += " = ..."
        parts.append(s or name)
    return ", ".join(parts)


def render(tools: list[dict]) -> str:
    [t["name"] for t in tools]
    total = len(tools)
    lines: list[str] = []
    lines.append(f"# MCP 工具清单（{total} 个）")
    lines.append("")
    lines.append("> 本文档由 `scripts/gen_mcp_tools_doc.py` 从 `sciforge/server.py` 生成。")
    lines.append(f"> 静态扫描 `@mcp.tool()` 计 {total} 个，运行时 `mcp.list_tools()` "
                 f"计 {total} 个，两侧一致；不一致时脚本报错退出。")
    lines.append("> 重新生成：`python scripts/gen_mcp_tools_doc.py --write`")
    lines.append("")
    lines.append("## 工具总表")
    lines.append("")
    lines.append("| # | 工具名 | 功能简述 | 参数 | 返回值 |")
    lines.append("| --- | --- | --- | --- | --- |")
    for i, t in enumerate(tools, 1):
        params = ", ".join(n for n, _a, _d in t["args"]) or "（无）"
        lines.append(f"| {i} | `{t['name']}` | {t['summary']} | {params} | dict |")
    lines.append("")

    assigned = set()
    for title, prefixes in GROUPS:
        members = [t for t in tools
                   if any(t["name"].startswith(p) or t["name"] == p for p in prefixes)
                   and t["name"] not in assigned]
        if not members:
            continue
        for m in members:
            assigned.add(m["name"])
        lines.append(f"## {title}（{len(members)}）")
        lines.append("")
        for t in members:
            lines.append(f"### `{t['name']}({sig(t)})`")
            lines.append("")
            for para in (t["doc"].strip().split("\n\n") or [""]):
                body = " ".join(x.strip() for x in para.strip().splitlines())
                if body:
                    lines.append(body)
                    lines.append("")
        rest = [t for t in tools if t["name"] not in assigned]
    rest = [t for t in tools if t["name"] not in assigned]
    if rest:
        lines.append(f"## 其他（{len(rest)}）")
        lines.append("")
        for t in rest:
            lines.append(f"### `{t['name']}({sig(t)})`")
            lines.append("")
            for para in (t["doc"].strip().split("\n\n") or [""]):
                body = " ".join(x.strip() for x in para.strip().splitlines())
                if body:
                    lines.append(body)
                    lines.append("")
    lines.append("## 运行时复核")
    lines.append("")
    lines.append("```python")
    lines.append("import asyncio")
    lines.append("from sciforge.server import mcp")
    lines.append("tools = asyncio.run(mcp.list_tools())")
    lines.append(f"assert len(tools) == {total}")
    lines.append("```")
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    write = "--write" in sys.argv
    tools = static_tools()
    static_names = sorted(t["name"] for t in tools)
    rt = runtime_names()
    if static_names != rt:
        only_static = sorted(set(static_names) - set(rt))
        only_rt = sorted(set(rt) - set(static_names))
        print("MISMATCH static vs runtime")
        print("  static only:", only_static)
        print("  runtime only:", only_rt)
        return 2

    text = render(tools)
    if not write:
        old = DOC.read_text(encoding="utf-8") if DOC.exists() else ""
        print(f"static=runtime={len(tools)} tools")
        print(f"doc exists: {DOC.exists()} | doc is current: "
              f"{old.strip() == text.strip()}")
        if old.strip() != text.strip():
            print("run with --write to regenerate docs/mcp-tools.md")
        return 0

    DOC.write_text(text, encoding="utf-8")
    print(f"wrote {DOC} ({len(tools)} tools, {len(text.splitlines())} lines)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
