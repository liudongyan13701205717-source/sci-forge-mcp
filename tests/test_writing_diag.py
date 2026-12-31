"""T55 写作诊断深化（writing_diag.py，离线、纯函数）。

覆盖 5 个公开函数：figure_narrative_diag / contribution_evidence_map / limitations_coverage /
abstract_conclusion_consistency / argument_flow_score。中英文双语 + 空输入边界。
"""

from __future__ import annotations

import sys
from pathlib import Path


_PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_PROJECT_ROOT))

from sciforge.workbench import writing_diag as wd  # noqa: E402


SECTIONS_EN = {
    "Introduction": (
        "Deep pruning matters for on-device deployment of large language models. "
        "However, existing methods trade accuracy for speed and ignore latency on mobile hardware. "
        "We hypothesize that structured pruning with learned thresholds preserves accuracy at 50% sparsity."
    ),
    "Methods": (
        "We compare four pruning methods on three benchmark datasets. "
        "We regress accuracy on sparsity and report a t-test for pairwise differences."
    ),
    "Results": (
        "As shown in Figure 1, accuracy improved to 92.5% (p<0.01) when we compare against the unpruned baseline. "
        "Figure 2 shows that latency dropped by 3-fold. Table 1 lists the baselines.\n\n"
        "Our method significantly outperforms all baselines on every benchmark."
    ),
    "Discussion": (
        "We found that our method reached 92.5% accuracy while cutting latency 3-fold. "
        "This confirms our hypothesis. Limitations: single-center study, small sample size, cannot infer causality."
    ),
}
FIG_REFS_EN = [
    {"id": "Fig1", "caption": "Accuracy vs sparsity", "first_mention_section": "Results"},
    {"id": "Fig2", "caption": "Latency on mobile", "first_mention_section": "Results"},
    {"id": "Fig3", "caption": "Never cited", "first_mention_section": "Results"},
    {"id": "Table1", "caption": "Baselines"},
]


# ---------- 1. figure_narrative_diag ----------

def test_figure_narrative_diag_orphan_and_unsupported():
    r = wd.figure_narrative_diag(FIG_REFS_EN, SECTIONS_EN)
    assert r["ok"] and r["n_figures"] == 4
    assert r["summary"]["n_cited"] == 3 and r["summary"]["n_orphan"] == 1
    assert r["summary"]["citation_rate"] == 0.75
    by_id = {f["id"]: f for f in r["figures"]}
    assert by_id["Fig3"]["cited"] is False
    assert by_id["Fig1"]["cited"] and by_id["Fig1"]["first_mention_section"] == "Results"
    assert by_id["Table1"]["kind"] == "tab"
    types = {i["type"] for i in r["issues"]}
    assert "orphan_figure" in types
    assert next(i for i in r["issues"] if i["type"] == "orphan_figure")["severity"] == "high"
    # Results 第二段「significantly outperforms」无图 → unsupported_claim
    res = r["per_section"]["Results"]
    assert res["claim_paragraphs"] == 2 and res["supported_paragraphs"] == 1
    assert res["unsupported_paragraphs"][0]["snippet"].startswith("our method")
    assert r["order"]["fig"]["out_of_order"] == []


def test_figure_narrative_diag_order_proximity_and_zh():
    secs = {
        "引言": "剪枝很重要。本研究旨在探讨结构化剪枝对精度的影响，我们假设学习阈值可保持精度。",
        "结果": (
            "如图2所示，延迟降低到原来的三分之一，显著优于基线。\n\n"
            "图1 精度随稀疏度变化\n\n"
            "图2 移动端延迟对比\n\n"
            "图1进一步表明精度保持稳定。\n\n"
            "我们的方法在所有数据集上显著优于基线，准确率达到 92.5%。"
        ),
    }
    refs = [{"id": "图1", "caption": "精度"}, {"id": "图2", "caption": "延迟"}]
    r = wd.figure_narrative_diag(refs, secs)
    assert r["ok"]
    assert r["order"]["fig"]["out_of_order"] == ["图1"]  # 图2 先于图1 被正文引用
    assert r["order"]["fig"]["observed"] == ["图2", "图1"]
    types = [i["type"] for i in r["issues"]]
    assert "out_of_order" in types
    by_id = {f["id"]: f for f in r["figures"]}
    assert by_id["图1"]["proximity"] == "near" and by_id["图1"]["caption_like_lines"] == 1
    assert by_id["图2"]["proximity"] == "near"
    assert by_id["图1"]["n_mentions"] == 1  # 题注行「图1 精度随…」不计为正文引用
    assert r["per_section"]["结果"]["unsupported_paragraphs"], "末段有声称（显著优于/达到）却无图引用"


def test_figure_narrative_diag_far_and_provided_fallback():
    secs = {
        "Results": (
            "We first refer to Figure 1 here. " + "filler sentence without any claim. " * 30 + "\n\n"
            "Another paragraph. " * 20 + "\n\n"
            "Figure 1. The caption sits far away from the first mention."
        ),
    }
    r = wd.figure_narrative_diag([{"id": "Fig1"}], secs)
    assert r["ok"] and r["figures"][0]["proximity"] == "far"
    assert r["summary"]["n_far"] == 1
    # 文本扫不到引用 → 用 mentioned_chars 兜底
    r2 = wd.figure_narrative_diag(
        [{"id": "Fig7", "mentioned_chars": [12, 40]}], {"Results": "No figure is referenced in this text at all."})
    assert r2["ok"] and r2["figures"][0]["cited"] and r2["figures"][0]["mention_source"] == "provided"
    assert r2["summary"]["n_cited"] == 1


def test_figure_narrative_diag_empty_inputs():
    assert wd.figure_narrative_diag([], SECTIONS_EN)["ok"] is False
    assert wd.figure_narrative_diag(FIG_REFS_EN, {})["ok"] is False
    assert wd.figure_narrative_diag(None, None)["ok"] is False
    assert "error" in wd.figure_narrative_diag([], {})


# ---------- 2. contribution_evidence_map ----------

def test_contribution_evidence_map_strong_weak_none_and_orphan():
    claims = [
        {"id": "C1", "text": "Our pruning method improves inference accuracy to 92.5% on ImageNet", "section": "Results"},
        {"id": "C2", "text": "The method reduces latency by 3-fold on mobile devices", "section": "Results"},
        {"id": "C3", "text": "The approach is robust to distribution shift", "section": "Discussion"},
    ]
    ev = [
        {"id": "E1", "kind": "figure", "ref": "Fig1", "summary": "Accuracy of the pruning method on ImageNet reaches 92.5%"},
        {"id": "E2", "kind": "table", "ref": "Table2", "summary": "Latency comparison on mobile devices, 3x faster"},
        {"id": "E3", "kind": "citation", "ref": "Smith2024", "summary": "A survey of quantization techniques for transformer inference"},
    ]
    r = wd.contribution_evidence_map(claims, ev)
    assert r["ok"] and r["coverage"]["n_claims"] == 3
    cov = {c["id"]: c["coverage"] for c in r["claims"]}
    assert cov["C1"] == "strong" and cov["C2"] == "strong" and cov["C3"] == "none"
    assert r["claims"][0]["best"]["evidence_id"] == "E1"
    assert r["claims"][0]["best"]["score"] >= r["thresholds"]["strong"]
    assert "92.5%" in r["claims"][0]["best"]["shared_keywords"]
    # E3 与 claim 有轻微词重叠（inference），高于 _WEAK=0.12 不算孤儿；
    # 孤儿分支用一条与任何 claim 零重叠的证据单独验证。
    assert [o["id"] for o in r["orphan_evidence"]] == []
    ev2 = ev + [{"id": "E4", "kind": "citation", "ref": "Nobody2024",
                 "summary": "A study of medieval cathedral architecture in Normandy"}]
    r2 = wd.contribution_evidence_map(claims, ev2)
    assert [o["id"] for o in r2["orphan_evidence"]] == ["E4"]
    assert r["coverage"]["strong_rate"] == 0.667
    assert r["matrix"]["C1"]["E1"] > r["matrix"]["C1"]["E3"]
    types = {i["type"] for i in r["issues"]}
    assert {"claim_without_evidence"} <= types
    types2 = {i["type"] for i in r2["issues"]}
    assert {"claim_without_evidence", "orphan_evidence"} <= types2
    assert all(0 <= v <= 1 for row in r["matrix"].values() for v in row.values())


def test_contribution_evidence_map_zh_weak_and_difflib():
    claims = [
        {"id": "贡献1", "text": "本文提出的剪枝方法在 ImageNet 上将准确率提升到 92.5%", "section": "结果"},
        {"id": "贡献2", "text": "该方法在移动端把延迟降低了 3 倍", "section": "结果"},
    ]
    ev = [
        {"id": "图1", "kind": "figure", "ref": "图1", "summary": "剪枝方法在 ImageNet 上的准确率，达到 92.5%"},
        {"id": "实验B", "kind": "experiment", "ref": "Exp-B", "summary": "关于数据增强与正则化的消融实验"},
    ]
    r = wd.contribution_evidence_map(claims, ev)
    assert r["ok"]
    cov = {c["id"]: c["coverage"] for c in r["claims"]}
    assert cov["贡献1"] == "strong"
    assert cov["贡献2"] in ("weak", "none")  # 无对应证据
    assert [o["id"] for o in r["orphan_evidence"]] == ["实验B"]
    # 同一文本相似度必为 1，不相干文本接近 0（difflib + 关键词两路）
    assert wd._sim("structured pruning accuracy", "structured pruning accuracy")["score"] == 1.0
    assert wd._sim("structured pruning accuracy", "quantization survey transformers")["jaccard"] == 0.0


def test_contribution_evidence_map_empty_inputs():
    assert wd.contribution_evidence_map([], [{"id": "E"}])["ok"] is False
    assert wd.contribution_evidence_map([{"id": "C", "text": "x"}], [])["ok"] is False
    assert wd.contribution_evidence_map(None, None)["ok"] is False
    assert wd.contribution_evidence_map([{"id": "C"}], [{"id": "E", "summary": "s"}])["ok"] is False  # claim 无 text


# ---------- 3. limitations_coverage ----------

def test_limitations_coverage_cross_sectional_human():
    disc = ("Limitations: this was a single-center cross-sectional study with a small sample size (n=24); "
            "we cannot infer causality. Self-reported outcomes may introduce reporting bias.")
    sd = {"sample_size": 24, "design": "cross-sectional", "n_sites": 1, "self_report": True, "model": "human"}
    r = wd.limitations_coverage(disc, sd)
    assert r["ok"] and r["has_limitations_statement"] is True
    assert r["design"]["design"] == "cross-sectional" and r["design"]["sample_size"] == 24
    ids_c = {c["id"] for c in r["covered"]}
    ids_m = {m["id"] for m in r["missing"]}
    assert {"causal_inference", "sample_size", "single_site", "reporting_bias"} <= ids_c
    assert "confounding" in ids_m  # 横断面观察性设计应提混杂，文中未提
    assert r["expected_n"] == 5 and r["coverage"] == 0.8
    assert next(m for m in r["missing"] if m["id"] == "confounding")["suggest"]
    assert any(i["type"] == "missing_limitation" for i in r["issues"])


def test_limitations_coverage_rules_by_design_and_zh():
    # 动物模型 + 单中心 → 转化局限 / 单中心外推；中文匹配
    r = wd.limitations_coverage("本研究存在局限：小鼠模型向人体转化 translation 存在物种差异。", {"model": "animal", "n_sites": 1})
    assert r["ok"]
    assert "translational" in {c["id"] for c in r["covered"]}
    assert "single_site" in {m["id"] for m in r["missing"]}
    assert r["coverage"] == 0.5
    # RCT 单盲 → 盲法缺失 + 依从性 + 外推；n=12 → 功效
    r2 = wd.limitations_coverage("Limitations include lack of blinding and poor adherence.", {"design": "RCT", "single_blind": True, "n": 12})
    ids_c = {c["id"] for c in r2["covered"]}
    ids_m = {m["id"] for m in r2["missing"]}
    assert {"blinding", "adherence"} <= ids_c
    assert {"sample_size", "rct_generalizability", "attrition"} <= ids_m
    assert next(m for m in r2["missing"] if m["id"] == "sample_size")["severity"] == "high"
    # in silico → 模拟与真实差距；中文「局限」
    r3 = wd.limitations_coverage("局限：模拟仿真结果与真实世界数据存在差距，需进一步经验验证。", {"model": "in_silico"})
    assert r3["ok"] and r3["has_limitations_statement"]
    assert "simulation_reality" in {c["id"] for c in r3["covered"]} and r3["coverage"] == 1.0
    assert r3["verdict"] == "局限交代完备"
    # 无任何局限字样
    r4 = wd.limitations_coverage("Our findings are robust and widely applicable.", {"design": "longitudinal", "sample_size": 500, "n_sites": 3})
    assert r4["has_limitations_statement"] is False and r4["coverage"] == 0.0
    assert any(i["type"] == "no_limitations_statement" for i in r4["issues"])


def test_limitations_coverage_no_inferable_rules_and_empty():
    # 推不出任何类别：coverage=None，不崩
    r = wd.limitations_coverage("Some discussion text without design hints.", {"model": "human"})
    assert r["ok"] and r["expected_n"] == 0 and r["coverage"] is None
    assert r["covered"] == [] and r["missing"] == []
    assert wd.limitations_coverage("", {"design": "rct"})["ok"] is False
    assert wd.limitations_coverage("text", {})["ok"] is False
    assert wd.limitations_coverage(None, None)["ok"] is False


# ---------- 4. abstract_conclusion_consistency ----------

def test_abstract_conclusion_consistency_overclaim_and_results_check():
    ab = ("We propose X. Results show 92.5% accuracy and a 3-fold speedup. "
          "These findings demonstrate that pruning is safe for deployment.")
    co = "We presented X. Our method reaches 92.5% accuracy. The results suggest pruning may be safe for deployment."
    r = wd.abstract_conclusion_consistency(ab, co, results_numbers=[92.5, "3-fold"])
    assert r["ok"]
    assert r["strength"]["abstract"]["stance"] == "strong" and r["strength"]["conclusion"]["stance"] == "weak"
    assert r["abstract_stronger"] is True and r["strength_ok"] is False
    assert "demonstrate" in r["strength"]["abstract"]["words"]
    assert r["number_mismatch"]["shared"] == ["92.5"]
    types = {i["type"] for i in r["issues"]}
    assert "abstract_overclaims" in types and "abstract_numbers_absent_in_conclusion" in types
    assert 0 <= r["consistency_score"] < 0.9
    # 数字不在 Results 清单 → 高危
    r2 = wd.abstract_conclusion_consistency(ab, co, results_numbers=[92.5])
    assert r2["number_mismatch"]["not_in_results"]
    assert any(i["type"] == "number_not_in_results" for i in r2["issues"])


def test_abstract_conclusion_consistency_consistent_and_zh():
    ab = "本文提出 X。实验表明准确率达到 92.5%，延迟降低 3 倍。结果提示该方法可能适合部署。"
    co = "本文提出了 X。实验表明准确率达到 92.5%，延迟降低 3 倍。结果提示该方法可能适合部署，未来将进一步验证。"
    r = wd.abstract_conclusion_consistency(ab, co)
    assert r["ok"] and r["abstract_stronger"] is False and r["strength_ok"] is True
    assert r["consistency_score"] == 1.0 and r["verdict"] == "一致"
    assert r["number_mismatch"]["conclusion_only"] == [] and r["number_mismatch"]["abstract_only"] == []
    assert r["new_claims"] == []  # 「未来将进一步验证」属展望句，不计新主张
    # 两段均含「表明」(medium) 与「提示/可能」(weak)，最高级别相同 → 强度一致
    assert r["strength"]["abstract"]["stance"] == r["strength"]["conclusion"]["stance"] == "medium"
    assert "提示" in r["strength"]["conclusion"]["by_level"]["weak"]


def test_abstract_conclusion_consistency_new_claim_and_new_number():
    ab = "We propose X. Results show 92.5% accuracy."
    co = ("Our method achieves 92.5% accuracy and reduces energy consumption by 47%. "
          "Pruning also improves model interpretability and fairness across demographic groups.")
    r = wd.abstract_conclusion_consistency(ab, co)
    assert r["ok"]
    assert [n["raw"] for n in r["number_mismatch"]["conclusion_only"]] == ["47%"]
    assert any(i["type"] == "conclusion_new_numbers" for i in r["issues"])
    assert r["new_claims"], "结论含摘要没有的新主张"
    assert any(i["type"] == "conclusion_new_claim" for i in r["issues"])
    assert 0 <= r["consistency_score"] <= 1


def test_abstract_conclusion_consistency_number_extraction_and_empty():
    nums = wd._numbers("GPT-4 in 2019 [12] (Fig. 3): 92.5% accuracy, 3-fold faster, n=1,234, v2.0, p<0.01")
    raws = [n["raw"] for n in nums]
    assert "92.5%" in raws and "0.01" in raws and "1234" in raws
    assert "3fold" in raws and next(n for n in nums if n["raw"] == "3fold")["unit"] == "fold"
    assert not any(r.startswith(("4", "2019", "12", "3")) and r in {"4", "2019", "12", "3"} for r in raws)
    assert wd.abstract_conclusion_consistency("", "x")["ok"] is False
    assert wd.abstract_conclusion_consistency("x", "")["ok"] is False
    assert wd.abstract_conclusion_consistency(None, None)["ok"] is False


# ---------- 5. argument_flow_score ----------

def test_argument_flow_score_good_en_paper():
    r = wd.argument_flow_score(SECTIONS_EN)
    assert r["ok"] and 0 <= r["total"] <= 1
    assert set(r["roles"]) == {"intro", "methods", "results", "discussion"}
    assert r["missing_roles"] == [] and r["order_ok"] is True
    d = r["dimensions"]
    assert d["structure"]["score"] == 1.0
    assert d["research_question"]["found"] and d["research_question"]["markers"] == ["hypothesize"]
    assert d["research_question"]["score"] == 1.0  # 假设句在引言末
    assert d["methods_coverage"]["found"] == ["compare", "benchmark"]
    assert d["methods_coverage"]["uncovered"] == [] and d["methods_coverage"]["score"] == 1.0
    # Results 被切成 2 段：第一段有数字、第二段是纯文字结论 → 比例 0.5（口径：含数字子节占比）
    assert d["results_quantitative"]["with_numbers"] == 1
    assert d["results_quantitative"]["score"] == 0.5
    assert d["discussion_restates"]["number_overlap"] == ["3", "92.5"]
    assert d["discussion_restates"]["score"] == 1.0
    assert r["grade"] == "A" and r["reasons"]
    assert all(0 <= v["score"] <= 1 for v in d.values())


def test_argument_flow_score_weak_zh_paper_with_headings():
    secs = {
        "引言": "背景介绍。" * 30,  # 无研究问题句
        "方法": "我们比较了四种方法。",
        "结果": (
            "## 3.1 主结果\n我们比较了各方法的准确率，准确率显著提升。\n"
            "## 3.2 消融实验\nWe performed ablation and clustered users.\n"
            "## 3.3 鲁棒性\nEverything is stable."
        ),
        "讨论": "这些结果意义深远，值得进一步研究。",
    }
    r = wd.argument_flow_score(secs)
    assert r["ok"] and r["grade"] in ("C", "D")
    d = r["dimensions"]
    assert d["research_question"]["found"] is False and d["research_question"]["score"] == 0.0
    assert d["methods_coverage"]["found"] == ["compare", "cluster", "ablation"]
    assert d["methods_coverage"]["uncovered"] == ["cluster", "ablation"]
    assert d["methods_coverage"]["score"] == 0.333
    assert [s["name"] for s in d["results_quantitative"]["subsections"]] == ["3.1 主结果", "3.2 消融实验", "3.3 鲁棒性"]
    assert d["results_quantitative"]["with_numbers"] == 0 and d["results_quantitative"]["score"] == 0.0
    assert d["discussion_restates"]["score"] == 0.0
    types = {i["type"] for i in r["issues"]}
    assert {"no_research_question", "analysis_not_in_methods", "results_subsection_without_numbers",
            "discussion_no_restatement"} <= types
    assert 0 <= r["total"] < 0.5


def test_argument_flow_score_missing_sections_and_conclusion_substitute():
    r = wd.argument_flow_score({"Results": "Accuracy was 92.5% (t-test, p<0.05).", "Conclusion": "We found 92.5% accuracy."})
    assert r["ok"] and set(r["missing_roles"]) == {"intro", "methods", "discussion"}
    assert r["order_ok"] is True
    d = r["dimensions"]
    assert d["structure"]["score"] == 0.625  # 仅 Results 属核心节：1/4 在场 ×0.5 + 顺序 ok ×0.5
    assert "research_question" not in d  # 无 Intro → 不评估
    assert d["methods_coverage"]["methods_present"] is False and d["methods_coverage"]["score"] == 0.0
    assert d["discussion_restates"]["section_used"] == "conclusion"
    assert d["discussion_restates"]["score"] == 1.0
    assert any(i["type"] == "missing_section" for i in r["issues"])
    assert any("未评估" in x for x in r["reasons"])
    # 合并节 "Results and Discussion" 同时归两个角色；顺序错乱被检出
    r2 = wd.argument_flow_score({
        "Methods": "We compare.", "Results and Discussion": "We compared; accuracy 92.5%. We found 92.5%.",
        "Introduction": "We aim to test X.", "Abstract": "short.",
    })
    assert r2["ok"] and set(r2["roles"]["results"]) == {"Results and Discussion"}
    assert r2["roles"]["discussion"] == ["Results and Discussion"]
    assert r2["order_ok"] is False and r2["roles"]["abstract"] == ["Abstract"]
    assert any(i["type"] == "section_order" for i in r2["issues"])


def test_argument_flow_score_empty_and_weights():
    assert wd.argument_flow_score({})["ok"] is False
    assert wd.argument_flow_score({"Intro": "   "})["ok"] is False
    assert wd.argument_flow_score(None)["ok"] is False
    # 总分 = 可用维度按权重加权
    r = wd.argument_flow_score(SECTIONS_EN)
    d = r["dimensions"]
    expect = round(sum(v["weight"] * v["score"] for v in d.values()) / sum(v["weight"] for v in d.values()), 3)
    assert r["total"] == expect == 0.9
