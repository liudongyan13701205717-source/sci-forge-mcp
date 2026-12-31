"""T55 评审辅助深化：意见收敛 / 多视角模拟审稿 / 修改计划 / 完整性评分 / 回复对齐。

纯文本与结构分析，零 I/O、不联网、不调 LLM；相似度用标准库 difflib。
与 analysis.py 现有 conflict_check（COI 声明）/ rebuttal_tracker（待办骨架）/
review_score_summary（评分汇总）不重叠。中英双语输入均可处理。
"""

from __future__ import annotations

import difflib
import re
from collections import Counter
from typing import Any

# ---------- 共享常量与工具 ----------

SEVERITY_WEIGHT = {"critical": 4, "major": 3, "moderate": 2, "minor": 1}

_SEV_PATTERNS = (
    ("critical", r"critical|fatal|致命|重大|严重问题"),
    ("major", r"major|主要|重要|核心|严重"),
    ("moderate", r"moderate|medium|中等|一般"),
    ("minor", r"minor|typo|grammatical|次要|小修|文字|拼写|语法|笔误"),
)

_STOP_EN = {
    "the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "with", "is", "are",
    "was", "were", "be", "been", "this", "that", "these", "those", "it", "its", "as", "at",
    "by", "from", "not", "but", "has", "have", "had", "do", "does", "which", "there",
    "their", "they", "we", "our", "you", "your", "if", "than", "then", "so", "such",
    "can", "could", "should", "would", "may", "might", "will", "more", "most", "very",
    "also", "only", "into", "about", "over", "some", "any", "each", "all",
    "paper", "authors", "author", "section", "page", "results", "reviewer", "please",
}


def _norm_severity(raw: Any) -> str:
    """严重度字符串归一化为 critical/major/moderate/minor；无法识别返回空串。"""
    s = str(raw or "").strip().lower()
    if not s:
        return ""
    for key, pat in _SEV_PATTERNS:
        if re.search(pat, s):
            return key
    return ""


def _sev_weight(sev: str) -> int:
    """严重度 → 权重；未知/空按 moderate 计。"""
    return SEVERITY_WEIGHT.get(sev, SEVERITY_WEIGHT["moderate"])


def _norm_text(s: Any) -> str:
    """小写 + 合并空白，供相似度比较。"""
    return re.sub(r"\s+", " ", str(s or "")).strip().lower()


def _tokens(s: str) -> list[str]:
    """简易分词：英文小写词（去停用词）+ 中文 2-gram，去重保持顺序。"""
    out: list[str] = []
    for w in re.findall(r"[a-z0-9]{2,}", s.lower()):
        if w not in _STOP_EN and w not in out:
            out.append(w)
    for run in re.findall(r"[\u4e00-\u9fff]+", s):
        if len(run) == 1:
            continue
        for i in range(len(run) - 1):
            if run[i:i + 2] not in out:
                out.append(run[i:i + 2])
    return out


def _parse_reviews(reviews: Any) -> list[tuple[str, list[dict[str, Any]]]]:
    """reviews 入参 → [(审稿人名, [issue 字典])]，过滤空文本并连续编号。

    issue 字典键：id（如 R1.2）/ text / severity（归一化）/ raw_severity / section / category。
    """
    parsed: list[tuple[str, list[dict[str, Any]]]] = []
    if not isinstance(reviews, list):
        return parsed
    for i, rev in enumerate(reviews, 1):
        if not isinstance(rev, dict):
            continue
        name = str(rev.get("reviewer") or f"R{i}").strip() or f"R{i}"
        issues_raw = rev.get("issues") or []
        if not isinstance(issues_raw, list):
            continue
        issues: list[dict[str, Any]] = []
        for it in issues_raw:
            if isinstance(it, dict):
                text = str(it.get("text") or "").strip()
                raw_sev = str(it.get("severity") or "")
                section = str(it.get("section") or "").strip()
                category = str(it.get("category") or "").strip()
            else:
                text = str(it or "").strip()
                raw_sev, section, category = "", "", ""
            if not text:
                continue
            issues.append({"text": text, "severity": _norm_severity(raw_sev),
                           "raw_severity": raw_sev, "section": section,
                           "category": category, "id": f"{name}.{len(issues) + 1}"})
        if issues:
            parsed.append((name, issues))
    return parsed


def _flat_issues(parsed: list[tuple[str, list[dict[str, Any]]]]) -> list[dict[str, Any]]:
    """拍平 issue 并标注 reviewer 与全局序号 gidx。"""
    flat: list[dict[str, Any]] = []
    for name, issues in parsed:
        for it in issues:
            flat.append({**it, "reviewer": name, "gidx": len(flat)})
    return flat


def _similarity(a_text: str, b_text: str, a_toks: set[str], b_toks: set[str]) -> float:
    """两条 issue 的相似度 = max(1.1 × 词重叠系数, 0.5 × difflib 字符 ratio + 0.5 × 词重叠系数)，上限 1。

    词重叠系数 overlap = |交集| / min(|A|, |B|)：短句改写（如「缺少消融实验」vs「补充消融实验分析」）
    的 Jaccard 会被各自独有词稀释，而 overlap 只看较短一方被覆盖多少，更适合审稿意见这类短文本。
    中文 2-gram 切分会把「消融实验」拆成 3 个 gram，真正同主题的短句 overlap 常恰好落在 0.5，
    故乘 1.1 让其越过默认阈值；不相关短句共享词极少（overlap ≤ 0.2），不受影响。
    取 max 让英文长句由字符 ratio 兜底。
    """
    r = difflib.SequenceMatcher(None, _norm_text(a_text), _norm_text(b_text)).ratio()
    smaller = min(len(a_toks), len(b_toks))
    ov = len(a_toks & b_toks) / smaller if smaller else 0.0
    return min(1.0, max(1.1 * ov, 0.5 * r + 0.5 * ov))


def _cluster(flat: list[dict[str, Any]], threshold: float) -> list[list[int]]:
    """单链聚类：按出现顺序，把每条 issue 分到「簇内最大相似度 > threshold」的最相似簇。

    返回每个簇的成员全局序号（gidx）列表；没有任何簇超过阈值时新开一簇。
    """
    groups: list[list[int]] = []
    toks = [set(_tokens(x["text"])) for x in flat]
    for gi, it in enumerate(flat):
        best_ci, best_s = -1, 0.0
        for ci, group in enumerate(groups):
            for mj in group:
                s = _similarity(it["text"], flat[mj]["text"], toks[gi], toks[mj])
                if s > best_s:
                    best_s, best_ci = s, ci
        if best_ci >= 0 and best_s > threshold:
            groups[best_ci].append(gi)
        else:
            groups.append([gi])
    return groups


def _cluster_severity(members: list[dict[str, Any]]) -> str:
    """簇内最高严重度（归一化名）；全部未知时返回空串。"""
    sevs = [m["severity"] for m in members if m["severity"]]
    return max(sevs, key=_sev_weight) if sevs else ""


# ---------- 1. 跨审稿人意见收敛分析 ----------

def reviewer_convergence(reviews: list, threshold: float = 0.5) -> dict[str, Any]:
    """跨审稿人意见收敛分析：相似 issue 聚类 → 共识 / 独有 + 收敛度量化。

    Args:
        reviews: [{reviewer: str, issues: [{text, severity, section, category}]}]；severity 缺省按 moderate。
        threshold: 相似度阈值（0-1），> threshold 视为同一问题，默认 0.5。

    Returns:
        dict：{
            ok, n_reviewers, n_issues, threshold,
            consensus: [{topic, n_reviewers, reviewers, severity, cluster_id,
                         members: [{reviewer, id, text}]}],   # ≥2 位审稿人，按人数降序
            unique: [{reviewer, id, text, severity, cluster_id}],
            contribution: {审稿人: 共识贡献率 0-1},          # 该审稿人 issue 落入共识簇的比例
            convergence: 共识问题数 / 总簇数（0-1）,
            issue_convergence: 共识 issue 数 / 总 issue 数（0-1）,
            cluster_sizes: [int], n_clusters: int
        }；reviews 为空或无有效 issue → ok=False。
    """
    parsed = _parse_reviews(reviews)
    if not parsed:
        return {"ok": False, "error": "reviews 为空或无有效 issue"}
    threshold = max(0.0, min(1.0, float(threshold)))
    flat = _flat_issues(parsed)
    groups = _cluster(flat, threshold)
    consensus: list[dict[str, Any]] = []
    unique: list[dict[str, Any]] = []
    consens_issue_count: Counter = Counter()
    per_reviewer_total: Counter = Counter(x["reviewer"] for x in flat)
    for ci, group in enumerate(groups):
        members = [flat[g] for g in group]
        revs = sorted({m["reviewer"] for m in members})
        if len(revs) >= 2:
            consensus.append({"cluster_id": ci, "topic": members[0]["text"][:120],
                              "n_reviewers": len(revs), "reviewers": revs,
                              "severity": _cluster_severity(members),
                              "members": [{"reviewer": m["reviewer"], "id": m["id"],
                                           "text": m["text"][:200]} for m in members]})
            for m in members:
                if m["reviewer"] in revs:
                    consens_issue_count[m["reviewer"]] += 1
        else:
            m = members[0]
            unique.append({"cluster_id": ci, "reviewer": m["reviewer"], "id": m["id"],
                           "text": m["text"][:200], "severity": m["severity"]})
    consensus.sort(key=lambda c: (-c["n_reviewers"], -_sev_weight(c["severity"])))
    contribution = {r: round(consens_issue_count[r] / per_reviewer_total[r], 2)
                    for r in sorted(per_reviewer_total)}
    n_cons = len(consensus)
    n_clusters = len(groups)
    n_issues = len(flat)
    n_cons_issues = sum(len(c["members"]) for c in consensus)
    return {"ok": True, "n_reviewers": len(parsed), "n_issues": n_issues, "threshold": threshold,
            "consensus": consensus, "unique": unique, "contribution": contribution,
            "convergence": round(n_cons / n_clusters, 2) if n_clusters else 0.0,
            "issue_convergence": round(n_cons_issues / n_issues, 2) if n_issues else 0.0,
            "cluster_sizes": [len(g) for g in groups], "n_clusters": n_clusters}


# ---------- 2. 多视角模拟审稿 ----------

_PERSONAS: dict[str, dict[str, Any]] = {
    "methodologist": {
        "label": "方法学家",
        "focus": "设计描述完整性",
        "items": [
            ("control_group", "是否交代对照/比较基线",
             r"control|baseline|compared (?:with|to|against)|对照|基线|相比"),
            ("randomization", "是否交代随机化", r"random|随机"),
            ("blinding", "是否交代盲法", r"blind|盲法|盲评"),
            ("replication", "是否交代重复/多种子", r"replicat|repeat|seed|runs|重复|复现|随机种子"),
            ("sample_size", "是否交代样本量", r"n\s*=\s*\d+|sample size|样本量|参与者|被试"),
            ("procedure", "是否有可复现的流程步骤", r"step|procedure|pipeline|protocol|流程|步骤|实验设置"),
        ],
    },
    "statistician": {
        "label": "统计学家",
        "focus": "检验报告完整性",
        "items": [
            ("test_statistic", "是否报告检验统计量",
             r"\b[tzFχ²]\s*(?:\([^)]{0,12}\))?\s*[=<>]\s*-?\d|\bchi-square|卡方|统计量"),
            ("df", "是否报告自由度", r"\bdf\s*=|\bd\.f\.\s*\d|自由度"),
            ("ci", "是否报告置信区间", r"\bCI\b|95\s*%\s*(?:CI|confidence)|confidence interval|置信区间|可信区间"),
            ("p_value", "是否报告 p 值", r"\bp\s*[<=]\s*0?\.\d|\bp\s*=\s*0?\.\d|p\s*值|p-value"),
            ("effect_size", "是否报告效应量", r"cohen|hedge|effect size|η²|η2|效应量|克莱姆"),
            ("n_per_analysis", "每个分析是否都报了 n", r"\(\s*n\s*=\s*\d+|\bn\s*=\s*\d+|样本量"),
            ("multiple_testing", "多重比较是否校正", r"bonferroni|holm|\bFDR\b|multiple compar|多重比较|校正"),
        ],
    },
    "domain_expert": {
        "label": "领域专家",
        "focus": "文献定位与 benchmark 比较",
        "items": [
            ("citation_count", "是否有足量引用（≥10 处）", None),
            ("recent_refs", "是否有近 3 年文献年份", None),
            ("benchmark_comparison", "是否与已知 benchmark/基线比较",
             r"benchmark|state-of-the-art|\bSOTA\b|baseline|比较|对比|优于|imagenet|coco|glue|squad"),
            ("related_work", "是否有相关工作/文献综述段",
             r"related work|literature|prior work|previous|相关工作|文献综述|研究现状"),
            ("limitations", "是否讨论局限", r"limitation|局限|不足|threats to validity"),
            ("novelty_claim", "是否有明确贡献/新颖性陈述",
             r"we (?:propose|introduce|present)|贡献|提出|novel|首次"),
        ],
    },
}

_CURRENT_YEAR = 2026


def _evidence(text: str, pattern: str) -> str:
    """返回首个匹配片段（上下文 ±40 字符），无匹配返回空串。"""
    m = re.search(pattern, text, re.IGNORECASE)
    if not m:
        return ""
    s, e = max(0, m.start() - 40), min(len(text), m.end() + 40)
    return re.sub(r"\s+", " ", text[s:e]).strip()


def _count_citations(text: str) -> int:
    """粗数引用：方括号编号 [1] / [1,2] / [3-5] / [1]-[12] 与 (Author et al., 2024) 两种形态；范围展开计数。"""
    n = 0
    for b in re.findall(r"\[(\d+(?:\s*[,，–-]\s*\d+)*)\]", text):
        for part in re.split(r"[,，]", b):
            m = re.match(r"\s*(\d+)\s*[–-]\s*(\d+)\s*$", part)
            n += max(0, int(m.group(2)) - int(m.group(1)) + 1) if m else 1
    # [1]-[12] 形态：两个相邻方括号用连字符连接 → 按范围展开（替换掉上面已计的 2）
    for a, b in re.findall(r"\[(\d+)\]\s*[–-]\s*\[(\d+)\]", text):
        n += max(0, int(b) - int(a) - 1)
    n += len(re.findall(r"\([A-Z][^()]{0,80}?(?:19|20)\d{2}[a-z]?[^()]{0,20}?\)", text))
    return n


def _persona_scan(persona: str, text: str) -> list[dict[str, Any]]:
    """对 text 执行单个 persona 的检查清单，返回 [{item, label, found, evidence}]。"""
    items: list[dict[str, Any]] = []
    for key, label, pattern in _PERSONAS[persona]["items"]:
        if key == "citation_count":
            n = _count_citations(text)
            items.append({"item": key, "label": label, "found": n >= 10,
                          "evidence": f"检测到 {n} 处引用（阈值 10）"})
        elif key == "recent_refs":
            years = [int(y) for y in re.findall(r"\b(?:19|20)\d{2}\b", text)]
            recent = sorted({y for y in years if 0 <= _CURRENT_YEAR - y <= 3})
            items.append({"item": key, "label": label, "found": bool(recent),
                          "evidence": (f"近 3 年年份：{', '.join(map(str, recent))}" if recent
                                       else f"未检出近 3 年年份（共 {len(years)} 个年份）")})
        else:
            assert pattern is not None
            ev = _evidence(text, pattern)
            items.append({"item": key, "label": label, "found": bool(ev), "evidence": ev})
    return items


def reviewer_persona_review(text: str, section_focus: str = "") -> dict[str, Any]:
    """多视角模拟审稿（模板法，非 LLM）：三个 persona 的检查清单 + 对 text 的扫描结果。

    Args:
        text: 论文/章节正文（中英均可）。
        section_focus: 可选，标注关注章节（如 "methods" / "方法"）；扫描仍为全文，
            仅写入返回并在 notes 提示章节归属需人工核对。

    Returns:
        dict：{
            ok, text_chars, section_focus, current_year,
            personas: {方法学家/统计学家/领域专家: {key, focus, checklist: [{item, label, found, evidence}],
                        coverage: 0-1, severity: none/minor/moderate/major/critical, reasons: [str]}},
            overall_severity: 三视角最高严重度,
            missing: {persona 标签: [未命中 item 标签]}, notes: [str]
        }；text 为空 → ok=False。

    严重度规则（按 coverage）：≥0.85 none；≥0.65 minor；≥0.45 moderate；≥0.25 major；否则 critical。
    """
    text = str(text or "")
    if not text.strip():
        return {"ok": False, "error": "text 为空"}
    section_focus = str(section_focus or "").strip()
    rank = {"none": 0, "minor": 1, "moderate": 2, "major": 3, "critical": 4}
    personas: dict[str, Any] = {}
    missing: dict[str, list[str]] = {}
    notes: list[str] = []
    for key, cfg in _PERSONAS.items():
        checklist = _persona_scan(key, text)
        n_found = sum(1 for c in checklist if c["found"])
        cov = n_found / len(checklist)
        if cov >= 0.85:
            sev = "none"
        elif cov >= 0.65:
            sev = "minor"
        elif cov >= 0.45:
            sev = "moderate"
        elif cov >= 0.25:
            sev = "major"
        else:
            sev = "critical"
        reasons = [f"检查项覆盖 {n_found}/{len(checklist)}（{cfg['focus']}）"]
        reasons += [f"{c['label']}：未检出" for c in checklist if not c["found"]]
        personas[cfg["label"]] = {"key": key, "focus": cfg["focus"], "checklist": checklist,
                                  "coverage": round(cov, 2), "severity": sev, "reasons": reasons}
        missing[cfg["label"]] = [c["label"] for c in checklist if not c["found"]]
    if section_focus:
        notes.append(f"已标注关注章节「{section_focus}」；检查为全文扫描，章节归属需人工核对。")
    overall = max((p["severity"] for p in personas.values()), key=lambda s: rank[s])
    return {"ok": True, "text_chars": len(text), "section_focus": section_focus,
            "current_year": _CURRENT_YEAR, "personas": personas, "overall_severity": overall,
            "missing": missing, "notes": notes}


# ---------- 3. 审稿意见 → 修改计划 ----------

_ACTION_HOURS = {
    "clarify_in_text": 1.0,
    "add_analysis": 4.0,
    "rerun_experiment": 8.0,
    "new_experiment": 16.0,
    "polite_decline_with_reason": 1.5,
}
# (动作, 文本正则, 限定严重度集合（空=不限）, 依据说明)，按顺序首次命中
_ACTION_RULES: list[tuple[str, str, str, str]] = [
    ("new_experiment", r"experiment|实验|ablation|消融|dataset|数据集|new data", "critical|major",
     "要求新增实验/数据且严重度高"),
    ("rerun_experiment", r"rerun|re-run|replicat|reproduce|复现|重跑|重复实验|seed|种子", "",
     "要求重跑/复现/换种子"),
    ("polite_decline_with_reason", r"out of scope|beyond the scope|not the focus|超出范围|不在范围|超出本文", "",
     "明显超出研究范围"),
    ("add_analysis", r"analysis|analy[sz]e|statistic|ablation|post-?hoc|分析|统计|消融|检验", "",
     "要求补充分析/统计检验"),
    ("clarify_in_text", r"clarif|explain|justif|motivat|rewrite|reword|ambiguous|unclear|"
                        r"说明|解释|澄清|阐述|改写|表述|不清楚", "",
     "可通过文字澄清/解释解决"),
]
_FALLBACK_SEVERITY = {
    "critical": ("add_analysis", "严重度高且未匹配关键词，默认补充分析"),
    "major": ("add_analysis", "严重度高且未匹配关键词，默认补充分析"),
}

_REBUTTAL_SKELETON = {
    "clarify_in_text": "We thank the reviewer for pointing this out; we have clarified the description in the revised text.",
    "add_analysis": "We thank the reviewer for this suggestion; we have added the requested analysis and report it in the revised manuscript.",
    "rerun_experiment": "We thank the reviewer for raising this concern; we have rerun the experiment and updated the results accordingly.",
    "new_experiment": "We thank the reviewer for this suggestion; we have conducted the additional experiment and report the findings in the revised manuscript.",
    "polite_decline_with_reason": "We thank the reviewer for this suggestion; we respectfully explain below why it falls outside the scope of this work.",
}


def _pick_action(text: str, severity: str) -> tuple[str, str]:
    """根据 issue 文本与严重度选择动作类型，返回 (动作, 依据)。"""
    low = _norm_text(text)
    for action, pattern, sevs, reason in _ACTION_RULES:
        if sevs and severity not in sevs.split("|"):
            continue
        if re.search(pattern, low):
            return action, reason
    if severity in _FALLBACK_SEVERITY:
        return _FALLBACK_SEVERITY[severity]
    return "clarify_in_text", "未匹配关键词，默认文字澄清"


def _priority(sev: str, n_reviewers: int) -> float:
    """优先级 = 严重度权重 × (1 + 0.5 × (共识人数 - 1))。"""
    return round(_sev_weight(sev) * (1 + 0.5 * (n_reviewers - 1)), 2)


def response_plan_generator(reviews: list, constraints: dict | None = None) -> dict[str, Any]:
    """审稿意见 → 修改计划：按（严重度 × 共识人数）排优先级，分配动作与工时，在预算内排序。

    Args:
        reviews: 同 reviewer_convergence（[{reviewer, issues: [...]}]）。
        constraints: {time_budget_hours: float, can_rerun_experiments: bool, max_new_analyses: int}；
            缺省 time_budget_hours=40、can_rerun_experiments=True、max_new_analyses=5。

    Returns:
        dict：{
            ok, n_items, constraints: {实际生效值}, total_hours, used_hours, remaining_hours,
            plan: [{rank, cluster_id, id, reviewer, reviewers, text, severity, n_reviewers,
                    priority, action, hours, reason, status: scheduled|deferred,
                    defer_reason?, rebuttal_skeleton}],
            deferred: [plan 中 status=deferred 的条目],
            action_counts: {动作: 已排入条数}, budget_note: str
        }；reviews 为空 → ok=False。

    工时表（小时）：clarify 1 / add_analysis 4 / rerun 8 / new_experiment 16 / decline 1.5。
    规则：can_rerun_experiments=False 时 rerun/new_experiment 改为 polite_decline_with_reason；
    累计工时超预算或 add_analysis 条数超过 max_new_analyses 的条目标 deferred。
    """
    parsed = _parse_reviews(reviews)
    if not parsed:
        return {"ok": False, "error": "reviews 为空或无有效 issue"}
    constraints = constraints if isinstance(constraints, dict) else {}
    try:
        budget = float(constraints.get("time_budget_hours", 40))
    except (TypeError, ValueError):
        budget = 40.0
    budget = max(0.0, budget)
    can_rerun = constraints.get("can_rerun_experiments", True)
    can_rerun = True if can_rerun is None else bool(can_rerun)
    try:
        max_new = int(constraints.get("max_new_analyses", 5))
    except (TypeError, ValueError):
        max_new = 5
    max_new = max(0, max_new)

    flat = _flat_issues(parsed)
    groups = _cluster(flat, 0.5)
    items: list[dict[str, Any]] = []
    for ci, group in enumerate(groups):
        members = [flat[g] for g in group]
        revs = sorted({m["reviewer"] for m in members})
        sev = _cluster_severity(members)
        action, reason = _pick_action(" ".join(m["text"] for m in members), sev)
        if action in ("rerun_experiment", "new_experiment") and not can_rerun:
            reason = f"{reason}；约束 can_rerun_experiments=False → 改为礼貌拒绝并说明理由"
            action = "polite_decline_with_reason"
        items.append({"cluster_id": ci, "id": members[0]["id"], "reviewers": revs,
                      "reviewer": ", ".join(revs), "text": members[0]["text"][:200],
                      "severity": sev, "n_reviewers": len(revs),
                      "priority": _priority(sev, len(revs)), "action": action,
                      "hours": _ACTION_HOURS[action], "reason": reason,
                      "rebuttal_skeleton": _REBUTTAL_SKELETON[action], "status": "scheduled"})
    items.sort(key=lambda x: (-x["priority"], x["cluster_id"]))

    used = 0.0
    n_added = 0
    for rank, it in enumerate(items, 1):
        it["rank"] = rank
        over_budget = used + it["hours"] > budget + 1e-9
        over_analyses = it["action"] == "add_analysis" and n_added >= max_new
        if over_budget or over_analyses:
            it["status"] = "deferred"
            parts = []
            if over_budget:
                parts.append("超出时间预算")
            if over_analyses:
                parts.append(f"超过 max_new_analyses={max_new}")
            it["defer_reason"] = "且".join(parts)
            continue
        used += it["hours"]
        if it["action"] == "add_analysis":
            n_added += 1
    scheduled = [x for x in items if x["status"] == "scheduled"]
    deferred = [x for x in items if x["status"] == "deferred"]
    action_counts = Counter(x["action"] for x in scheduled)
    note = (f"预算 {budget:g}h：已排 {used:g}h / {len(scheduled)} 条；"
            f"延后 {len(deferred)} 条（合计 {sum(x['hours'] for x in deferred):g}h）")
    return {"ok": True, "n_items": len(items),
            "constraints": {"time_budget_hours": budget, "can_rerun_experiments": can_rerun,
                            "max_new_analyses": max_new},
            "total_hours": round(sum(x["hours"] for x in items), 1),
            "used_hours": round(used, 1), "remaining_hours": round(budget - used, 1),
            "plan": items, "deferred": deferred,
            "action_counts": dict(action_counts), "budget_note": note}


# ---------- 4. 单份审稿意见完整性评分 ----------

_REC_POSITIVE = re.compile(r"\b(?:weak\s+)?accept(?:ance)?\b|接收|录用|直接接受", re.I)
_REC_NEGATIVE = re.compile(r"reject|major revision|minor revision|拒稿|大修|小修|拒绝", re.I)
_LOC_PATTERN = re.compile(
    r"\b(?:section|sec\.|page|p\.|line|l\.|figure|fig\.|table|eq\.|equation)\s*\d+(?:\.\d+)*"
    r"|第\s*[\d.一二三四五六七八九十]+\s*(?:节|页|行|段|章)|图\s*\d+|表\s*\d+|式\s*\(\d+\)", re.I)
_ACTIONABLE_PATTERN = re.compile(
    r"\b(?:should|consider|suggest|recommend|need(?:s)? to|must|please|require)\b"
    r"|需|建议|应|宜|请|考虑|要求|补充", re.I)
_MAJOR_PATTERN = re.compile(r"\bmajor\b|主要问题|重大", re.I)


def _as_text_list(v: Any) -> list[str]:
    """字段值 → 非空字符串列表（str 按行/分号切，list 逐项，dict 取 text/comment）。"""
    if v is None:
        return []
    if isinstance(v, str):
        return [x.strip() for x in re.split(r"[\n;]+|(?=\d+[.)]\s)", v) if x.strip()]
    if isinstance(v, list):
        out: list[str] = []
        for x in v:
            if isinstance(x, dict):
                s = str(x.get("text") or x.get("comment") or x.get("issue") or "").strip()
            else:
                s = str(x or "").strip()
            if s:
                out.append(s)
        return out
    if isinstance(v, dict):
        s = str(v.get("text") or v.get("comment") or "").strip()
        return [s] if s else []
    s = str(v).strip()
    return [s] if s else []


def review_completeness_score(review: dict) -> dict[str, Any]:
    """单份审稿意见完整性评分：结构完整性 / 可操作性 / 具体性 / 与推荐的连贯性 → 0-1 分。

    Args:
        review: {summary, strengths, weaknesses, comments_to_author, minor_issues,
                 recommendation, confidence}；各字段可为 str / list[str] / list[{text}]。

    Returns:
        dict：{
            ok, score: 0-1, level: high/medium/low,
            structure: {present: [有内容的字段], missing: [空字段], score: 0-1},
            actionability: {score: 0-1, actionable: [命中条目], not_actionable: [未命中条目]},
            specificity: {score: 0-1, located: [含定位的条目], unlocated: [无定位的条目],
                          n_references: 定位提及次数},
            coherence: {score: 0-1, n_major: int, n_weaknesses: int, recommendation: str,
                        contradictions: [str]},
            reasons: [str], weights: {维度: 权重}
        }；review 为空/None/非 dict → ok=False。

    权重：结构 0.3 / 可操作性 0.3 / 具体性 0.2 / 连贯性 0.2。
    推荐分类：正面 = accept / weak accept / 接收 / 录用（minor revision 不算正面，仍需修改）；
    负面 = reject / major revision / minor revision / 拒稿 / 大修 / 小修。
    连贯性矛盾示例：major 数 ≥4 却推荐 accept（−0.5），major 数 ≥1 且推荐 accept（−0.25），
    推荐负面（reject/revision）却无 weakness（−0.5），正面推荐但无 strengths（−0.1）。
    """
    if not isinstance(review, dict) or not review:
        return {"ok": False, "error": "review 为空或类型错误"}
    fields = ("summary", "strengths", "weaknesses", "comments_to_author", "minor_issues",
              "recommendation", "confidence")
    texts = {f: _as_text_list(review.get(f)) for f in fields}
    present = [f for f in fields if texts[f]]
    missing = [f for f in fields if not texts[f]]
    structure_score = round(len(present) / len(fields), 2)

    weak = texts["weaknesses"] + texts["comments_to_author"]
    actionable = [w for w in weak if _ACTIONABLE_PATTERN.search(w)]
    not_actionable = [w for w in weak if not _ACTIONABLE_PATTERN.search(w)]
    action_score = round(len(actionable) / len(weak), 2) if weak else 0.0

    all_items = weak + texts["minor_issues"]
    located = [w for w in all_items if _LOC_PATTERN.search(w)]
    unlocated = [w for w in all_items if not _LOC_PATTERN.search(w)]
    n_refs = sum(len(_LOC_PATTERN.findall(w)) for w in all_items)
    spec_score = round(len(located) / len(all_items), 2) if all_items else 0.0

    rec = str(review.get("recommendation") or "").strip()
    rec_l = rec.lower()
    sev_list = [_norm_severity(w) for w in weak]
    n_major = sum(1 for w, s in zip(weak, sev_list)
                  if _MAJOR_PATTERN.search(w) or s in ("major", "critical"))
    pos = bool(_REC_POSITIVE.search(rec_l)) and not _REC_NEGATIVE.search(rec_l)
    neg = bool(_REC_NEGATIVE.search(rec_l))
    contradictions: list[str] = []
    coh = 1.0
    if pos and n_major >= 4:
        coh -= 0.5
        contradictions.append(f"{n_major} 条 major/critical 却推荐「{rec}」")
    elif pos and n_major >= 1:
        coh -= 0.25
        contradictions.append(f"{n_major} 条 major/critical 却推荐「{rec}」")
    if neg and not weak:
        coh -= 0.5
        contradictions.append(f"推荐「{rec}」但未列出任何 weakness/comments")
    if pos and not texts["strengths"]:
        coh -= 0.1
        contradictions.append("正面推荐但未列出 strengths")
    coh = round(max(0.0, coh), 2)

    weights = {"structure": 0.3, "actionability": 0.3, "specificity": 0.2, "coherence": 0.2}
    score = round(structure_score * 0.3 + action_score * 0.3 + spec_score * 0.2 + coh * 0.2, 2)
    level = "high" if score >= 0.75 else "medium" if score >= 0.5 else "low"
    reasons = [
        f"结构：{len(present)}/{len(fields)} 个字段有内容（缺：{', '.join(missing) or '无'}）",
        (f"可操作性：{len(actionable)}/{len(weak)} 条 weakness/comments 含修改建议关键词"
         if weak else "可操作性：无 weakness/comments 可评（记 0）"),
        (f"具体性：{len(located)}/{len(all_items)} 条定位到节/页/行/图（定位提及 {n_refs} 次）"
         if all_items else "具体性：无条目可评（记 0）"),
        f"连贯性：major/critical {n_major} 条，推荐「{rec or '未填'}」，矛盾 {len(contradictions)} 项",
    ]
    return {"ok": True, "score": score, "level": level,
            "structure": {"present": present, "missing": missing, "score": structure_score},
            "actionability": {"score": action_score, "actionable": actionable,
                              "not_actionable": not_actionable},
            "specificity": {"score": spec_score, "located": located, "unlocated": unlocated,
                            "n_references": n_refs},
            "coherence": {"score": coh, "n_major": n_major, "n_weaknesses": len(weak),
                          "recommendation": rec, "contradictions": contradictions},
            "reasons": reasons, "weights": weights}


# ---------- 5. 回复信对齐检查 ----------

_ID_PATTERNS = [
    re.compile(r"\bR\s*(\d+)\s*[.\-–/]\s*(\d+)\b"),                                   # R1.3 / R1-3 / R1/3
    re.compile(r"\bReviewer\s*#?\s*(\d+)\s*,?\s*(?:comment|point|issue|concern)\s*#?\s*(\d+)", re.I),
    re.compile(r"审稿人\s*(\d+)\s*[，,、]?\s*(?:意见|问题|评论|comment)\s*(\d+)"),
]
_TAG_SPLIT = re.compile(r"\bR\s*\d+\s*[.\-–/]\s*\d+\b|\bReviewer\s*#?\s*\d+\b|审稿人\s*\d+", re.I)
_CHANGE_PATTERN = re.compile(
    r"\b(?:we\s+(?:have|'ve|has)|added|rewrote|rewritten|revised|modified|updated|clarified|"
    r"changed|included|incorporated|expanded|removed|corrected|new\s+(?:text|paragraph|section|figure|table|analysis))\b"
    r"|已(?:经)?(?:修改|添加|补充|重写|改写|修订|更新|澄清|删除|更正|加入|增加|新增)|我们(?:已|已经|修改|补充|添加|重写)",
    re.I)
_POINTER_PATTERN = re.compile(
    r"\b(?:section|sec\.|page|p\.|line|l\.|lines|paragraph|para\.|figure|fig\.|table|eq\.|equation|"
    r"appendix|supplementary)\s*\S{0,12}\d"
    r"|第\s*[\d.一二三四五六七八九十]+\s*(?:节|页|行|段|章)|图\s*\d+|表\s*\d+|附录|补充材料", re.I)


def _find_id_tags(text: str) -> list[tuple[int, int, int]]:
    """提取回复信中的编号标签 → [(reviewer 序号, comment 序号, 位置)]，按位置排序。"""
    tags: list[tuple[int, int, int]] = []
    for pat in _ID_PATTERNS:
        for m in pat.finditer(text):
            tags.append((int(m.group(1)), int(m.group(2)), m.start()))
    tags.sort(key=lambda t: t[2])
    return tags


def _reviewer_index(reviewer: str) -> int:
    """从审稿人名推断序号（R1 / Reviewer 1 / 审稿人1 → 1）；无数字返回 -1。"""
    m = re.search(r"\d+", reviewer)
    return int(m.group()) if m else -1


def _block_bounds(text: str) -> list[tuple[int, int]]:
    """按编号标签把回复信切成块，返回 [(起点, 终点)]；无标签时整封为一块。"""
    starts = [m.start() for m in _TAG_SPLIT.finditer(text)]
    if not starts:
        return [(0, len(text))]
    bounds = [(s, e) for s, e in zip(starts, starts[1:] + [len(text)])]
    return bounds


def _keyword_hit_ratio(issue_text: str, block: str) -> float:
    """issue 的英文词/中文 2-gram 在 block 中出现的比例。"""
    toks = set(_tokens(issue_text))
    if not toks:
        return 0.0
    return len(toks & set(_tokens(block))) / len(toks)


def rebuttal_alignment_map(reviews: list, response_text: str) -> dict[str, Any]:
    """回复信对齐检查：每条审稿 issue 是否被回应 / 是否说明改动 / 是否指向位置。

    Args:
        reviews: 同 reviewer_convergence（[{reviewer, issues: [...]}]）。
        response_text: 回复信全文（中英均可）。

    Returns:
        dict：{
            ok, n_issues, n_addressed, coverage: 0-1,
            map: [{id, reviewer, text, severity, status: addressed|keyword_only|unaddressed,
                   has_change_verb, has_pointer, flags: [str], block_chars}],
            unaddressed: [id], no_change_verb: [id], no_pointer: [id],
            issues: [人类可读的问题描述], tags_found: [如 "R1.3"]
        }；reviews 无有效 issue 或 response_text 为空 → ok=False。

    判定：status=addressed 需回复信中找到该 issue 编号（R1.3 / Reviewer 1, comment 3 / 审稿人1 意见3）；
    找不到编号但关键词命中率 ≥0.3（KEYWORD_THRESHOLD）→ keyword_only；否则 unaddressed。
    has_change_verb：回应片段含「we have/added/rewritten/已…」类词；has_pointer：含 section/page/line/第 N 节 等。
    flags：未回应 / 仅关键词命中，未按编号回应 / 回应但未说明具体改动 / 承诺改动但未指向位置。
    """
    parsed = _parse_reviews(reviews)
    if not parsed:
        return {"ok": False, "error": "reviews 为空或无有效 issue"}
    response_text = str(response_text or "")
    if not response_text.strip():
        return {"ok": False, "error": "response_text 为空"}
    keyword_threshold = 0.3
    tags = _find_id_tags(response_text)
    tag_index: dict[tuple[int, int], int] = {}
    for r, c, pos in tags:
        tag_index.setdefault((r, c), pos)
    bounds = _block_bounds(response_text)
    blocks = [response_text[s:e] for s, e in bounds]
    rows: list[dict[str, Any]] = []
    issues: list[str] = []
    for name, rev_issues in parsed:
        ridx = _reviewer_index(name)
        for k, it in enumerate(rev_issues, 1):
            pos = tag_index.get((ridx, k)) if ridx > 0 else None
            block = ""
            if pos is not None:
                status = "addressed"
                block = next(response_text[s:e] for s, e in bounds if s <= pos < e)
            else:
                ratios = [(_keyword_hit_ratio(it["text"], b), b) for b in blocks]
                best_ratio, best_block = max(ratios, key=lambda x: x[0])
                if best_ratio >= keyword_threshold:
                    status = "keyword_only"
                    block = best_block
                else:
                    status = "unaddressed"
            has_change = bool(_CHANGE_PATTERN.search(block))
            has_pointer = bool(_POINTER_PATTERN.search(block))
            flags: list[str] = []
            if status == "unaddressed":
                flags.append("未回应")
            elif status == "keyword_only":
                flags.append("仅关键词命中，未按编号回应")
            if status != "unaddressed" and not has_change:
                flags.append("回应但未说明具体改动")
            if status != "unaddressed" and has_change and not has_pointer:
                flags.append("承诺改动但未指向位置")
            if flags:
                issues.append(f"{it['id']}（{name}）：{'；'.join(flags)}")
            rows.append({"id": it["id"], "reviewer": name, "text": it["text"][:200],
                         "severity": it["severity"], "status": status,
                         "has_change_verb": has_change, "has_pointer": has_pointer,
                         "flags": flags, "block_chars": len(block)})
    n = len(rows)
    addressed = sum(1 for r in rows if r["status"] == "addressed")
    return {"ok": True, "n_issues": n, "n_addressed": addressed,
            "coverage": round(addressed / n, 2) if n else 0.0,
            "map": rows,
            "unaddressed": [r["id"] for r in rows if r["status"] == "unaddressed"],
            "no_change_verb": [r["id"] for r in rows
                               if r["status"] != "unaddressed" and not r["has_change_verb"]],
            "no_pointer": [r["id"] for r in rows
                           if r["status"] != "unaddressed" and r["has_change_verb"] and not r["has_pointer"]],
            "issues": issues,
            "tags_found": sorted({f"R{r}.{c}" for r, c, _ in tags})}
