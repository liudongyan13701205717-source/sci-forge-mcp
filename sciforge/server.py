"""MCP stdio server 入口：注册三条功能线的工具集。

阶段 0：仅注册工具签名（空实现 stub），打通 opencode MCP 通道；
后续阶段在各自模块内填充真实实现。
"""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP


mcp = FastMCP(
    "sci-forge",
    instructions=(
        "SciForge：论文复现五步闭环、论文写作助力、端到端交付。"
        "所有工具均本地自建，不依赖任何官方站点。"
    ),
)


@mcp.tool()
def reproduce_paper(
    pdf_path: str,
    framework: str = "pytorch",
) -> dict:
    """论文复现五步闭环：解析 PDF → 复现方案 → 生成代码 → 沙箱运行比对 → 产出交付物。

    Args:
        pdf_path: 论文 PDF 的本地绝对路径。
        framework: 生成代码框架，`pytorch` 或 `tensorflow`，默认 pytorch。
    """
    from sciforge.reproduce.api import reproduce_paper as _impl

    return _impl(pdf_path=pdf_path, framework=framework)


@mcp.tool()
def reproduce_status(task_id: str) -> dict:
    """查询论文复现任务的异步状态与阶段进度。"""
    from sciforge.reproduce.api import reproduce_status as _impl

    return _impl(task_id=task_id)


@mcp.tool()
def write_section(
    paper_id: str,
    section: str,
    prompt: str,
    format: str = "latex",
) -> dict:
    """论文写作助力：按章节引导生成内容（摘要/问题/假设/符号/建模/求解/结果/参考文献/附录）。

    Args:
        paper_id: 论文/项目标识。
        section: 章节名，如 abstract/introduction/problem/assumptions/notation/
            modeling/solution/results/references/appendix。
        prompt: 该章节的写作引导/要点。
        format: 输出格式，`latex` 或 `markdown`。
    """
    from sciforge.write.api import write_section as _impl

    return _impl(paper_id=paper_id, section=section, prompt=prompt, format=format)


@mcp.tool()
def export_document(
    paper_id: str,
    target: str = "pdf",
) -> dict:
    """论文写作助力：将已写 doc（markdown）导出为 LaTeX / PDF / docx。

    Args:
        paper_id: 论文/项目标识。
        target: 导出目标，`pdf` 或 `docx`（LaTeX 源始终生成）。
    """
    from sciforge.export.api import export_document as _impl

    return _impl(paper_id=paper_id, target=target)


@mcp.tool()
def get_deliverables(task_id: str = "") -> dict:
    """端到端交付：列出某任务（复现/写作）的交付物清单（图/数据/源码/报告）。

    Args:
        task_id: 复现任务 ID（或写作项目 ID，二者其一）。
    """
    from sciforge.deliver.api import get_deliverables as _impl

    return _impl(task_id=task_id)


@mcp.tool()
def ideate_paper(
    topic: str,
    paper_id: str,
) -> dict:
    """研究起点：由研究方向构思选题，产出研究缺口、候选假设、多视角评审与实验计划。

    Args:
        topic: 研究方向/主题/关键词。
        paper_id: 论文/项目标识（产物存 projects/{paper_id}/research/）。
    """
    from sciforge.core import get_layout
    from sciforge.research.api import ideate_paper as _impl

    return _impl(topic=topic, paper_id=paper_id, layout=get_layout())


@mcp.tool()
def inject_results(
    paper_id: str,
    task_id: str,
    section: str = "results",
) -> dict:
    """将复现任务的真实实验结果并入论文对应章节（实验数据→论文）。

    Args:
        paper_id: 论文/项目标识。
        task_id: 已完成复现闭环的任务 ID。
        section: 注入目标章节，`results` 或 `experiments`。
    """
    from sciforge.core import get_layout
    from sciforge.research.api import inject_results as _impl

    return _impl(paper_id=paper_id, task_id=task_id, layout=get_layout(), section=section)


@mcp.tool()
def research_verdict(task_id: str) -> dict:
    """结果分析自旋门：根据复现产物给出 PROCEED/REFINE/PIVOT 决策建议。

    Args:
        task_id: 已完成复现闭环的任务 ID。
    """
    from sciforge.core import get_layout
    from sciforge.research.api import decision_readout as _impl

    return _impl(task_id=task_id, layout=get_layout())


@mcp.tool()
def research_plan(
    topic: str,
    paper_id: str,
) -> dict:
    """研究计划书：由选题展开成完整研究计划（RQ/假设/目标/贡献/方法/数据/
    基线/指标/消融/里程碑/风险），可复用已有 ideation/experiment plan。

    Args:
        topic: 研究方向/主题/关键词。
        paper_id: 论文/项目标识（产物存 projects/{paper_id}/research/research_plan.*）。
    """
    from sciforge.core import get_layout
    from sciforge.research.plan import research_plan as _impl

    return _impl(topic=topic, paper_id=paper_id, layout=get_layout()).to_dict()


@mcp.tool()
def literature_review(
    topic: str,
    paper_id: str,
) -> dict:
    """文献综述：基于免 key OpenAlex 检索生成综述框架（代表文献/主题聚类/
    研究缺口/综述结构），可直接作为 related work 素材。

    Args:
        topic: 综述主题/关键词。
        paper_id: 论文/项目标识（产物存 projects/{paper_id}/research/literature_review.*）。
    """
    from sciforge.core import get_layout
    from sciforge.research.survey import literature_review as _impl

    return _impl(topic=topic, paper_id=paper_id, layout=get_layout()).to_dict()


@mcp.tool()
def auto_title_abstract(paper_id: str) -> dict:
    """标题/摘要/关键词提炼：从已写正文自动生成投稿所需元数据。

    Args:
        paper_id: 论文/项目标识（产物存 projects/{paper_id}/research/metadata.*）。
    """
    from sciforge.core import get_layout
    from sciforge.research.extract import auto_title_abstract as _impl

    return _impl(paper_id=paper_id, layout=get_layout()).to_dict()


@mcp.tool()
def peer_review(paper_id: str) -> dict:
    """模拟同行评审：对已有论文生成结构化审稿意见（novelty/rigor/clarity/
    soundness 评分 + 推荐 + 优点/缺点/修改建议）。

    Args:
        paper_id: 论文/项目标识（产物存 projects/{paper_id}/research/peer_review.*）。
    """
    from sciforge.core import get_layout
    from sciforge.research.review import peer_review as _impl

    return _impl(paper_id=paper_id, layout=get_layout()).to_dict()


@mcp.tool()
def venue_suggest(
    topic: str,
    paper_id: str,
) -> dict:
    """投稿建议：根据主题/关键词推荐目标期刊与会议（内置映射库 + 可选 LLM）。

    Args:
        topic: 研究方向/主题/关键词。
        paper_id: 论文/项目标识（产物存 projects/{paper_id}/research/venue_suggest.*）。
    """
    from sciforge.core import get_layout
    from sciforge.research.venue import venue_suggest as _impl

    return _impl(topic=topic, paper_id=paper_id, layout=get_layout()).to_dict()


@mcp.tool()
def paper_polish(
    paper_id: str,
    mode: str = "completeness",
) -> dict:
    """论文润色与检查：对已有正文做质量检查并产出建议。

    Args:
        paper_id: 论文/项目标识。
        mode: 检查模式，`completeness`(完整性) / `consistency`(一致性) /
            `grammar`(语言润色)，默认 completeness。
    """
    from sciforge.core import get_layout
    from sciforge.research.polish import paper_polish as _impl

    return _impl(paper_id=paper_id, layout=get_layout(), mode=mode).to_dict()


@mcp.tool()
def compare_metrics(
    paper_id: str,
    tasks: list[str],
    baseline: str = "",
    metric: str = "",
) -> dict:
    """对比表与显著性检验：汇总多个任务/基线的指标序列并做检验。

    Args:
        paper_id: 论文/项目标识。
        tasks: 一个或多个复现任务 ID（读取各自 results.json 的指标序列）。
        baseline: 作为对照组的任务 ID，默认取 tasks[0]。
        metric: 可选，仅统计名称含该子串的指标；留空则全部。
    """
    from sciforge.core import get_layout
    from sciforge.research.bench import compare_metrics as _impl

    return _impl(paper_id=paper_id, task_ids=list(tasks),
                 layout=get_layout(), baseline=baseline, metric=metric).to_dict()


@mcp.tool()
def check_novelty(paper_id: str, max_papers: int = 8) -> dict:
    """创新性检查：从标题/摘要抽关键词检索相似工作，给出重叠与候选差异点。

    Args:
        paper_id: 论文/项目标识（需已有 doc.md 或 metadata.json）。
        max_papers: 检索的相似论文数量上限，默认 8。
    """
    from sciforge.core import get_layout
    from sciforge.research.novelty import check_novelty as _impl

    return _impl(paper_id=paper_id, layout=get_layout(), limit=max_papers).to_dict()


@mcp.tool()
def package_submission(
    paper_id: str,
    task_id: str = "",
) -> dict:
    """投稿材料一键打包：把论文导出物与研究/复现产物打成 zip（含 cover letter）。

    Args:
        paper_id: 论文/项目标识。
        task_id: 可选，一并打包该复现任务的代码/数据/图表。
    """
    from sciforge.core import get_layout
    from sciforge.deliver.package import package_submission as _impl

    return _impl(paper_id=paper_id, layout=get_layout(), task_id=task_id)


@mcp.tool()
def citation_landscape(paper_id: str, doi_or_topic: str) -> dict:
    """引文邻域与热度分析：围绕 DOI 或主题分析热度/年度分布/高被引代表。

    Args:
        paper_id: 论文/项目标识。
        doi_or_topic: 目标 DOI（含 10.xxxx）或主题关键词。
    """
    from sciforge.core import get_layout
    from sciforge.research.community import citation_landscape as _impl

    return _impl(paper_id=paper_id, layout=get_layout(),
                 doi_or_topic=doi_or_topic).to_dict()


@mcp.tool()
def project_memory(
    paper_id: str,
    action: str = "read",
    note: str = "",
    milestone: str = "",
    status: str = "",
) -> dict:
    """项目进度记账：为论文/项目维护可回溯 timeline（备忘/里程碑/状态）。

    Args:
        paper_id: 论文/项目标识。
        action: `read`(读取) / `note`(备忘) / `milestone`(里程碑) / `status`(状态)。
        note: 备忘/说明文本。
        milestone: 里程碑标识（如 1.0.0、方案评审）。
        status: 状态描述（如 构思/实验/写作/已投稿/返修）。
    """
    from sciforge.core import get_layout
    from sciforge.core.memory import project_memory as _impl

    return _impl(paper_id=paper_id, layout=get_layout(), action=action,
                 note=note, milestone=milestone, status=status).to_dict()


@mcp.tool()
def review_code(task_id: str) -> dict:
    """复现代化码静态点评：对任务下的 .py 做风格/风险/可复现性检查。

    Args:
        task_id: 已生成代码的复现任务 ID。
    """
    from sciforge.core import get_layout
    from sciforge.reproduce.codereview import review_code as _impl

    return _impl(task_id=task_id, layout=get_layout()).to_dict()


@mcp.tool()
def science_list_dbs(domain: str = "") -> dict:
    """列出当前可用的科学数据库（跨 7 大领域，共 46 个），可按领域筛选。

    Args:
        domain: 可选领域筛选，如 literature/proteins/chemistry/genomics/
            pathways/omics/datasets；留空则列出全部。
    """
    from sciforge.science.api import science_list_dbs as _impl
    return _impl(domain=domain)


@mcp.tool()
def science_search(database: str, query: str, limit: int = 5) -> dict:
    """在指定科学数据库中进行关键词检索。

    Args:
        database: 数据库标识（如 openalex/uniprot/chembl），先用
            science_list_dbs 查看全部。
        query: 检索关键词。
        limit: 返回条数上限，默认 5。
    """
    from sciforge.science.api import science_search as _impl
    return _impl(database=database, query=query, limit=limit)


@mcp.tool()
def science_fetch(database: str, id: str, format: str = "") -> dict:
    """按记录 ID 从指定科学数据库获取单条完整记录。

    Args:
        database: 数据库标识。
        id: 记录 ID（如 P53_HUMAN / 1ABC / W123456789）。
        format: 期望返回格式，留空用默认。
    """
    from sciforge.science.api import science_fetch as _impl
    return _impl(database=database, id=id, format=format)


@mcp.tool()
def science_cross_lookup(query: str, databases: list[str] | None = None,
                         limit: int = 5) -> dict:
    """跨多个科学数据库联合查询同一关键词。

    Args:
        query: 检索关键词。
        databases: 可选，限定查询的数据库列表；留空则全库搜索。
        limit: 每个库返回条数上限，默认 5。
    """
    from sciforge.science.api import science_cross_lookup as _impl
    return _impl(query=query, databases=databases, limit=limit)


@mcp.tool()
def science_batch_search(query: str, databases: list[str] | None = None,
                         limit: int = 10) -> dict:
    """批量跨库检索：在多个数据库上并行执行同一查询并汇总结果。

    Args:
        query: 检索关键词。
        databases: 可选，要检索的数据库列表；留空则覆盖主要库。
        limit: 每个库返回条数上限，默认 10。
    """
    from sciforge.science.api import science_batch_search as _impl
    return _impl(query=query, databases=databases, limit=limit)


@mcp.resource("science://databases")
def science_databases_resource() -> dict:
    from sciforge.science import DOMAINS
    from sciforge.science.api import science_list_dbs
    return {"databases": science_list_dbs()["databases"], "domains": DOMAINS}


@mcp.resource("science://databases/{domain}")
def science_domain_resource(domain: str) -> dict:
    from sciforge.science.api import science_list_dbs
    return science_list_dbs(domain=domain)


@mcp.tool()
def ref_to_bibtex(doi: str) -> dict:
    """按 DOI 生成 BibTeX 条目。

    Args:
        doi: DOI 标识（含 10.xxxx 前缀）。
    """
    from sciforge.research.references import ref_to_bibtex as _impl
    return _impl(doi=doi)


@mcp.tool()
def batch_ref_export(text: str) -> dict:
    """批量导出参考文献：解析文本中的 DOI/引用，转成 BibTeX 条目。

    Args:
        text: 一段任意文本，内含一个或多个 DOI 或引用信息。
    """
    from sciforge.research.references import batch_ref_export as _impl
    return _impl(text=text)


@mcp.tool()
def recommend_papers(topic: str, limit: int = 5, sources: list[str] | None = None) -> dict:
    """围绕研究主题推荐论文。

    Args:
        topic: 研究方向/主题/关键词。
        limit: 返回条数上限，默认 5。
        sources: 可选来源过滤，留空用默认源。
    """
    from sciforge.research.recommender import recommend_papers as _impl
    return _impl(topic=topic, limit=limit, sources=sources)


@mcp.tool()
def run_panel(
    text: str,
    mode: str = "full",
    journal: str = "",
    design: str = "",
    adjudications: dict | None = None,
    author_response: str = "",
    gold_set: list | None = None,
    paper_id: str = "",
    layout=None,
) -> dict:
    """多视角同行评审面板（7 席位：field_analyst/eic/methodology_R1/domain_R2/perspective_R3/devils_advocate/editorial_synthesizer）。

    Args:
        text: 论文全文（必填）。
        mode: 运行模式，`full`/`quick`/`re-review`/`methodology_focus`/`calibration`，默认 full。
        journal: 目标期刊名（用于 eic journal-fit），可选。
        design: 研究设计描述（如 "randomized controlled trial"），用于 validators 指南选择，可选。
        adjudications: CRITICAL 裁决字典 {issue_id: adjudication}，adjudication ∈ {addressed, countered, unaddressed, wontfix}。
        author_response: 作者回应文本（re-review 模式用）。
        gold_set: calibration 模式用的金标准集合 [{text, verdict}, ...]。
        paper_id / layout: 给定时落盘 projects/{paper_id}/research/review_*.

    Returns:
        dict：{ok, verdict, phases: {phase1, phase2}, decision, ...}。
    """
    from sciforge.review.panel import run_panel as _impl
    from sciforge.core import get_layout

    return _impl(
        text=text,
        mode=mode,
        journal=journal,
        design=design,
        adjudications=adjudications,
        author_response=author_response,
        gold_set=gold_set,
        paper_id=paper_id,
        layout=layout or get_layout(),
    )


@mcp.tool()
def validate_review_intake(intake: dict) -> dict:
    """评审准入门：校验评审请求是否满足本地评审前置条件（fail-closed）。

    Args:
        intake: 评审请求字典，含 paper_id, mode, authorization, conflict_of_interest, external_services。

    Returns:
        dict：{ok, status (READY_FOR_LOCAL_REVIEW/BLOCKED), paper_id, mode, blockers, warnings}。
    """
    from sciforge.review.validators import validate_review_intake as _impl

    return _impl(intake)


@mcp.tool()
def select_reporting_guidelines(design: str, text: str = "", as_of: str = "") -> dict:
    """按研究设计选择报告指南并做覆盖审计（非计分、带日期）。

    Args:
        design: 研究设计描述（如 "randomized controlled trial"），空则从 text 前 2000 字探测。
        text: 论文正文（用于覆盖审计）。
        as_of: 审计日期（ISO 格式），缺省取今天。

    Returns:
        dict：{ok, selected, probe_source, coverage, coverage_summary, text_provided, note, audit_date}。
    """
    from sciforge.review.validators import select_reporting_guidelines as _impl

    return _impl(design=design, text=text, as_of=as_of)


@mcp.tool()
def validate_claims_evidence(claims: list, evidence: list) -> dict:
    """claim/evidence 对齐矩阵：每条 claim 判定 ALIGNED / PARTIAL / UNSUPPORTED。

    Args:
        claims: [{"id", "text", "requires_evidence?"}] 或纯字符串列表。
        evidence: [{"id", "text"}] 或纯字符串列表。

    Returns:
        dict：{ok, n_claims, n_evidence, matrix, summary}。
    """
    from sciforge.review.validators import validate_claims_evidence as _impl

    return _impl(claims=claims, evidence=evidence)


@mcp.tool()
def review_panel_intake(intake: dict) -> dict:
    """评审准入门（兼容旧名，等同 validate_review_intake）。

    Args:
        intake: 同 validate_review_intake。

    Returns:
        dict：同 validate_review_intake。
    """
    from sciforge.review.validators import validate_review_intake as _impl

    return _impl(intake)


@mcp.tool()
def select_guidelines(design: str, text: str = "", as_of: str = "") -> dict:
    """报告指南选择（兼容旧名，等同 select_reporting_guidelines）。

    Args:
        design: 研究设计描述。
        text: 论文正文。
        as_of: 审计日期。

    Returns:
        dict：同 select_reporting_guidelines。
    """
    from sciforge.review.validators import select_reporting_guidelines as _impl

    return _impl(design=design, text=text, as_of=as_of)


@mcp.tool()
def claims_evidence_matrix(claims: list, evidence: list) -> dict:
    """claim/evidence 对齐矩阵（兼容旧名，等同 validate_claims_evidence）。

    Args:
        claims: claim 列表。
        evidence: evidence 列表。

    Returns:
        dict：同 validate_claims_evidence。
    """
    from sciforge.review.validators import validate_claims_evidence as _impl

    return _impl(claims=claims, evidence=evidence)


@mcp.tool()
def verify(text: str, sources: dict | None = None) -> dict:
    """claim→source 核验：解析 doc.md 中 claims + 引文（含锚点），5 类锚点分类，输出 gate_refuse。

    Args:
        text: 待核验文本（doc.md 全文）。
        sources: 可选，外部来源索引 {anchor_key: source_text}。

    Returns:
        dict：{ok, gate_refuse, findings, summary, offline}。
    """
    from sciforge.claims.verify import verify as _impl

    return _impl(text=text, sources=sources)


@mcp.tool()
def gate_2_5(context: dict) -> dict:
    """完整性门 Stage 2.5：代码生成 → 执行之间的完整性门。

    Args:
        context: {code, plan}。

    Returns:
        dict：{stage, passed, blocked_patterns, checks, bypassed}。
    """
    from sciforge.claims.gates import gate_2_5 as _impl

    return _impl(context)


@mcp.tool()
def gate_4_5(context: dict) -> dict:
    """完整性门 Stage 4.5：结果 → 论文/交付之间的完整性门。

    Args:
        context: {results, runs, claims, doc_text, negative_results}。

    Returns:
        dict：{stage, passed, blocked_patterns, checks, bypassed}。
    """
    from sciforge.claims.gates import gate_4_5 as _impl

    return _impl(context)


@mcp.tool()
def run_gates(context: dict) -> dict:
    """一次性跑两道完整性门（2.5 + 4.5）。

    Args:
        context: 同时包含 gate_2_5 和 gate_4_5 所需字段。

    Returns:
        dict：{"2.5": ..., "4.5": ...}。
    """
    from sciforge.claims.gates import run_gates as _impl

    return _impl(context)


@mcp.tool()
def request_bypass(gate: dict, reason: str) -> dict:
    """fail-closed bypass：无理由拒绝放行；有理由记录放行。

    Args:
        gate: gate_2_5/gate_4_5/run_gates 返回的 gate 字典。
        reason: 放行理由（必填，fail-closed）。

    Returns:
        dict：{allowed, stage, bypassed, bypass_reason, error}。
    """
    from sciforge.claims.gates import request_bypass as _impl

    return _impl(gate=gate, reason=reason)


@mcp.tool()
def build_passport(
    task_id: str,
    results: dict | None = None,
    runs: list | None = None,
    claims: list | None = None,
    gate_results: dict | None = None,
    hypothesis: str = "",
    negative_results: list | None = None,
    doc_text: str = "",
    as_of: str = "",
) -> dict:
    """Material Passport（per-run artifact）：含 experiment provenance + claim 审计。

    Args:
        task_id: 任务标识。
        results: 实验结果 dict。
        runs: 运行记录列表。
        claims: claim 列表。
        gate_results: run_gates 返回的双门结果。
        hypothesis: 初始假设。
        negative_results: 反面证据列表。
        doc_text: 论文全文（用于 claim 审计）。
        as_of: 生成日期（ISO），缺省今天。

    Returns:
        dict：Material Passport artifact。
    """
    from sciforge.claims.gates import build_passport as _impl

    return _impl(
        task_id=task_id,
        results=results,
        runs=runs,
        claims=claims,
        gate_results=gate_results,
        hypothesis=hypothesis,
        negative_results=negative_results,
        doc_text=doc_text,
        as_of=as_of,
    )


@mcp.tool()
def journal_fit(paper_text: str, venue: str) -> dict:
    """journal-fit 评分：论文与目标期刊/会议的匹配度（领域/体裁/方法/结构/合规）。

    Args:
        paper_text: 论文全文。
        venue: 目标期刊/会议名（如 Nature, Cell, NeurIPS）。

    Returns:
        dict：{ok, venue, score, breakdown, gaps, recommendations}。
    """
    from sciforge.venue.fit import journal_fit as _impl

    return _impl(paper_text=paper_text, venue=venue)


@mcp.tool()
def list_disciplines(domain: str = "") -> dict:
    """列出当前注册的学科（自动发现，零注册即可发现）。

    Args:
        domain: 可选领域筛选，预留参数（当前忽略，供未来按领域分组）。

    Returns:
        dict：{ok, disciplines: [学科名列表]}。
    """
    from sciforge.disciplines import list_disciplines as _impl

    return {"ok": True, "disciplines": _impl()}


@mcp.tool()
def get_discipline(name: str) -> dict:
    """获取指定学科的完整配置（结构体裁/引用样式/报告标准/顶刊/单位公式）。

    Args:
        name: 学科名（如 mathematics, physics, medicine）。

    Returns:
        dict：学科配置对象。
    """
    from dataclasses import asdict

    from sciforge.disciplines import get_discipline as _impl
    from sciforge.formal.lean import is_lean_capable

    d = _impl(name)
    if d is None:
        return {"ok": False, "error": f"未知学科: {name}"}
    out = {"ok": True, "discipline": asdict(d)}
    out["discipline"]["formal_lean"] = is_lean_capable(d.name)
    return out


@mcp.tool()
def prisma_review(topic: str, hits: list[dict] | None = None,
                  databases: list[str] | None = None, limit: int = 10,
                  include_keywords: list[str] | None = None,
                  exclude_keywords: list[str] | None = None,
                  paper_id: str = "", persist: bool = False) -> dict:
    """PRISMA 系统综述：7 阶段协议（规划→多库检索→筛选→全文评估→主题综合→引文核验→文档生成），带流程计数。

    Args:
        topic: 综述主题（检索查询语句）。
        hits: 预取检索结果（可选，给定则跳过检索阶段）。
        databases: 检索库列表（不足 3 个自动补默认库）。
        limit: 每库检索条数上限，默认 10。
        include_keywords: title/abstract 纳入关键词（未命中即排除）。
        exclude_keywords: title/abstract 排除关键词（命中即排除）。
        paper_id: 项目标识（persist=True 时落盘）。
        persist: 是否落盘 prisma.json/md，默认 False。

    Returns:
        dict：{ok, topic, counts, included, themes, verification, queries, phases, notes, offline}。
    """
    from sciforge.core import get_layout
    from sciforge.research.prisma import flow as _impl

    layout = get_layout() if (persist and paper_id) else None
    return _impl(topic=topic, hits=hits, databases=databases, limit=limit,
                 include_keywords=include_keywords, exclude_keywords=exclude_keywords,
                 paper_id=paper_id, layout=layout, persist=persist)


@mcp.tool()
def convert_citation(bibtex: str, style: str = "apa") -> dict:
    """引用样式转换：解析 BibTeX 条目并渲染为指定样式。

    Args:
        bibtex: BibTeX 条目文本（@article{...} 等）。
        style: 目标样式，可选 apa / chicago-notes / chicago-author-date /
            mla / ieee / vancouver，默认 apa。

    Returns:
        dict：{ok, style, citation, missing}。missing 为缺字段清单（优雅降级标注 (missing)）。
    """
    from sciforge.research.styles import parse_bibtex, render

    cit = parse_bibtex(bibtex or "")
    return render(cit, style)


@mcp.tool()
def convert_citation_all(bibtex: str) -> dict:
    """引用样式一键转换：BibTeX → 全部 6 种样式（APA/Chicago×2/MLA/IEEE/Vancouver）。

    Args:
        bibtex: BibTeX 条目文本。

    Returns:
        dict：{ok, styles: {style: rendered}, missing}。
    """
    from sciforge.research.styles import parse_bibtex, render_all

    return render_all(parse_bibtex(bibtex or ""))


@mcp.tool()
def revision_coach(comments_text: str, paper_id: str = "") -> dict:
    """修订教练：评审意见 → 结构化路线图（comment→类型 CRITICAL/MAJOR/MINOR→位置→回应计划）。

    Args:
        comments_text: 评审意见原文（多条意见用编号/空行分隔）。
        paper_id: 可选，给定时落盘 rebuttal_plan.json。

    Returns:
        dict：{ok, total, roadmap, summary}。
    """
    from sciforge.core import get_layout
    from sciforge.research.rebuttal import revision_coach as _impl

    layout = get_layout() if paper_id else None
    return _impl(comments_text, paper_id=paper_id, layout=layout)


@mcp.tool()
def rebuttal_audit(rebuttal_text: str, comments: str, paper_id: str = "") -> dict:
    """rebuttal 审计：逐条检查 rebuttal 是否回应了每条评审意见（fail-closed）。

    Args:
        rebuttal_text: rebuttal 草稿全文。
        comments: 评审意见原文。
        paper_id: 可选，给定时落盘 rebuttal_audit.json。

    Returns:
        dict：{ok, total, addressed, unaddressed, coverage, pass}。
    """
    from sciforge.core import get_layout
    from sciforge.research.rebuttal import rebuttal_audit as _impl

    layout = get_layout() if paper_id else None
    return _impl(rebuttal_text, comments, paper_id=paper_id, layout=layout)


@mcp.tool()
def detect_style(text: str) -> dict:
    """机器文风检测：hedging 密度 + 模板化句式 + 空洞连接词 → 0-100 分 + 证据列表。

    Args:
        text: 待检文本（论文正文或章节）。

    Returns:
        dict：{ok, score, sentences, metrics, evidence}。分数越高越像机器生成。
    """
    from sciforge.research.quality import detect_style as _impl

    return _impl(text)


@mcp.tool()
def claim_strength(text: str) -> dict:
    """claim-strength ladder：检测表述强度（associated<predicts<causes）与无授权的强度上移。

    Args:
        text: 待检文本。

    Returns:
        dict：{ok, max_level, claims, escalations}。
    """
    from sciforge.research.quality import claim_strength as _impl

    return _impl(text)


@mcp.tool()
def calibrate_style(text: str) -> dict:
    """风格校准：从已有正文学习作者声音画像（句长分布/用词偏好/结构习惯）。

    Args:
        text: 已有正文（如 doc.md 全文）。

    Returns:
        dict：{ok, sentences, tokens, structure}。画像可用于 score_style_text 评分。
    """
    from sciforge.research.stylecal import learn_style as _impl

    return _impl(text)


@mcp.tool()
def score_style_text(text: str, profile: dict) -> dict:
    """文风评分：新文本与作者画像的相似度（0-100，越高越接近作者声音）。

    Args:
        text: 待评文本。
        profile: calibrate_style 产出的画像 dict。

    Returns:
        dict：{ok, score, components, verdict}。
    """
    from sciforge.research.stylecal import score_text as _impl

    return _impl(text, profile)


@mcp.tool()
def verify_citation(doi: str) -> dict:
    """引用核验：核验单个 DOI 是否真实存在（Crossref）。离线可用、免 key。

    Args:
        doi: 待核验的 DOI（如 "10.1038/s41586-020-2649-2"）。

    Returns:
        dict：{ok, doi, reason, checked_at}。
    """
    from sciforge.research.verify import verify_citation as _impl

    return _impl(doi)


@mcp.tool()
def verify_claim(claim: str, topic: str = "", limit: int = 5) -> dict:
    """主张核验：检索 OpenAlex 支持证据并判定 SUPPORTED/PARTIAL/UNSUPPORTED。离线可用、免 key。

    Args:
        claim: 待核验的主张/论断文本。
        topic: 检索主题（为空时用 claim 前 80 字符）。
        limit: 检索条数上限。

    Returns:
        dict：{ok, claim, evidence, verdict, notes}。
    """
    from sciforge.research.verify import verify_claim as _impl

    return _impl(claim, topic=topic, limit=limit)


@mcp.tool()
def verify_reference_list(refs: list[str]) -> dict:
    """批量引用核验：逐条核验参考文献 DOI。离线可用、免 key。

    Args:
        refs: DOI 字符串列表。

    Returns:
        dict：{ok, total, valid, invalid, notes}。
    """
    from sciforge.research.verify import verify_reference_list as _impl

    return _impl(refs)


@mcp.tool()
def paper_metadata(doi: str) -> dict:
    """论文元数据：经 Crossref 获取标题/作者/年份/期刊/摘要。离线可用、免 key。

    Args:
        doi: 论文 DOI。

    Returns:
        dict：{ok, title, authors, year, venue, doi, url, abstract, notes}。
    """
    from sciforge.research.papers import paper_metadata as _impl

    return _impl(doi)


@mcp.tool()
def citation_graph(doi: str, depth: int = 1) -> dict:
    """引用图谱：经 OpenAlex 获取被引数与参考文献。离线可用、免 key。

    Args:
        doi: 论文 DOI。
        depth: 展开深度（当前实现仅一层）。

    Returns:
        dict：{ok, root, citing_count, referenced, notes}。
    """
    from sciforge.research.papers import citation_graph as _impl

    return _impl(doi, depth=depth)


@mcp.tool()
def download_paper_pdf(doi: str, out_dir: str = "") -> dict:
    """论文 PDF 下载：经 OpenAlex OA 定位并下载开放获取 PDF。离线可用、免 key。

    Args:
        doi: 论文 DOI。
        out_dir: 保存目录（默认当前目录）。

    Returns:
        dict：{ok, path, source, size_bytes, notes}。
    """
    from sciforge.research.papers import download_paper_pdf as _impl

    return _impl(doi, out_dir=out_dir)


@mcp.tool()
def scout_topic(topic: str, limit: int = 10) -> dict:
    """主题侦察：多源聚合检索 + 去重 + 评分排序（被引/新近度/关键词）。离线可用、免 key。

    Args:
        topic: 检索主题/关键词。
        limit: 每源检索条数上限。

    Returns:
        dict：{ok, topic, total, ranked, notes}。
    """
    from sciforge.research.scout import scout_topic as _impl

    return _impl(topic, limit=limit)


@mcp.tool()
def scout_compare(topics: list[str], limit: int = 5) -> dict:
    """主题对比：多主题横向对比（按命中数降序）。离线可用、免 key。

    Args:
        topics: 主题列表。
        limit: 每主题检索条数上限。

    Returns:
        dict：{ok, topics, comparison, notes}。
    """
    from sciforge.research.scout import scout_compare as _impl

    return _impl(topics, limit=limit)


@mcp.tool()
def rag_answer(question: str, topic: str = "", limit: int = 5) -> dict:
    """检索增强问答：检索相关文献并用本地模板合成答案（无 LLM）。离线可用、免 key。

    Args:
        question: 用户问题。
        topic: 检索主题（为空时用问题前 80 字符）。
        limit: 检索条数上限。

    Returns:
        dict：{ok, question, sources, answer, method, notes}。
    """
    from sciforge.research.rag import rag_answer as _impl

    return _impl(question, topic=topic, limit=limit)


@mcp.tool()
def rag_sources(question: str, limit: int = 5) -> dict:
    """RAG 来源：仅检索并排序相关来源（按被引降序）。离线可用、免 key。

    Args:
        question: 检索问题/主题。
        limit: 检索条数上限。

    Returns:
        dict：{ok, question, sources, notes}。
    """
    from sciforge.research.rag import rag_sources as _impl

    return _impl(question, limit=limit)


@mcp.tool()
def find_code_for_paper(title: str, limit: int = 5) -> dict:
    """论文找代码：定位论文并检索关联代码/数据集（HuggingFace/Zenodo）。离线可用、免 key。

    Args:
        title: 论文标题。
        limit: 代码检索条数上限。

    Returns:
        dict：{ok, paper, code_links, notes}。
    """
    from sciforge.research.code_link import find_code_for_paper as _impl

    return _impl(title, limit=limit)


@mcp.tool()
def link_papers_to_code(topic: str, limit: int = 5) -> dict:
    """主题找代码：主题论文批量关联代码/数据集。离线可用、免 key。

    Args:
        topic: 检索主题。
        limit: 论文条数上限。

    Returns:
        dict：{ok, topic, links, notes}。
    """
    from sciforge.research.code_link import link_papers_to_code as _impl

    return _impl(topic, limit=limit)


# ---------- v3 backlog: retraction / citation-context / alerts / discovery / credibility / screening ----------

def _layout_for(paper_id: str):
    from sciforge.core import get_layout

    lay = get_layout()
    lay.ensure()
    return lay


@mcp.tool()
def retraction_watch(paper_id: str, records: list, databases: list | None = None) -> dict:
    """撤稿/更正监测 + 信任评分：检测一组文献是否已被撤稿或更正，并给可解释信任分。

    Args:
        paper_id: 项目标识。
        records: DOI 字符串、标题字符串或 {doi,title} dict 的列表。
        databases: 可选数据源白名单（联网时用）。

    Returns:
        dict：{ok, checked, retracted, corrected, suspicious, works, min_trust_score, verdict, offline}。
    """
    from sciforge.research.retraction import check_works

    return check_works(
        paper_id=paper_id, layout=_layout_for(paper_id), records=records,
        sources=databases,
    ).to_dict()


@mcp.tool()
def citation_context(sentences: list, paper_id: str = "") -> dict:
    """引文上下文立场分类：判定每条引注是支持 / 对比 / 提及，附触发线索与置信度。

    Args:
        sentences: 含 [..] 引注标记的句子或段落列表。
        paper_id: 可选项目标识（提供则持久化报告）。

    Returns:
        dict：{ok, spans, counts, verdict, method}。
    """
    from sciforge.research.citation_context import classify

    layout = _layout_for(paper_id) if paper_id else None
    return classify(sentences, paper_id=paper_id, layout=layout)


@mcp.tool()
def evidence_alert(paper_id: str, query: str = "", databases: list | None = None,
                   limit: int = 25, alert_id: str = "",
                   enabled: bool | None = None) -> dict:
    """证据流监测：把已存检索式变成自更新告警，返回本次新增命中。

    Args:
        paper_id: 项目标识。
        query: 检索式（alert_id 为空时用于创建监测）。
        databases: 数据源白名单。
        limit: 单轮条数上限。
        alert_id: 既有监测 id（运行既有监测时传入）。
        enabled: 传 False 停用该监测。

    Returns:
        dict：{ok, action, id, first_seen, new, new_count, cumulative_seen}。
    """
    from sciforge.research.alerts import list_alerts, remove_alert, run_alert

    layout = _layout_for(paper_id)
    action = (query or "").strip().lower()
    if action == "list":
        return list_alerts(layout=layout, paper_id=paper_id)
    if action == "remove":
        return remove_alert(layout=layout, paper_id=paper_id,
                            alert_id=alert_id or query)
    return run_alert(layout=layout, paper_id=paper_id, query=query,
                     databases=databases, limit=limit, alert_id=alert_id,
                     enabled=enabled)


@mcp.tool()
def discovery_curve(paper_id: str, query: str, databases: list | None = None,
                    max_rounds: int = 8, min_new_per_round: int = 3,
                    limit: int = 25) -> dict:
    """迭代发现曲线 + 停止判据：逐轮检索，输出累计曲线与可辩护的饱和终止规则。

    Args:
        paper_id: 项目标识。
        query: 检索式。
        databases: 数据源白名单。
        max_rounds: 轮数上限。
        min_new_per_round: 每轮新增下限（连续 2 轮低于即判定 plateau）。
        limit: 单轮条数上限。

    Returns:
        dict：{ok, rounds, total_unique, curve, new_per_round, stop_reason}。
    """
    from sciforge.research.discovery import evaluate

    return evaluate(paper_id=paper_id, layout=_layout_for(paper_id), query=query,
                    databases=databases, max_rounds=max_rounds,
                    min_new_per_round=min_new_per_round, limit=limit)


@mcp.tool()
def credibility_score(paper_id: str, records: list) -> dict:
    """引文可信度评分：载体质量 × 引用度 × 诚信记录 × 字段完备性，附可复算 breakdown。

    Args:
        paper_id: 项目标识。
        records: 文献 dict 列表（title/doi/venue/cited_by/year/authors/status）。

    Returns:
        dict：{ok, items, ranked, mean_score}（tier A/B/C）。
    """
    from sciforge.research.credibility import score_works

    return score_works(paper_id=paper_id, layout=_layout_for(paper_id),
                       records=records)


@mcp.tool()
def blinded_screening(paper_id: str, records: list,
                      reviewer_names: list | None = None,
                      adjudications: dict | None = None) -> dict:
    """双盲独立筛选 + 冲突裁决：多筛选人 κ 一致性、冲突清单与第三方终裁。

    Args:
        paper_id: 项目标识。
        records: [{"id","title","decisions":[...]}] 形式。
        reviewer_names: 筛选人名（用于报告标签）。
        adjudications: {"<id>": "include"|"exclude"} 终裁。

    Returns:
        dict：{ok, n_items, pairwise, conflicts, kappa_overall, agreement}。
    """
    from sciforge.review.screening import screen

    return screen(paper_id=paper_id, layout=_layout_for(paper_id), records=records,
                  reviewer_names=reviewer_names, adjudications=adjudications)


@mcp.tool()
def grounded_compose(paper_id: str, sources: list, outline: list | None = None,
                     text: str = "") -> dict:
    """源约束写作：按大纲从来源生成草稿，并审计每句是否绑定来源 span（有违规则阻断）。

    Args:
        paper_id: 项目标识。
        sources: 来源列表（{id, span/text} 或字符串）。
        outline: [["小节标题", [句子/素材...]], ...]；缺省按来源逐条生成。
        text: 直接审计既有正文（提供则跳过 draft，只做 audit）。

    Returns:
        dict：{ok, draft, violations, grounded_ratio, sentences}。
        ok=False 表示存在未绑定来源的句子。
    """
    from sciforge.research.composer import audit, draft

    layout = _layout_for(paper_id)
    if text:
        return audit(paper_id=paper_id, layout=layout, text=text, sources=sources)
    d = draft(paper_id=paper_id, layout=layout, sources=sources, outline=outline)
    if not d.get("ok"):
        return d
    a = audit(paper_id=paper_id, layout=layout, text=d["draft"], sources=sources)
    a["draft"] = d["draft"]
    return a


@mcp.tool()
def screening_audit(paper_id: str, records: list,
                    reviewer_names: list | None = None,
                    adjudications: dict | None = None,
                    round_id: str = "") -> dict:
    """筛选决定审计日志：盲筛 κ + 冲突 + 终裁，导出可引用的 JSON/Markdown。

    Args:
        paper_id: 项目标识。
        records: [{"id","title","decisions":[...]}]。
        reviewer_names: 筛选人名。
        adjudications: {"<id>": "include"|"exclude"} 终裁。
        round_id: 轮次标识（用于审计日志）。

    Returns:
        dict：{ok, round_id, counts, decisions, markdown, kappa_overall}。
    """
    from sciforge.review.screening import export_audit_log

    return export_audit_log(paper_id=paper_id, layout=_layout_for(paper_id),
                           records=records, reviewer_names=reviewer_names,
                           adjudications=adjudications, round_id=round_id)


@mcp.tool()
def evidence_grade(paper_id: str, outcomes: list, rob: dict | None = None) -> dict:
    """证据权重层：RoB2/ROBINS-I 偏倚汇总 + GRADE 确定性分级（降级/升级因素可复算）。

    Args:
        paper_id: 项目标识。
        outcomes: [{outcome, design, downgrades, upgrades}]。
            design: rct / cohort / case-control / case series ...
            downgrades: risk_of_bias / inconsistency / indirectness /
                        imprecision / publication_bias
            upgrades: large_effect / dose_response / confounding_would_reduce
        rob: {"tool": "rob2"|"robins-i", "domains": {"D1_...": "y"|"py"|"pn"|"n"|"ni"}}。

    Returns:
        dict：{ok, rows(含 start/downgrades/upgrades/certainty), rob, summary}。
    """
    from sciforge.research.grade import grade

    return grade(paper_id=paper_id, layout=_layout_for(paper_id),
                 outcomes=outcomes, rob=rob)


@mcp.tool()
def screening_triage(paper_id: str, records: list,
                     saturation_window: int = 10) -> dict:
    """主动学习式筛选分流：按启发式信息量排「先看谁」，并给饱和提示。

    Args:
        paper_id: 项目标识。
        records: [{"id","title","abstract","doi","cited_by","year","decisions"}]。
        saturation_window: 连续排除多少条触发饱和提示。

    Returns:
        dict：{ok, queue(按 score 降序), included_count, excluded_count,
               unresolved_count, saturation_note, method}。
    """
    from sciforge.research.triage import triage

    return triage(paper_id=paper_id, layout=_layout_for(paper_id),
                  records=records, saturation_window=saturation_window)


@mcp.tool()
def read(path: str, offset: int = 1, limit: int = 2000) -> dict:
    """读文件或目录（OpenCode read 语义）。

    每次返回一页：默认至多 2000 行（上限 2000），文本行带 1 基行号前缀
    `N: content`；目录每行一个条目。offset/limit 分段读大文件；
    返回 `next` 指示下一页起点；二进制文件报错。

    Args:
        path: 文件或目录路径。
        offset: 起始行/条目（1 基），默认 1。
        limit: 最大行数/条目数（默认且上限 2000）。

    Returns:
        dict：{ok, path, type, content, next, total_lines} 或 {ok: False, error}。
    """
    from sciforge.agent import fs as _impl

    return _impl.read_file(path, offset=offset, limit=limit)


@mcp.tool()
def write(path: str, content: str) -> dict:
    """写文件到本地文件系统，已存在则覆盖（OpenCode write 语义）。

    缺失的父目录自动创建。新建文件或整体覆盖用本工具；局部修改用 edit。

    Args:
        path: 目标文件路径。
        content: 要写入的内容。

    Returns:
        dict：{ok, path, existed, message} 或 {ok: False, error}。
    """
    from sciforge.agent import fs as _impl

    return _impl.write_file(path, content)


@mcp.tool()
def edit(path: str, old_string: str, new_string: str,
         replace_all: bool = False) -> dict:
    """精确查找替换文件内容（OpenCode edit 语义）。

    oldString 必须与文件内容精确匹配（含缩进）。默认必须唯一命中；
    命中多次时需补充上下文或设 replace_all=true。0 命中时给出空白容错建议。

    Args:
        path: 要编辑的文件。
        old_string: 查找并替换的精确文本。
        new_string: 替换为的文本（必须与 old_string 不同）。
        replace_all: 替换全部出现；默认 false（要求唯一命中）。

    Returns:
        dict：{ok, path, replacements, message} 或 {ok: False, error}。
    """
    from sciforge.agent import fs as _impl

    return _impl.edit_file(path, old_string, new_string, replace_all=replace_all)


@mcp.tool()
def shell(command: str, workdir: str = "", timeout_ms: int = 120000) -> dict:
    """执行 shell 命令（OpenCode shell 语义；需审批）。

    组合 stdout+stderr；全量输出落盘，返回有界尾部（截断时附全量输出路径）。

    Args:
        command: shell 命令串。
        workdir: 工作目录；默认当前目录。尽量在此参数指定而非命令内 cd。
        timeout_ms: 超时毫秒（1000-600000），默认 120000。

    Returns:
        dict：{ok, exit_code, duration_ms, output, truncated, full_output_path}。
    """
    from sciforge.agent import shell as _impl

    return _impl.run_shell(command, workdir=workdir, timeout_ms=timeout_ms)


@mcp.tool()
def glob(pattern: str, path: str = "", hidden: bool = False,
         limit: int = 100) -> dict:
    """按 glob 模式匹配文件（OpenCode glob 语义；`**` 跨层级）。

    结果按修改时间排序（常用文件优先）。跳过 .git/node_modules 等。

    Args:
        pattern: glob 模式（如 "**/*.ts"）。
        path: 搜索目录；默认当前目录。
        hidden: 包含隐藏文件/目录（默认 false）。
        limit: 最大返回数（默认 100，上限 1000）。

    Returns:
        dict：{ok, pattern, count, files: [相对路径], truncated}。
    """
    from sciforge.agent import fsindex as _impl

    return _impl.glob_files(pattern, path=path, hidden=hidden, limit=limit)


@mcp.tool()
def grep(pattern: str, path: str = "", include: str = "",
         literal: bool = False, case_sensitive: bool = False,
         context: int = 0) -> dict:
    """递归搜索文件内容，正则或字面量（OpenCode grep 语义）。

    输出 `文件:行号: 内容`；默认大小写不敏感；跳过二进制与常见垃圾目录。

    Args:
        pattern: 正则或字面文本。
        path: 搜索的文件或目录；默认当前目录。
        include: 文件名 glob 过滤（如 "*.py" 或 "*.{ts,tsx}"）。
        literal: true 时按字面量匹配（默认 false）。
        case_sensitive: 大小写敏感（默认 false）。
        context: 每条命中附带上下文行数（0-5，默认 0）。

    Returns:
        dict：{ok, pattern, matches: [{file, line, text}], count, truncated}。
    """
    from sciforge.agent import fsindex as _impl

    return _impl.grep_search(pattern, path=path, include=include, literal=literal,
                             case_sensitive=case_sensitive, context=context)


@mcp.tool()
def web_fetch(url: str, timeout: int = 30, format: str = "markdown") -> dict:
    """抓取 http(s) URL，返回 Markdown/纯文本/HTML（OpenCode webfetch 语义）。

    HTML 默认转 Markdown（标题/链接/列表/代码/表格）；非 HTML 文本原样返回。

    Args:
        url: HTTP/HTTPS URL。
        timeout: 超时秒数（5-120），默认 30。
        format: text / markdown / html，默认 markdown。

    Returns:
        dict：{ok, url, final_url, status, content_type, format, bytes, text}。
    """
    from sciforge.agent import web as _impl

    return _impl.fetch_url(url, timeout=timeout, format=format)


@mcp.tool()
def web_search(query: str, limit: int = 8) -> dict:
    """通用网页搜索（OpenCode websearch 语义；DuckDuckGo 免 key 兜底）。

    Args:
        query: 搜索关键词。
        limit: 结果上限 1-20，默认 8。

    Returns:
        dict：{ok, query, provider, results: [{title, url, snippet}], count}。
    """
    from sciforge.agent import web as _impl

    return _impl.search_web(query, limit=limit)


@mcp.tool()
def skill_list() -> dict:
    """列出已安装 Skill（~/.sciforge-desktop/skills/；桌面 skill_install 安装）。

    Returns:
        dict：{ok, skills_dir, count, skills: [{name, description, path, chars}]}。
    """
    from sciforge.workbench import skills as _impl

    return _impl.list_skills()


@mcp.tool()
def skill_read(name: str) -> dict:
    """读取已安装 Skill 的 SKILL.md 全文（含 frontmatter），供按需加载流程。

    Args:
        name: Skill 名（见 skill_list）。

    Returns:
        dict：{ok, name, path, content} 或 {ok: False, error}。
    """
    from sciforge.workbench import skills as _impl

    return _impl.read_skill(name)


@mcp.tool()
def bibtex_import(bibtex_text: str) -> dict:
    """解析 BibTeX 文本（Zotero/文献管理器导出的 .bib）→ 文献卡片列表。

    自写解析器：@type{key, field = {value}}，支持嵌套花括号/引号值/数字值。

    Args:
        bibtex_text: .bib 文件内容（可多条目）。

    Returns:
        dict：{ok, count, cards: [{key, type, title, authors, year, venue, doi, bibtex}]}。
    """
    from sciforge.workbench import bibtex_import as _impl

    return _impl.import_bibtex(bibtex_text)


@mcp.tool()
def review_align(text: str, comments: list) -> dict:
    """审稿意见与原文逐句对照：每条意见 → 最相关原句 + 行号 + 重合度。

    Args:
        text: 原文全文。
        comments: 审稿意见列表（字符串或 {text} 对象数组）。

    Returns:
        dict：{ok, alignments: [{comment, line, sentence, score, weak}], count, sentences}。
    """
    from sciforge.workbench import align as _impl

    return _impl.align_review(text, comments)


@mcp.tool()
def csl_json_import(csl_text: str) -> dict:
    """导入 Zotero CSL JSON → 文献卡片（补齐 bibtex_import 的另一半格式）。

    Args:
        csl_text: CSL JSON 文本（数组或单对象）。

    Returns:
        dict：{ok, count, cards: [{key, type, title, authors, year, venue, doi, url}]}。
    """
    from sciforge.workbench import archive as _impl

    return _impl.import_csl_json(csl_text)


@mcp.tool()
def archive_search(query: str, sessions: list = None, projects: list = None,
                   lit_cards: list = None, skills: list = None,
                   limit: int = 30) -> dict:
    """统一研究档案检索：跨会话、课题时间线、文献卡片、Skill 四类存储。

    Args:
        query: 检索关键词。
        sessions: [{name, messages: [{text, ts}]}]（可选）。
        projects: [{name, timeline: [{name, text, result, ts}]}]（可选）。
        lit_cards: [{title, authors, year, venue, doi}]（可选）。
        skills: [{name, description}]（可选）。
        limit: 命中上限，默认 30。

    Returns:
        dict：{ok, query, hits: [{kind, title, snippet, source, ts}], total}。
    """
    from sciforge.workbench import archive as _impl

    return _impl.archive_search(query, sessions or [], projects or [],
                                lit_cards or [], skills or [], limit=limit)


@mcp.tool()
def project_report(project: dict) -> dict:
    """课题 → 结题报告骨架（Markdown）：时间线汇总、工具使用、验证率、产出清单。

    Args:
        project: {name, data: {timeline: [{t, name, ok, text, ts}]}}（课题文档）。

    Returns:
        dict：{ok, markdown, path（落盘路径，可能为空）, stats}。
    """
    from sciforge.workbench import archive as _impl

    return _impl.build_project_report(project)


@mcp.tool()
def lit_merge(cards: list) -> dict:
    """文献卡片去重合并：DOI 相同或标题归一化相同视为同条，字段取并集。

    Args:
        cards: 文献卡片列表（与文献卡片库同构）。

    Returns:
        dict：{ok, count, duplicates, cards}。
    """
    from sciforge.workbench import archive as _impl

    return _impl.lit_merge(cards)


@mcp.tool()
def research_pipeline(topic: str, corpus: dict = None) -> dict:
    """开题编排：topic + 本地语料 → 研究简报（代表文献/年份覆盖/缺口/建议工具链）。

    Args:
        topic: 研究主题。
        corpus: {lit_cards: [...], notes: [str]}（可选）。

    Returns:
        dict：{ok, brief: {topic, top_papers, gaps, suggested_tools, ...}}。
    """
    from sciforge.workbench import lab as _impl

    return _impl.research_pipeline(topic, corpus)


@mcp.tool()
def citation_extract(text: str) -> dict:
    """从论文文本的 References 段提取结构化引文（[n] 编号行）。

    Args:
        text: 论文全文或 References 段（PDF 复制粘贴即可）。

    Returns:
        dict：{ok, count, duplicates, cards: [{key, title, year, raw}]}。
    """
    from sciforge.workbench import lab as _impl

    return _impl.citation_extract(text)


@mcp.tool()
def text_overlap(a: str, b: str) -> dict:
    """两段文本重合检测：3-gram Jaccard/Dice + 公共片段（自查重复率/审稿比对）。

    Args:
        a: 文本 A。
        b: 文本 B。

    Returns:
        dict：{ok, jaccard, dice, shared_grams, level}。
    """
    from sciforge.workbench import lab as _impl

    return _impl.text_overlap(a, b)


@mcp.tool()
def gantt_plan(tasks: list, start: str = "") -> dict:
    """研究排期：任务/里程碑 → 甘特网格（周刻度，串行铺排）。

    Args:
        tasks: [{name, weeks, milestone?}]。
        start: 起始日 YYYY-MM-DD（默认今天）。

    Returns:
        dict：{ok, total_weeks, tasks: [{name, start_week, weeks, start, end, milestone}]}。
    """
    from sciforge.workbench import lab as _impl

    return _impl.gantt_plan(tasks, start=start)


@mcp.tool()
def hypothesis_list() -> dict:
    """列出全部科研假设及其证据与状态。"""
    from sciforge.workbench import lab as _impl

    return _impl.hypothesis_list()


@mcp.tool()
def hypothesis_update(hid: str, statement: str = "", status: str = "",
                      evidence: str = "") -> dict:
    """登记/更新科研假设（status ∈ proposed/testing/supported/refuted，证据追加）。

    Args:
        hid: 假设 ID（如 H1）。
        statement: 假设陈述（新登记时必填）。
        status: 状态（可选）。
        evidence: 追加的证据描述（可选）。

    Returns:
        dict：{ok, hypothesis, count}。
    """
    from sciforge.workbench import lab as _impl

    return _impl.hypothesis_update(hid, statement=statement, status=status,
                                   evidence=evidence)


@mcp.tool()
def data_profile(csv_text: str) -> dict:
    """CSV 数据体检：列类型/缺失率/数值摘要/恒定列警告。

    Args:
        csv_text: CSV 文本（含表头）。

    Returns:
        dict：{ok, rows, columns, profile: [{column, type, missing, mean...}], warnings}。
    """
    from sciforge.workbench import lab as _impl

    return _impl.data_profile(csv_text)


@mcp.tool()
def experiment_log(name: str, params: dict = None, result: str = "",
                   metrics: dict = None, hid: str = "") -> dict:
    """登记一次实验（参数/结果/指标 → JSONL 台账，可对比可导出；hid 关联假设）。

    Args:
        name: 实验名。
        params: 参数 dict（可选）。
        result: 结论一句话（可选）。
        metrics: 指标 dict（可选）。
        hid: 关联假设 ID（可选，对应 hypothesis_update 的 hid，如 H1）。

    Returns:
        dict：{ok, experiment}。
    """
    from sciforge.workbench import lab as _impl

    return _impl.experiment_log(name, params=params, result=result, metrics=metrics, hid=hid)


@mcp.tool()
def experiment_list(name: str = "") -> dict:
    """实验台账列表（可按实验名过滤，最近 50 条）。"""
    from sciforge.workbench import lab as _impl

    return _impl.experiment_list(name)


@mcp.tool()
def df_to_latex(csv_text: str, caption: str = "", label: str = "") -> dict:
    """CSV → LaTeX booktabs 表格（论文表格一键生成）。

    Args:
        csv_text: CSV 文本（首行表头）。
        caption: 表题（可选）。
        label: LaTeX label（可选）。

    Returns:
        dict：{ok, latex, rows, columns}。
    """
    from sciforge.workbench import lab as _impl

    return _impl.df_to_latex(csv_text, caption=caption, label=label)


@mcp.tool()
def email_draft(kind: str, title: str = "", venue: str = "", context: str = "",
                name: str = "") -> dict:
    """学术邮件草稿骨架：submission（投稿信）/ rebuttal（回复审稿）/ collaboration（合作邀约）。

    Args:
        kind: 邮件类型。
        title: 论文题目/方向（可选）。
        venue: 期刊或会议（可选）。
        context: 背景说明（可选）。
        name: 署名（可选）。

    Returns:
        dict：{ok, kind, subject, body}。
    """
    from sciforge.workbench import lab as _impl

    return _impl.email_draft(kind, title=title, venue=venue, context=context, name=name)


@mcp.tool()
def abstract_check(abstract: str, word_limit: int = 250) -> dict:
    """摘要体检：字数/超长句/被动语态/贡献陈述缺失检查。

    Args:
        abstract: 摘要文本。
        word_limit: 字数上限，默认 250。

    Returns:
        dict：{ok, words, limit, sentences, passive_count, issues: [...]}。
    """
    from sciforge.workbench import lab as _impl

    return _impl.abstract_check(abstract, word_limit=word_limit)


@mcp.tool()
def deadline_add(venue: str, deadline: str, note: str = "") -> dict:
    """登记投稿截止日（YYYY-MM-DD），返回含倒计时的完整清单。

    Args:
        venue: 期刊/会议名。
        deadline: 截止日。
        note: 备注（可选）。

    Returns:
        dict：{ok, deadlines: [{venue, deadline, days_left}]}。
    """
    from sciforge.workbench import lab as _impl

    return _impl.deadline_add(venue, deadline, note=note)


@mcp.tool()
def deadline_list() -> dict:
    """截稿日清单（按剩余天数排序，含 today）。"""
    from sciforge.workbench import lab as _impl

    return _impl.deadline_list()


@mcp.tool()
def arxiv_search(query: str, limit: int = 5) -> dict:
    """arXiv 官方 API 检索（免费无 key；需真实网络）。

    Args:
        query: 检索词。
        limit: 结果上限 1-20，默认 5。

    Returns:
        dict：{ok, results: [{title, url, year, authors, abstract}]} 或网络错误。
    """
    from sciforge.workbench import lab as _impl

    return _impl.arxiv_search(query, limit=limit)


@mcp.tool()
def zotero_local(limit: int = 20) -> dict:
    """连接本机 Zotero 桌面客户端（localhost:23119）拉取最近文献条目。

    Args:
        limit: 条目上限 1-100，默认 20。

    Returns:
        dict：{ok, cards: [...]} 或不可达错误（需 Zotero 开启 Local API）。
    """
    from sciforge.workbench import lab as _impl

    return _impl.zotero_local(limit=limit)


@mcp.tool()
def zotero_save(items: list) -> dict:
    """把文献条目写回本机 Zotero 库（connector API；需 Zotero 桌面端启动）。

    Args:
        items: [{title, authors, year, doi, url}]（与文献卡片同构）。

    Returns:
        dict：{ok, saved} 或不可达错误。
    """
    from sciforge.workbench import lab as _impl

    return _impl.zotero_save(items)


@mcp.tool()
def arxiv_download(url_or_id: str, save_dir: str = "") -> dict:
    """下载 arXiv PDF 到本地 papers 目录（路径可接 parse/reproduce 链路）。

    Args:
        url_or_id: arXiv ID（2401.12345）或含 ID 的 URL。
        save_dir: 保存目录（默认 ~/.sciforge-desktop/papers/）。

    Returns:
        dict：{ok, arxiv_id, path, bytes}。
    """
    from sciforge.workbench import lab as _impl

    return _impl.arxiv_download(url_or_id, save_dir=save_dir)


@mcp.tool()
def experiment_compare(names: list = None) -> dict:
    """实验对比报告：台账各实验最近一次 metrics → Markdown 对比表。

    Args:
        names: 要对比的实验名列表（缺省=全部）。

    Returns:
        dict：{ok, compared, metrics, markdown}。
    """
    from sciforge.workbench import lab as _impl

    return _impl.experiment_compare(names)


@mcp.tool()
def arxiv_pipeline(query: str, limit: int = 5, download_top: bool = False) -> dict:
    """一键链：arXiv 检索 →（可选）下载第一篇 PDF → 结果可接 parse/引用提取。

    Args:
        query: 检索词。
        limit: 结果上限 1-20，默认 5。
        download_top: 是否下载第一篇 PDF（默认 false）。

    Returns:
        dict：{ok, results, count, download?, pdf_path?}。
    """
    from sciforge.workbench import lab as _impl

    return _impl.arxiv_pipeline(query, limit=limit, download_top=download_top)


@mcp.tool()
def experiment_report(names: list = None) -> dict:
    """实验报告：对比表 + 趋势数据（每次 run 的指标时间序列，供画曲线）。

    Args:
        names: 实验名列表（缺省=全部）。

    Returns:
        dict：{ok, compare, series: {metric: {name: [{at, value}]}}, total_runs}。
    """
    from sciforge.workbench import lab as _impl

    return _impl.experiment_report(names)


@mcp.tool()
def zotero_status(cards: list) -> dict:
    """双向同步状态：比对工作台卡片与 Zotero 库（DOI/标题），标记已同步项。

    Args:
        cards: 工作台文献卡片列表。

    Returns:
        dict：{ok, count, synced, cards: [{title, in_zotero}]}。
    """
    from sciforge.workbench import lab as _impl

    return _impl.zotero_status(cards)


@mcp.tool()
def research_sprint(topic: str, corpus: dict = None, weeks: int = 12) -> dict:
    """研究冲刺编排：pipeline 简报 + 排期骨架 + 行动清单，一次给出可执行开题包。

    Args:
        topic: 研究主题。
        corpus: {lit_cards, notes}（可选）。
        weeks: 冲刺总周数，默认 12。

    Returns:
        dict：{ok, brief, plan: [...], actions: [...], markdown}。
    """
    from sciforge.workbench import lab as _impl

    return _impl.research_sprint(topic, corpus, weeks=weeks)


@mcp.tool()
def report_export(markdown: str, filename: str = "report", fmt: str = "html") -> dict:
    """把 Markdown 报告落盘为 .md / .html（html 带样式，双击即看）。

    Args:
        markdown: 报告 Markdown 全文。
        filename: 文件名主干（默认 report）。
        fmt: md 或 html，默认 html。

    Returns:
        dict：{ok, path, md_path?}。
    """
    from sciforge.workbench import lab as _impl

    return _impl.report_export(markdown, filename=filename, fmt=fmt)


@mcp.tool()
def md_to_latex(markdown: str, title: str = "") -> dict:
    """Markdown 报告 → LaTeX 全文（article 骨架：节/列表/强调，UTF8 中文）。

    Args:
        markdown: 报告 Markdown 全文。
        title: 文档标题（可选）。

    Returns:
        dict：{ok, latex}。
    """
    from sciforge.workbench import lab as _impl

    return _impl.md_to_latex(markdown, title=title)


@mcp.tool()
def perf_stats() -> dict:
    """工具调用性能档案（各工具次数/平均耗时/最大耗时/错误数；桌面端自动记录）。

    Returns:
        dict：{ok, tools: [{name, count, avg_ms, max_ms, errors}]}。
    """
    from sciforge.workbench import lab as _impl

    return _impl.perf_stats()


@mcp.tool()
def papers_list() -> dict:
    """列出已下载的 arXiv PDF（~/.sciforge-desktop/papers/，供 parse/reproduce 选取）。

    Returns:
        dict：{ok, papers: [{name, path, bytes, modified}]}。
    """
    from sciforge.workbench import lab as _impl

    return _impl.papers_list()


@mcp.tool()
def bm25_search(query: str, documents: list, limit: int = 10) -> dict:
    """BM25 文献语义检索（词频饱和+长度归一，强于子串匹配）。

    Args:
        query: 检索词（可多词）。
        documents: [{id, text, ...任意元数据}]。
        limit: 命中上限，默认 10。

    Returns:
        dict：{ok, hits: [{id, score, matched, doc}], total}。
    """
    from sciforge.workbench import core_research as _impl

    return _impl.bm25_search(query, documents, limit=limit)


@mcp.tool()
def citation_network(cards: list) -> dict:
    """引用网络：卡片间共享作者/标题词重合 → 边；按连接度排核心文献。

    Args:
        cards: [{title, authors, year, doi}]。

    Returns:
        dict：{ok, nodes, edges, core_papers: [{title, links}], isolated}。
    """
    from sciforge.workbench import core_research as _impl

    return _impl.citation_network(cards)


@mcp.tool()
def research_gaps(topic: str, cards: list) -> dict:
    """多维度缺口分析：年份断层/关键词盲区/来源单一/综述缺失。

    Args:
        topic: 研究主题。
        cards: 文献卡片列表。

    Returns:
        dict：{ok, gaps: [...], n_gaps}。
    """
    from sciforge.workbench import core_research as _impl

    return _impl.research_gaps(topic, cards)


@mcp.tool()
def overlap_matrix(texts: list) -> dict:
    """N 篇文本两两 3-gram 重合矩阵（≤12 篇），高重合对预警。

    Args:
        texts: 文本数组。

    Returns:
        dict：{ok, high_pairs: [{a, b, jaccard, level}], n_alerts}。
    """
    from sciforge.workbench import core_research as _impl

    return _impl.overlap_matrix(texts)


@mcp.tool()
def t_test(a: list, b: list, paired: bool = False) -> dict:
    """Welch/配对 t 检验 + Cohen's d 效应量（实验台账外的快速显著性判断）。

    Args:
        a: 第一组数值。
        b: 第二组数值。
        paired: 配对检验（等长），默认 false。

    Returns:
        dict：{ok, t, df, p_approx, cohens_d, effect, significant, verdict}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.t_test(a, b, paired=paired)


@mcp.tool()
def disambiguate_authors(cards: list) -> dict:
    """作者消歧：姓+名首字母归一分簇，配合论文与年份跨度。

    Args:
        cards: 文献卡片列表。

    Returns:
        dict：{ok, n_authors, people: [{key, papers, year_span, titles}]}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.disambiguate_authors(cards)


@mcp.tool()
def trend_analysis(cards: list, top_n: int = 8) -> dict:
    """时序趋势：语料按年的高频词 + 新兴词（近两年首现）+ 衰退词（早期后消失）。

    Args:
        cards: 文献卡片列表（需覆盖 ≥2 个年份）。
        top_n: 每年取前 N 高频词，默认 8。

    Returns:
        dict：{ok, years, yearly_top, emerging, fading}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.trend_analysis(cards, top_n=top_n)


@mcp.tool()
def review_draft(topic: str, cards: list) -> dict:
    """综述自动初稿：词共现聚类分主题 → 各节代表文献 + 引用嵌入（人工改写基底）。

    Args:
        topic: 综述主题。
        cards: 文献卡片（≥3 篇）。

    Returns:
        dict：{ok, markdown, themes, clustered, orphan}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.review_draft(topic, cards)


@mcp.tool()
def paper_pipeline(pdf_path: str) -> dict:
    """PDF 一键链：解析（标题/作者/分节）→ References 引文提取 → 结构化产出。

    Args:
        pdf_path: 本地 PDF 路径（可来自 papers_list/arxiv_download）。

    Returns:
        dict：{ok, title, authors, sections, references: {count, cards}}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.paper_pipeline(pdf_path)


@mcp.tool()
def keyword_extract(text: str, top_n: int = 10) -> dict:
    """TF-IDF 风格关键词抽取（单文档，报告/摘要用）。

    Args:
        text: 原文。
        top_n: 关键词上限，默认 10。

    Returns:
        dict：{ok, keywords: [(word, score)], n_words, n_sents}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.keyword_extract(text, top_n=top_n)


@mcp.tool()
def readability(text: str) -> dict:
    """可读性体检：句长分布/段落结构/长句比例/中英占比 + 改进建议。

    Args:
        text: 原文。

    Returns:
        dict：{ok, sentences, avg_sentence_len, paragraphs, cn_en_ratio, issues}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.readability(text)


@mcp.tool()
def citation_density(text: str) -> dict:
    """逐段引用密度：找出无引用的长段落（审稿自查）。

    Args:
        text: 原文（空行分段）。

    Returns:
        dict：{ok, paragraphs, thin_paragraphs, details, verdict}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.citation_density(text)


@mcp.tool()
def corpus_stats(cards: list) -> dict:
    """文献库全景统计：年份分布 / venue Top / 作者 Top / 类型分布。

    Args:
        cards: 文献卡片列表。

    Returns:
        dict：{ok, n, year_dist, top_venues, top_authors, types}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.corpus_stats(cards)


@mcp.tool()
def pdf_sections(pdf_path: str) -> dict:
    """PDF → 分节全文（阅读模式数据源）：标题/作者/各节文本与词数。

    Args:
        pdf_path: 本地 PDF 路径。

    Returns:
        dict：{ok, title, authors, sections: [{heading, text, words}]}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.pdf_sections(pdf_path)


@mcp.tool()
def sentence_diff(old: str, new: str) -> dict:
    """两版本文本逐句对照：新增/删除/修改清单（改稿对照）。

    Args:
        old: 旧版文本。
        new: 新版文本。

    Returns:
        dict：{ok, added, removed, modified: [{removed, modified_to, similarity}]}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.sentence_diff(old, new)


@mcp.tool()
def venue_match(title: str, abstract: str, venues: list) -> dict:
    """论文 → 候选 venue 匹配评分（标题+摘要词与 venue 定位词重合）。

    Args:
        title: 论文标题。
        abstract: 摘要。
        venues: [{name, keywords: [..]}]。

    Returns:
        dict：{ok, matches: [{name, score, matched}]}（按分排序）。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.venue_match(title, abstract, venues)


@mcp.tool()
def terminology_check(text: str) -> dict:
    """术语一致性：同一概念的多种写法检测（连字符/大小写/单复数变体）。

    Args:
        text: 原文。

    Returns:
        dict：{ok, n_inconsistent, inconsistent: [{canonical, variants, n}]}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.terminology_check(text)


@mcp.tool()
def ref_format_check(references_text: str) -> dict:
    """参考文献格式一致性：编号断档/缺年份/作者风格混杂。

    Args:
        references_text: References 段文本。

    Returns:
        dict：{ok, n_entries, issues: [...]}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.ref_format_check(references_text)


@mcp.tool()
def outline_compare(outline: list, text: str) -> dict:
    """大纲 vs 实际文章比对：缺写章节/计划外章节/覆盖率。

    Args:
        outline: 计划章节名列表。
        text: 正文（# 标题行识别章节）。

    Returns:
        dict：{ok, planned, written, missing_sections, extra_sections, coverage_pct}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.outline_compare(outline, text)


@mcp.tool()
def claims_extractor(text: str) -> dict:
    """从文本抽取可检验论断清单（claim 句 + 类型 + 可检验性粗判）。

    Args:
        text: 原文。

    Returns:
        dict：{ok, claims: [{claim, type, has_number, checkable}], checkable_count}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.claims_extractor(text)


@mcp.tool()
def conflict_check(text: str) -> dict:
    """利益冲突（COI）声明检查：声明存在性/资助说明/缺项。

    Args:
        text: 论文相关段落（含 COI/Acknowledgement）。

    Returns:
        dict：{ok, has_coi_statement, has_funding_note, declares_none, issues}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.conflict_check(text)


@mcp.tool()
def author_profile(cards: list, author: str) -> dict:
    """作者全景：指定作者的论文/年份跨度/合作者 Top/venue 分布。

    Args:
        cards: 文献卡片列表。
        author: 作者名（模糊匹配）。

    Returns:
        dict：{ok, n_papers, year_span, papers, top_coauthors, top_venues}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.author_profile(cards, author)


@mcp.tool()
def coauthor_graph(cards: list, top_n: int = 10) -> dict:
    """合作者网络：作者节点+合著边（权重=合著次数）。

    Args:
        cards: 文献卡片列表。
        top_n: Top 合作对数量，默认 10。

    Returns:
        dict：{ok, n_authors, n_edges, top_edges, top_authors}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.coauthor_graph(cards, top_n=top_n)


@mcp.tool()
def title_suggest(keywords: list, task: str = "") -> dict:
    """标题生成建议：关键词 + 学术标题模式模板（6 条）。

    Args:
        keywords: 关键词列表（≥2）。
        task: 应用任务（可选）。

    Returns:
        dict：{ok, titles: [...]}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.title_suggest(keywords, task=task)


@mcp.tool()
def bibtex_validate(bibtex_text: str) -> dict:
    """BibTeX 校验：必填字段（按类型）/重复 key。

    Args:
        bibtex_text: .bib 内容。

    Returns:
        dict：{ok, n_entries, issues: [...]}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.bibtex_validate(bibtex_text)


@mcp.tool()
def doi_validate(dois: list) -> dict:
    """DOI 格式与前缀 checksum 校验（批量）。

    Args:
        dois: DOI 列表。

    Returns:
        dict：{ok, count, invalid, results: [{doi, valid, ...}]}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.doi_validate(dois)


@mcp.tool()
def url_check(urls: list, timeout: int = 15) -> dict:
    """批量 URL 有效性检查（需真实网络）。

    Args:
        urls: URL 列表（≤30）。
        timeout: 单个超时秒，默认 15。

    Returns:
        dict：{ok, count, bad, results: [{url, status, error}]}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.url_check(urls, timeout=timeout)


@mcp.tool()
def word_freq_compare(a: str, b: str, top_n: int = 10) -> dict:
    """两文本词汇分布差异：各自独有高频词。

    Args:
        a: 文本 A。
        b: 文本 B。
        top_n: 各取前 N，默认 10。

    Returns:
        dict：{ok, only_a, only_b}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.word_freq_compare(a, b, top_n=top_n)


@mcp.tool()
def paragraph_flow(text: str) -> dict:
    """段间衔接：衔接词密度 + 段落长度方差（结构流畅度）。

    Args:
        text: 原文（空行分段）。

    Returns:
        dict：{ok, paragraphs, flow_markers, density, verdict}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.paragraph_flow(text)


@mcp.tool()
def limit_check(abstract_words: int = 0, figures: int = 0,
                references: int = 0, limits: dict = None) -> dict:
    """期刊限制 vs 实际：摘要字数/图数/文献数核对。

    Args:
        abstract_words: 实际摘要词数。
        figures: 实际图数。
        references: 实际文献数。
        limits: {abstract_words, figures, references}（默认 250/8/60）。

    Returns:
        dict：{ok, checks: [...], limits}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.limit_check(abstract_words, figures, references, limits=limits)


@mcp.tool()
def author_contributions(authors: list, roles_hint: dict = None) -> dict:
    """CRediT 作者贡献声明骨架（14 角色，人工确认）。

    Args:
        authors: 作者列表。
        roles_hint: {作者: [角色]}（可选，默认 Investigation）。

    Returns:
        dict：{ok, markdown, roles}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.author_contributions(authors, roles_hint=roles_hint)


@mcp.tool()
def data_statement(has_public: bool = True, repo_url: str = "",
                   contact: str = "corresponding author") -> dict:
    """数据可用性声明骨架（公开/按需提供）。"""
    from sciforge.workbench import analysis as _impl

    return _impl.data_statement(has_public, repo_url=repo_url, contact=contact)


@mcp.tool()
def code_availability(has_code: bool = True, repo_url: str = "") -> dict:
    """代码可用性声明骨架。"""
    from sciforge.workbench import analysis as _impl

    return _impl.code_availability(has_code, repo_url=repo_url)


@mcp.tool()
def rebuttal_tracker(reviews: list) -> dict:
    """审稿意见逐条跟踪骨架（R{n}-{m} 编号 + 状态 + markdown）。

    Args:
        reviews: ["审稿人1意见文本", ...] 或 [{text}]。

    Returns:
        dict：{ok, count, items, markdown}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.rebuttal_tracker(reviews)


@mcp.tool()
def figure_inventory(text: str) -> dict:
    """图表清单：正文 Figure/Table 提及位置核对。

    Args:
        text: 正文。

    Returns:
        dict：{ok, n_figures, declared, mentions}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.figure_inventory(text)


@mcp.tool()
def acronym_check(text: str) -> dict:
    """缩写首次定义检查：未定义即用的缩写清单。

    Args:
        text: 正文。

    Returns:
        dict：{ok, n_acronyms, undefined_first_use: [...]}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.acronym_check(text)


@mcp.tool()
def self_citation_rate(cards: list, author: str) -> dict:
    """自引率（基于卡片 cited_authors 字段粗算）。

    Args:
        cards: 文献卡片（含 cited_authors 字段时才有效）。
        author: 目标作者。

    Returns:
        dict：{ok, n_papers, n_citing_self, rate}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.self_citation_rate(cards, author)


@mcp.tool()
def paraphrase_check(sent_pairs: list) -> dict:
    """同义改写检测：句对相似度（疑似改写区间判定）。

    Args:
        sent_pairs: [{a, b}]。

    Returns:
        dict：{ok, pairs, n_paraphrase}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.paraphrase_check(sent_pairs)


@mcp.tool()
def structure_suggest(paragraph: str) -> dict:
    """段落 PEEL 结构建议（Point/Evidence/Explanation/Link）。

    Args:
        paragraph: 段落文本。

    Returns:
        dict：{ok, n_sentences, peel, missing, verdict}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.structure_suggest(paragraph)


@mcp.tool()
def pdf_table_extract(pdf_path: str) -> dict:
    """PDF 表格启发式提取（多列数字行块）。

    Args:
        pdf_path: 本地 PDF。

    Returns:
        dict：{ok, n_tables, tables: [{rows, n_rows, n_cols}]}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.pdf_table_extract(pdf_path)


@mcp.tool()
def venue_stats(cards: list, venue: str) -> dict:
    """单 venue 概览：发文量/主题词/作者。

    Args:
        cards: 文献卡片。
        venue: 期刊/会议名（模糊匹配）。

    Returns:
        dict：{ok, n_papers, year_dist, top_words, top_authors}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.venue_stats(cards, venue)


@mcp.tool()
def topic_outline(topic: str, cards: list) -> dict:
    """主题 → 综述大纲骨架（基于语料聚类 + 通用结构）。

    Args:
        topic: 主题。
        cards: 文献卡片。

    Returns:
        dict：{ok, outline, n_sections, based_on}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.topic_outline(topic, cards)


@mcp.tool()
def polish_suggest(text: str) -> dict:
    """改写建议清单：被动语态/超长句/模糊词。

    Args:
        text: 原文。

    Returns:
        dict：{ok, n_suggestions, suggestions: [{sentence, type, suggest}]}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.polish_suggest(text)


@mcp.tool()
def paper_notes(action: str = "list", paper: str = "", note: str = "") -> dict:
    """阅读笔记（按论文键存储）：list/add/del。

    Args:
        action: list / add / del。
        paper: 论文键（arXiv ID 或标题）。
        note: 笔记内容（add 时必填）。

    Returns:
        dict：{ok, notes: {论文: [{text, at}]}}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.paper_notes(action, paper=paper, note=note)


@mcp.tool()
def todo_from_text(text: str) -> dict:
    """从文本提取任务清单（TODO/待办/下一步/建议 行动项）。

    Args:
        text: 原文。

    Returns:
        dict：{ok, todos: [{index, task, source_line}]}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.todo_from_text(text)


@mcp.tool()
def gap_to_search(gaps: list) -> dict:
    """缺口 → 检索查询生成（每缺口产 2 条检索式：英文+中文）。

    Args:
        gaps: 缺口列表（字符串或 {gap}）。

    Returns:
        dict：{ok, queries: [{gap, queries: [2 条]}]}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.gap_to_search(gaps)


@mcp.tool()
def deadlines_from_text(text: str) -> dict:
    """从文本提取截稿日（YYYY-MM-DD + 上下文 venue 识别）。

    Args:
        text: 原文（CFP/邮件/日程）。

    Returns:
        dict：{ok, deadlines: [{deadline, venue}]}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.deadlines_from_text(text)


@mcp.tool()
def experiment_matrix(base: dict, grid: dict) -> dict:
    """实验参数网格：base × grid 笛卡尔积 → 实验清单（≤200 组）。

    Args:
        base: 基础参数。
        grid: {参数: [取值...]}。

    Returns:
        dict：{ok, count, experiments: [{params, label}]}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.experiment_matrix(base, grid)


@mcp.tool()
def review_score_summary(scores: list) -> dict:
    """多审稿人评分汇总：各维度均值/区间/共识判定。

    Args:
        scores: [{scores: {维度: 分}}]。

    Returns:
        dict：{ok, summary: {维度: {mean, min, max}}, overall_mean, consensus}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.review_score_summary(scores)


@mcp.tool()
def claims_validate(claims: list, evidence_text: str) -> dict:
    """论断 vs 证据文本比对（词覆盖 → verified/partial/unverified）。

    Args:
        claims: 论断列表（字符串或 {claim}）。
        evidence_text: 证据文本（实验/结果部分）。

    Returns:
        dict：{ok, verified, results: [{claim, coverage, status}], verdict}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.claims_validate(claims, evidence_text)


@mcp.tool()
def abstract_structure_check(abstract: str) -> dict:
    """摘要四段结构检查：背景/方法/结果/结论。

    Args:
        abstract: 摘要文本。

    Returns:
        dict：{ok, structure, missing, verdict}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.abstract_structure_check(abstract)


@mcp.tool()
def keyword_consistency(text: str, keywords: list) -> dict:
    """关键词全文一致性：频次/首现/缺席清单。

    Args:
        text: 原文。
        keywords: 关键词列表（≤15）。

    Returns:
        dict：{ok, keywords: [{keyword, count, present}], absent, verdict}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.keyword_consistency(text, keywords)


@mcp.tool()
def reference_recency(references_text: str, stale_years: int = 8) -> dict:
    """参考文献时效性：近 5 年占比/最旧/超龄计数。

    Args:
        references_text: References 段文本。
        stale_years: 超龄阈值，默认 8。

    Returns:
        dict：{ok, recent_5y_pct, oldest, newest, stale_count, verdict}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.reference_recency(references_text, stale_years=stale_years)


@mcp.tool()
def writing_progress(outline: list, text: str) -> dict:
    """写作进度：各章节字数 vs 计划，未写章节清单。

    Args:
        outline: 计划章节列表。
        text: 当前正文。

    Returns:
        dict：{ok, outline_n, written_n, section_words, missing_sections, total_words}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.writing_progress(outline, text)


@mcp.tool()
def citation_balance(text: str) -> dict:
    """引用平衡：各段引用数分布（过密/无引段落统计）。

    Args:
        text: 原文（空行分段）。

    Returns:
        dict：{ok, n_paras, counts, mean, overcited_paras, uncited_paras, verdict}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.citation_balance(text)


@mcp.tool()
def anova_oneway(groups: dict) -> dict:
    """单因素方差分析：F 统计量、平方和、eta² 效应量。

    Args:
        groups: {组名: [数值…]}，≥2 组。

    Returns:
        dict：{ok, groups: {组: {n, mean, sd}}, F, df_between, df_within, eta_squared, effect_size}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.anova_oneway(groups)


@mcp.tool()
def correlation_matrix(variables: dict) -> dict:
    """Pearson 相关矩阵：两两 r + 强弱/方向。

    Args:
        variables: {变量名: [数值…]}，各变量等长，≥2 个。

    Returns:
        dict：{ok, n, pairs: {"a~b": {r, strength, direction}}, strongest}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.correlation_matrix(variables)


@mcp.tool()
def effect_size_ci(mean_diff: float, sd_pooled: float, n1: int, n2: int,
                   conf: float = 0.95) -> dict:
    """Cohen's d 及置信区间（正态近似）。

    Args:
        mean_diff: 两 组均值差。
        sd_pooled: 合并标准差。
        n1: 组 1 样本量。
        n2: 组 2 样本量。
        conf: 置信水平，默认 0.95。

    Returns:
        dict：{ok, d, ci95, se, interpretation, magnitude}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.effect_size_ci(mean_diff, sd_pooled, n1, n2, conf=conf)


@mcp.tool()
def sample_size_estimator(effect_d: float = 0.5, alpha: float = 0.05,
                          power: float = 0.8) -> dict:
    """两独立样本 t 检验样本量估算（每组）。

    Args:
        effect_d: 预期 Cohen's d，默认 0.5（中）。
        alpha: 显著性水平，默认 0.05。
        power: 检验功效，默认 0.8。

    Returns:
        dict：{ok, n_per_group, total, effect_d, magnitude}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.sample_size_estimator(effect_d, alpha=alpha, power=power)


@mcp.tool()
def multiple_comparison_correction(p_values: list, method: str = "bh") -> dict:
    """多重比较校正：Bonferroni 或 Benjamini-Hochberg（FDR）。

    Args:
        p_values: 原始 p 值列表。
        method: "bonferroni" 或 "bh"，默认 bh。

    Returns:
        dict：{ok, method, results: [{raw, adjusted, sig_raw, sig_adj}], n_sig_adjusted}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.multiple_comparison_correction(p_values, method=method)


@mcp.tool()
def power_analysis(effect_d: float, n1: int, n2: int, alpha: float = 0.05) -> dict:
    """事后功效分析：给定效应量与样本量，检测出该效应的概率。

    Args:
        effect_d: 观测到的 Cohen's d。
        n1: 组 1 样本量。
        n2: 组 2 样本量。
        alpha: 显著性水平，默认 0.05。

    Returns:
        dict：{ok, power, adequate, verdict}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.power_analysis(effect_d, n1, n2, alpha=alpha)


@mcp.tool()
def chart_spec(data: dict, chart_type: str = "auto", title: str = "") -> dict:
    """图表规格（Vega-Lite JSON）：数据 → 可渲染 spec。

    Args:
        data: {x: [...], y: [...]} 或 {x: [...], series: {名: [...]}}。
        chart_type: auto/line/bar/point/area。
        title: 图表标题。

    Returns:
        dict：{ok, chart_type, n_points, vega_lite}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.chart_spec(data, chart_type=chart_type, title=title)


@mcp.tool()
def figure_caption_draft(figure_desc: str, finding: str = "", panel: str = "") -> dict:
    """图注起草：图内容 + 发现 → 结构化图注 + 自查清单。

    Args:
        figure_desc: 图的内容描述。
        finding: 图显示的核心结果。
        panel: 子图编号（如 "3a"）。

    Returns:
        dict：{ok, caption, checklist}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.figure_caption_draft(figure_desc, finding=finding, panel=panel)


@mcp.tool()
def table_to_latex_booktabs(rows: list, header: list = None, caption: str = "",
                            label: str = "", note: str = "") -> dict:
    """行数据 → LaTeX booktabs 表格（列对齐自动猜测，支持表注）。

    Args:
        rows: 二维列表。
        header: 表头列表（可省略）。
        caption: 表题。
        label: LaTeX label。
        note: 表注。

    Returns:
        dict：{ok, latex, n_rows, n_cols, align}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.table_to_latex_booktabs(rows, header=header, caption=caption,
                                         label=label, note=note)


@mcp.tool()
def bibliometric_overview(cards: list) -> dict:
    """文献计量总览：年份分布、Lotka、Bradford、合作率。

    Args:
        cards: 文献卡片列表。

    Returns:
        dict：{ok, n, years, top_authors, lotka_single_pub_ratio, top_venues, bradford_core_ratio, collab_rate}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.bibliometric_overview(cards)


@mcp.tool()
def keyword_trends(cards: list, top_n: int = 5) -> dict:
    """关键词逐年趋势：每年 Top 词、新兴词、衰退词。

    Args:
        cards: 文献卡片（需覆盖 ≥2 个年份）。
        top_n: 每年取前 N 词。

    Returns:
        dict：{ok, years, yearly_top, emerging, declining}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.keyword_trends(cards, top_n=top_n)


@mcp.tool()
def coauthor_metrics(cards: list) -> dict:
    """合作网络指标：密度、平均度、连通分量、桥接作者。

    Args:
        cards: 文献卡片列表。

    Returns:
        dict：{ok, n_authors, n_edges, density, avg_degree, components, bridge_authors}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.coauthor_metrics(cards)


@mcp.tool()
def thesis_defense_qa(topic: str, findings: list = None, weakness: str = "") -> dict:
    """答辩预测问题：按主题/发现/弱点生成分类问题 + 应对要点。

    Args:
        topic: 论文主题。
        findings: 核心发现列表（可选）。
        weakness: 已知弱点（可选，会生成针对性追问）。

    Returns:
        dict：{ok, questions: {类别: [问题…]}, tips}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.thesis_defense_qa(topic, findings, weakness)


@mcp.tool()
def research_journal_prompt(entries: list = None, period: str = "本周") -> dict:
    """研究日志提示：进展/卡点/想法/下一步 反思问题 + 模板。

    Args:
        entries: 本周任务条目（可选，用于统计完成率）。
        period: 周期描述，默认"本周"。

    Returns:
        dict：{ok, prompts, entries_summary, template}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.research_journal_prompt(entries, period)


@mcp.tool()
def lab_meeting_agenda(items: list, minutes: int = 60) -> dict:
    """组会议程：条目按类型/优先级分配时间，问题优先。

    Args:
        items: [{title, type: progress|problem|discussion, priority: high?}]。
        minutes: 总时长，默认 60。

    Returns:
        dict：{ok, agenda: [{title, type, minutes}], markdown}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.lab_meeting_agenda(items, minutes)


@mcp.tool()
def factorial_design(factors: dict, randomize: bool = True) -> dict:
    """析因设计：因素×水平 → 运行清单（全因子/部分因子，含随机化顺序）。

    Args:
        factors: {因素: [水平…]}。
        randomize: 是否随机化运行顺序。

    Returns:
        dict：{ok, design, n_runs, runs, main_effects, two_way_interactions, blocks}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.factorial_design(factors, randomize=randomize)


@mcp.tool()
def randomization_check(assignment: dict, baseline: dict = None) -> dict:
    """随机化平衡检查：各组基线变量 SMD（标准化均数差）。

    Args:
        assignment: {组名: [样本id…]}。
        baseline: {变量名: {样本id: 数值}}。

    Returns:
        dict：{ok, groups, baseline: {变量: {means, smd, balanced}}, verdict}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.randomization_check(assignment, baseline)


@mcp.tool()
def meta_analysis_pooled(effects: list, variances: list, method: str = "random") -> dict:
    """元分析汇总效应量：逆方差加权 + DerSimonian-Laird τ² + Q/I² 异质性。

    Args:
        effects: 各研究效应量。
        variances: 各研究方差。
        method: fixed 或 random（默认）。

    Returns:
        dict：{ok, pooled_effect, se, ci95, p_approx, heterogeneity: {Q, I_squared, tau_squared}}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.meta_analysis_pooled(effects, variances, method=method)


@mcp.tool()
def funnel_plot_data(effects: list, ses: list) -> dict:
    """漏斗图数据 + Egger 回势检验（发表偏倚）。

    Args:
        effects: 各研究效应量。
        ses: 各研究标准误。

    Returns:
        dict：{ok, points, egger: {intercept, t, bias_indicated}, asymmetry}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.funnel_plot_data(effects, ses)


@mcp.tool()
def heterogeneity_subgroup(effects: list, variances: list, subgroups: list) -> dict:
    """亚组分析：按亚组汇总 + 组间 Q 检验。

    Args:
        effects: 各研究效应量。
        variances: 各研究方差。
        subgroups: 各研究所属亚组名。

    Returns:
        dict：{ok, subgroups: {组: {k, pooled, ci95, I_squared}}, between_group: {Q_between, p_approx}}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.heterogeneity_subgroup(effects, variances, subgroups)


@mcp.tool()
def forest_plot_rows(effects: list, cis: list, labels: list = None) -> dict:
    """森林图行数据（各研究效应+CI，供表格/图表渲染）。

    Args:
        effects: 各研究效应量。
        cis: 各研究 CI [[lo, hi], …]。
        labels: 研究标签。

    Returns:
        dict：{ok, rows: [{label, effect, ci_lo, ci_hi, significant}], x_range}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.forest_plot_rows(effects, cis, labels)


@mcp.tool()
def bayes_factor_t(t_stat: float, n1: int, n2: int, prior_scale: float = 0.707) -> dict:
    """独立样本 t 检验的 JZS 贝叶斯因子 BF₁₀。

    Args:
        t_stat: t 统计量。
        n1: 组 1 样本量。
        n2: 组 2 样本量。
        prior_scale: Cauchy 先验尺度，默认 0.707。

    Returns:
        dict：{ok, BF10, BF01, verdict, strength}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.bayes_factor_t(t_stat, n1, n2, prior_scale)


@mcp.tool()
def credible_interval_estimate(post_mean: float, post_sd: float, cred: float = 0.95) -> dict:
    """后验可信区间（正态近似）。

    Args:
        post_mean: 后验均值。
        post_sd: 后验标准差。
        cred: 可信水平，默认 0.95。

    Returns:
        dict：{ok, ci, excludes_zero, interpretation}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.credible_interval_estimate(post_mean, post_sd, cred)


@mcp.tool()
def bayesian_update_beta(prior_alpha: float, prior_beta: float,
                         successes: int, trials: int) -> dict:
    """Beta-Binomial 共轭更新：先验 + 数据 → 后验均值/95% 可信区间。

    Args:
        prior_alpha: 先验 Beta α。
        prior_beta: 先验 Beta β。
        successes: 成功数。
        trials: 试验数。

    Returns:
        dict：{ok, prior, data, posterior: {alpha, beta, mean, ci95}, shrinkage}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.bayesian_update_beta(prior_alpha, prior_beta, successes, trials)


@mcp.tool()
def ols_regression(X: list, y: list, feature_names: list = None) -> dict:
    """多元线性回归（OLS，纯 Python）：系数/SE/t/R²。

    Args:
        X: 自变量矩阵（n×k）。
        y: 因变量。
        feature_names: 自变量名。

    Returns:
        dict：{ok, coefficients: [{name, beta, se, t, p_approx, significant}], r_squared, adj_r_squared}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.ols_regression(X, y, feature_names)


@mcp.tool()
def logistic_regression(X: list, y: list, feature_names: list = None,
                        iterations: int = 100, lr: float = 0.1) -> dict:
    """逻辑回归（梯度下降）：标准化系数/几率比/准确率/AUC。

    Args:
        X: 自变量矩阵。
        y: 0/1 标签。
        feature_names: 自变量名。
        iterations: 迭代次数。
        lr: 学习率。

    Returns:
        dict：{ok, coefficients: [{name, beta_std, odds_ratio}], accuracy, auc}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.logistic_regression(X, y, feature_names, iterations, lr)


@mcp.tool()
def survival_km(times: list, events: list, groups: list = None) -> dict:
    """Kaplan-Meier 生存曲线（+两组 log-rank 检验）。

    Args:
        times: 生存时间。
        events: 事件指示（1=事件，0=删失）。
        groups: 组别（两组时做 log-rank）。

    Returns:
        dict：{ok, curve 或 groups: {组: {curve, median}}, logrank: {chi2, p_approx}}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.survival_km(times, events, groups)


@mcp.tool()
def classification_report(y_true: list, y_pred: list, labels: list = None) -> dict:
    """分类评估：混淆矩阵 + 每类 P/R/F1 + 宏平均。

    Args:
        y_true: 真实标签。
        y_pred: 预测标签。
        labels: 标签列表（可省略）。

    Returns:
        dict：{ok, accuracy, macro_f1, confusion_matrix, per_class, worst_class}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.classification_report(y_true, y_pred, labels)


@mcp.tool()
def cross_validation_scores(scores_folds: list, metric: str = "accuracy") -> dict:
    """交叉验证汇总：均值/SD/95%CI + 稳定性。

    Args:
        scores_folds: 各折得分。
        metric: 指标名。

    Returns:
        dict：{ok, mean, sd, ci95, folds, stability}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.cross_validation_scores(scores_folds, metric)


@mcp.tool()
def learning_curve_data(train_sizes: list, train_scores: list, val_scores: list) -> dict:
    """学习曲线诊断：过拟合/欠拟合/是否需要更多数据。

    Args:
        train_sizes: 训练规模。
        train_scores: 训练得分。
        val_scores: 验证得分。

    Returns:
        dict：{ok, diagnosis, final_gap, more_data_helps, advice}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.learning_curve_data(train_sizes, train_scores, val_scores)


@mcp.tool()
def ablation_summary(baseline: dict, ablations: dict, higher_is_better: bool = True) -> dict:
    """消融实验汇总：各组件移除后相对基线的变化 + 贡献排序。

    Args:
        baseline: {指标: 基线值}。
        ablations: {组件名: {指标: 值}}。
        higher_is_better: 指标越大越好（默认）。

    Returns:
        dict：{ok, ranked: [{ablation, 指标: {ablation, delta, pct}}], most_important}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.ablation_summary(baseline, ablations, higher_is_better)


@mcp.tool()
def bootstrap_ci(data: list, stat: str = "mean", n_boot: int = 2000, conf: float = 0.95) -> dict:
    """Bootstrap 置信区间（百分位法，可复现）。

    Args:
        data: 观测值。
        stat: mean 或 median。
        n_boot: 重抽样次数。
        conf: 置信水平。

    Returns:
        dict：{ok, point, ci, boot_se, bias}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.bootstrap_ci(data, stat, n_boot, conf)


@mcp.tool()
def permutation_test(a: list, b: list, n_perm: int = 5000,
                     alternative: str = "two-sided") -> dict:
    """置换检验（非参数）：均值差 → p 值。

    Args:
        a: 组 A。
        b: 组 B。
        n_perm: 置换次数。
        alternative: two-sided / greater / less。

    Returns:
        dict：{ok, observed_diff, p, significant}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.permutation_test(a, b, n_perm, alternative)


@mcp.tool()
def sensitivity_analysis(base_result: float, scenarios: dict, threshold_pct: float = 10) -> dict:
    """敏感性分析：各假设变动对结果的影响 → 关键假设。

    Args:
        base_result: 基准结果。
        scenarios: {假设名: 变动后结果}。
        threshold_pct: 变动阈值（%），默认 10。

    Returns:
        dict：{ok, scenarios: [{assumption, change_pct, critical}], critical_assumptions, robust}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.sensitivity_analysis(base_result, scenarios, threshold_pct)


@mcp.tool()
def outlier_detect(values: list, method: str = "iqr", threshold: float = 1.5) -> dict:
    """异常值检测：IQR / Z-score / 改进 Z-score（MAD）。

    Args:
        values: 数值列表。
        method: iqr（默认）/ zscore / mad。
        threshold: 阈值（IQR 默认 1.5，z 默认 3）。

    Returns:
        dict：{ok, outliers: [{index, value}], n_outliers, outlier_pct, advice}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.outlier_detect(values, method, threshold)


@mcp.tool()
def missing_data_plan(data: dict) -> dict:
    """缺失数据处置：各列缺失模式 → 推荐处理（删除/插补/多重插补）。

    Args:
        data: {列名: [值或 None…]}。

    Returns:
        dict：{ok, columns: {列: {missing, pct}}, overall_missing_pct, recommendations}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.missing_data_plan(data)


@mcp.tool()
def data_normalization(data: list, method: str = "zscore") -> dict:
    """数据标准化：z-score / min-max / robust。

    Args:
        data: 数值列表。
        method: zscore（默认）/ minmax / robust。

    Returns:
        dict：{ok, normalized, params, advice}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.data_normalization(data, method)


@mcp.tool()
def reproducibility_checklist(study: dict) -> dict:
    """可复现性清单（ACM/NeurIPS 风格）：逐项核对，给缺失项与优先级。

    Args:
        study: {data_statement, code_url, environment, seeds, hardware, hyperparameters, metrics_defined, statistics, compute_cost, ethics, preregistered, negative_results, involves_human}。

    Returns:
        dict：{ok, score, done, missing, verdict, priority}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.reproducibility_checklist(study)


@mcp.tool()
def environment_lock_summary(packages: dict) -> dict:
    """环境锁定摘要：包版本 → 可复现风险 + requirements 文本。

    Args:
        packages: {包名: 版本 或 "any"}。

    Returns:
        dict：{ok, requirements, risks, verdict}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.environment_lock_summary(packages)


@mcp.tool()
def seed_strategy(n_runs: int = 3, method: str = "fixed") -> dict:
    """随机种子策略：fixed / multi / bootstrap → 种子列表与报告模板。

    Args:
        n_runs: 运行次数（multi 时）。
        method: fixed / multi / bootstrap。

    Returns:
        dict：{ok, method, seeds, report}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.seed_strategy(n_runs, method)


@mcp.tool()
def notebook_cleanup_guide(cells: list) -> dict:
    """Notebook 整理：硬编码路径/分散导入/魔术命令/残留错误 → 清理清单。

    Args:
        cells: [{type: code|md, source, outputs?}]。

    Returns:
        dict：{ok, issues, duplicate_imports, verdict}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.notebook_cleanup_guide(cells)


@mcp.tool()
def ethics_checklist(study_type: str = "general", involves_human: bool = False,
                     involves_animal: bool = False, involves_data: bool = False) -> dict:
    """伦理清单：按研究类型生成必审项。

    Args:
        study_type: 研究类型描述。
        involves_human: 涉及人类受试者。
        involves_animal: 涉及动物。
        involves_data: 涉及数据（隐私/许可）。

    Returns:
        dict：{ok, items: [{item, level}], n_required, verdict}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.ethics_checklist(study_type, involves_human, involves_animal, involves_data)


@mcp.tool()
def consent_form_draft(study_title: str, procedures: str, risks: str = "无已知风险",
                       benefits: str = "无直接收益", duration: str = "约 30 分钟") -> dict:
    """知情同意书骨架（需 IRB 审核）。

    Args:
        study_title: 研究标题。
        procedures: 受试者要做的事。
        risks: 风险描述。
        benefits: 收益描述。
        duration: 时长。

    Returns:
        dict：{ok, markdown, warning}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.consent_form_draft(study_title, procedures, risks, benefits, duration)


@mcp.tool()
def ai_use_disclosure(uses: list) -> dict:
    """AI 使用披露声明（按用途生成符合期刊要求的声明）。

    Args:
        uses: 用途列表：语言润色 / 数据分析 / 代码辅助 / 图像生成 / 文献检索。

    Returns:
        dict：{ok, statement, models_to_disclose}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.ai_use_disclosure(uses)


@mcp.tool()
def budget_draft(items: list, total_cap: float = None, currency: str = "CNY") -> dict:
    """经费预算草案：分项 → 汇总/占比/超支警告 + Markdown 表。

    Args:
        items: [{name, category, amount, note?}]。
        total_cap: 总上限。
        currency: 币种。

    Returns:
        dict：{ok, total, by_category, cap_warning, markdown}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.budget_draft(items, total_cap, currency)


@mcp.tool()
def grant_timeline(milestones: list, start: str = "", years: int = 3) -> dict:
    """基金时间线：里程碑 → 按年/季度铺排。

    Args:
        milestones: [{name, month: 1-36, deliverable?}]。
        start: 起始日期（可选）。
        years: 项目年数。

    Returns:
        dict：{ok, milestones, by_year, markdown}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.grant_timeline(milestones, start, years)


@mcp.tool()
def academic_translate_check(source: str, translation: str, lang_pair: str = "zh-en") -> dict:
    """译文核对：数字/单位保留、句子数对齐、疑似漏译。

    Args:
        source: 原文。
        translation: 译文。
        lang_pair: 语言对。

    Returns:
        dict：{ok, issues, repeated_terms_to_check, verdict}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.academic_translate_check(source, translation, lang_pair)


@mcp.tool()
def terminology_glossary(source: str, translation: str, pairs: int = 15) -> dict:
    """从对齐文本抽术语表候选（需人工确认）。

    Args:
        source: 原文。
        translation: 译文。
        pairs: 候选数。

    Returns:
        dict：{ok, source_terms, translation_candidates}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.terminology_glossary(source, translation, pairs)


@mcp.tool()
def pseudocode_to_text(algorithm: dict) -> dict:
    """结构化算法描述 → 可读伪代码（Markdown）。

    Args:
        algorithm: {name, inputs, outputs, steps: [str | {text, indent}]}。

    Returns:
        dict：{ok, markdown, n_steps, latex_hint}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.pseudocode_to_text(algorithm)


@mcp.tool()
def complexity_estimate(loop_structure: dict) -> dict:
    """复杂度估算：嵌套循环 → 大 O。

    Args:
        loop_structure: {levels: [{size, body_cost}]}。

    Returns:
        dict：{ok, time_complexity, space_complexity}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.complexity_estimate(loop_structure)


@mcp.tool()
def algorithm_describe(code: str, name: str = "") -> dict:
    """从代码抽算法要点 → 论文可用的自然语言描述骨架。

    Args:
        code: Python 代码。
        name: 算法名（可省略）。

    Returns:
        dict：{ok, functions, n_loops, max_loop_nesting, recursive, description_skeleton}。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.algorithm_describe(code, name)


@mcp.tool()
def acf_pacf(data: list, max_lag: int = 12) -> dict:
    """ACF + PACF（Durbin-Levinson）：AR/MA 定阶辅助。

    Args:
        data: list: 时间序列数值列表
        max_lag: int = 12: 最大滞后
    Returns:
        dict：见实现。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.acf_pacf(data, max_lag)


@mcp.tool()
def stationarity_check(data: list) -> dict:
    """平稳性检验（ADF 简化版）：t 统计量 + 平稳/非平稳结论与差分建议。

    Args:
        data: list: 时间序列数值列表
    Returns:
        dict：见实现。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.stationarity_check(data)


@mcp.tool()
def change_point_detect(data: list, min_seg: int = 5) -> dict:
    """变点检测（均值二元分割）：分割点、两侧均值、显著性。

    Args:
        data: list: 时间序列数值列表
        min_seg: int = 5: 最小段长
    Returns:
        dict：见实现。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.change_point_detect(data, min_seg)


@mcp.tool()
def seasonal_profile(data: list, period: int = 12) -> dict:
    """季节性剖析：季节指数、峰谷位置、季节强度。

    Args:
        data: list: 时间序列数值列表
        period: int = 12: 周期长度
    Returns:
        dict：见实现。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.seasonal_profile(data, period)


@mcp.tool()
def forecast_accuracy(actual: list, forecast: list) -> dict:
    """预测精度：MAE/RMSE/MAPE/sMAPE + 方向命中率。

    Args:
        actual: list: 真实值
        forecast: list: 预测值（等长）
    Returns:
        dict：见实现。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.forecast_accuracy(actual, forecast)


@mcp.tool()
def morans_i(values: dict, weights: dict) -> dict:
    """全局 Moran's I：空间自相关（z 分数与聚集/分散判定）。

    Args:
        values: dict: {id: 数值}
        weights: dict: {id: {邻居id: 权重}}
    Returns:
        dict：见实现。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.morans_i(values, weights)


@mcp.tool()
def lisa_clusters(values: dict, weights: dict) -> dict:
    """局部 Moran（LISA）：热点/冷点/异点分类与近似 p 值。

    Args:
        values: dict: {id: 数值}
        weights: dict: {id: {邻居id: 权重}}
    Returns:
        dict：见实现。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.lisa_clusters(values, weights)


@mcp.tool()
def point_pattern_stats(points: list, study_area: float = None) -> dict:
    """点格局：最近邻指数（Clark-Evans R）判定聚集/均匀/随机。

    Args:
        points: list: [(x, y), ...]
        study_area: float = None: 研究区面积（缺省用外接矩形）
    Returns:
        dict：见实现。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.point_pattern_stats(points, study_area)


@mcp.tool()
def permutation_importance_report(baseline_score: float, perturbed: dict) -> dict:
    """置换重要性汇总：Δ 分数排名与归一化贡献。

    Args:
        baseline_score: float: 基线分数
        perturbed: dict: {特征名: 置换后分数}
    Returns:
        dict：见实现。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.permutation_importance_report(baseline_score, perturbed)


@mcp.tool()
def partial_dependence_shape(grid: list, predictions: list, feature: str = "") -> dict:
    """部分依赖曲线形态：单调/平台/阈值/U 型 + 解释句。

    Args:
        grid: list: 特征网格
        predictions: list: 对应预测（等长）
        feature: str = "": 特征名
    Returns:
        dict：见实现。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.partial_dependence_shape(grid, predictions, feature)


@mcp.tool()
def error_analysis_slices(examples: list) -> dict:
    """分片错误分析：各 slice 准确率、最差分片、公平性提示。

    Args:
        examples: list: [{slice, correct: bool}]
    Returns:
        dict：见实现。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.error_analysis_slices(examples)


@mcp.tool()
def beta_binomial_update(prior_alpha: float, prior_beta: float, successes: int, trials: int) -> dict:
    """Beta-二项共轭更新：后验、均值、95% 可信区间。

    Args:
        prior_alpha: float: 先验 α
        prior_beta: float: 先验 β
        successes: int: 成功数
        trials: int: 试验数
    Returns:
        dict：见实现。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.beta_binomial_update(prior_alpha, prior_beta, successes, trials)


@mcp.tool()
def normal_normal_update(prior_mean: float, prior_sd: float, data_mean: float, data_sd: float, n: int) -> dict:
    """正态-正态共轭更新：闭式后验均值/sd/95% CI。

    Args:
        prior_mean: float: 先验均值
        prior_sd: float: 先验 sd
        data_mean: float: 样本均值
        data_sd: float: 样本 sd
        n: int: 样本量
    Returns:
        dict：见实现。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.normal_normal_update(prior_mean, prior_sd, data_mean, data_sd, n)


@mcp.tool()
def posterior_predictive_normal(post_mean: float, post_sd: float, sigma: float, n_future: int = 1) -> dict:
    """后验预测分布：新数据均值/区间（参数不确定+噪声）。

    Args:
        post_mean: float: 后验均值
        post_sd: float: 后验 sd
        sigma: float: 残差 sd
        n_future: int = 1: 未来数据点数
    Returns:
        dict：见实现。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.posterior_predictive_normal(post_mean, post_sd, sigma, n_future)


@mcp.tool()
def cox_ph_fit(data: list, max_iter: int = 50) -> dict:
    """Cox 比例风险（Breslow + Newton）：HR、se、z、p、95% CI。

    Args:
        data: list: [{time, event: 0|1, covariates: {名: 值}}]
        max_iter: int = 50: 最大迭代
    Returns:
        dict：见实现。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.cox_ph_fit(data, max_iter)


@mcp.tool()
def concordance_index(risk_scores: list, times: list, events: list) -> dict:
    """Harrell's C-index：风险分与生存时间一致性。

    Args:
        risk_scores: list: 风险分数
        times: list: 生存时间
        events: list: 事件指示（bool）
    Returns:
        dict：见实现。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.concordance_index(risk_scores, times, events)


@mcp.tool()
def risk_of_bias_robin2(domains: dict, overall_override: str = "") -> dict:
    """RoB 2 偏倚风险：五域判定 → 总体判定。

    Args:
        domains: dict: {域名: low|some|high}（五域）
        overall_override: str = "": 人工复核覆盖
    Returns:
        dict：见实现。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.risk_of_bias_robin2(domains, overall_override)


@mcp.tool()
def prisma_flow_counts(records_identified: int, duplicates_removed: int, screened: int, excluded_at_screen: int, fulltext_assessed: int, excluded_at_fulltext: int, studies_included: int) -> dict:
    """PRISMA 2020 流程计数：逐级核对 + 去重率/产出率。

    Args:
        records_identified: int: 初检记录数
        duplicates_removed: int: 去重移除数
        screened: int: 进入筛选数
        excluded_at_screen: int: 筛选排除数
        fulltext_assessed: int: 全文评估数
        excluded_at_fulltext: int: 全文排除数
        studies_included: int: 纳入研究数
    Returns:
        dict：见实现。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.prisma_flow_counts(records_identified, duplicates_removed, screened, excluded_at_screen, fulltext_assessed, excluded_at_fulltext, studies_included)


@mcp.tool()
def preregistration_checklist(registration: dict) -> dict:
    """预注册完整性清单（OSF 风格）：逐项核对与缺失项。

    Args:
        registration: dict: {hypotheses, primary_outcome, sample_size, power_analysis, analysis_plan, registered_before_data, ...}
    Returns:
        dict：见实现。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.preregistration_checklist(registration)


@mcp.tool()
def sequential_analysis_check(n_looks: int, spending: str = "obrien-fleming") -> dict:
    """成组序贯设计：期中次数 → 各次 Z 边界（Pocock/OBF）。

    Args:
        n_looks: int: 分析次数（1-5）
        spending: str = "obrien-fleming": alpha 消耗函数
    Returns:
        dict：见实现。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.sequential_analysis_check(n_looks, spending)


@mcp.tool()
def fft_spectrum_peaks(data: list, fs: float = 1.0, top_k: int = 5) -> dict:
    """频谱峰值：DFT 功率谱 + 主峰频率/周期（信号周期、年周期探测）。

    Args:
        data: list
        fs: float = 1.0
        top_k: int = 5
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.fft_spectrum_peaks(data, fs, top_k)


@mcp.tool()
def welch_psd(data: list, segment: int = 64, fs: float = 1.0) -> dict:
    """Welch 平均周期图：分段 Hann 窗降方差功率谱。

    Args:
        data: list
        segment: int = 64
        fs: float = 1.0
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.welch_psd(data, segment, fs)


@mcp.tool()
def spectral_entropy(data: list) -> dict:
    """谱熵：功率谱分布香农熵（归一化 0-1），信号复杂度/混沌度。

    Args:
        data: list
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.spectral_entropy(data)


@mcp.tool()
def cross_correlation_lag(x: list, y: list, max_lag: int = 20) -> dict:
    """互相关：最佳滞后与相关系数（lead/lag 时滞分析）。

    Args:
        x: list
        y: list
        max_lag: int = 20
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.cross_correlation_lag(x, y, max_lag)


@mcp.tool()
def network_centrality(edges: list) -> dict:
    """网络中心性：度/接近/中介中心性，找 hub 与 bridge。

    Args:
        edges: list
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.network_centrality(edges)


@mcp.tool()
def community_label_propagation(edges: list, max_iter: int = 20) -> dict:
    """标签传播社区发现：分组 + 模块度。

    Args:
        edges: list
        max_iter: int = 20
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.community_label_propagation(edges, max_iter)


@mcp.tool()
def graph_clustering_coeff(edges: list) -> dict:
    """网络聚类系数（局部/全局）+ 平均度：小世界判断。

    Args:
        edges: list
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.graph_clustering_coeff(edges)


@mcp.tool()
def graph_shortest_path_stats(edges: list) -> dict:
    """最短路统计：直径、平均路径长度、连通分量数。

    Args:
        edges: list
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.graph_shortest_path_stats(edges)


@mcp.tool()
def topic_coherence_umass(topics: list, docs: list) -> dict:
    """主题一致性（UMass coherence）：主题内词对共现对数概率。

    Args:
        topics: list
        docs: list
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.topic_coherence_umass(topics, docs)


@mcp.tool()
def keyword_cooccurrence_map(texts: list, keywords: list, window: int = 5) -> dict:
    """关键词共现：窗口共现计数 + PMI 关联边表（CiteSpace 式）。

    Args:
        texts: list
        keywords: list
        window: int = 5
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.keyword_cooccurrence_map(texts, keywords, window)


@mcp.tool()
def text_similarity_pairwise(texts: list) -> dict:
    """文本两两相似度（TF-IDF 余弦）：重复/抄袭/聚类。

    Args:
        texts: list
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.text_similarity_pairwise(texts)


@mcp.tool()
def named_entity_heuristic(text: str) -> dict:
    """启发式实体抽取：年份/数字单位/DOI/arXiv/邮箱/大写词组。

    Args:
        text: str
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.named_entity_heuristic(text)


@mcp.tool()
def power_two_proportions(p1: float, p2: float, alpha: float = 0.05, power: float = 0.8) -> dict:
    """两比例比较样本量：每组 n（z 检验，Cohen h）。

    Args:
        p1: float
        p2: float
        alpha: float = 0.05
        power: float = 0.8
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.power_two_proportions(p1, p2, alpha, power)


@mcp.tool()
def power_correlation(r: float, n: int = 0, alpha: float = 0.05, power: float = 0.8) -> dict:
    """相关检验功效：给 r 求 n / 给 n 求功效（Fisher z）。

    Args:
        r: float
        n: int = 0
        alpha: float = 0.05
        power: float = 0.8
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.power_correlation(r, n, alpha, power)


@mcp.tool()
def power_anova_approx(k: int, f: float, alpha: float = 0.05, power: float = 0.8) -> dict:
    """单因素 ANOVA 样本量（Cohen f，近似式）。

    Args:
        k: int
        f: float
        alpha: float = 0.05
        power: float = 0.8
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.power_anova_approx(k, f, alpha, power)


@mcp.tool()
def ks_test_distribution(data: list, dist: str = 'normal') -> dict:
    """KS 拟合优度：数据 vs 正态/均匀/指数（D + 渐近 p）。

    Args:
        data: list
        dist: str = 'normal'
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.ks_test_distribution(data, dist)


@mcp.tool()
def roc_auc_score(scores: list, labels: list) -> dict:
    """ROC-AUC（Mann-Whitney 秩和，处理并列）+ Hanley-McNeil SE。

    Args:
        scores: list
        labels: list
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.roc_auc_score(scores, labels)


@mcp.tool()
def cronbach_alpha(items: list) -> dict:
    """Cronbach's α：量表内部一致性（受试者×题项矩阵）。

    Args:
        items: list
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.cronbach_alpha(items)


@mcp.tool()
def cohens_kappa(rater_a: list, rater_b: list) -> dict:
    """Cohen's κ：两评分者分类一致性（校正随机一致）。

    Args:
        rater_a: list
        rater_b: list
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.cohens_kappa(rater_a, rater_b)


@mcp.tool()
def icc_reliability(subjects: list) -> dict:
    """ICC(2,1) 绝对一致：多评分者连续变量信度。

    Args:
        subjects: list
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.icc_reliability(subjects)


@mcp.tool()
def ar_yule_walker_forecast(data: list, order: int = 2, steps: int = 5) -> dict:
    """AR(p) Yule-Walker 拟合 + 多步预测。

    Args:
        data: list
        order: int = 2
        steps: int = 5
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.ar_yule_walker_forecast(data, order, steps)


@mcp.tool()
def holt_linear_trend(data: list, alpha: float = 0.3, beta: float = 0.1, steps: int = 5) -> dict:
    """Holt 线性趋势双指数平滑：带趋势序列短期预测 + 区间。

    Args:
        data: list
        alpha: float = 0.3
        beta: float = 0.1
        steps: int = 5
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.holt_linear_trend(data, alpha, beta, steps)


@mcp.tool()
def ewma_control_chart(data: list, lam: float = 0.2, L: float = 3.0) -> dict:
    """EWMA 控制图：指数加权移动平均 + 控制限 + 越界点。

    Args:
        data: list
        lam: float = 0.2
        L: float = 3.0
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.ewma_control_chart(data, lam, L)


@mcp.tool()
def cusum_control_chart(data: list, k: float = 0.5, h: float = 5.0) -> dict:
    """CUSUM 控制图：累计和上下臂 + 报警点。

    Args:
        data: list
        k: float = 0.5
        h: float = 5.0
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.cusum_control_chart(data, k, h)


@mcp.tool()
def granger_causality_test(x: list, y: list, lag: int = 2) -> dict:
    """Granger 因果 F 检验：x 是否改善 y 的预测。

    Args:
        x: list
        y: list
        lag: int = 2
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.granger_causality_test(x, y, lag)


@mcp.tool()
def interrupted_time_series(pre: list, post: list) -> dict:
    """中断时间序列（ITS）：干预水平跳变 + 斜率变化检验。

    Args:
        pre: list
        post: list
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.interrupted_time_series(pre, post)


@mcp.tool()
def two_level_effects(factor_names: list, responses: list, levels: list = None) -> dict:
    """两水平全因子：主效应 + 两两交互效应（Yates 顺序响应）。

    Args:
        factor_names: list
        responses: list
        levels: list = None
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.two_level_effects(factor_names, responses, levels)


@mcp.tool()
def rsm_quadratic_fit(x1: list, x2: list, y: list) -> dict:
    """响应面二次模型（2 因素）：系数 + R² + 驻点与曲面类型。

    Args:
        x1: list
        x2: list
        y: list
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.rsm_quadratic_fit(x1, x2, y)


@mcp.tool()
def latin_square_generate(n: int = 4, seed: int = 42) -> dict:
    """拉丁方设计生成（随机化行列与符号）。

    Args:
        n: int = 4
        seed: int = 42
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.latin_square_generate(n, seed)


@mcp.tool()
def manova_oneway(groups: dict, alpha: float = 0.05) -> dict:
    """单因素 MANOVA：Wilks Λ + Rao F 近似。

    Args:
        groups: dict
        alpha: float = 0.05
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.manova_oneway(groups, alpha)


@mcp.tool()
def mahalanobis_outliers(data: list, threshold: float = 3.5) -> dict:
    """马氏距离离群检测（考虑协方差）+ 卡方近似 p。

    Args:
        data: list
        threshold: float = 3.5
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.mahalanobis_outliers(data, threshold)


@mcp.tool()
def pca_components(data: list, k: int = 2) -> dict:
    """PCA 幂迭代：前 k 主成分、方差解释率、载荷。

    Args:
        data: list
        k: int = 2
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.pca_components(data, k)


@mcp.tool()
def partial_correlation(data: list, labels: list = None) -> dict:
    """偏相关矩阵（精度矩阵法）：控制其余变量后的两两相关。

    Args:
        data: list
        labels: list = None
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.partial_correlation(data, labels)


@mcp.tool()
def missingness_patterns(data: list) -> dict:
    """缺失模式表：按行缺失组合计数 + 列缺失率。

    Args:
        data: list
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.missingness_patterns(data)


@mcp.tool()
def rubin_pool(estimates: list) -> dict:
    """Rubin 合并规则：多重插补估计合并 + 总方差/FMI。

    Args:
        estimates: list
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.rubin_pool(estimates)


@mcp.tool()
def propensity_smd(exposed: list, control: list) -> dict:
    """协变量平衡：两组标准化均值差（SMD）。

    Args:
        exposed: list
        control: list
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.propensity_smd(exposed, control)


@mcp.tool()
def process_capability(data: list, lsl: float = None, usl: float = None) -> dict:
    """过程能力：Cp / Cpk / PPM 不合格率估计。

    Args:
        data: list
        lsl: float = None
        usl: float = None
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.process_capability(data, lsl, usl)


@mcp.tool()
def gauge_rr_summary(data: list) -> dict:
    """测量系统 GRR 简化：重复性+再现性占总变异百分比 + ndc。

    Args:
        data: list
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.gauge_rr_summary(data)


@mcp.tool()
def egger_regression_test(effects: list, ses: list) -> dict:
    """Egger 回归检验：漏斗图不对称（发表偏倚）。

    Args:
        effects: list
        ses: list
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.egger_regression_test(effects, ses)


@mcp.tool()
def begg_mazumdar_test(effects: list, ses: list) -> dict:
    """Begg-Mazumdar 秩相关检验（Kendall τ）：发表偏倚。

    Args:
        effects: list
        ses: list
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.begg_mazumdar_test(effects, ses)


@mcp.tool()
def stl_decompose(data: list, period: int) -> dict:
    """经典加法分解：移动平均趋势 + 季节位均值 + 残差 + 季节强度。

    Args:
        data: list
        period: int
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.stl_decompose(data, period)


@mcp.tool()
def seasonal_strength_test(data: list, period: int, alpha: float = 0.05) -> dict:
    """季节性 F 检验：去趋势后按位相分组 ANOVA（精确 F p 值）。

    Args:
        data: list
        period: int
        alpha: float = 0.05
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.seasonal_strength_test(data, period, alpha)


@mcp.tool()
def kpss_test(data: list, lags: int = None) -> dict:
    """KPSS 水平平稳性检验（原假设=平稳，与 ADF 互补）。

    Args:
        data: list
        lags: int = None
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.kpss_test(data, lags)


@mcp.tool()
def ljung_box_test(data: list, lags: int = 10) -> dict:
    """Ljung-Box 白噪声检验：前 h 阶自相关联合为 0（残差诊断）。

    Args:
        data: list
        lags: int = 10
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.ljung_box_test(data, lags)


@mcp.tool()
def theil_sen_trend(data: list, x: list = None) -> dict:
    """Theil-Sen 稳健趋势斜率 + Mann-Kendall 检验（抗离群点）。

    Args:
        data: list
        x: list = None
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.theil_sen_trend(data, x)


@mcp.tool()
def kmeans_cluster(data: list, k: int = 3, iters: int = 100, restarts: int = 5) -> dict:
    """K-Means（k-means++ 初始化 + 多重启）：标签/中心/惯性。

    Args:
        data: list
        k: int = 3
        iters: int = 100
        restarts: int = 5
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.kmeans_cluster(data, k, iters, restarts)


@mcp.tool()
def hierarchical_cluster(data: list, k: int = 3, linkage: str = 'average') -> dict:
    """凝聚层次聚类（average/complete/single）+ 截断 k 簇。

    Args:
        data: list
        k: int = 3
        linkage: str = 'average'
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.hierarchical_cluster(data, k, linkage)


@mcp.tool()
def silhouette_score(data: list, labels: list) -> dict:
    """轮廓系数：样本级 s 值 + 逐簇均值（聚类质量）。

    Args:
        data: list
        labels: list
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.silhouette_score(data, labels)


@mcp.tool()
def adjusted_rand_index(labels_a: list, labels_b: list) -> dict:
    """调整兰德指数 ARI：两次聚类一致性（稳定性/对照真值）。

    Args:
        labels_a: list
        labels_b: list
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.adjusted_rand_index(labels_a, labels_b)


@mcp.tool()
def competing_risk_cif(time: list, event: list, cause: int = 1) -> dict:
    """Aalen-Johansen 竞争风险累积发生率 CIF（多原因）。

    Args:
        time: list
        event: list
        cause: int = 1
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.competing_risk_cif(time, event, cause)


@mcp.tool()
def cuminc_compare(time_g1: list, event_g1: list, time_g2: list, event_g2: list, cause: int = 1, horizon: float = None) -> dict:
    """两组竞争风险 CIF 比较（固定时点近似 z 检验）。

    Args:
        time_g1: list
        event_g1: list
        time_g2: list
        event_g2: list
        cause: int = 1
        horizon: float = None
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.cuminc_compare(time_g1, event_g1, time_g2, event_g2, cause, horizon)


@mcp.tool()
def time_dependent_auc(time: list, event: list, scores: list, horizon: float) -> dict:
    """时间依赖 AUC（cumulative/dynamic 简化）：horizon 处区分度。

    Args:
        time: list
        event: list
        scores: list
        horizon: float
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.time_dependent_auc(time, event, scores, horizon)


@mcp.tool()
def power_survival_logrank(hr: float, alpha: float = 0.05, power: float = 0.8, ratio: float = 1.0, event_rate: float = 0.8) -> dict:
    """Log-rank 所需事件数（Schoenfeld）→ 总样本量。

    Args:
        hr: float
        alpha: float = 0.05
        power: float = 0.8
        ratio: float = 1.0
        event_rate: float = 0.8
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.power_survival_logrank(hr, alpha, power, ratio, event_rate)


@mcp.tool()
def power_mcnemar(p01: float, p10: float, alpha: float = 0.05, power: float = 0.8) -> dict:
    """McNemar 配对设计样本量（对子数）。

    Args:
        p01: float
        p10: float
        alpha: float = 0.05
        power: float = 0.8
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.power_mcnemar(p01, p10, alpha, power)


@mcp.tool()
def power_poisson_rates(rate1: float, rate2: float, time: float = 1.0, alpha: float = 0.05, power: float = 0.8, ratio: float = 1.0) -> dict:
    """两组事件率比较（人时）所需人数。

    Args:
        rate1: float
        rate2: float
        time: float = 1.0
        alpha: float = 0.05
        power: float = 0.8
        ratio: float = 1.0
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.power_poisson_rates(rate1, rate2, time, alpha, power, ratio)


@mcp.tool()
def sample_size_ci_mean(sd: float, half_width: float, alpha: float = 0.05) -> dict:
    """估计精度导向样本量：CI 半宽定 n（Fleiss 修正）。

    Args:
        sd: float
        half_width: float
        alpha: float = 0.05
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.sample_size_ci_mean(sd, half_width, alpha)


@mcp.tool()
def meta_regression(effects: list, ses: list, moderator: list) -> dict:
    """元回归：效应量 ~ 调节变量（混合效应，矩估计 tau²）。

    Args:
        effects: list
        ses: list
        moderator: list
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.meta_regression(effects, ses, moderator)


@mcp.tool()
def leave_one_out_meta(effects: list, ses: list) -> dict:
    """留一法敏感性：逐项剔除重算合并值，标记翻转项。

    Args:
        effects: list
        ses: list
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.leave_one_out_meta(effects, ses)


@mcp.tool()
def mutual_information_score(x: list, y: list, bins: int = 8) -> dict:
    """互信息（分箱 + Miller-Madow 校正）：非线性依赖度量。

    Args:
        x: list
        y: list
        bins: int = 8
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.mutual_information_score(x, y, bins)


@mcp.tool()
def distance_correlation(x: list, y: list, n_perm: int = 49) -> dict:
    """距离相关 dCor + 置换检验：任意形状独立性检验。

    Args:
        x: list
        y: list
        n_perm: int = 49
    Returns:
        dict：见实现说明。
    """
    from sciforge.workbench import analysis as _impl

    return _impl.distance_correlation(x, y, n_perm)


@mcp.tool()
def research_templates() -> dict:
    """列出内置科研模板（综述/实证/方法/复现/开题/预注册），含章节骨架与引导消息。

    Returns:
        dict：{ok, templates: [{id, name, desc, tag, sections, kickoff}]}。
    """
    from sciforge.workbench import templates as _impl

    return {"ok": True, "templates": _impl.list_templates()}


@mcp.tool()
def research_template(id: str) -> dict:
    """取单个科研模板的完整内容（章节骨架 + 引导消息）。

    Args:
        id: 模板 id（见 research_templates）。

    Returns:
        dict：{ok, template} 或 {ok: False, error}。
    """
    from sciforge.workbench import templates as _impl

    t = _impl.get_template(id)
    if t is None:
        return {"ok": False, "error": f"未知模板: {id}"}
    return {"ok": True, "template": t}


@mcp.tool()
def latex_outline(tex: str) -> dict:
    """提取 LaTeX 源码的章节结构大纲（section/subsection/subsubsection，带行号）。

    Args:
        tex: LaTeX 源码文本。

    Returns:
        dict：{ok, outline: [{level, title, line}], sections: int}。
    """
    from sciforge.workbench import latex as _impl

    return _impl.outline(tex)


@mcp.tool()
def bibtex_from_metadata(title: str, doi: str = "", authors: str = "", year: str = "",
                         venue: str = "") -> dict:
    """由文献元数据生成 BibTeX 条目（最小合法 @article/@misc，缺字段兜底）。

    Args:
        title: 文献标题。
        doi: DOI（可选）。
        authors: 作者串（可选，"and" 分隔）。
        year: 年份（可选）。
        venue: 期刊/会议名（可选）。

    Returns:
        dict：{ok, bibtex, key}。
    """
    from sciforge.workbench import bibtex as _impl

    return _impl.make_entry(title=title, doi=doi, authors=authors, year=year, venue=venue)


@mcp.tool()
def review_prompt(text: str, claim_strength: dict | None = None,
                  detect_style: dict | None = None) -> dict:
    """生成「深度审稿」提示词：全文（>32k 截断）+ 本地双视角预分析，供 LLM 接续分析。

    Args:
        text: 待审全文。
        claim_strength: claim_strength 工具的返回（可选）。
        detect_style: detect_style 工具的返回（可选）。

    Returns:
        dict：{ok, prompt, truncated: bool, chars: int}。
    """
    from sciforge.workbench import review as _impl

    return _impl.build_deep_review_prompt(text, claim_strength=claim_strength,
                                          detect_style=detect_style)


@mcp.tool()
def session_search(query: str, limit: int = 50) -> dict:
    """跨会话搜索（桌面端本地会话库）：大小写不敏感匹配 user/assistant/tool 条目。

    Args:
        query: 搜索关键词（空查询报错）。
        limit: 命中上限，默认 50。

    Returns:
        dict：{ok, query, hits: [{session_id, session_name, t, snippet}], total}。
        无桌面会话库（纯 MCP 环境）时返回 ok=True, hits=[], note 说明。
    """
    from sciforge.workbench import search as _impl

    return _impl.search_sessions(query, limit=limit)


@mcp.tool()
def lean_check(code: str, timeout: int = 60) -> dict:
    """Lean 4 形式化验证：对给出的 Lean 代码做真实编译校验，返回结构化诊断。

    Args:
        code: 完整的 Lean 4 代码（可含 import/def/theorem）。
        timeout: 编译超时秒数，默认 60。

    Returns:
        dict：{ok, degraded, timed_out, diagnostics: [{severity, line, col, message}],
        elapsed_ms, lean_version, message}。Lean 未安装时 degraded=True 并给出安装指引。
    """
    from sciforge.formal.lean import lean_check as _impl

    return _impl(code, timeout=timeout)


@mcp.tool()
def lean_scaffold(statement: str, context: str = "", proposition: str = "", name: str = "") -> dict:
    """把定理的自然语言陈述转成 Lean 4 定理骨架（:= by sorry，供人工补证明）。

    Args:
        statement: 定理的自然语言陈述（也可直接是含 `theorem ... : ... := by sorry` 的 Lean 代码）。
        context: 可选背景说明（写进注释）。
        proposition: 可选，Lean 命题类型（如 `∀ n : Nat, n + 0 = n`）——给出则生成该命题的真骨架。
        name: 可选，定理名。

    Returns:
        dict：{ok, scaffold: Lean 4 代码文本}。纯文本转换，不联网。
    """
    from sciforge.formal.lean import lean_scaffold as _impl

    try:
        return {"ok": True, "scaffold": _impl(statement, context=context, proposition=proposition, name=name)}
    except ValueError as e:
        return {"ok": False, "error": str(e)}


@mcp.tool()
def lean_capable_disciplines() -> dict:
    """列出适用 Lean 4 形式化验证的学科（数学/计算机/逻辑/统计/运筹等）。

    Returns:
        dict：{ok, disciplines: [学科名列表], count}。
    """
    from sciforge.formal.lean import LEAN_CAPABLE_DISCIPLINES

    names = sorted(LEAN_CAPABLE_DISCIPLINES)
    return {"ok": True, "disciplines": names, "count": len(names)}


@mcp.tool()
def method_transfer_recommend(field: str, problem: str, top_k: int = 5) -> dict:
    """跨学科方法迁移推荐：给目标领域与问题，从内置跨领域方法知识库（45 条）召回最可迁移的方法。

    基于关键词/同义匹配 + 文本相似度 + 领域距离奖励；优先返回源领域≠目标领域的跨学科方法。

    Args:
        field: 目标领域（可写中/英文别名）。
        problem: 问题描述。
        top_k: 返回条数（1-20，默认 5）。

    Returns:
        dict：{ok, field, results:[{method, source_field, mechanism, similarity, adaptation_reason, cases, …}]}。
    """
    from sciforge.workbench import transfer as _impl

    return _impl.method_transfer_recommend(field, problem, top_k)


@mcp.tool()
def method_lineage(method: str) -> dict:
    """一个方法在学科间的迁徙史：起源于哪个领域、被哪些领域借用、每次迁移保留/改变了什么。

    Args:
        method: 方法名（可写中/英文别名，如 Ising model）。

    Returns:
        dict：{ok, method, origin, mechanism, borrowed_by, migrations:[{from, to, kept, changed}], fields_involved}。
    """
    from sciforge.workbench import transfer as _impl

    return _impl.method_lineage(method)


@mcp.tool()
def analogy_hypotheses(field: str, problem: str, n: int = 3) -> dict:
    """类比假设生成：基于跨领域方法机制生成可检验假设草稿（含预期观测、验证方式、证伪条件）。

    Args:
        field: 目标领域。
        problem: 问题描述。
        n: 生成条数（1-20，默认 3）。

    Returns:
        dict：{ok, hypotheses:[{id, method, statement, expected_observation, validation, falsifiable_if}], template}。
    """
    from sciforge.workbench import transfer as _impl

    return _impl.analogy_hypotheses(field, problem, n)


@mcp.tool()
def transfer_fit_score(method: str, target_field: str, data_notes: str = "") -> dict:
    """跨领域方法适配度评估：多维打分（结构相似度/数据可得性/可检验性/领域距离）+ 总分 + 每维理由。

    Args:
        method: 候选方法名。
        target_field: 目标领域。
        data_notes: 目标数据的描述（用于判断数据可得性）。

    Returns:
        dict：{ok, method, source_field, target_field, dimensions:{…:{score, reason}}, total, precedent}。
    """
    from sciforge.workbench import transfer as _impl

    return _impl.transfer_fit_score(method, target_field, data_notes)


@mcp.tool()
def cross_field_survey(method_keyword: str) -> dict:
    """按方法关键词列出知识库里所有涉及该方法/同族方法的条目，并按领域分组。

    Args:
        method_keyword: 方法关键词（中/英文）。

    Returns:
        dict：{ok, keyword, count, matches:[…], by_field:{领域: [方法]}, n_fields}。
    """
    from sciforge.workbench import transfer as _impl

    return _impl.cross_field_survey(method_keyword)


@mcp.tool()
def figure_narrative_diag(figure_refs: list, sections: dict) -> dict:
    """论文图表叙事诊断：图是否被引用、首次引用是否在附近、哪些论证段缺图支撑、有无孤儿图。

    Args:
        figure_refs: [{id, caption, first_mention_section?, mentioned_chars?}]。
        sections: {节名: 正文文本}。

    Returns:
        dict：{ok, issues:[{type, severity, location, suggestion}], summary}。
    """
    from sciforge.workbench import writing_diag as _impl

    return _impl.figure_narrative_diag(figure_refs, sections)


@mcp.tool()
def contribution_evidence_map(claims: list, evidence: list) -> dict:
    """贡献-证据对齐：每条主张匹配到证据（strong/weak/none）、孤儿证据、覆盖率与问题列表。

    Args:
        claims: [{id, text, section}]。
        evidence: [{id, kind, ref, summary}]。

    Returns:
        dict：{ok, claims:[{id, coverage, best, matches}], orphan_evidence, coverage, issues, verdict}。
    """
    from sciforge.workbench import writing_diag as _impl

    return _impl.contribution_evidence_map(claims, evidence)


@mcp.tool()
def limitations_coverage(discussion_text: str, study_design: dict) -> dict:
    """讨论章局限性完备度：按研究设计推出应提及的局限类别，与讨论文本比对 covered/missing + 覆盖率。

    Args:
        discussion_text: 讨论章（或结论章）文本。
        study_design: {sample_size, design, n_sites, single_blind, self_report, model …}。

    Returns:
        dict：{ok, covered, missing, expected, coverage_rate}。
    """
    from sciforge.workbench import writing_diag as _impl

    return _impl.limitations_coverage(discussion_text, study_design)


@mcp.tool()
def abstract_conclusion_consistency(abstract: str, conclusion: str, results_numbers: list = None) -> dict:
    """摘要-结论一致性：核心数字是否一致、结论强度词是否摘要强于结论、结论是否含摘要没有的新主张。

    Args:
        abstract: 摘要文本。
        conclusion: 结论文本。
        results_numbers: 可选的结果数字清单（辅助校对）。

    Returns:
        dict：{ok, issues, number_mismatch, strength_check, summary}。
    """
    from sciforge.workbench import writing_diag as _impl

    return _impl.abstract_conclusion_consistency(abstract, conclusion, results_numbers or [])


@mcp.tool()
def argument_flow_score(sections: dict) -> dict:
    """论证流评分：按 Intro→Methods→Results→Discussion 检查研究问题句/方法覆盖/结果量化/讨论重述发现。

    Args:
        sections: {节名: 文本}（节名可为中/英文）。

    Returns:
        dict：{ok, dimensions:{…:{score, weight, …}}, total, grade, reasons, issues, verdict}。
    """
    from sciforge.workbench import writing_diag as _impl

    return _impl.argument_flow_score(sections)


@mcp.tool()
def garden_of_forking_paths(analysis_plan: dict, outcomes: list = None) -> dict:
    """多宇宙/分析自由度盘点：统计合理分析组合总数、各自由度贡献、报告比例、未探索的高影响自由度。

    Args:
        analysis_plan: {predictors, outcomes, covariates_sets, inclusion_criteria, transforms, models}（任一可缺省）。
        outcomes: 实际报告的分析列表（可选）。

    Returns:
        dict：{ok, total_combinations, truncated, degrees, reported_ratio, unexplored, warning}。
    """
    from sciforge.workbench import repro_audit as _impl

    return _impl.garden_of_forking_paths(analysis_plan, outcomes or [])


@mcp.tool()
def p_hacking_risk_signals(p_values: list, n_tests: int = 0, alpha: float = 0.05) -> dict:
    """p 值分布异常信号检测（纯统计，不做指控）：alpha 下方堆积、p 曲线左偏、多重比较、winner's curse。

    Args:
        p_values: p 值列表（可为 float 或 {p, n, effect}）。
        n_tests: 检验总数（可选）。
        alpha: 显著性阈值。

    Returns:
        dict：{ok, signals:[{name, observed, expected, flag}], risk_score, risk_level, disclaimer}。
    """
    from sciforge.workbench import repro_audit as _impl

    return _impl.p_hacking_risk_signals(p_values, n_tests, alpha)


@mcp.tool()
def prereg_deviation_audit(prereg: dict, reported: dict) -> dict:
    """预注册与报告的偏差审计：假设增删/主结局变更/N 偏差/分析方法变更/排除标准变更 + 透明度评分。

    Args:
        prereg: {hypotheses, primary_outcome, n_planned, analysis, exclusions}。
        reported: 同结构 + n_actual（可含 notes 说明）。

    Returns:
        dict：{ok, deviations:[{item, type, severity, disclosed}], n_deviations, transparency_score, verdict}。
    """
    from sciforge.workbench import repro_audit as _impl

    return _impl.prereg_deviation_audit(prereg, reported)


@mcp.tool()
def multiverse_summary(specs: list) -> dict:
    """多宇宙结果汇总：估计值分布、显著比例、符号一致性、翻转宇宙、结论稳健性等级。

    Args:
        specs: [{universe, estimate, ci_low, ci_high, p}]。

    Returns:
        dict：{ok, n_universes, estimate_stats, significant_ratio, sign_consistency, flipped, robustness}。
    """
    from sciforge.workbench import repro_audit as _impl

    return _impl.multiverse_summary(specs)


@mcp.tool()
def effect_size_power_retro(effect: float, n: int, test: str = "two_sample",
                            alpha: float = 0.05, r: float = 0.5) -> dict:
    """事后功效与可信度审视：事后功效、MDE、所需 N，并明确警示事后功效不提供 p 值之外的信息。

    Args:
        effect: 观测效应量（Cohen d 或 r 尺度）。
        n: 每组样本量（two_sample）或样本量。
        test: two_sample | one_sample | paired | correlated。
        alpha: 显著性阈值。
        r: correlated 检验时用（须在 (-1,1)）。

    Returns:
        dict：{ok, post_hoc_power, mde_80, n_required_80, sensitivity, warning}。
    """
    from sciforge.workbench import repro_audit as _impl

    return _impl.effect_size_power_retro(effect, n, test, alpha, r)


@mcp.tool()
def reviewer_convergence(reviews: list, threshold: float = 0.5) -> dict:
    """跨审稿人意见收敛分析：issue 聚类 → 共识问题/独有问题、每位审稿人共识贡献率、收敛度。

    Args:
        reviews: [{reviewer, issues:[{text, severity, section, category}]}]。
        threshold: 同题聚类相似度阈值。

    Returns:
        dict：{ok, consensus, unique, per_reviewer, convergence}。
    """
    from sciforge.workbench import review_ext as _impl

    return _impl.reviewer_convergence(reviews, threshold)


@mcp.tool()
def reviewer_persona_review(text: str, section_focus: str = "") -> dict:
    """多视角模拟审稿（模板法）：方法学家/统计学家/领域专家三个 persona 的检查清单 + 对文本的自动扫描。

    Args:
        text: 待审文本。
        section_focus: 可选，聚焦的节。

    Returns:
        dict：{ok, personas:{methods|statistics|domain:{checklist, severity}}, summary}。
    """
    from sciforge.workbench import review_ext as _impl

    return _impl.reviewer_persona_review(text, section_focus)


@mcp.tool()
def response_plan_generator(reviews: list, constraints: dict = None) -> dict:
    """审稿意见→修改计划：按严重度×共识人数排优先级，分配动作类型与工时，预算内排序、超预算标记 defer。

    Args:
        reviews: [{reviewer, issues:[…]}]。
        constraints: {time_budget_hours, can_rerun_experiments, max_new_analyses}（可选）。

    Returns:
        dict：{ok, plan:[{issue, priority, action, hours, skeleton}], deferred, totals}。
    """
    from sciforge.workbench import review_ext as _impl

    return _impl.response_plan_generator(reviews, constraints or {})


@mcp.tool()
def review_completeness_score(review: dict) -> dict:
    """单份审稿意见完整性评分：结构完整性/可操作性/具体性/与推荐连贯性（四维加权 0-1）。

    Args:
        review: {summary, strengths, weaknesses, comments_to_author, minor_issues, recommendation, confidence}。

    Returns:
        dict：{ok, score, dimensions, contradictions, reasons}。
    """
    from sciforge.workbench import review_ext as _impl

    return _impl.review_completeness_score(review)


@mcp.tool()
def rebuttal_alignment_map(reviews: list, response_text: str) -> dict:
    """回复信对齐检查：每条审稿 issue 是否被回应、回应是否说明改动、承诺改动是否指向位置。

    Args:
        reviews: [{reviewer, issues:[{id/text, …}]}]。
        response_text: 回复信全文。

    Returns:
        dict：{ok, aligned, unanswered, vague, no_location, coverage_rate}。
    """
    from sciforge.workbench import review_ext as _impl

    return _impl.rebuttal_alignment_map(reviews, response_text)


@mcp.tool()
def lean_prove(name: str, proposition: str, proof: str = "", timeout: int = 90) -> dict:
    """Lean 4 命题/证明真编译校验：给定命题类型与证明体，用真实 Lean 编译器验证是否证明完整（无 sorry）。

    Args:
        name: 定理/引理名。
        proposition: Lean 命题类型，如 `∀ n : Nat, n + 0 = n`。
        proof: 证明体（可省略 `:=` 或写 `by ...` 战术序列）；留空则生成含 sorry 的骨架并校验命题类型是否合法。
        timeout: 编译超时秒数。

    Returns:
        dict：{ok, verified, proof_complete, degraded, timed_out, diagnostics, lean_version, code, message}。
        proof_complete=True 表示编译通过且不含 sorry/admit（真正证明完成）。
    """
    from sciforge.formal.lean import lean_prove as _impl

    return _impl(name, proposition, proof=proof, timeout=timeout)


@mcp.tool()
def research_start(question: str, project: str = "", workspace: str = "") -> dict:
    """【科研主链路 1/6】开启课题：输入一个问题或猜想，建立状态并返回建议的下一步。

    Args:
        question: 研究问题或猜想（自然语言）。
        project: 课题名（可选；缺省由问题自动生成）。
        workspace: 工作区目录（可选；缺省当前目录）。状态落在 <workspace>/.sciforge/research/<project>/。

    Returns:
        dict：{ok, project, stage, state_path, workflow, next_action}。
    """
    from sciforge.workbench import research_loop as _impl

    return _impl.research_start(question, project=project, workspace=workspace)


@mcp.tool()
def research_hypotheses(project: str, hypotheses: list, question: str = "", workspace: str = "") -> dict:
    """【科研主链路 2/6】登记可证伪假设：每条含陈述、预期观测、证伪条件；同步进假设库。

    Args:
        project: 课题名。
        hypotheses: 假设列表，字符串或 {id, statement, predicted_observation, falsifier}。
        question: 若课题未初始化，可在此给出问题。
        workspace: 工作区目录（可选）。

    Returns:
        dict：{ok, stage, hypotheses, unfalsified（缺证伪判据的编号）, next_action}。
    """
    from sciforge.workbench import research_loop as _impl

    return _impl.research_hypotheses(project, hypotheses, question=question, workspace=workspace)


@mcp.tool()
def research_derive(project: str, hypothesis_id: str, steps: list, assumptions: list = None,
                    lean_proofs: list = None, workspace: str = "") -> dict:
    """【科研主链路 3/6】记录逐步推导链：校验前提引用闭合、找出未验证前提；可附带 Lean 形式化证明验证。

    Args:
        project: 课题名。
        hypothesis_id: 假设编号（如 H1）。
        steps: 推导步骤列表，字符串或 {statement, from: 引用的步骤号列表, method}。
        assumptions: 依赖的前提假设列表（可选）。
        lean_proofs: 可选，Lean 形式化证明列表 [{name, proposition, proof}]（由 agent 给出，本工具调真 Lean 编译器验证）。
        workspace: 工作区目录（可选）。

    Returns:
        dict：{ok, derivation:{steps, premise_closure_ok, weakest_links, completeness, lean_results}, summary, next_action}。
    """
    from sciforge.workbench import research_loop as _impl

    return _impl.research_derive(project, hypothesis_id, steps, assumptions=assumptions,
                                 lean_proofs=lean_proofs, workspace=workspace)


@mcp.tool()
def research_experiment(project: str, hypothesis_id: str, design: dict, data: dict = None,
                        test: str = "auto", name: str = "", workspace: str = "") -> dict:
    """【科研主链路 4/6】实验测试：按设计记录实验（关联假设 hid 入台账）；给 data 则自动做统计检验并判定假设。

    Args:
        project: 课题名。
        hypothesis_id: 假设编号。
        design: 实验设计 dict（如 {independent, dependent, baseline, sample_size, seeds, paired, alpha}）。
        data: 可选 {组名: [数值...]}；两组→t 检验、三组及以上→ANOVA、{x:[...], y:[...]} 配 test="correlation"→Pearson。
        test: auto | t | paired | anova | correlation。
        name: 实验名（可选，自动生成）。
        workspace: 工作区目录（可选）。

    Returns:
        dict：{ok, experiment, verdict(supported|refuted|inconclusive|pending), reason, stats（含精确 p 值）, next_action}。
    """
    from sciforge.workbench import research_loop as _impl

    return _impl.research_experiment(project, hypothesis_id, design, data=data, test=test,
                                     name=name, workspace=workspace)


@mcp.tool()
def research_conclude(project: str, conclusion: str, claims: list = None, workspace: str = "") -> dict:
    """【科研主链路 5/6】汇总结论：把每条主张对齐到实验证据，给出证据覆盖率与未支撑主张清单。

    Args:
        project: 课题名。
        conclusion: 结论正文。
        claims: 可选主张列表（字符串或 {text, hid}）；缺省时从结论自动抽取。
        workspace: 工作区目录（可选）。

    Returns:
        dict：{ok, verdict, evidence_coverage, claims:[{claim, hid, verdict, reason}], limitations, next_action}。
    """
    from sciforge.workbench import research_loop as _impl

    return _impl.research_conclude(project, conclusion, claims=claims, workspace=workspace)


@mcp.tool()
def research_paper(project: str, sections: dict = None, format_target: str = "both",
                   workspace: str = "") -> dict:
    """【科研主链路 6/6】论文成稿：把课题状态（问题/假设/推导/实验结果/结论）组装成 paper.md + paper.tex。

    Args:
        project: 课题名。
        sections: 可选 agent 撰写的段落 {abstract, introduction, methods, discussion, conclusion}（中文节名亦可）。
        format_target: both | tex | md。
        workspace: 工作区目录（可选）。

    Returns:
        dict：{ok, md_path, tex_path, sections, agent_written_sections, auto_filled, next_action}。
    """
    from sciforge.workbench import research_loop as _impl

    return _impl.research_paper(project, sections=sections, format_target=format_target, workspace=workspace)


@mcp.tool()
def research_status(project: str = "", workspace: str = "") -> dict:
    """查询科研主链路进度：各阶段状态、假设/实验/结论概览；project 为空时列出当前工作区所有课题。

    Args:
        project: 课题名（可选）。
        workspace: 工作区目录（可选）。

    Returns:
        dict：{ok, stage, stage_label, hypothesis_statuses, n_experiments, next_action, …} 或 {ok, projects, count}。
    """
    from sciforge.workbench import research_loop as _impl

    return _impl.research_status(project=project, workspace=workspace)


def run() -> None:
    mcp.run()


if __name__ == "__main__":
    run()
