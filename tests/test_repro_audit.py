"""repro_audit.py（可复现性与偏倚自检）测试：5 个公开函数 + 边界。"""

from __future__ import annotations

import pytest

from sciforge.workbench import repro_audit as ra

PLAN = {"predictors": ["x1", "x2"], "outcomes": ["y1", "y2"],
        "covariates_sets": [[], ["age"], ["age", "sex"]],
        "transforms": ["none", "log"], "models": ["ols", "logit"]}


def test_garden_of_forking_paths_counts_combinations():
    r = ra.garden_of_forking_paths(PLAN, [])
    assert r["ok"] is True
    # covariates_sets 中空集没有选项文本被过滤 → 2 个选项；2*2*2*2*2 = 32
    assert r["total_combinations"] == 32
    assert r["n_degrees"] == 5
    assert {d["name"] for d in r["degrees"]} == {"predictors", "outcomes", "covariates_sets",
                                                 "transforms", "models"}
    assert r["truncated"] is False
    assert r["warning"] and isinstance(r["advice"], str)


def test_garden_of_forking_paths_reported_ratio_and_truncation():
    outcomes = [{"predictors": "x1", "outcomes": "y1", "covariates_sets": [], "transforms": "none",
                 "models": "ols"}]
    r = ra.garden_of_forking_paths(PLAN, outcomes)
    assert r["ok"] is True
    assert 0.0 < r["reported_ratio"] <= 1.0
    assert isinstance(r["unexplored"], list)
    # 超大组合空间必须截断而不是爆内存
    big = {"predictors": [f"x{i}" for i in range(30)], "outcomes": [f"y{i}" for i in range(30)],
           "covariates_sets": [[f"c{i}"] for i in range(30)], "transforms": [f"t{i}" for i in range(30)],
           "models": [f"m{i}" for i in range(30)]}
    rb = ra.garden_of_forking_paths(big, [])
    assert rb["ok"] is True and rb["truncated"] is True


def test_garden_of_forking_paths_empty():
    assert ra.garden_of_forking_paths({}, [])["ok"] is False
    assert ra.garden_of_forking_paths(PLAN, None)["ok"] is True  # 空报告列表合法


def test_p_hacking_risk_signals_basic_and_disclaimer():
    r = ra.p_hacking_risk_signals([0.001, 0.02, 0.049, 0.048, 0.2, 0.3], n_tests=6)
    assert r["ok"] is True
    assert r["n"] == 6 and r["alpha"] == 0.05
    assert isinstance(r["signals"], list) and r["signals"]
    for s in r["signals"]:
        assert {"name", "observed", "expected", "flag"} <= set(s)
    assert r["risk_level"] in {"low", "moderate", "high"}
    # 必须带免责声明：统计信号不等于不当行为
    assert isinstance(r["disclaimer"], str) and r["disclaimer"].strip()
    assert "不等于" in r["disclaimer"] or "not" in r["disclaimer"].lower()


def test_p_hacking_risk_signals_detects_alpha_pileup():
    # 20 个刚好卡在 0.045-0.05 的 p 值 → 应在 alpha 下方堆积
    r = ra.p_hacking_risk_signals([0.045 + i * 0.0002 for i in range(20)])
    assert r["ok"] is True
    cal = next(s for s in r["signals"] if s["name"] == "caliper_just_below_alpha")
    assert cal["flag"] is True
    assert r["risk_level"] in {"moderate", "high"}


def test_p_hacking_risk_signals_empty_and_bad_alpha():
    assert ra.p_hacking_risk_signals([])["ok"] is False
    r = ra.p_hacking_risk_signals([0.01, 0.5], alpha=1.5)  # 越界夹取
    assert r["ok"] is True and 0.0 < r["alpha"] < 1.0


PREREG = {"hypotheses": ["H1"], "primary_outcome": "y1", "n_planned": 100,
          "analysis": "t-test", "exclusions": "none"}


def test_prereg_deviation_audit_detects_deviations():
    reported = {"hypotheses": ["H1", "H2"], "primary_outcome": "y2", "n_actual": 80,
                "analysis": "mixed model", "exclusions": "drop outliers"}
    r = ra.prereg_deviation_audit(PREREG, reported)
    assert r["ok"] is True
    assert r["n_deviations"] >= 3
    items = {d["item"] for d in r["deviations"]}
    assert any("hypothesis" in i for i in items)
    assert "primary_outcome" in items
    for d in r["deviations"]:
        assert {"item", "type", "severity"} <= set(d)
        assert d["type"] in {"added", "removed", "changed"}
    assert 0.0 <= r["transparency_score"] <= 100.0
    assert isinstance(r["undisclosed"], list)


def test_prereg_deviation_audit_clean_and_empty():
    same = {"hypotheses": ["H1"], "primary_outcome": "y1", "n_actual": 100,
            "analysis": "t-test", "exclusions": "none"}
    r = ra.prereg_deviation_audit(PREREG, same)
    assert r["ok"] is True
    assert r["n_deviations"] == 0
    assert r["transparency_score"] == 100.0  # 0-100 分制
    assert ra.prereg_deviation_audit({}, {})["ok"] is False


SPECS = [{"universe": "u1", "estimate": 0.5, "ci_low": 0.1, "ci_high": 0.9, "p": 0.02},
         {"universe": "u2", "estimate": -0.2, "ci_low": -0.5, "ci_high": 0.1, "p": 0.3},
         {"universe": "u3", "estimate": 0.45, "ci_low": 0.05, "ci_high": 0.85, "p": 0.03}]


def test_multiverse_summary_robustness():
    r = ra.multiverse_summary(SPECS)
    assert r["ok"] is True
    assert r["n_universes"] == 3
    st = r["estimate_stats"]
    assert st["min"] == pytest.approx(-0.2) and st["max"] == pytest.approx(0.5)
    assert r["significant_ratio"] == pytest.approx(2 / 3, abs=0.01)
    assert r["sign_consistency"] == pytest.approx(2 / 3, abs=0.01)
    assert r["robustness"] in {"robust", "moderate", "fragile"}
    assert isinstance(r["reasons"], list) and r["reasons"]
    assert ra.multiverse_summary([])["ok"] is False


def test_multiverse_summary_all_significant_same_sign_is_robust():
    specs = [{"universe": f"u{i}", "estimate": 0.4 + i * 0.01, "ci_low": 0.1, "ci_high": 0.8, "p": 0.01}
             for i in range(5)]
    r = ra.multiverse_summary(specs)
    assert r["ok"] is True and r["robustness"] == "robust"


def test_effect_size_power_retro_known_values():
    r = ra.effect_size_power_retro(0.5, 64, "two_sample")
    assert r["ok"] is True
    # d=0.5, n=64/group → 功效约 0.80（经典值）
    assert 0.75 <= r["post_hoc_power"] <= 0.85
    assert r["mde_80"] == pytest.approx(0.5, abs=0.05)
    assert r["n_required_80"] > 0
    assert "事后功效" in r["warning"]
    assert isinstance(r["sensitivity"], dict)


def test_effect_size_power_retro_other_tests_and_edges():
    for t in ("one_sample", "paired", "correlated"):
        kw = {"r": 0.5} if t == "correlated" else {}
        r = ra.effect_size_power_retro(0.4, 30, t, **kw)
        assert r["ok"] is True and 0.0 <= r["post_hoc_power"] <= 1.0
    assert ra.effect_size_power_retro(0.5, 1, "two_sample")["ok"] is False   # n 太小
    assert ra.effect_size_power_retro(0.5, 30, "unknown_test")["ok"] is False
    bad = ra.effect_size_power_retro(0.5, 30, "correlated", r=1.0)
    assert bad["ok"] is False  # r 必须在 (-1,1)
