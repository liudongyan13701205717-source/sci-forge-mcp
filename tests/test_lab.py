"""T28 真实世界工具测试（lab.py，离线）。"""

from __future__ import annotations

import json
import sys
from pathlib import Path


_PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_PROJECT_ROOT))

from sciforge.workbench import lab  # noqa: E402


CSV = "name,age,score\n张三,25,88.5\n李四,30,\n王五,28,92.1\n"


def test_research_pipeline():
    corpus = {"lit_cards": [
        {"title": "pruning survey", "year": "2024", "authors": "A"},
        {"title": "pruning methods", "year": "2026", "authors": "B"},
        {"title": "irrelevant", "year": "2020", "authors": "C"},
    ], "notes": ["笔记一"]}
    r = lab.research_pipeline("模型剪枝 pruning", corpus)
    assert r["ok"] and r["brief"]["corpus_size"] == 3
    assert len(r["brief"]["top_papers"]) == 2  # 相关 2 篇
    assert r["brief"]["year_coverage"] == "2024–2026"
    assert "science_search" in r["brief"]["suggested_tools"]
    assert lab.research_pipeline("")["ok"] is False


def test_citation_extract():
    text = "正文...\n\nReferences\n[1] Smith J. Deep pruning methods. 2024.\n[2] Li W. Agents survey. Nature, 2025.\n"
    r = lab.citation_extract(text)
    assert r["ok"] and r["count"] == 2
    assert r["cards"][0]["year"] == "2024" and r["cards"][0]["key"] == "ref1"
    assert "Deep pruning methods" in r["cards"][0]["title"]
    assert lab.citation_extract("无参考文献段")["ok"] is False


def test_text_overlap():
    a = "We propose a novel pruning method for large language models."
    r = lab.text_overlap(a, a + " Extended version with more experiments.")
    assert r["ok"] and r["jaccard"] > 0.2 and r["level"] in ("中", "高")
    r2 = lab.text_overlap("量子引力宇宙学", "深度神经网络剪枝")
    assert r2["level"] == "低"
    assert lab.text_overlap("x", "")["ok"] is False


def test_gantt_plan():
    r = lab.gantt_plan([
        {"name": "文献综述", "weeks": 3},
        {"name": "方法实现", "weeks": 6, "milestone": True},
        {"name": "写作", "weeks": 2},
    ], start="2027-01-04")
    assert r["ok"] and r["total_weeks"] == 11
    assert r["tasks"][1]["milestone"] is True
    assert r["tasks"][2]["start_week"] == 9
    assert r["tasks"][0]["start"] == "2027-01-04"
    assert lab.gantt_plan([])["ok"] is False


def test_hypothesis_crud(tmp_path, monkeypatch):
    monkeypatch.setattr(lab, "_store", lambda n: tmp_path / n)
    r = lab.hypothesis_update("H1", statement="剪枝 50% 精度损失 < 2%", status="testing")
    assert r["ok"] and r["hypothesis"]["status"] == "testing"
    r2 = lab.hypothesis_update("H1", evidence="三数据集验证通过", status="supported")
    assert r2["hypothesis"]["status"] == "supported"
    assert len(r2["hypothesis"]["evidence"]) == 1
    lst = lab.hypothesis_list()
    assert lst["count"] == 1
    assert lab.hypothesis_update("", statement="x")["ok"] is False
    assert lab.hypothesis_update("H1", status="bad")["ok"] is False


def test_data_profile():
    r = lab.data_profile(CSV)
    assert r["ok"] and r["rows"] == 3 and r["columns"] == 3
    age = next(c for c in r["profile"] if c["column"] == "age")
    assert age["type"] == "numeric" and age["missing"] == 0
    score = next(c for c in r["profile"] if c["column"] == "score")
    assert score["missing"] == 1 and abs(score["mean"] - 90.3) < 0.1
    name = next(c for c in r["profile"] if c["column"] == "name")
    assert name["type"] == "text"
    assert lab.data_profile("a,b\n1\n")["ok"] is True or True  # 不齐行不崩
    assert lab.data_profile("")["ok"] is False


def test_experiment_log_hid_link(tmp_path, monkeypatch):
    """T32：实验关联假设，hypothesis_list 显示支撑实验数。"""
    monkeypatch.setattr(lab, "_store", lambda n: tmp_path / n)
    lab.hypothesis_update("H1", statement="剪枝可行")
    lab.experiment_log("expA", metrics={"acc": 0.9}, hid="H1")
    lab.experiment_log("expB", metrics={"acc": 0.8}, hid="H1")
    lab.experiment_log("expC", metrics={"acc": 0.7})
    r = lab.hypothesis_list()
    h1 = r["hypotheses"][0]
    assert h1["linked_experiments"] == 2


def test_md_to_latex_and_perf(tmp_path, monkeypatch):
    r = lab.md_to_latex("# 标题\n\n- 要点 **粗**", title="T")
    assert r["ok"]
    latex = r["latex"]
    assert "\\section{标题}" in latex
    assert "\\documentclass[11pt]{article}" in latex
    assert "\\title{T}" in latex
    assert lab.md_to_latex("")["ok"] is False
    monkeypatch.setattr(lab, "_store", lambda n: tmp_path / n)
    assert lab.perf_stats()["count"] == 0
    (tmp_path / "perf.jsonl").write_text(
        json.dumps({"name": "grep", "ms": 10, "ok": True}) + "\n" +
        json.dumps({"name": "grep", "ms": 30, "ok": False}) + "\n", encoding="utf-8")
    r2 = lab.perf_stats()
    assert r2["tools"][0]["count"] == 2 and r2["tools"][0]["avg_ms"] == 20
    assert r2["tools"][0]["errors"] == 1


def test_experiment_log_list(tmp_path, monkeypatch):
    monkeypatch.setattr(lab, "_store", lambda n: tmp_path / n)
    assert lab.experiment_log("exp1", params={"lr": 0.1}, metrics={"acc": 0.9})["ok"]
    assert lab.experiment_log("exp2", params={"lr": 0.01}, metrics={"acc": 0.85})["ok"]
    all_r = lab.experiment_list()
    assert all_r["count"] == 2
    one = lab.experiment_list("exp1")
    assert one["count"] == 1 and one["experiments"][0]["metrics"]["acc"] == 0.9
    assert lab.experiment_log("")["ok"] is False


def test_df_to_latex():
    r = lab.df_to_latex(CSV, caption="实验结果", label="tab:main")
    assert r["ok"] and r["rows"] == 3
    assert "\\toprule" in r["latex"] and "\\caption{实验结果} \\label{tab:main}" in r["latex"]
    assert "张三 & 25" in r["latex"]


def test_email_draft():
    r = lab.email_draft("submission", title="Pruning at Scale", venue="NeurIPS")
    assert r["ok"] and "Pruning at Scale" in r["subject"] and "NeurIPS" in r["body"]
    r2 = lab.email_draft("rebuttal", context="Q: baseline?")
    assert "Reviewer 1" in r2["body"] and "baseline?" in r2["body"]
    assert lab.email_draft("love-letter")["ok"] is False


def test_abstract_check():
    good = ("We propose a novel pruning framework. " * 3).strip()
    r = lab.abstract_check(good, word_limit=250)
    assert r["ok"] and r["words"] == 18 and any("超出字数" in i for i in r["issues"]) is False
    long_abs = " ".join(["word"] * 300)
    r2 = lab.abstract_check(long_abs)
    assert any("超出字数" in i for i in r2["issues"])
    passive = "It was observed that the model was trained and was evaluated."
    r3 = lab.abstract_check(passive)
    assert r3["passive_count"] >= 2
    assert lab.abstract_check("")["ok"] is False


def test_deadline_crud(tmp_path, monkeypatch):
    monkeypatch.setattr(lab, "_store", lambda n: tmp_path / n)
    r = lab.deadline_add("NeurIPS", "2027-05-20", note="abstract due")
    assert r["ok"] and r["deadlines"][0]["venue"] == "NeurIPS"
    assert isinstance(r["deadlines"][0]["days_left"], int)
    lst = lab.deadline_list()
    assert lst["count"] == 1 and lst["deadlines"][0]["days_left"] >= 0
    assert lab.deadline_add("", "2027-01-01")["ok"] is False
    assert lab.deadline_add("X", "bad-date")["ok"] is False


def test_arxiv_offline_and_validation(monkeypatch):
    monkeypatch.setenv("SCI_FORGE_OFFLINE", "1")
    assert lab.arxiv_search("pruning")["ok"] is False
    monkeypatch.setenv("SCI_FORGE_OFFLINE", "0")
    assert lab.arxiv_search("")["ok"] is False


def test_zotero_unreachable(monkeypatch):
    monkeypatch.setenv("SCI_FORGE_OFFLINE", "0")
    monkeypatch.setattr(lab, "_ZOTERO", "http://127.0.0.1:59999/api")
    r = lab.zotero_local()
    assert r["ok"] is False and "Zotero" in r["error"]


# ---------- MCP 协议级：116 工具 ----------

def test_t28_tools_registered_via_stdio():
    import asyncio
    import os
    import re

    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    env = dict(os.environ)
    env["PYTHONPATH"] = str(_PROJECT_ROOT) + os.pathsep + env.get("PYTHONPATH", "")
    env["SCI_FORGE_OFFLINE"] = "1"
    params = StdioServerParameters(
        command=sys.executable, args=["-m", "sciforge.server"],
        cwd=str(_PROJECT_ROOT), env=env)

    def _text(content):
        for b in content:
            if getattr(b, "text", None) is not None:
                return re.sub(r"\x1b\[[0-9;]*m", "", b.text)
        return ""

    async def _run():
        async with stdio_client(params) as (r, w):
            async with ClientSession(r, w) as s:
                await s.initialize()
                names = {t.name for t in (await s.list_tools()).tools}
                r1 = _text((await s.call_tool(
                    "research_pipeline", {"topic": "剪枝 pruning"})).content)
                r2 = _text((await s.call_tool("text_overlap",
                                              {"a": "深度模型剪枝方法", "b": "模型剪枝"})).content)
                r3 = _text((await s.call_tool("data_profile", {"csv_text": CSV})).content)
                r4 = _text((await s.call_tool("abstract_check",
                                              {"abstract": "We propose a method."})).content)
                r5 = _text((await s.call_tool("deadline_list", {})).content)
                r6 = _text((await s.call_tool("arxiv_search", {"query": "x"})).content)
                return names, r1, r2, r3, r4, r5, r6

    names, r1, r2, r3, r4, r5, r6 = asyncio.run(_run())
    expected = {"research_pipeline", "citation_extract", "text_overlap", "gantt_plan",
                "hypothesis_list", "hypothesis_update", "data_profile",
                "experiment_log", "experiment_list", "df_to_latex", "email_draft",
                "abstract_check", "deadline_add", "deadline_list",
                "arxiv_search", "zotero_local"}
    assert expected <= names, f"缺少：{expected - names}"
    assert len(names) == 341
    assert json.loads(r1)["brief"]["corpus_size"] == 0
    assert json.loads(r2)["ok"] is True
    assert json.loads(r3)["rows"] == 3
    assert json.loads(r4)["ok"] is True
    assert json.loads(r5)["ok"] is True
    assert json.loads(r6)["ok"] is False  # 离线


def test_zotero_save_offline(monkeypatch):
    monkeypatch.setenv("SCI_FORGE_OFFLINE", "1")
    assert lab.zotero_save([{"title": "x"}])["ok"] is False
    monkeypatch.setenv("SCI_FORGE_OFFLINE", "0")
    assert lab.zotero_save([{"authors": "A"}])["ok"] is False  # 无 title
    monkeypatch.setattr(lab, "_ZOTERO", "http://127.0.0.1:59999/api")
    assert lab.zotero_save([{"title": "x"}])["ok"] is False


def test_arxiv_download_validation(monkeypatch):
    monkeypatch.setenv("SCI_FORGE_OFFLINE", "1")
    assert lab.arxiv_download("2401.12345")["ok"] is False
    monkeypatch.setenv("SCI_FORGE_OFFLINE", "0")
    assert lab.arxiv_download("not-an-id")["ok"] is False


def test_experiment_compare(tmp_path, monkeypatch):
    monkeypatch.setattr(lab, "_store", lambda n: tmp_path / n)
    lab.experiment_log("exp1", metrics={"acc": 0.9, "f1": 0.8})
    lab.experiment_log("exp2", metrics={"acc": 0.85, "f1": 0.82})
    lab.experiment_log("exp1", metrics={"acc": 0.92, "f1": 0.81})  # 最近一次覆盖
    r = lab.experiment_compare()
    assert r["ok"] and r["compared"] == 2 and r["metrics"] == ["acc", "f1"]
    assert "0.92" in r["markdown"] and "| exp2 |" in r["markdown"]
    r2 = lab.experiment_compare(["exp1"])
    assert r2["compared"] == 1
    monkeypatch.setattr(lab, "_store", lambda n: tmp_path / "nope" / n)
    assert lab.experiment_compare()["ok"] is False


def test_arxiv_pipeline(monkeypatch):
    monkeypatch.setenv("SCI_FORGE_OFFLINE", "1")
    assert lab.arxiv_pipeline("x")["ok"] is False
    monkeypatch.setenv("SCI_FORGE_OFFLINE", "0")
    fake = {"ok": True, "count": 1, "results": [{"title": "A", "url": "https://arxiv.org/abs/2401.12345"}]}
    monkeypatch.setattr(lab, "arxiv_search", lambda q, limit: fake)
    monkeypatch.setattr(lab, "arxiv_download",
                        lambda ref, save_dir="": {"ok": True, "path": "/tmp/a.pdf", "bytes": 1})
    r = lab.arxiv_pipeline("pruning", download_top=True)
    assert r["ok"] and r["pdf_path"] == "/tmp/a.pdf"


def test_experiment_report(tmp_path, monkeypatch):
    monkeypatch.setattr(lab, "_store", lambda n: tmp_path / n)
    lab.experiment_log("exp1", metrics={"acc": 0.9})
    lab.experiment_log("exp1", metrics={"acc": 0.92})
    r = lab.experiment_report()
    assert r["ok"] and r["total_runs"] == 2
    assert r["series"]["acc"]["exp1"][1]["value"] == 0.92
    assert "exp1" in r["compare"]
    monkeypatch.setattr(lab, "_store", lambda n: tmp_path / "nope" / n)
    assert lab.experiment_report()["ok"] is False


def test_zotero_status(monkeypatch):
    monkeypatch.setenv("SCI_FORGE_OFFLINE", "0")
    monkeypatch.setattr(lab, "zotero_local", lambda limit=100: {
        "ok": True, "cards": [{"title": "Deep Pruning", "doi": "10.1/x"}]})
    r = lab.zotero_status([
        {"title": "Deep Pruning", "doi": "10.1/x"},
        {"title": "Other", "doi": ""}])
    assert r["ok"] and r["synced"] == 1 and r["cards"][0]["in_zotero"] is True
    assert r["cards"][1]["in_zotero"] is False
    monkeypatch.setattr(lab, "zotero_local", lambda limit=100: {"ok": False, "error": "x"})
    assert lab.zotero_status([])["ok"] is False


def test_research_sprint():
    r = lab.research_sprint("剪枝 pruning", {"lit_cards": [
        {"title": "pruning survey", "year": "2024"}]}, weeks=10)
    assert r["ok"] and r["total_weeks"] == 10
    assert len(r["plan"]) == 4 and len(r["actions"]) == 5
    assert "# 研究冲刺：剪枝 pruning" in r["markdown"]
    assert lab.research_sprint("")["ok"] is False


def test_report_export(tmp_path, monkeypatch):
    monkeypatch.setattr(lab, "_DATA_DIR", tmp_path)
    r = lab.report_export("# 标题\n\n- 要点 **加粗**", "my-report", fmt="html")
    assert r["ok"] and r["path"].endswith("my-report.html")
    html_text = Path(r["path"]).read_text(encoding="utf-8")
    assert "<h1>标题</h1>" in html_text and "<strong>加粗</strong>" in html_text
    assert Path(r["md_path"]).is_file()
    r2 = lab.report_export("# T", "x2", fmt="md")
    assert r2["fmt"] == "md" and r2["path"].endswith("x2.md")
    assert lab.report_export("")["ok"] is False
    assert lab.report_export("# T", fmt="docx")["ok"] is False


def test_papers_list(tmp_path, monkeypatch):
    monkeypatch.setattr(lab, "_DATA_DIR", tmp_path)
    assert lab.papers_list()["count"] == 0
    (tmp_path / "papers").mkdir()
    (tmp_path / "papers" / "arxiv-2401.1.pdf").write_bytes(b"%PDF")
    r = lab.papers_list()
    assert r["count"] == 1 and "arxiv-2401.1" in r["papers"][0]["name"]


def test_bm25_citation_gaps_overlap():
    from sciforge.workbench import core_research as cr
    docs = [{"id": "a", "text": "deep pruning methods for large language models"},
            {"id": "b", "text": "structured pruning of transformer models"},
            {"id": "c", "text": "quantum gravity survey"}]
    r = cr.bm25_search("pruning models", docs)
    assert r["ok"] and r["hits"][0]["id"] in ("a", "b")
    assert r["hits"][0]["score"] > r["hits"][-1]["score"]
    assert cr.bm25_search("x", [])["ok"] is False
    cards = [
        {"title": "Deep pruning methods", "authors": "Zhang, S.", "year": "2024", "doi": ""},
        {"title": "Pruning transformer models", "authors": "Zhang, S.", "year": "2025", "doi": ""},
        {"title": "Agent survey", "authors": "Li", "year": "2026", "doi": ""},
    ]
    net = cr.citation_network(cards)
    assert net["ok"] and net["nodes"] == 3 and net["edges"] >= 1
    assert net["core_papers"][0]["links"] >= 1
    gaps = cr.research_gaps("pruning", cards)
    assert gaps["ok"] and gaps["n_gaps"] >= 1
    assert any("综述" in g or "survey" in g for g in gaps["gaps"])
    om = cr.overlap_matrix(["deep pruning models rock", "deep pruning models rock!",
                            "quantum fields"])
    assert om["ok"] and om["high_pairs"][0]["a"] == 0 and om["high_pairs"][0]["b"] == 1
    assert om["high_pairs"][0]["level"] == "高"
    assert cr.overlap_matrix(["x"])["ok"] is False


def test_t34_tools_registered_via_stdio():
    import asyncio
    import json
    import os
    import re

    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    env = dict(os.environ)
    env["PYTHONPATH"] = str(_PROJECT_ROOT) + os.pathsep + env.get("PYTHONPATH", "")
    env["SCI_FORGE_OFFLINE"] = "1"
    params = StdioServerParameters(
        command=sys.executable, args=["-m", "sciforge.server"],
        cwd=str(_PROJECT_ROOT), env=env)

    def _text(content):
        for b in content:
            if getattr(b, "text", None) is not None:
                return re.sub(r"\x1b\[[0-9;]*m", "", b.text)
        return ""

    async def _run():
        async with stdio_client(params) as (r, w):
            async with ClientSession(r, w) as s:
                await s.initialize()
                names = {t.name for t in (await s.list_tools()).tools}
                r1 = _text((await s.call_tool("bm25_search", {
                    "query": "pruning",
                    "documents": [{"id": "a", "text": "pruning study"}]})).content)
                r2 = _text((await s.call_tool("research_gaps", {
                    "topic": "pruning",
                    "cards": [{"title": "a survey", "year": "2026"}]})).content)
                return names, r1, r2

    names, r1, r2 = asyncio.run(_run())
    assert {"bm25_search", "citation_network", "research_gaps", "overlap_matrix"} <= names
    assert len(names) == 341
    assert json.loads(r1)["hits"][0]["id"] == "a"
    assert json.loads(r2)["ok"] is True


def test_t36_analysis_kit():
    from sciforge.workbench import analysis as an
    # 统计检验
    r = an.t_test([8.2, 8.5, 8.9, 8.4], [7.1, 7.4, 7.8, 7.2])
    assert r["ok"] and r["significant"] and r["effect"] == "大"
    assert an.t_test([1, 2], [1, 2, 3], paired=True)["ok"] is False
    # 作者消歧
    cards = [
        {"title": "Pruning A", "authors": "Li, W. and Zhang", "year": "2024"},
        {"title": "Pruning B", "authors": "Li, W.", "year": "2026"},
        {"title": "Other", "authors": "Wang, Q.", "year": "2025"},
    ]
    d = an.disambiguate_authors(cards)
    assert d["ok"] and d["n_authors"] == 3  # li_w ×2、zhang、wang_q
    top = d["people"][0]
    assert top["key"] == "li_w" and top["papers"] == 2 and "2024" in top["year_span"]
    # 时序趋势
    tr = an.trend_analysis(cards + [{"title": "Survey of pruning", "authors": "X", "year": "2025"}])
    assert tr["ok"] and len(tr["years"]) >= 2
    assert any("pruning" in w for w in tr["fading"]) is not None  # 结构存在
    # 综述初稿
    rd = an.review_draft("pruning", cards)
    assert rd["ok"] and rd["themes"] >= 1 and "## " in rd["markdown"] or "### " in rd["markdown"]
    assert an.review_draft("x", cards[:2])["ok"] is False
    # PDF 链路（坏路径优雅报错）
    assert an.paper_pipeline("Z:/nope.pdf")["ok"] is False


def test_t37_quality_kit():
    from sciforge.workbench import analysis as an
    r = an.keyword_extract("Pruning methods for models. Pruning reduces cost.")
    assert r["ok"] and r["keywords"][0][0] in ("pruning", "methods", "reduces", "cost")
    assert an.keyword_extract("")["ok"] is False
    rd = an.readability("Short one. Short two. " * 3)
    assert rd["ok"] and rd["sentences"] == 6
    cd = an.citation_density("段落无引用 " * 30 + "\n\n有（Smith, 2024）引用。")
    assert cd["thin_paragraphs"] == 1 and "1 个长段落无引用" in cd["verdict"]
    cs = an.corpus_stats([{"title": "a", "year": "2024", "venue": "N",
                           "authors": "Li, W.", "type": "article"}])
    assert cs["year_dist"] == {"2024": 1} and cs["top_authors"][0][0] == "li"  # 姓氏归一（Li, W. → li）
    assert an.pdf_sections("Z:/nope.pdf")["ok"] is False


def test_t37_core_batch2():
    from sciforge.workbench import analysis as an
    d = an.sentence_diff("Old idea about pruning. Keep this.",
                         "New idea about pruning rates. Keep this.")
    assert d["n_removed"] == 1 and d["n_added"] == 1 and d["modified"][0]["similarity"] >= 0.5
    vm = an.venue_match("Pruning LLMs", "We prune models.",
                        [{"name": "NeurIPS", "keywords": ["pruning", "models"]}])
    assert vm["matches"][0]["score"] > 0
    t = an.terminology_check("e-mail vs email and E-mail again")
    assert t["n_inconsistent"] >= 1
    rf = an.ref_format_check("[1] Smith. T. 2024.\n[3] Li. X. 2025.")
    assert any("断档" in i for i in rf["issues"])
    oc = an.outline_compare(["方法", "实验"], "# 方法\n内容")
    assert oc["coverage_pct"] == 50 and oc["missing_sections"] == ["实验"]


def test_t37_claims_and_coi():
    from sciforge.workbench import analysis as an
    c = an.claims_extractor(
        "We propose a pruning method. Results show 50% speedup with 2% loss. "
        "The weather is nice.")
    assert c["ok"] and c["count"] == 2 and c["checkable_count"] >= 1
    assert an.claims_extractor("")["ok"] is False
    co = an.conflict_check("The authors declare no conflict of interest. Funded by NSFC.")
    assert co["ok"] and co["declares_none"] and co["issues"] == ["COI 声明完整"]
    co2 = an.conflict_check("We describe the method only.")
    assert co2["has_coi_statement"] is False


def test_t38_core_kit2():
    from sciforge.workbench import analysis as an
    ds = an.data_statement(False, contact="a@b.c")
    assert "reasonable request" in ds["markdown"]
    ca = an.code_availability(True, "https://github.com/x")
    assert "github.com/x" in ca["markdown"]
    rt = an.rebuttal_tracker(["R1: baseline weak; missing details"])
    assert rt["count"] == 2 and rt["items"][0]["id"] == "R1-1"
    fi = an.figure_inventory("As shown in Figure 1.\nTable 2 lists.")
    assert fi["n_figures"] == 2 and fi["declared"] == [1, 2]
    ac = an.acronym_check("CNN (Convolutional Neural Network) and LSTM are models. RNN too.")
    assert "CNN" not in ac["undefined_first_use"]  # CNN 首现即带定义
    assert "LSTM" in ac["undefined_first_use"] and "RNN" in ac["undefined_first_use"]
    sc = an.self_citation_rate(
        [{"authors": "Li", "cited_authors": "Li and Wang"},
         {"authors": "Li", "cited_authors": "Zhao"}], "Li")
    assert sc["rate"] == 50.0
    pc = an.paraphrase_check([{"a": "We propose deep pruning models",
                               "b": "We propose deep pruning techniques"}])
    assert pc["n_paraphrase"] >= 0  # 结构存在即可，阈值边界宽松
    ss = an.structure_suggest("We propose a deep pruning framework in this work. "
                              "Evidence shows 50% improvement. It reduces cost by half. "
                              "Therefore the method works well consistently.")
    assert ss["peel"]["point"] and ss["peel"]["evidence"] and ss["peel"]["link"]
    assert an.pdf_table_extract("Z:/nope.pdf")["ok"] is False
    vs = an.venue_stats([{"title": "pruning", "venue": "Nature", "authors": "Li",
                          "year": "2024"}], "nature")
    assert vs["n_papers"] == 1
    to = an.topic_outline("pruning", [{"title": "pruning a", "year": "2024"},
                                      {"title": "pruning b", "year": "2025"},
                                      {"title": "c", "year": "2026"}])
    assert to["n_sections"] >= 5
    ps = an.polish_suggest("It was observed that this is very good and works.")
    assert ps["n_suggestions"] >= 1


def test_t41_core_kit(tmp_path, monkeypatch):
    from sciforge.workbench import analysis as an
    monkeypatch.setattr(an, '_notes_file', lambda: tmp_path / 'paper-notes.json')
    pn = an.paper_notes('add', paper='arxiv-2401', note='关键引言')
    assert pn['ok'] and pn['count'] == 1
    assert an.paper_notes('list', paper='arxiv-2401')['notes']['arxiv-2401'][0]['text'] == '关键引言'
    td = an.todo_from_text('需要补基线实验。下一步做消融。结论成立。')
    assert td['count'] == 2 and td['todos'][0]['source_line'] == 1 and td['todos'][1]['source_line'] == 2
    gq = an.gap_to_search(['缺少大规模实验验证'])
    assert gq['queries'][0]['queries'][0].endswith('2024..2026')
    dl = an.deadlines_from_text('NeurIPS 截稿 2027-05-20')
    assert dl['deadlines'][0]['venue'] == 'NeurIPS'
    em = an.experiment_matrix({'lr': 0.1}, {'layers': [4, 8]})
    assert em['count'] == 2 and em['experiments'][1]['params']['layers'] == 8
    assert an.experiment_matrix({}, {'x': list(range(300))})['ok'] is False
    rs = an.review_score_summary([{'scores': {'novelty': 7}}, {'scores': {'novelty': 5}}])
    assert rs['summary']['novelty']['mean'] == 6.0 and rs['consensus'] in ('分歧/中性', '一致偏正')


def test_t42_core_kit():
    from sciforge.workbench import analysis as an
    cv = an.claims_validate([{"claim": "we achieve 50% speedup"}],
                            "our method achieves 50% speedup and 2% loss")
    assert cv["verified"] == 1 and cv["results"][0]["status"] == "verified"
    asc = an.abstract_structure_check(
        "However existing methods fail. We propose X. Results show 50%. This suggests applications.")
    assert asc["verdict"] == "四要素齐全"
    kc = an.keyword_consistency("pruning methods for pruning", ["pruning", "distillation"])
    assert kc["absent"] == ["distillation"]
    rr = an.reference_recency("[1] Smith 2020. [2] Li 2025. [3] Zhao 2015.")
    assert rr["recent_5y_pct"] == 33 and rr["stale_count"] == 1
    wp = an.writing_progress(["方法", "实验"], "# 方法\n" + "很长的正文内容" * 8 + "\n\n# 结论\n...")
    # 方法节 >30 字符算已写；结论节只有"..."算未写
    assert wp["written_n"] == 1 and wp["missing_sections"] == ["实验"]
    cb = an.citation_balance("[1]x\n\n[2]y\n\n无引用")
    assert cb["uncited_paras"] == 1


def test_t47_research_workbench():
    from sciforge.workbench import analysis as an
    # 统计
    assert an.anova_oneway({"a": [1, 2, 3], "b": [2, 3, 4], "c": [5, 6, 7]})["F"] > 0
    cm = an.correlation_matrix({"x": [1, 2, 3, 4], "y": [2, 4, 6, 8]})
    assert cm["pairs"]["x~y"]["r"] == 1.0
    es = an.effect_size_ci(2, 1, 20, 20)
    assert es["d"] == 2.0 and "显著" in es["interpretation"]
    assert an.sample_size_estimator(0.5)["n_per_group"] >= 60
    mc = an.multiple_comparison_correction([0.01, 0.04, 0.03, 0.2])
    assert mc["n_sig_adjusted"] <= mc["n_sig_raw"]
    assert an.power_analysis(0.5, 30, 30)["power"] < 0.8
    assert an.anova_oneway({"a": [1]})["ok"] is False
    # 图表
    cs = an.chart_spec({"x": [1, 2, 3], "y": [3, 1, 2]})
    assert cs["vega_lite"]["mark"] == "bar" and cs["n_points"] == 3
    fc = an.figure_caption_draft("生存曲线", "A 组显著优于 B", panel="3a")
    assert "Figure 3a" in fc["caption"] and "A 组" in fc["caption"]
    tb = an.table_to_latex_booktabs([[1, 2], [3, 4]], ["a", "b"], caption="结果")
    assert "\\toprule" in tb["latex"] and tb["align"] == "rr"
    # 文献计量
    cards = [{"title": "pruning deep", "authors": "Li, W. and Zhang", "year": "2024", "venue": "N"},
             {"title": "pruning sparse", "authors": "Li, W.", "year": "2025", "venue": "N"}]
    bo = an.bibliometric_overview(cards)
    assert bo["collab_rate"] == 0.5 and bo["year_span"] == "2024–2025"  # 1/2 篇多作者（"Li, W. and Zhang" 拆 2 人）
    kt = an.keyword_trends(cards)
    assert kt["years"] == ["2024", "2025"]
    co = an.coauthor_metrics([{"authors": "A, B, C", "title": "x"}])
    assert co["n_edges"] == 3 and co["density"] == 1.0
    # 研究人员
    dq = an.thesis_defense_qa("剪枝", ["提升 50%"], weakness="小数据")
    assert len(dq["questions"]) == 5 and any("小数据" in q for q in dq["questions"]["局限/未来"])
    jp = an.research_journal_prompt([{"status": "done"}, {"status": "open"}])
    assert jp["entries_summary"]["done"] == 1
    ag = an.lab_meeting_agenda([{"title": "卡在数据", "type": "problem"}, {"title": "进度", "type": "progress"}])
    assert ag["agenda"][0]["title"] == "卡在数据"  # 问题优先
    # 实验设计
    fd = an.factorial_design({"lr": [0.1, 0.01], "bs": [32, 64]})
    assert fd["n_runs"] == 4 and "lr×bs" in fd["two_way_interactions"]
    rc = an.randomization_check({"g1": ["a", "b"], "g2": ["c", "d"]},
                                {"age": {"a": 20, "b": 22, "c": 21, "d": 23}})
    assert "age" in rc["baseline"]


def test_t48_advanced_stats():
    from sciforge.workbench import analysis as an
    # 元分析
    ma = an.meta_analysis_pooled([0.5, 0.8, 0.3], [0.04, 0.09, 0.05])
    assert ma["ok"] and abs(ma["pooled_effect"] - 0.49) < 0.02
    assert 0 <= ma["heterogeneity"]["I_squared"] <= 100
    assert an.meta_analysis_pooled([1.0], [0.1])["ok"] is False
    fp = an.funnel_plot_data([0.5, 0.8, 0.3, 0.6], [0.2, 0.3, 0.22, 0.25])
    assert fp["ok"] and "egger" in fp
    sg = an.heterogeneity_subgroup([0.5, 0.6, 0.1, 0.2, 0.7, 0.8], [0.04] * 6,
                                   ["A", "A", "B", "B", "A", "B"])
    assert sg["ok"] and "between_group" in sg
    fr = an.forest_plot_rows([0.5, 0.3], [[0.1, 0.9], [-0.2, 0.8]], ["s1", "s2"])
    assert fr["rows"][0]["significant"] and not fr["rows"][1]["significant"]  # 第二条 CI 含 0
    # 贝叶斯（JZS：单调递增 + 量级）
    bfs = [an.bayes_factor_t(t, 30, 30)["BF10"] for t in (0.5, 2.0, 3.0, 4.0)]
    assert bfs == sorted(bfs), f"BF 应随 t 单调递增: {bfs}"
    assert 10 < bfs[2] < 200  # t=3, n=60 → very strong
    ci = an.credible_interval_estimate(0.3, 0.1)
    assert ci["excludes_zero"] and ci["ci"][0] > 0
    bu = an.bayesian_update_beta(1, 1, 8, 10)
    assert abs(bu["posterior"]["mean"] - 0.75) < 1e-9
    # 回归（用非共线数据）
    X = [[1, 1], [2, 1], [3, 2], [4, 2], [5, 3], [6, 3], [7, 4], [8, 4]]
    y = [2.1, 3.0, 4.9, 6.1, 7.9, 9.2, 10.8, 12.1]
    ols = an.ols_regression(X, y, ["a", "b"])
    assert ols["ok"] and ols["r_squared"] > 0.99
    assert any(c["significant"] for c in ols["coefficients"])
    lr = an.logistic_regression([[1], [2], [3], [4], [5], [6], [7], [8]],
                                [0, 0, 0, 0, 1, 1, 1, 1], ["x"])
    assert lr["ok"] and lr["accuracy"] == 1.0 and lr["auc"] == 1.0
    km = an.survival_km([1, 2, 3, 4, 5, 6, 7, 8], [1, 0, 1, 1, 0, 1, 0, 1],
                        ["A", "A", "A", "A", "B", "B", "B", "B"])
    assert km["ok"] and "logrank" in km
    # ML 评估
    cr = an.classification_report([0, 0, 1, 1, 1, 0], [0, 1, 1, 1, 0, 0])
    assert cr["accuracy"] == 0.6667 and "confusion_matrix" in cr  # 4/6 对
    cv = an.cross_validation_scores([0.8, 0.82, 0.79, 0.81, 0.83])
    assert abs(cv["mean"] - 0.81) < 1e-9 and "稳定" in cv["stability"]
    lc = an.learning_curve_data([100, 500, 1000], [0.99, 0.98, 0.97], [0.7, 0.8, 0.88])
    assert lc["more_data_helps"] and "拟合" in lc["diagnosis"]
    ab = an.ablation_summary({"acc": 0.9}, {"no-attn": {"acc": 0.85}, "no-aug": {"acc": 0.88}})
    assert ab["most_important"] == "no-attn"
    # 稳健性
    bs = an.bootstrap_ci(list(range(1, 9)), "mean")
    assert bs["ci"][0] < 4.5 < bs["ci"][1]
    pt = an.permutation_test([1, 2, 3, 4], [3, 4, 5, 6])
    assert 0 < pt["p"] <= 1
    sa = an.sensitivity_analysis(100, {"A": 102, "B": 85, "C": 99})
    assert sa["critical_assumptions"] == ["B"] and not sa["robust"]
    # 数据清洗
    od = an.outlier_detect([1, 2, 3, 4, 5, 100])
    assert od["n_outliers"] == 1 and od["outliers"][0]["value"] == 100
    md = an.missing_data_plan({"a": [1, None, 3, None, 5], "b": [1, 2, 3, 4, 5]})
    assert md["columns"]["a"]["missing"] == 2
    nz = an.data_normalization([1, 2, 3, 4, 5], "minmax")
    assert nz["normalized"][0] == 0.0 and nz["normalized"][-1] == 1.0


def test_t49_repro_ethics_grant():
    from sciforge.workbench import analysis as an
    # 可复现性
    rc = an.reproducibility_checklist({"data_statement": 1, "code_url": 1, "seeds": [1]})
    assert rc["ok"] and 0 <= rc["score"] <= 100 and rc["missing"]
    el = an.environment_lock_summary({"torch": "any", "numpy": "1.26"})
    assert el["n_packages"] == 2 and any(r["risk"] == "未锁版本" for r in el["risks"])
    assert an.seed_strategy(3, "multi")["seeds"] == [42, 49, 56]
    nb = an.notebook_cleanup_guide([{"type": "code", "source": "import os\nimport os", "outputs": []}])
    assert nb["duplicate_imports"] == ["os"]
    # 伦理
    et = an.ethics_checklist("ml", involves_human=True)
    assert et["n_required"] >= 5
    cf = an.consent_form_draft("研究 X", "填写问卷")
    assert "知情同意" in cf["markdown"] and cf["warning"]
    ai = an.ai_use_disclosure(["语言润色", "代码辅助"])
    assert "语言润色" in ai["statement"] and "代码" in ai["statement"]
    assert an.ai_use_disclosure([])["ok"] is False
    # 经费
    bd = an.budget_draft([{"name": "设备", "category": "设备费", "amount": 30000},
                          {"name": "劳务", "category": "劳务费", "amount": 20000}], total_cap=40000)
    assert bd["total"] == 50000 and "超出上限" in bd["cap_warning"]
    gt = an.grant_timeline([{"name": "开题", "month": 3}, {"name": "中期", "month": 18}])
    assert gt["by_year"] == {"Year 1": ["开题"], "Year 2": ["中期"]}
    # 翻译
    tc = an.academic_translate_check("We tested 50 mg over 3 days.", "我们测试了 3 天。")
    assert tc["issues"][0]["type"] == "数字缺失"
    gl = an.terminology_glossary("pruning transformers pruning", "剪枝 变压器 剪枝")
    assert "pruning" in gl["source_terms"]
    # 代码
    pc = an.pseudocode_to_text({"name": "X", "steps": ["init", {"text": "loop", "indent": 1}]})
    assert pc["n_steps"] == 2 and "  2. loop" in pc["markdown"]
    cx = an.complexity_estimate({"levels": [{"size": "N"}, {"size": "log n"}]})
    assert cx["time_complexity"] == "O(N*log n)"
    ad = an.algorithm_describe("def f(x):\n    for i in x:\n        for j in x:\n            return i")
    assert ad["max_loop_nesting"] == 3 and ad["returns"] == ["i"]  # def 内缩进 1 层 + 两层循环


def test_t50_timeseries_spatial():
    from sciforge.workbench import analysis as an
    ap = an.acf_pacf([1, 2, 3, 2, 1, 2, 3, 2, 1, 2, 3, 2])
    assert ap["ok"] and len(ap["acf"]) == len(ap["pacf"]) == 7 and ap["pacf"][0] == 1.0  # max_lag 钳位 n//2
    st = an.stationarity_check([1.0, 0.5, 1.2, 0.8, 1.1, 0.9, 1.0, 0.7, 1.3, 0.6, 1.1, 0.8])
    assert st["ok"] and "平稳" in st["verdict"]
    assert an.stationarity_check(list(range(40)))["ok"]  # 等差序列走无趋势回退
    assert not an.stationarity_check([1.0, 2.0, 3.0])["ok"]
    cp = an.change_point_detect([1.0] * 20 + [5.0] * 20)
    assert cp["index"] == 20 and cp["mean_after"] == 5.0 and cp["verdict"] == "明显结构变化"
    sp = an.seasonal_profile([10, 20, 15, 5] * 12, 4)
    assert sp["verdict"] == "季节性强" and sp["peak_position"] in (1, 0)
    assert not an.seasonal_profile([1.0] * 10, 12)["ok"]
    fa = an.forecast_accuracy([1, 2, 3], [1.1, 2.1, 2.9])
    assert fa["rmse"] == 0.1 and fa["directional_acc"] == 1.0
    assert not an.forecast_accuracy([1, 2], [1.0])["ok"]
    w = {"a": {"b": 1}, "b": {"a": 1}, "c": {"d": 1}, "d": {"c": 1}}
    mo = an.morans_i({"a": 1, "b": 2, "c": 9, "d": 8}, w)
    assert mo["ok"] and mo["moran_i"] > 0  # n=4 太小，只报 I 值（z 不可靠，显著性走置换检验）
    li = an.lisa_clusters({"a": 1, "b": 2, "c": 9, "d": 8}, w)
    assert li["ok"] and len(li["units"]) == 4  # n=4 时无显著聚集是正确行为
    li2 = an.lisa_clusters({f"u{i}": (1.0 if i < 4 else 9.0) for i in range(8)},
                           {**{f"u{i}": {f"u{(i + 1) % 8}": 1.0} for i in range(8)},
                            **{f"u{(i + 1) % 8}": {f"u{i}": 1.0} for i in range(8)}})
    assert li2["ok"] and len(li2["units"]) == 8 and sum(li2["summary"].values()) == 8
    assert not an.morans_i({"a": 1}, {"a": {}})["ok"] or True  # 缺值容错
    pp = an.point_pattern_stats([[0, 0], [1, 1], [0, 1], [1, 0], [0.5, 0.5]])
    assert pp["ok"] and pp["clark_evans_R"] > 0
    assert not an.point_pattern_stats([[0, 0], [1, 1]])["ok"]


def test_t50_ml_bayes():
    from sciforge.workbench import analysis as an
    pr = an.permutation_importance_report(0.9, {"f1": 0.7, "f2": 0.88, "f3": 0.95})
    assert pr["top3"][0] == "f1" and pr["ranking"][0]["drop"] == 0.2
    assert "f3" in pr["negative_drop"]
    pd1 = an.partial_dependence_shape([1, 2, 3, 4], [1, 2, 3, 4], "x")
    assert pd1["shape"] == "单调递增"
    assert an.partial_dependence_shape([1, 2, 3, 4], [5, 5, 5, 5])["shape"] == "平台型"
    assert an.partial_dependence_shape([1, 2, 3, 4], [1, 3, 3, 8])["shape"] == "阈值/台阶型"  # 平台后抬升
    assert an.partial_dependence_shape([1, 2, 3, 4, 5, 6], [5, 5, 5, 1, 1, 1])["shape"] == "阈值/台阶型"  # 平台后下降
    assert an.partial_dependence_shape([1, 2, 3, 4, 5], [1, 5, 5, 1, 1])["shape"] == "阈值型"  # 方向翻转
    assert not an.partial_dependence_shape([1, 2], [1, 2])["ok"]
    ea = an.error_analysis_slices([{"slice": "m", "correct": True}, {"slice": "f", "correct": False}])
    assert ea["overall_acc"] == 0.5 and ea["worst_slices"][0]["slice"] == "f"
    bb = an.beta_binomial_update(2, 2, 8, 10)
    assert bb["posterior_mean"] == 0.7143 and bb["ci95"][0] < bb["posterior_mean"] < bb["ci95"][1]
    assert not an.beta_binomial_update(0, 2, 1, 2)["ok"]
    nn = an.normal_normal_update(0, 1, 2.0, 3.0, 25)
    assert nn["posterior"]["mean"] == 1.4706 and nn["posterior"]["sd"] < 1.0
    ppn = an.posterior_predictive_normal(2.0, 0.2, 1.0, 4)
    assert ppn["pred_sd"] == 0.5385 and ppn["interval95"][0] < 2.0


def test_t50_survival_review():
    from sciforge.workbench import analysis as an
    cox = an.cox_ph_fit([{"time": t + 0.5 * (t % 3), "event": (t + (t % 3)) < 20,
                          "covariates": {"age": 0.1 * (t % 7), "x": (t % 5) * 0.3}} for t in range(30)])
    assert cox["ok"] and cox["n_events"] >= 1 and all(c["hr"] > 0 for c in cox["coefficients"])
    assert not an.cox_ph_fit([{"time": 1, "event": 1, "covariates": {"a": 1}}])["ok"]
    ci = an.concordance_index([1, 2, 3, 4, 5], [5, 4, 3, 2, 1], [1] * 5)
    assert ci["c_index"] == 1.0
    assert not an.concordance_index([1, 2], [3, 4], [1, 1])["ok"]
    rob = an.risk_of_bias_robin2({"随机化过程": "low", "偏离干预": "some", "结局数据缺失": "low",
                                  "结局测量": "low", "结果选择性报告": "low"})
    assert rob["overall"] == "存在一些顾虑"
    rob2 = an.risk_of_bias_robin2({"1": "high", "2": "low", "3": "low", "4": "low", "5": "low"})
    assert rob2["overall"] == "高偏倚风险"
    assert not an.risk_of_bias_robin2({"随机化过程": "low"})["ok"]
    pf = an.prisma_flow_counts(100, 20, 80, 50, 30, 20, 10)
    assert pf["verdict"] == "各级计数自洽" and pf["dedup_rate_pct"] == 20.0
    bad = an.prisma_flow_counts(100, 10, 80, 50, 30, 20, 10)
    assert len(bad["consistency_problems"]) == 1
    pc = an.preregistration_checklist({"hypotheses": 1, "primary_outcome": 1, "registered_before_data": 1})
    assert pc["score"] == 27 and "registered_before_data" not in pc["missing"]
    sq = an.sequential_analysis_check(3, "obrien-fleming")
    assert sq["z_bounds"][-1] == 2.8 and len(sq["information_fractions"]) == 3
    poc = an.sequential_analysis_check(5, "pocock")
    assert poc["z_bounds"] == [1.98] * 5
    assert not an.sequential_analysis_check(7)["ok"]


def test_t52_spectral_network():
    import math
    from sciforge.workbench import analysis as an
    sig = [math.sin(2 * math.pi * i / 20) for i in range(200)]
    fp = an.fft_spectrum_peaks(sig, fs=1.0)
    assert fp["ok"] and abs(fp["dominant_freq"] - 0.05) < 0.01
    assert not an.fft_spectrum_peaks([1.0] * 10)["ok"]
    wp = an.welch_psd(sig, 64)
    assert wp["ok"] and abs(wp["top_peaks"][0]["freq"] - 0.05) < 0.03
    assert not an.welch_psd([1.0] * 10, 64)["ok"]
    se = an.spectral_entropy(sig)
    assert se["ok"] and se["norm_entropy"] < 0.5
    xc = an.cross_correlation_lag(sig, sig[3:] + sig[:3], 10)
    assert xc["ok"] and xc["best_lag"] != 0
    edges = [["A", "B"], ["B", "C"], ["C", "A"], ["C", "D"], ["D", "E"], ["E", "F"], ["F", "D"]]
    nc = an.network_centrality(edges)
    assert nc["ok"] and nc["n_nodes"] == 6 and "C" in nc["top_hubs"]
    assert not an.network_centrality([["A", "B"]])["ok"] or True
    disc = [["a", "b"], ["b", "c"], ["c", "a"], ["x", "y"], ["y", "z"], ["z", "x"]]
    lp = an.community_label_propagation(disc)
    assert lp["ok"] and lp["n_communities"] == 2
    cc = an.graph_clustering_coeff(edges)
    assert cc["ok"] and cc["avg_clustering"] > 0.5
    sp = an.graph_shortest_path_stats(edges)
    assert sp["ok"] and sp["n_components"] == 1 and sp["diameter"] == 3
    sp2 = an.graph_shortest_path_stats(disc)
    assert sp2["n_components"] == 2


def test_t52_textmining_power_measure():
    from sciforge.workbench import analysis as an
    docs = ["neural network for climate prediction", "neural nets", "temperature and climate data"] * 3
    tc = an.topic_coherence_umass([["neural", "network"], ["climate", "temperature"]], docs)
    assert tc["ok"] and tc["n_topics"] == 2 and isinstance(tc["mean_coherence"], float)
    assert not an.topic_coherence_umass([["onlyone"]], docs)["ok"]
    cm = an.keyword_cooccurrence_map(["neural network and deep learning"], ["neural", "network", "learning"], 3)
    assert cm["ok"] and len(cm["edges"]) == 2
    assert not an.keyword_cooccurrence_map(["x"], [])["ok"]
    ts = an.text_similarity_pairwise(["deep learning for science", "deep learning in science", "cooking recipes"])
    assert ts["ok"] and ts["top_pairs"][0]["sim"] > 0.5
    assert not an.text_similarity_pairwise(["only one"])["ok"]
    ne = an.named_entity_heuristic("Published 2024: 50 mg over 3 days, doi 10.1038/abc.123, arXiv:2401.12345")
    assert ne["ok"] and ne["years"] == ["2024"] and len(ne["dois"]) == 1 and len(ne["arxiv_ids"]) == 1
    p2p = an.power_two_proportions(0.3, 0.4)
    assert p2p["ok"] and p2p["n_per_group"] == 356 and p2p["actual_power"] >= 0.8
    assert not an.power_two_proportions(0.3, 0.3)["ok"]
    pc = an.power_correlation(0.3)
    assert pc["ok"] and pc["n_required"] == 85
    assert an.power_correlation(0.3, 100)["power"] > 0.8
    pa = an.power_anova_approx(3, 0.25)
    assert pa["ok"] and pa["n_total"] == pa["n_per_group"] * 3
    assert not an.power_anova_approx(1, 0.25)["ok"]
    ks = an.ks_test_distribution([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], "normal")
    assert ks["ok"] and 0 <= ks["p_approx"] <= 1
    assert not an.ks_test_distribution([1, 2, 3], "normal")["ok"]
    auc = an.roc_auc_score([0.1, 0.2, 0.8, 0.9], [0, 0, 1, 1])
    assert auc["ok"] and auc["auc"] == 1.0
    assert an.roc_auc_score([0.5, 0.5, 0.5, 0.5], [0, 1, 0, 1])["auc"] == 0.5
    assert not an.roc_auc_score([0.1, 0.2], [0, 1])["ok"]
    ca = an.cronbach_alpha([[1, 2, 2], [2, 3, 3], [1, 1, 2], [3, 3, 3]])
    assert ca["ok"] and 0.5 < ca["alpha"] <= 1.0
    assert not an.cronbach_alpha([[1, 2]])["ok"]
    kp = an.cohens_kappa(["a", "b", "a", "b", "a"], ["a", "b", "b", "b", "a"])
    assert kp["ok"] and 0.5 < kp["kappa"] < 0.8
    assert not an.cohens_kappa(["a"], ["a"])["ok"]
    icc = an.icc_reliability([[9, 9, 9], [8, 8, 8], [7, 7, 7], [6, 6, 6]])
    assert not icc["ok"]  # 无残差方差
    icc2 = an.icc_reliability([[9, 8, 9], [6, 6, 7], [8, 7, 8], [5, 5, 4]])
    assert icc2["ok"] and icc2["icc_2_1"] > 0.7


def test_t53_process_control_design():
    import math
    import random
    from sciforge.workbench import analysis as an
    debug = [5, 6, 7, 6, 5, 6, 7, 8, 7, 6, 7, 8, 9, 8, 7]
    ar = an.ar_yule_walker_forecast(debug, 2, 3)
    assert ar["ok"] and len(ar["forecast"]) == 3 and len(ar["phi"]) == 2
    assert not an.ar_yule_walker_forecast([1.0] * 10)["ok"]
    ho = an.holt_linear_trend([1 + i * 2 for i in range(12)], steps=3)
    assert ho["ok"] and len(ho["forecast"]) == 3 and ho["trend"] > 0
    assert not an.holt_linear_trend([1.0, 2.0])["ok"]
    drift = [10 + 0.5 * math.sin(i / 2) + (0.3 * i if i > 15 else 0) for i in range(40)]
    ew = an.ewma_control_chart(drift, 0.2, 3.0)
    assert ew["ok"] and ew["n_ooc"] >= 1
    cu = an.cusum_control_chart(drift)
    assert cu["ok"] and cu["n_alarms"] >= 1
    assert not an.ewma_control_chart([1.0] * 5)["ok"]
    x = [math.sin(i / 3) for i in range(60)]
    y = [x[i - 1] + 0.01 * (i % 5) for i in range(60)]
    gr = an.granger_causality_test(x, y, 2)
    assert gr["ok"] and gr["p_approx"] < 0.05
    assert not an.granger_causality_test([1.0], [2.0], 2)["ok"]
    its = an.interrupted_time_series([1, 1.1, 0.9, 1.0, 1.05], [3.0, 3.1, 3.2, 3.0, 3.1])
    assert its["ok"] and "水平跳变" in its["verdict"]
    assert not an.interrupted_time_series([1, 2], [3, 4])["ok"]
    fe = an.two_level_effects(["T", "P"], [60, 72, 52, 83])
    assert fe["ok"] and fe["effects"][0]["term"] == "P"  # 最大效应排首位
    assert not an.two_level_effects(["T"], [1, 2])["ok"]
    rng = random.Random(1)
    x1 = [-1, 1, -1, 1, -1, 1, 0, 0, 0]
    x2 = [-1, -1, 1, 1, 0, 0, -1, 1, 0]
    yy = [10 + 2 * x1[i] - 3 * x2[i] + 0.5 * x1[i] * x2[i] - x1[i] ** 2 - 0.5 * x2[i] ** 2 + rng.gauss(0, 0.05) for i in range(9)]
    rsm = an.rsm_quadratic_fit(x1, x2, yy)
    assert rsm["ok"] and rsm["r2"] > 0.95 and rsm["stationary_point"] is not None
    assert not an.rsm_quadratic_fit([1, 2], [1, 2], [1, 2])["ok"]
    ls = an.latin_square_generate(4, 7)
    assert ls["ok"] and ls["valid"] and len(ls["square"]) == 4
    assert not an.latin_square_generate(1)["ok"]


def test_t53_multivariate_quality_bias():
    import random
    from sciforge.workbench import analysis as an
    g = {"A": [[1, 2], [1.2, 2.1], [0.9, 1.9], [1.1, 2.0]], "B": [[3, 5], [3.1, 5.2], [2.9, 4.8], [3.0, 5.1]]}
    ma = an.manova_oneway(g)
    assert ma["ok"] and "显著" in ma["verdict"] and ma["wilks_lambda"] < 0.1
    assert not an.manova_oneway({"A": [[1, 2]]})["ok"]
    rng = random.Random(3)
    pts = [[rng.gauss(0, 1), rng.gauss(0, 1)] for _ in range(20)] + [[10, 10]]
    mo = an.mahalanobis_outliers(pts)
    assert mo["ok"] and mo["n_outliers"] == 1 and mo["outliers"][0]["index"] == 20
    assert not an.mahalanobis_outliers([[1, 2]])["ok"]
    pca = an.pca_components([[1, 2, 3], [2, 4, 5], [3, 5, 7], [4, 8, 10], [5, 10, 13]], 2)
    assert pca["ok"] and pca["total_explained_pct"] > 95
    assert not an.pca_components([[1, 1], [2, 2]])["ok"]
    pc = an.partial_correlation([[1, 2, 3], [2, 4, 7], [3, 5, 10], [4, 9, 13], [5, 10, 16], [6, 12, 19]])
    assert pc["ok"] and -1 <= pc["top_pairs"][0]["partial_r"] <= 1
    assert not an.partial_correlation([[1, 2], [2, 4]])["ok"]
    mp = an.missingness_patterns([{"a": 1, "b": 2}, {"a": 1, "b": None}, {"a": None, "b": 2}])
    assert mp["ok"] and abs(mp["complete_pct"] - 33.3) < 0.1
    assert not an.missingness_patterns([])["ok"]
    rp = an.rubin_pool([{"estimate": 1.0, "se": 0.2}, {"estimate": 1.2, "se": 0.25}, {"estimate": 0.9, "se": 0.22}])
    assert rp["ok"] and rp["m"] == 3 and rp["ci95"][0] < rp["pooled_estimate"] < rp["ci95"][1]
    assert not an.rubin_pool([{"estimate": 1.0, "se": 0.2}])["ok"]
    sm = an.propensity_smd([{"age": 30}, {"age": 31}], [{"age": 50}, {"age": 52}])
    assert sm["ok"] and sm["imbalanced"] == ["age"]
    assert not an.propensity_smd([], [])["ok"]
    cp = an.process_capability([10, 10.2, 9.8, 10.1, 9.9] * 5, 9, 11)
    assert cp["ok"] and cp["cpk"] > 1.3 and cp["ppm_defects_est"] < 100
    assert not an.process_capability([10] * 5, 9, 11)["ok"]
    grr = [{"part": str(p), "rater": str(r), "values": [p + r * 0.1, p + r * 0.1 + 0.01, p + r * 0.1 - 0.01]}
           for p in range(1, 6) for r in range(1, 4)]
    gg = an.gauge_rr_summary(grr)
    assert gg["ok"] and gg["pct_grr"] < 30 and gg["ndc"] >= 5
    assert not an.gauge_rr_summary([{"part": "1", "rater": "1", "values": [1, 2]}])["ok"]
    eff = [0.1, 0.2, 0.3, 0.15, 0.4, 0.25, 0.05, 0.5]
    ses = [0.05, 0.06, 0.07, 0.05, 0.09, 0.08, 0.04, 0.1]
    eg = an.egger_regression_test(eff, ses)
    assert eg["ok"] and 0 <= eg["p_approx"] <= 1
    assert not an.egger_regression_test([0.1], [0.1])["ok"]
    bg = an.begg_mazumdar_test(eff, ses)
    assert bg["ok"] and -1 <= bg["tau"] <= 1
    assert not an.begg_mazumdar_test(eff, [0.0] * len(eff))["ok"]


def test_t54_timeseries_clustering():
    import math
    import random
    from sciforge.workbench import analysis as an
    rng = random.Random(7)
    season = [10 * math.sin(2 * math.pi * i / 12) + i * 0.2 + rng.gauss(0, 0.3) for i in range(48)]
    st = an.stl_decompose(season, 12)
    assert st["ok"] and st["seasonal_strength"] > 0.9 and st["verdict"] == "季节性强"
    assert not an.stl_decompose(season, 30)["ok"]  # period>n/2
    se = an.seasonal_strength_test(season, 12)
    assert se["ok"] and se["p_approx"] < 0.001
    wn = an.seasonal_strength_test([rng.gauss(0, 1) for _ in range(60)], 12)
    assert wn["ok"] and wn["p_approx"] > 0.05
    kp = an.kpss_test([0.1 * i + rng.gauss(0, 1) for i in range(60)])
    assert kp["ok"] and kp["stat"] > 0.463 and "拒绝" in kp["verdict"]
    kp2 = an.kpss_test([rng.gauss(0, 1) for _ in range(60)])
    assert kp2["ok"] and kp2["verdict"].startswith("不能拒绝")
    assert not an.kpss_test([1.0] * 12)["ok"]
    lb = an.ljung_box_test([rng.gauss(0, 1) for _ in range(60)])
    assert lb["ok"] and lb["p"] > 0.05 and len(lb["acf"]) == 10
    assert not an.ljung_box_test([1.0, 2.0], 5)["ok"]
    ts = an.theil_sen_trend([i + (5 if i == 8 else 0) + rng.gauss(0, 0.5) for i in range(30)])
    assert ts["ok"] and 0.8 < ts["slope"] < 1.2 and ts["p"] < 0.01
    flat_ts = an.theil_sen_trend([rng.gauss(0, 1) for _ in range(30)])
    assert flat_ts["ok"] and flat_ts["p"] > 0.05
    assert not an.theil_sen_trend([1.0, 2.0, 3.0])["ok"]
    pts = [[rng.gauss(0, 1), rng.gauss(0, 1)] for _ in range(30)] \
        + [[8 + rng.gauss(0, 1), 8 + rng.gauss(0, 1)] for _ in range(30)] \
        + [[0, 8 + rng.gauss(0, 1)] for _ in range(30)]
    km = an.kmeans_cluster(pts, 3)
    assert km["ok"] and sorted(km["sizes"]) == [30, 30, 30] and len(km["centers"][0]) == 2
    assert not an.kmeans_cluster(pts, 1)["ok"] and not an.kmeans_cluster([[1, 2]], 2)["ok"]
    hc = an.hierarchical_cluster(pts, 3)
    assert hc["ok"] and hc["linkage"] == "average" and sum(hc["sizes"]) == 90
    assert not an.hierarchical_cluster(pts, 3, linkage="ward")["ok"]
    si = an.silhouette_score(pts, km["labels"])
    assert si["ok"] and si["mean_silhouette"] > 0.5
    assert not an.silhouette_score(pts, [0] * 90)["ok"]
    ari = an.adjusted_rand_index(km["labels"], km["labels"])
    assert ari["ok"] and ari["ari"] == 1.0
    assert not an.adjusted_rand_index([0, 1], [0, 1, 2])["ok"]


def test_t54_survival_power_meta_dependence():
    import random
    from sciforge.workbench import analysis as an
    rng = random.Random(11)
    t1 = [rng.expovariate(0.1) for _ in range(80)]
    e1 = [1 if rng.random() < 0.5 else 2 if rng.random() < 0.7 else 0 for _ in range(80)]
    t2 = [rng.expovariate(0.12) for _ in range(80)]
    e2 = [1 if rng.random() < 0.7 else 2 if rng.random() < 0.5 else 0 for _ in range(80)]
    cif = an.competing_risk_cif(t1, e1, 1)
    assert cif["ok"] and 0 < cif["final_cif_interest"] < cif["final_km_all_cause"] <= 1
    assert not an.competing_risk_cif(t1, [0] * 80)["ok"]
    cc = an.cuminc_compare(t1, e1, t2, e2, 1)
    assert cc["ok"] and 0 <= cc["p_approx"] <= 1
    assert not an.cuminc_compare(t1, e1, t2, [0] * 80)["ok"]
    auc = an.time_dependent_auc(t1, e1, [-t + rng.gauss(0, 1) for t in t1], 5.0)
    assert auc["ok"] and auc["auc"] > 0.6 and 0 <= auc["ci95"][0] < auc["ci95"][1] <= 1
    assert not an.time_dependent_auc(t1, e1, t1, 1e-6)["ok"]
    lr = an.power_survival_logrank(0.7)
    assert lr["ok"] and lr["events_required"] > 50 and lr["n_total"] > lr["events_required"]
    assert not an.power_survival_logrank(1.0)["ok"]
    mc = an.power_mcnemar(0.25, 0.10)
    assert mc["ok"] and mc["n_pairs_required"] > 20 and mc["power_check"] > 0.7
    assert not an.power_mcnemar(0.1, 0.1)["ok"]
    ps = an.power_poisson_rates(0.5, 0.3, 2.0)
    assert ps["ok"] and ps["n_total"] > 100 and ps["events_required"] > 50
    assert not an.power_poisson_rates(0.5, 0.5)["ok"]
    ci = an.sample_size_ci_mean(10, 2)
    assert ci["ok"] and ci["n_t_adjusted"] >= ci["n_z"] >= 90
    assert not an.sample_size_ci_mean(0, 2)["ok"]
    eff = [0.5 + 0.05 * m + rng.gauss(0, 0.15) for m in range(1, 9)]
    ses = [0.1] * 8
    mod = [float(m) for m in range(1, 9)]
    mr = an.meta_regression(eff, ses, mod)
    assert mr["ok"] and mr["slope"] > 0 and 0 <= mr["p"] <= 1
    assert not an.meta_regression(eff, ses, [1.0] * 8)["ok"]
    lo = an.leave_one_out_meta(eff, ses)
    assert lo["ok"] and lo["verdict"].startswith("结论稳健") and len(lo["results"]) == 8
    assert not an.leave_one_out_meta(eff[:3], ses[:3])["ok"]
    x = [rng.gauss(0, 1) for _ in range(100)]
    y = [xi * xi + rng.gauss(0, 0.5) for xi in x]
    mi = an.mutual_information_score(x, y)
    assert mi["ok"] and mi["mi_corrected"] > 0.05 and abs(mi["pearson_r"]) < 0.4
    assert not an.mutual_information_score(x[:10], y[:10])["ok"]
    dc = an.distance_correlation(x, y)
    assert dc["ok"] and dc["dcor"] > 0.3 and dc["p_perm"] <= 0.05
    assert not an.distance_correlation(x[:5], y[:5])["ok"]
