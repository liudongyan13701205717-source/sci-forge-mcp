"""transfer.py（跨学科方法迁移）测试：6 个公开函数 + 空输入边界。"""

from __future__ import annotations

import pytest

from sciforge.workbench import transfer as tr


def test_known_fields_returns_knowledge_base():
    r = tr.known_fields()
    assert r["ok"] is True
    assert r["n_fields"] >= 30  # 知识库覆盖的领域数（方法条目 45 条）
    assert len(r["fields"]) == r["n_fields"]
    assert all({"field", "family", "has_profile"} <= set(f) for f in r["fields"])
    assert any(f["has_profile"] for f in r["fields"])


def test_method_transfer_recommend_cross_domain():
    r = tr.method_transfer_recommend("社会学", "谣言在社交网络中的扩散", top_k=5)
    assert r["ok"] is True
    assert 0 < len(r["results"]) <= 5
    assert r["n_candidates"] >= 40
    for item in r["results"]:
        assert {"method", "source_field", "mechanism", "similarity", "adaptation_reason"} <= set(item)
        assert 0.0 <= item["similarity"] <= 1.0
    # 真正的跨学科：推荐的源领域不应全是目标领域自身
    assert any(x["source_field"] != "社会学" for x in r["results"])


def test_method_transfer_recommend_english_and_topk_clamp():
    r = tr.method_transfer_recommend("biology", "spread of rumors in social networks", top_k=200)
    assert r["ok"] is True and len(r["results"]) <= 20  # top_k 夹取
    r2 = tr.method_transfer_recommend("sociology", "market competition", top_k=1)
    assert r2["ok"] is True and len(r2["results"]) == 1


def test_method_transfer_recommend_empty_inputs():
    assert tr.method_transfer_recommend("", "problem")["ok"] is False
    assert tr.method_transfer_recommend("physics", "")["ok"] is False


def test_method_lineage_known_and_unknown():
    r = tr.method_lineage("Ising model")
    assert r["ok"] is True
    assert r["method"] and r["origin"] and r["mechanism"]
    assert isinstance(r["migrations"], list)
    assert isinstance(r["fields_involved"], list)
    assert r["borrowed_by"]
    # 未收录的方法：不应抛异常
    r2 = tr.method_lineage("不存在的奇怪方法xyz")
    assert r2["ok"] is False or not r2.get("migrations")
    assert tr.method_lineage("")["ok"] is False


def test_analogy_hypotheses_structure():
    r = tr.analogy_hypotheses("经济学", "market competition", n=3)
    assert r["ok"] is True
    assert 0 < len(r["hypotheses"]) <= 3
    assert "template" in r
    for h in r["hypotheses"]:
        assert {"id", "method", "statement", "expected_observation", "validation"} <= set(h)
        assert h["statement"]
    assert tr.analogy_hypotheses("", "x")["ok"] is False


def test_transfer_fit_score_dimensions_and_bounds():
    r = tr.transfer_fit_score("SIR 传播模型", "社会学", "问卷数据，1000 名用户，时间序列")
    assert r["ok"] is True
    assert {"dimensions", "total"} <= set(r)
    dims = r["dimensions"]
    assert isinstance(dims, dict) and dims
    for k, v in dims.items():
        assert {"score", "reason"} <= set(v), f"{k} 缺 score/reason"
        assert 0.0 <= v["score"] <= 1.0
    assert 0.0 <= r["total"] <= 1.0
    # 未知方法应报错而非崩
    assert tr.transfer_fit_score("不存在的奇怪方法xyz", "社会学")["ok"] is False


def test_cross_field_survey_groups_by_field():
    r = tr.cross_field_survey("Bayes")
    assert r["ok"] is True
    assert r["count"] >= 1
    assert isinstance(r["by_field"], dict) and r["by_field"]
    assert r["n_fields"] >= 1
    assert tr.cross_field_survey("")["ok"] is False


@pytest.mark.parametrize("fn", ["method_transfer_recommend", "analogy_hypotheses", "transfer_fit_score",
                                "cross_field_survey"])
def test_none_inputs_do_not_crash(fn):
    f = getattr(tr, fn)
    try:
        r = f(None, None)
    except TypeError:
        return  # 允许参数必填时抛 TypeError
    assert isinstance(r, dict) and r.get("ok") is False
