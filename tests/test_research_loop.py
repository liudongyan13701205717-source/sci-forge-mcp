"""research_loop.py（科研主链路）测试：7 个阶段函数 + 判定逻辑 + 论文生成。"""

from __future__ import annotations

import pytest

from sciforge.workbench import research_loop as rl


def _setup(tmp_path):
    r = rl.research_start("结构化剪枝是否能在 50% 稀疏度下保持精度？", project="t", workspace=str(tmp_path))
    assert r["ok"] and r["project"] == "t"
    return r


def test_research_start_creates_state_and_workflow(tmp_path):
    r = _setup(tmp_path)
    assert r["stage"] == "question"
    assert [w.split()[0] for w in r["workflow"]] == [
        "问题/猜想", "假设", "推导", "实验", "结论", "论文"]
    state = tmp_path / ".sciforge" / "research" / "t" / "loop.json"
    assert state.is_file()
    assert rl.research_start("", workspace=str(tmp_path))["ok"] is False


def test_research_start_resumes_existing_project(tmp_path):
    _setup(tmp_path)
    r = rl.research_start("新的问题", project="t", workspace=str(tmp_path))
    assert r["ok"] and r["resumed"] is True


def test_research_hypotheses_registers_and_flags_unfalsified(tmp_path):
    _setup(tmp_path)
    r = rl.research_hypotheses("t", [
        {"id": "H1", "statement": "剪枝后准确率不下降", "predicted_observation": ">=92%", "falsifier": "<92%"},
        {"id": "H2", "statement": "剪枝后推理更快"},
    ], workspace=str(tmp_path))
    assert r["ok"] and r["count"] == 2
    assert r["unfalsified"] == ["H2"]  # 缺证伪判据
    assert rl.research_hypotheses("t", [], workspace=str(tmp_path))["ok"] is False
    assert rl.research_hypotheses("t", ["x"], workspace=str(tmp_path))["ok"] is True


def test_research_derive_premise_closure_and_weakest_links(tmp_path):
    _setup(tmp_path)
    rl.research_hypotheses("t", [{"id": "H1", "statement": "剪枝保持精度"}], workspace=str(tmp_path))
    r = rl.research_derive("t", "H1", [
        {"statement": "去掉低幅值权重", "from": []},
        {"statement": "损失变化小", "from": [1]},
        {"statement": "因此精度不变", "from": [2]},
    ], assumptions=["低幅值权重对精度贡献小"], workspace=str(tmp_path))
    assert r["ok"] and r["derivation"]["premise_closure_ok"] is True
    assert r["derivation"]["weakest_links"]  # 未验证前提被标出

    # 引用未来步骤 → 前提闭合失败
    bad = rl.research_derive("t", "H1", [
        {"statement": "第一步", "from": [2]},
        {"statement": "第二步", "from": []},
    ], workspace=str(tmp_path))
    assert bad["ok"] and bad["derivation"]["premise_closure_ok"] is False
    assert bad["derivation"]["reference_issues"]

    assert rl.research_derive("t", "H9", ["x"], workspace=str(tmp_path))["ok"] is False


def test_research_experiment_verdict_supported_refuted_inconclusive(tmp_path):
    _setup(tmp_path)
    rl.research_hypotheses("t", [
        {"id": "H1", "statement": "剪枝后准确率提高"},
        {"id": "H2", "statement": "剪枝后准确率降低"},
    ], workspace=str(tmp_path))
    design = {"independent": "剪枝", "dependent": "准确率", "alpha": 0.05}

    r = rl.research_experiment("t", "H1", design,
                               data={"pruned": [92.1, 92.5, 92.3, 92.4, 92.2],
                                     "base": [91.8, 92.0, 91.9, 92.1, 91.7]}, workspace=str(tmp_path))
    assert r["ok"] and r["verdict"] == "supported"
    assert r["stats"]["p"] < 0.05

    # 同一数据对「降低」假设 → refuted（方向相反）
    r2 = rl.research_experiment("t", "H2", design,
                                data={"pruned": [92.1, 92.5, 92.3, 92.4, 92.2],
                                      "base": [91.8, 92.0, 91.9, 92.1, 91.7]}, workspace=str(tmp_path))
    assert r2["verdict"] == "refuted"

    # 不显著 → inconclusive
    r3 = rl.research_experiment("t", "H1", design,
                                data={"pruned": [1, 2, 3], "base": [1.2, 2.1, 2.9]}, workspace=str(tmp_path))
    assert r3["verdict"] == "inconclusive"

    # 无 data → pending
    r4 = rl.research_experiment("t", "H1", design, workspace=str(tmp_path))
    assert r4["ok"] and r4["verdict"] == "pending"


def test_research_experiment_anova_and_correlation(tmp_path):
    _setup(tmp_path)
    rl.research_hypotheses("t", [{"id": "H1", "statement": "组间有差异"}], workspace=str(tmp_path))
    r = rl.research_experiment("t", "H1", {"alpha": 0.05},
                               data={"a": [1, 2, 3], "b": [10, 11, 12], "c": [20, 21, 22]},
                               workspace=str(tmp_path))
    assert r["ok"] and r["stats"]["test"] == "anova" and r["stats"]["p"] < 0.05

    r2 = rl.research_experiment("t", "H1", {"alpha": 0.05},
                                data={"x": [1, 2, 3, 4, 5], "y": [2, 4, 6, 8, 10]},
                                test="correlation", workspace=str(tmp_path))
    assert r2["ok"] and r2["stats"]["test"] == "pearson" and r2["stats"]["r"] > 0.99
    assert r2["verdict"] in ("supported", "inconclusive")


def test_research_experiment_rejects_bad_inputs(tmp_path):
    _setup(tmp_path)
    rl.research_hypotheses("t", [{"id": "H1", "statement": "x"}], workspace=str(tmp_path))
    assert rl.research_experiment("t", "H1", "not a dict", workspace=str(tmp_path))["ok"] is False
    assert rl.research_experiment("t", "H9", {}, workspace=str(tmp_path))["ok"] is False
    assert rl.research_experiment("t", "H1", {}, data={"a": [1]}, workspace=str(tmp_path))["ok"] is False


def test_research_conclude_evidence_coverage(tmp_path):
    _setup(tmp_path)
    rl.research_hypotheses("t", [{"id": "H1", "statement": "剪枝后准确率提高"}], workspace=str(tmp_path))
    rl.research_experiment("t", "H1", {"alpha": 0.05},
                           data={"pruned": [92.1, 92.5, 92.3, 92.4, 92.2],
                                 "base": [91.8, 92.0, 91.9, 92.1, 91.7]}, workspace=str(tmp_path))
    r = rl.research_conclude("t", "剪枝在 50% 稀疏度下准确率提高，p<0.05。", workspace=str(tmp_path))
    assert r["ok"] and r["evidence_coverage"] == 1.0 and r["verdict"] == "supported"
    assert r["claims"] and r["claims"][0]["hid"] == "H1"
    assert (tmp_path / ".sciforge" / "research" / "t" / "conclusion.md").is_file()

    # 无实验证据的主张 → unsupported
    r2 = rl.research_conclude("t", "另一个完全没有实验支撑的断言 XYZ。", workspace=str(tmp_path))
    assert r2["ok"] and r2["verdict"] in ("unsupported", "partially_supported")
    assert rl.research_conclude("t", "", workspace=str(tmp_path))["ok"] is False


def test_research_paper_generates_md_and_tex(tmp_path):
    _setup(tmp_path)
    rl.research_hypotheses("t", [{"id": "H1", "statement": "剪枝后准确率提高",
                                  "predicted_observation": ">=92%", "falsifier": "<92%"}], workspace=str(tmp_path))
    rl.research_experiment("t", "H1", {"alpha": 0.05},
                           data={"pruned": [92.1, 92.5, 92.3, 92.4, 92.2],
                                 "base": [91.8, 92.0, 91.9, 92.1, 91.7]}, workspace=str(tmp_path))
    rl.research_conclude("t", "剪枝在 50% 稀疏度下准确率提高。", workspace=str(tmp_path))
    r = rl.research_paper("t", sections={"introduction": "本文研究剪枝。", "discussion": "讨论段落。", "abstract": "摘要。"}, workspace=str(tmp_path))
    assert r["ok"]
    md = (tmp_path / ".sciforge" / "research" / "t" / "paper.md").read_text(encoding="utf-8")
    assert "## 摘要" in md and "## 假设与证伪判据" in md and "## 实验结果" in md
    assert "H1" in md and "supported" in md and "p=" in md
    tex = (tmp_path / ".sciforge" / "research" / "t" / "paper.tex").read_text(encoding="utf-8")
    assert r"\begin{document}" in tex and r"\end{document}" in tex
    assert rl.research_paper("nope", workspace=str(tmp_path))["ok"] is False


def test_research_status_lists_projects(tmp_path):
    _setup(tmp_path)
    r = rl.research_status(workspace=str(tmp_path))
    assert r["ok"] and r["count"] == 1
    assert r["projects"][0]["project"] == "t"
    d = rl.research_status("t", workspace=str(tmp_path))
    assert d["ok"] and d["stage"] == "question"
    assert rl.research_status("missing", workspace=str(tmp_path))["ok"] is False


def test_stage_never_regresses(tmp_path):
    """补做更早阶段的工作不回退已完成的阶段。"""
    _setup(tmp_path)
    rl.research_hypotheses("t", [{"id": "H1", "statement": "x"}], workspace=str(tmp_path))
    rl.research_experiment("t", "H1", {}, workspace=str(tmp_path))
    # 再登记假设不应把 stage 退回 hypothesis
    rl.research_hypotheses("t", [{"id": "H2", "statement": "y"}], workspace=str(tmp_path))
    assert rl.research_status("t", workspace=str(tmp_path))["stage"] == "experiment"


def test_panel_board_files_written(tmp_path):
    """假设看板与实验台账写到 <workspace>/.sciforge/（面板插件读取）。"""
    _setup(tmp_path)
    rl.research_hypotheses("t", [{"id": "H1", "statement": "剪枝保持精度"}], workspace=str(tmp_path))
    rl.research_experiment("t", "H1", {"alpha": 0.05},
                           data={"a": [1, 2, 3], "b": [10, 11, 12]}, workspace=str(tmp_path))
    assert (tmp_path / ".sciforge" / "hypotheses.md").is_file()
    assert (tmp_path / ".sciforge" / "experiments.jsonl").is_file()


@pytest.mark.parametrize("fn,args", [
    ("research_start", ("",)),
    ("research_hypotheses", ("t", [])),
    ("research_derive", ("t", "H1", [])),
    ("research_conclude", ("t", "")),
])
def test_empty_inputs_return_not_ok(tmp_path, fn, args):
    _setup(tmp_path)
    r = getattr(rl, fn)(*args, workspace=str(tmp_path))
    assert isinstance(r, dict) and r.get("ok") is False


def test_expected_direction_covers_common_phrasings():
    """方向推断：高于/正相关 → +1；低于/负相关 → -1；无方向词 → 0。"""
    assert rl._expected_direction("7-9 小时组得分高于不足 6 小时组") == 1
    assert rl._expected_direction("睡眠时长与认知得分呈正相关") == 1
    assert rl._expected_direction("超过 9 小时组得分低于 7-9 小时组") == -1
    assert rl._expected_direction("剪枝后准确率不下降") == 0


def test_conclude_does_not_credit_derivation_assumptions(tmp_path):
    """推导里的前提假设（未被实验验证）不应让主张被判 supported。"""
    _setup(tmp_path)
    rl.research_hypotheses("t", [{"id": "H1", "statement": "睡眠不足组得分低于充足组"}], workspace=str(tmp_path))
    rl.research_derive("t", "H1", [{"statement": "睡眠不足损害前额叶功能"}, {"statement": "因此得分下降", "from": [1]}],
                       workspace=str(tmp_path))
    rl.research_experiment("t", "H1", {"alpha": 0.05},
                           data={"short": [60, 62, 58, 61], "full": [75, 78, 74, 76]}, workspace=str(tmp_path))
    r = rl.research_conclude("t", "x", claims=["睡眠不足损害前额叶功能", "睡眠不足组得分低于充足组"], workspace=str(tmp_path))
    by = {c["claim"]: c["verdict"] for c in r["claims"]}
    assert by["睡眠不足损害前额叶功能"] == "unsupported"
    assert by["睡眠不足组得分低于充足组"] == "supported"
