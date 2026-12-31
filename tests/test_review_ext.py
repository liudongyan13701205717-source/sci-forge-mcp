"""T55 评审辅助深化测试（review_ext.py，离线、无 LLM）。"""

from __future__ import annotations

import sys
from pathlib import Path


_PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_PROJECT_ROOT))

from sciforge.workbench import review_ext as rx  # noqa: E402


REVIEWS = [
    {"reviewer": "R1", "issues": [
        {"text": "The baseline comparison is weak; please add more baselines.",
         "severity": "major", "section": "Experiments", "category": "experiments"},
        {"text": "Clarify the training details in Section 3.", "severity": "minor", "section": "Methods"},
    ]},
    {"reviewer": "R2", "issues": [
        {"text": "Baseline comparisons are weak, add stronger baselines.", "severity": "major"},
        {"text": "Statistical significance tests are missing.", "severity": "major"},
    ]},
    {"reviewer": "R3", "issues": [
        {"text": "Please add significance analysis / statistical tests.", "severity": "moderate"},
        {"text": "Typo in abstract.", "severity": "minor"},
    ]},
]

METHODS_TEXT = (
    "We propose a novel pruning method. Compared with the random baseline, our method is better. "
    "We use 3 random seeds (3 runs) and double-blind evaluation, n=50 per group. "
    "Results: t(48)=2.1, p<0.05, 95% CI [0.1, 0.4], Cohen's d=0.6, Bonferroni corrected. "
    "Related work [1]-[12] and (Smith et al., 2024); we beat the SOTA benchmark on ImageNet. "
    "Limitations: small sample size."
)


# ---------- 1. reviewer_convergence ----------

def test_reviewer_convergence_consensus_and_unique():
    r = rx.reviewer_convergence(REVIEWS)
    assert r["ok"] and r["n_reviewers"] == 3 and r["n_issues"] == 6
    assert r["threshold"] == 0.5
    # 两组共识：baseline（R1+R2）、significance（R2+R3），各 2 位审稿人
    assert len(r["consensus"]) == 2
    assert all(c["n_reviewers"] == 2 for c in r["consensus"])
    assert {c["topic"].split()[0].lower() for c in r["consensus"]} == {"the", "statistical"}
    assert r["consensus"][0]["n_reviewers"] >= r["consensus"][-1]["n_reviewers"]  # 按人数降序
    assert len(r["unique"]) == 2  # R1 训练细节、R3 typo
    assert {u["reviewer"] for u in r["unique"]} == {"R1", "R3"}
    assert 0.0 <= r["convergence"] <= 1.0 and r["convergence"] == 0.5
    assert r["issue_convergence"] == 0.67
    assert r["contribution"] == {"R1": 0.5, "R2": 1.0, "R3": 0.5}
    assert sorted(r["cluster_sizes"]) == [1, 1, 2, 2] and r["n_clusters"] == 4


def test_reviewer_convergence_threshold_and_chinese():
    # 阈值抬高 → 不再聚类
    r = rx.reviewer_convergence(REVIEWS, threshold=0.95)
    assert r["ok"] and r["convergence"] == 0.0 and r["consensus"] == []
    # 中文短句改写也能聚到一起
    zh = rx.reviewer_convergence([
        {"reviewer": "审稿人1", "issues": [{"text": "实验缺少消融实验", "severity": "重大"}]},
        {"reviewer": "审稿人2", "issues": [{"text": "需要补充消融实验分析", "severity": "主要"}]},
    ])
    assert zh["ok"] and zh["convergence"] == 1.0
    assert zh["consensus"][0]["reviewers"] == ["审稿人1", "审稿人2"]
    assert zh["consensus"][0]["severity"] == "critical"


def test_reviewer_convergence_empty_inputs():
    assert rx.reviewer_convergence([])["ok"] is False
    assert rx.reviewer_convergence([{"reviewer": "R1", "issues": []}])["ok"] is False
    assert rx.reviewer_convergence([{"reviewer": "R1", "issues": [{"text": "  "}]}])["ok"] is False
    assert rx.reviewer_convergence("bad")["ok"] is False


# ---------- 2. reviewer_persona_review ----------

def test_reviewer_persona_review_checklists():
    r = rx.reviewer_persona_review(METHODS_TEXT, section_focus="methods")
    assert r["ok"] and r["text_chars"] == len(METHODS_TEXT) and r["section_focus"] == "methods"
    assert set(r["personas"]) == {"方法学家", "统计学家", "领域专家"}
    for label, p in r["personas"].items():
        assert p["checklist"] and all({"item", "label", "found", "evidence"} <= set(c) for c in p["checklist"])
        assert 0.0 <= p["coverage"] <= 1.0
        assert p["severity"] in ("none", "minor", "moderate", "major", "critical")
        assert p["reasons"]
        assert all(not c["found"] or c["evidence"] for c in p["checklist"])  # 命中必带证据
    stat = {c["item"]: c for c in r["personas"]["统计学家"]["checklist"]}
    assert stat["p_value"]["found"] and stat["effect_size"]["found"] and stat["ci"]["found"]
    assert stat["test_statistic"]["found"] and stat["multiple_testing"]["found"]  # t(48)=2.1
    assert not stat["df"]["found"]  # t(48) 不算显式 df=
    meth = {c["item"]: c for c in r["personas"]["方法学家"]["checklist"]}
    assert meth["randomization"]["found"] and meth["blinding"]["found"] and meth["control_group"]["found"]
    assert not meth["procedure"]["found"]
    assert r["personas"]["领域专家"]["checklist"][0]["found"]  # [1]-[12] 展开为 12 ≥ 10
    assert r["personas"]["领域专家"]["checklist"][0]["evidence"].startswith("检测到")
    assert r["overall_severity"] in ("none", "minor", "moderate", "major", "critical")
    assert any("methods" in n for n in r["notes"])


def test_reviewer_persona_review_sparse_text_and_chinese():
    sparse = rx.reviewer_persona_review("We did something and it worked.")
    assert sparse["ok"]
    assert sparse["personas"]["统计学家"]["severity"] == "critical"  # 无任何统计报告
    assert sparse["overall_severity"] in ("critical", "major")
    assert all(not c["found"] for c in sparse["personas"]["统计学家"]["checklist"])
    zh = rx.reviewer_persona_review("我们提出一种新方法。与对照组相比，随机分组，双盲评估，n=30。p<0.01，置信区间 [0.2, 0.5]。")
    assert zh["ok"]
    meth = {c["item"]: c["found"] for c in zh["personas"]["方法学家"]["checklist"]}
    assert meth["control_group"] and meth["randomization"] and meth["blinding"]
    assert zh["personas"]["统计学家"]["checklist"][3]["found"]  # p 值


def test_reviewer_persona_review_empty():
    assert rx.reviewer_persona_review("")["ok"] is False
    assert rx.reviewer_persona_review("   ")["ok"] is False


# ---------- 3. response_plan_generator ----------

def test_response_plan_generator_priority_and_actions():
    r = rx.response_plan_generator(REVIEWS, {"time_budget_hours": 100})
    assert r["ok"] and r["n_items"] == 4  # 4 个簇
    assert r["constraints"] == {"time_budget_hours": 100.0, "can_rerun_experiments": True,
                                "max_new_analyses": 5}
    plan = r["plan"]
    assert [x["rank"] for x in plan] == [1, 2, 3, 4]
    # 共识簇（2 人）× major 的优先级高于单人 major
    prios = [x["priority"] for x in plan]
    assert prios == sorted(prios, reverse=True)
    assert plan[0]["n_reviewers"] == 2 and plan[0]["priority"] == 4.5  # 3 × 1.5
    assert all(x["status"] == "scheduled" for x in plan) and r["deferred"] == []
    assert r["used_hours"] == r["total_hours"] and r["remaining_hours"] >= 0
    assert all(x["rebuttal_skeleton"].startswith("We thank the reviewer") for x in plan)
    assert all(x["action"] in rx._ACTION_HOURS for x in plan)
    assert plan[0]["action"] == "add_analysis"  # baseline + major → 分析
    # 动作类型识别
    assert rx._pick_action("Please run a new experiment on another dataset.", "major")[0] == "new_experiment"
    assert rx._pick_action("Please rerun with a different seed.", "minor")[0] == "rerun_experiment"
    assert rx._pick_action("This is out of scope for this paper.", "minor")[0] == "polite_decline_with_reason"
    assert rx._pick_action("Clarify the notation.", "minor")[0] == "clarify_in_text"
    assert rx._pick_action("需要补充统计分析", "major")[0] == "add_analysis"
    assert rx._pick_action("请解释符号含义", "minor")[0] == "clarify_in_text"
    assert sum(rx._ACTION_HOURS.values()) == 30.5


def test_response_plan_generator_budget_and_constraints():
    # 时间预算 6h：第一条 add_analysis(4h) 排入，后续 4h 条目超预算 → defer；1h 的 clarify 仍可排入
    r = rx.response_plan_generator(REVIEWS, {"time_budget_hours": 6})
    assert r["ok"] and r["used_hours"] <= 6.0
    assert [x["status"] for x in r["plan"]] == ["scheduled", "deferred", "scheduled", "scheduled"]
    assert r["deferred"][0]["defer_reason"] == "超出时间预算"
    assert set(r["action_counts"]) <= set(rx._ACTION_HOURS)
    assert r["plan"][2]["rank"] == 3  # rank 不因 defer 而重排
    # 不能重跑实验：rerun/new_experiment 改为礼貌拒绝
    revs = [{"reviewer": "R1", "issues": [
        {"text": "Please run a new experiment on another dataset.", "severity": "major"},
        {"text": "Please rerun with a different seed.", "severity": "minor"},
    ]}]
    r2 = rx.response_plan_generator(revs, {"can_rerun_experiments": False})
    assert all(x["action"] == "polite_decline_with_reason" for x in r2["plan"])
    assert all("can_rerun_experiments=False" in x["reason"] for x in r2["plan"])
    # max_new_analyses=1：第二条 add_analysis → deferred
    revs3 = [{"reviewer": "R1", "issues": [
        {"text": "Please add analysis of variance.", "severity": "major"},
        {"text": "Please add post-hoc analysis.", "severity": "major"},
        {"text": "Please add sensitivity analysis.", "severity": "minor"},
    ]}]
    r3 = rx.response_plan_generator(revs3, {"max_new_analyses": 1, "time_budget_hours": 100})
    assert sum(1 for x in r3["plan"] if x["status"] == "scheduled") == 1
    assert all(x["defer_reason"].startswith("超过 max_new_analyses=1") for x in r3["deferred"])
    assert "预算 100h" in r3["budget_note"]


def test_response_plan_generator_empty():
    assert rx.response_plan_generator([])["ok"] is False
    assert rx.response_plan_generator("bad", {"time_budget_hours": 10})["ok"] is False
    # 预算 0：全部 defer，不崩
    r = rx.response_plan_generator(REVIEWS, {"time_budget_hours": 0})
    assert r["ok"] and all(x["status"] == "deferred" for x in r["plan"]) and r["used_hours"] == 0


# ---------- 4. review_completeness_score ----------

def test_review_completeness_score_good_review():
    review = {
        "summary": "Solid paper with clear contribution.",
        "strengths": ["Clear writing", "Novel method"],
        "weaknesses": ["Major: Section 3 should include an ablation study",
                       "Figure 2 is unclear, please clarify the axes"],
        "comments_to_author": ["Line 10: typo in 'teh'"],
        "minor_issues": ["p.3 reference format"],
        "recommendation": "major revision",
        "confidence": "high",
    }
    r = rx.review_completeness_score(review)
    assert r["ok"] and 0.0 <= r["score"] <= 1.0 and r["level"] in ("high", "medium", "low")
    assert r["structure"]["present"] == ["summary", "strengths", "weaknesses",
                                         "comments_to_author", "minor_issues",
                                         "recommendation", "confidence"]
    assert r["structure"]["missing"] == [] and r["structure"]["score"] == 1.0
    assert r["actionability"]["score"] == 0.67  # 3 条中 2 条含 should/please
    assert r["specificity"]["n_references"] == 4  # Section 3, Figure 2, Line 10, p.3
    assert r["specificity"]["score"] == 1.0
    assert r["coherence"]["n_major"] == 1 and r["coherence"]["contradictions"] == []
    assert r["coherence"]["score"] == 1.0 and r["score"] == 0.9 and r["level"] == "high"
    assert len(r["reasons"]) == 4 and r["weights"] == {"structure": 0.3, "actionability": 0.3,
                                                       "specificity": 0.2, "coherence": 0.2}


def test_review_completeness_score_contradictions_and_sparse():
    # 5 个 major 却 recommend accept → 矛盾 −0.5，且无 strengths → 再 −0.1
    r = rx.review_completeness_score({
        "recommendation": "accept",
        "weaknesses": ["major: a", "major: b", "major: c", "major: d", "major: e"],
    })
    assert r["ok"] and r["coherence"]["score"] == 0.4
    assert any("5 条 major/critical 却推荐「accept」" in s for s in r["coherence"]["contradictions"])
    assert any("strengths" in s for s in r["coherence"]["contradictions"])
    assert r["level"] == "low"
    # 推荐 reject 却没有任何 weakness
    r2 = rx.review_completeness_score({"recommendation": "reject", "summary": "x"})
    assert r2["coherence"]["score"] == 0.5 and r2["coherence"]["n_major"] == 0
    # 1 个 major + accept → −0.25，且无 strengths → 再 −0.1 = 0.65；minor revision 不算矛盾
    r3 = rx.review_completeness_score({"recommendation": "accept", "weaknesses": ["major: a"]})
    assert r3["coherence"]["score"] == 0.65
    r4 = rx.review_completeness_score({"recommendation": "minor revision",
                                       "weaknesses": ["major: a"], "strengths": ["s"]})
    assert r4["coherence"]["contradictions"] == [] and r4["coherence"]["score"] == 1.0
    # 中文审稿意见
    r5 = rx.review_completeness_score({
        "summary": "整体不错", "strengths": ["写作清晰"],
        "weaknesses": ["主要问题：第 3 节应补充消融实验", "图 2 不清楚，请说明坐标轴"],
        "recommendation": "大修", "confidence": "高",
    })
    assert r5["ok"] and r5["coherence"]["n_major"] == 1 and r5["specificity"]["score"] == 1.0
    assert r5["actionability"]["score"] == 1.0 and len(r5["actionability"]["actionable"]) == 2
    assert r5["structure"]["missing"] == ["comments_to_author", "minor_issues"]


def test_review_completeness_score_empty():
    assert rx.review_completeness_score(None)["ok"] is False
    assert rx.review_completeness_score({})["ok"] is False
    assert rx.review_completeness_score("x")["ok"] is False
    # 全空字段的 dict 不崩：结构/可操作性/具体性记 0，连贯性无矛盾记 1 → 0.2
    r = rx.review_completeness_score({"summary": "", "weaknesses": []})
    assert r["ok"] and r["score"] == 0.2 and r["structure"]["score"] == 0.0
    assert r["coherence"]["score"] == 1.0 and r["actionability"]["score"] == 0.0


# ---------- 5. rebuttal_alignment_map ----------

def test_rebuttal_alignment_map_statuses_and_flags():
    response = (
        "R1.1: We have added three new baselines in Section 4.2, Table 3.\n"
        "R1.2: We clarified the training details.\n"          # 改动但无位置
        "Reviewer 2, comment 1: We agree the baselines are weak.\n"  # 回应但无改动动词
        "R3.2: Fixed the typo on page 1.\n"                   # Fixed 不在动词表 → 无改动动词
        "General: We thank all reviewers."
    )
    r = rx.rebuttal_alignment_map(REVIEWS, response)
    assert r["ok"] and r["n_issues"] == 6 and r["n_addressed"] == 4 and r["coverage"] == 0.67
    by_id = {x["id"]: x for x in r["map"]}
    assert by_id["R1.1"]["status"] == "addressed" and by_id["R1.1"]["has_change_verb"] and by_id["R1.1"]["has_pointer"]
    assert by_id["R1.1"]["flags"] == []
    assert by_id["R1.2"]["flags"] == ["承诺改动但未指向位置"]
    assert by_id["R2.1"]["status"] == "addressed" and by_id["R2.1"]["flags"] == ["回应但未说明具体改动"]
    assert by_id["R3.2"]["flags"] == ["回应但未说明具体改动"]
    # R2.2（significance）未按编号回应，但 R3 段落/General 无关键词 → unaddressed；R3.1 含 statistical 关键词与 R2.1 块? 否 → unaddressed
    assert by_id["R2.2"]["status"] == "unaddressed" and by_id["R3.1"]["status"] == "unaddressed"
    assert r["unaddressed"] == ["R2.2", "R3.1"]
    assert r["no_change_verb"] == ["R2.1", "R3.2"]
    assert r["no_pointer"] == ["R1.2"]
    assert r["tags_found"] == ["R1.1", "R1.2", "R2.1", "R3.2"]
    assert len(r["issues"]) == 5 and all("：" in s for s in r["issues"])
    assert all(x["block_chars"] > 0 for x in r["map"] if x["status"] != "unaddressed")


def test_rebuttal_alignment_map_keyword_only_and_chinese():
    # 无编号，但关键词命中 → keyword_only
    resp = "Regarding the baseline comparison being weak, we have added stronger baselines in Section 5."
    r = rx.rebuttal_alignment_map(REVIEWS, resp)
    by_id = {x["id"]: x for x in r["map"]}
    assert r["ok"] and r["n_addressed"] == 0
    assert by_id["R1.1"]["status"] == "keyword_only" and by_id["R1.1"]["has_pointer"]
    assert "仅关键词命中，未按编号回应" in by_id["R1.1"]["flags"]
    assert by_id["R2.2"]["status"] == "unaddressed" and r["tags_found"] == []
    assert "R1.1" in r["no_change_verb"] or "R1.1" not in r["no_change_verb"]  # 有 we have → 不在列表
    assert "R1.1" not in r["no_change_verb"]
    # 中文：编号「审稿人1 意见1」+「已补充…见第 4.2 节」
    zh_reviews = [
        {"reviewer": "审稿人1", "issues": [{"text": "实验缺少消融实验"}, {"text": "摘要中有错别字"}]},
        {"reviewer": "审稿人2", "issues": [{"text": "统计检验缺失"}]},
    ]
    zh_resp = "审稿人1 意见1：我们已补充消融实验，见第 4.2 节。\n审稿人1 意见2：已修改。"
    z = rx.rebuttal_alignment_map(zh_reviews, zh_resp)
    zid = {x["id"]: x for x in z["map"]}
    assert z["ok"] and z["tags_found"] == ["R1.1", "R1.2"]
    assert zid["审稿人1.1"]["status"] == "addressed" and zid["审稿人1.1"]["has_change_verb"] and zid["审稿人1.1"]["has_pointer"]
    assert zid["审稿人1.1"]["flags"] == []
    assert zid["审稿人1.2"]["flags"] == ["承诺改动但未指向位置"]
    assert zid["审稿人2.1"]["status"] == "unaddressed"
    assert z["coverage"] == 0.67 and z["unaddressed"] == ["审稿人2.1"]


def test_rebuttal_alignment_map_empty():
    assert rx.rebuttal_alignment_map([], "x")["ok"] is False
    assert rx.rebuttal_alignment_map(REVIEWS, "")["ok"] is False
    assert rx.rebuttal_alignment_map(REVIEWS, "   ")["ok"] is False
    assert rx.rebuttal_alignment_map("bad", "x")["ok"] is False
