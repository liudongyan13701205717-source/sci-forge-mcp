"""科研工作台主链路：问题/猜想 → 假设 → 推导（含 Lean 形式化验证）→ 实验测试 → 结论 → 论文。

设计原则：
- 状态落在工作区 `.sciforge/research/<project>/loop.json`（本地 JSON，可追踪、可恢复）；
  同时把假设看板 / 实验台账写到 `<workspace>/.sciforge/` 下（面板插件直接读取），
  并同步进 `lab.py` 全局台账（hypothesis_update / experiment_log，带 hid 关联）。
- 纯本地、免 key、不调 LLM：数值计算用 analysis.py 的精确 t/F 检验与 Pearson 检验；
  文本与证明骨架由 Agent（LLM）产出后传入，本模块负责结构化存储、一致性校验、统计判定与成稿。
- 每个函数返回 dict 且含 `ok`、`stage`（当前阶段）、`next_action`（下一步自然语言建议），
  供 OpenCode 的自然语言技能驱动，用户不需要敲任何命令。
"""
from __future__ import annotations

import math
import re
import time
from pathlib import Path
from typing import Any

from sciforge.workbench import analysis as _an
from sciforge.workbench import lab as _lab

STAGES = ("question", "hypothesis", "derivation", "experiment", "conclusion", "paper")
STAGE_LABEL = {
    "question": "问题/猜想",
    "hypothesis": "假设定义",
    "derivation": "逐步推导",
    "experiment": "实验测试",
    "conclusion": "结论与证据核验",
    "paper": "论文成稿",
}

_POS_RE = re.compile(
    r"提高|提升|增加|更高|高于|优于|大于|上升|促进|增强|正相关|正比|越长越|越多越|"
    r"positive|higher|increase|improv|greater|larger|enhanc|positively|correlat", re.I)
_NEG_RE = re.compile(
    r"降低|减少|减小|更低|低于|抑制|下降|缩短|减弱|延缓|负相关|越短越|越少越|"
    r"negative|lower|reduce|decreas|smaller|shorten|diminish|inhibit", re.I)
_STOP = {"the", "and", "for", "with", "that", "this", "from", "are", "was", "our", "can",
         "在", "的", "与", "和", "或", "对", "是", "为", "了", "中", "将", "能够", "可以", "影响"}


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ")


def _ws(workspace: str = "") -> Path:
    return Path(workspace).expanduser().resolve() if workspace else Path.cwd()


def _slug(s: str) -> str:
    t = re.sub(r"[^\w一-鿿-]+", "-", str(s or "").strip(), flags=re.UNICODE).strip("-_")
    return t[:48] or "research"


def _loop_dir(project: str, workspace: str = "") -> Path:
    return _ws(workspace) / ".sciforge" / "research" / _slug(project)


def _save(project: str, workspace: str, state: dict) -> Path:
    import json
    d = _loop_dir(project, workspace)
    d.mkdir(parents=True, exist_ok=True)
    state["updated"] = _now()
    p = d / "loop.json"
    p.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    _sync_board(state, workspace)
    return p


def _load(project: str, workspace: str) -> dict | None:
    import json
    p = _loop_dir(project, workspace) / "loop.json"
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _new_state(project: str, question: str) -> dict:
    now = _now()
    return {"project": project, "title": (question or "")[:60], "question": question or "",
            "stage": "question", "created": now, "updated": now, "hypotheses": {},
            "derivations": {}, "experiments": [], "conclusion": None, "paper": None}


def _touch_stage(state: dict, target: str) -> None:
    """stage 只前进不后退（补做更早阶段的工作不回退已完成的阶段）。"""
    if STAGES.index(target) > STAGES.index(state.get("stage", "question")):
        state["stage"] = target


def _sync_board(state: dict, workspace: str) -> None:
    """把假设/实验写成面板插件读取的 .sciforge/hypotheses.md 与 experiments.jsonl。"""
    import json
    root = _ws(workspace) / ".sciforge"
    try:
        root.mkdir(parents=True, exist_ok=True)
        lines = []
        for h in (state.get("hypotheses") or {}).values():
            lines.append(f"- [{h.get('status', 'proposed')}] **{h.get('id')}**：{h.get('statement', '')}")
        if lines:
            board = root / "hypotheses.md"
            # 多课题共用一个看板：按课题分区，本课题段落覆盖重写
            marker = f"## 课题：{state['project']}"
            old = board.read_text(encoding="utf-8") if board.exists() else ""
            block = marker + "\n" + "\n".join(lines)
            if marker in old:
                head, tail = old.split(marker, 1)
                tail = re.sub(r"^(?:\n## .*)*", "", tail)
                old = head.rstrip() + "\n\n" + block + tail
            else:
                old = (old.rstrip() + "\n\n" + block) if old.strip() else block
            board.write_text(old.rstrip() + "\n", encoding="utf-8")

        exps = state.get("experiments") or []
        if exps:
            ep = root / "experiments.jsonl"
            existing_names = set()
            if ep.exists():
                for ln in ep.read_text(encoding="utf-8").splitlines():
                    try:
                        existing_names.add(json.loads(ln).get("name"))
                    except ValueError:
                        pass
            with ep.open("a", encoding="utf-8") as f:
                for e in exps:
                    if e["name"] not in existing_names:
                        f.write(json.dumps({"name": e["name"], "status": e.get("verdict", "recorded"),
                                           "note": e.get("reason", ""), "hid": e.get("hypothesis_id", "")},
                                          ensure_ascii=False) + "\n")
    except OSError:
        pass  # 面板镜像失败不影响主状态


def _expected_direction(text: str) -> int:
    """从假设陈述推断预期方向：1=正向（提高/增加等），-1=负向（降低/减少等），0=未指明方向。

    否定式（"不下降"/"无显著差异"/"没有影响"）视为无方向：先剔除否定短语再匹配。"""
    t = re.sub(r"(?:不|无|非|未|没有|并非|not|no)\s*(?:显著\s*)?(?:提高|提升|增加|更高|高于|优于|大于|上升|促进|增强|正相关|"
               r"降低|减少|减小|更低|低于|抑制|下降|缩短|减弱|延缓|负相关|"
               r"increase|decrease|higher|lower|improve|reduce|differ|effect|correlat\w*)",
               " ", text or "", flags=re.I)
    pos = bool(_POS_RE.search(t))
    neg = bool(_NEG_RE.search(t))
    if pos and not neg:
        return 1
    if neg and not pos:
        return -1
    return 0


def _tokens(text: str) -> set[str]:
    s = (text or "").lower()
    words = set(re.findall(r"[a-z]{3,}", s))
    # 中文二字组，避免整词匹配不到
    zh = re.findall(r"[一-鿿]{2,}", s)
    grams = {w[i:i + 2] for w in zh for i in range(max(0, len(w) - 1))}
    return (words | grams) - _STOP


def _pearson(x: list, y: list) -> dict:
    n = min(len(x), len(y))
    if n < 3:
        return {"ok": False, "error": "相关检验每组至少 3 个样本"}
    xs, ys = x[:n], y[:n]
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((v - mx) ** 2 for v in xs)
    syy = sum((v - my) ** 2 for v in ys)
    if sxx == 0 or syy == 0:
        return {"ok": False, "error": "某一组方差为 0，无法做相关检验"}
    sxy = sum((xs[i] - mx) * (ys[i] - my) for i in range(n))
    r = max(-0.999999999, min(0.999999999, sxy / math.sqrt(sxx * syy)))
    df = n - 2
    t_stat = r * math.sqrt(df / (1 - r * r))
    p = _an._t_two_sided_p(t_stat, df)
    return {"ok": True, "test": "pearson", "r": round(r, 4), "t": round(t_stat, 4), "df": df,
            "p": float(f"{p:.6g}"), "significant": p < 0.05,
            "cohens_d": None, "n": n}


# ───────────────────────── 1. 开启课题 ─────────────────────────

def research_start(question: str, project: str = "", workspace: str = "") -> dict:
    """开启一个科研课题（问题或猜想起步），创建状态文件并进入主链路。

    Returns:
        {ok, project, stage, question, state_path, next_stage, next_action, workflow}
    """
    q = str(question or "").strip()
    if not q:
        return {"ok": False, "error": "question 不能为空：请先给出一个科研问题或猜想"}
    proj = _slug(project or q[:24])
    state = _load(proj, workspace)
    resumed = state is not None
    if state is None:
        state = _new_state(proj, q)
    else:
        state["question"] = q
    path = _save(proj, workspace, state)
    return {
        "ok": True, "project": proj, "resumed": resumed, "stage": state["stage"],
        "stage_label": STAGE_LABEL[state["stage"]], "question": q,
        "state_path": str(path),
        "workflow": ["问题/猜想 research_start", "假设 research_hypotheses",
                     "推导 research_derive", "实验 research_experiment",
                     "结论 research_conclude", "论文 research_paper"],
        "next_action": (
            "请根据问题提出 1~4 个可证伪的假设（每个说明预期观测与证伪条件），调用 research_hypotheses 登记；"
            "随后用 research_derive 逐步推导。"),
    }


# ───────────────────────── 2. 假设登记 ─────────────────────────

def research_hypotheses(project: str, hypotheses: list, question: str = "", workspace: str = "") -> dict:
    """登记猜想/假设列表，同步进假设库，进入 hypothesis 阶段。"""
    if not isinstance(hypotheses, list) or not hypotheses:
        return {"ok": False, "error": "hypotheses 须为非空列表（字符串或 {id, statement, predicted_observation, falsifier}）"}
    proj = _slug(project or "research")
    state = _load(proj, workspace)
    if state is None:
        if not question:
            return {"ok": False, "error": "课题尚未初始化，请给 question 参数或先调用 research_start"}
        state = _new_state(proj, question)
    if question:
        state["question"] = question

    items, missing_falsifier = [], []
    for i, h in enumerate(hypotheses):
        if isinstance(h, str):
            item = {"statement": h, "predicted_observation": "", "falsifier": ""}
        elif isinstance(h, dict):
            item = {"statement": str(h.get("statement") or h.get("text") or "").strip(),
                    "predicted_observation": str(h.get("predicted_observation") or h.get("prediction") or ""),
                    "falsifier": str(h.get("falsifier") or h.get("falsification") or "")}
        else:
            continue
        if not item["statement"]:
            continue
        hid = str(h.get("id") if isinstance(h, dict) else "" or f"H{i + 1}").strip() or f"H{i + 1}"
        # 避免覆盖已有同 id 假设：若已存在则沿用同 id 更新陈述（迭代修正假设是主链路的一部分）
        prev = state["hypotheses"].get(hid, {})
        rec = {**item, "id": hid, "status": prev.get("status", "proposed"),
               "evidence": list(prev.get("evidence") or []),
               "direction": _expected_direction(item["statement"])}
        state["hypotheses"][hid] = rec
        items.append(rec)
        if not rec["falsifier"] and not rec["predicted_observation"]:
            missing_falsifier.append(hid)
        # 同步进全局假设库（namespaced id 防跨课题 H1 冲突）
        try:
            _lab.hypothesis_update(hid=f"{proj}.{hid}", statement=rec["statement"],
                                   status=rec["status"] if rec["status"] in
                                   ("proposed", "testing", "supported", "refuted") else "proposed",
                                   evidence="登记于主链路（含预期观测）" if rec["predicted_observation"] else "")
        except Exception:  # noqa: BLE001 —— 台账同步失败不影响状态
            pass

    _touch_stage(state, "hypothesis")
    _save(proj, workspace, state)
    note = ("所有假设均给出了可证伪判据/预期观测。" if not missing_falsifier
            else f"建议为 {missing_falsifier} 补充预期观测或证伪条件（可用 predictions/falsifier 字段）。")
    return {"ok": True, "project": proj, "stage": state["stage"], "stage_label": STAGE_LABEL["hypothesis"],
            "hypotheses": items, "count": len(items), "unfalsified": missing_falsifier,
            "next_action": (
                f"请挑选最核心假设（如 {items[0]['id'] if items else 'H1'}）调用 research_derive，"
                "给出前提→引理/中间命题→结论的逐步推导，并标出尚未验证的前提假设。" + note)}


# ───────────────────────── 3. 逐步推导（含 Lean 形式化验证） ─────────────────────────

def research_derive(project: str, hypothesis_id: str, steps: list, assumptions: list | None = None,
                    lean_proofs: list | None = None, workspace: str = "") -> dict:
    """记录某假设的逐步推导链，校验前提引用闭合性、找出未验证前提，可附带 Lean 形式化证明验证。"""
    proj = _slug(project)
    state = _load(proj, workspace)
    if state is None:
        return {"ok": False, "error": f"课题 {proj} 不存在，请先调用 research_start"}
    hid = str(hypothesis_id or "").strip()
    if hid not in state["hypotheses"]:
        return {"ok": False, "error": f"假设 {hid} 不在课题中（已有：{list(state['hypotheses']) or '空'}）"}
    if not isinstance(steps, list) or not steps:
        return {"ok": False, "error": "steps 须为非空推导步骤列表"}

    norm_steps, ref_issues = [], []
    for idx, s in enumerate(steps, start=1):
        if isinstance(s, str):
            st = {"statement": s, "premises": [], "method": ""}
        elif isinstance(s, dict):
            raw_p = s.get("from", s.get("premises", []))
            if isinstance(raw_p, (int, str)) and not isinstance(raw_p, bool):
                raw_p = [raw_p]
            prem = []
            for p in raw_p or []:
                m = re.search(r"(\d+)$", str(p))
                if m:
                    prem.append(int(m.group(1)))
            st = {"statement": str(s.get("statement") or s.get("text") or ""), "premises": prem,
                  "method": str(s.get("method") or s.get("rule") or "")}
        else:
            continue
        for p in st["premises"]:
            if p < 1 or p >= idx:
                ref_issues.append({"step": idx, "premise": p,
                                   "reason": "前提编号越界或引用自身/未来步骤（应为已出现的更早步骤编号）"})
        norm_steps.append(st)

    ass = [str(a) for a in (assumptions or []) if str(a or "").strip()]
    # 未验证前提粗判：假设条件中不含"已验证/实测/已知定理/假设H"字样且未被实验覆盖 → 最脆弱环节
    known_txt = " ".join(h.get("statement", "") for h in state["hypotheses"].values()) + " " + state.get("question", "")
    weakest = []
    for a in ass:
        overlap = len(_tokens(a) & _tokens(known_txt))
        explicit_unverified = not re.search(r"已验证|已证|已知定理|已知条件|verified|proven|theorem", a, re.I)
        if explicit_unverified and overlap < 4:
            weakest.append(a)

    # 可选：Lean 形式化证明（由 agent 给出 Lean 命题类型与证明体）
    from sciforge.formal.lean import lean_prove
    lean_results = []
    for lp in lean_proofs or []:
        if isinstance(lp, dict):
            lname = str(lp.get("name") or f"lemma_{len(lean_results) + 1}")
            ltype = str(lp.get("proposition") or lp.get("statement_type") or lp.get("type") or lp.get("statement") or "")
            lproof = str(lp.get("proof") or "")
        else:
            lname, ltype, lproof = f"lemma_{len(lean_results) + 1}", str(lp), ""
        if not ltype:
            lean_results.append({"name": lname, "ok": False, "error": "缺 proposition（Lean 命题类型）"})
            continue
        r = lean_prove(lname, ltype, proof=lproof)
        lean_results.append({"name": lname, "ok": r.get("ok"), "verified": r.get("verified", False),
                             "proof_complete": r.get("proof_complete", False), "message": r.get("message", "")})

    hyp = state["hypotheses"][hid]
    n_with_prem = sum(1 for st in norm_steps if st["premises"])
    completeness = round(n_with_prem / len(norm_steps), 3)
    rec = {"hypothesis_id": hid, "steps": norm_steps, "assumptions": ass,
           "premise_closure_ok": not ref_issues, "reference_issues": ref_issues,
           "completeness": completeness, "weakest_links": weakest, "lean_results": lean_results,
           "at": _now()}
    state["derivations"][hid] = rec
    if hyp["status"] == "proposed":
        hyp["status"] = "testing"
        hyp["evidence"].append({"text": f"推导链 {len(norm_steps)} 步（前提闭合={'是' if not ref_issues else '否'}）",
                                "at": _now()})
        try:
            _lab.hypothesis_update(hid=f"{proj}.{hid}", status="testing", evidence="进入推导与实验阶段")
        except Exception:  # noqa: BLE001
            pass

    _touch_stage(state, "derivation")
    _save(proj, workspace, state)
    lean_pass = sum(1 for x in lean_results if x.get("proof_complete"))
    summary = (f"已记录 {len(norm_steps)} 步推导（{n_with_prem} 步显式标注前提），"
               f"{len(ref_issues)} 处前提引用问题，{len(weakest)} 个待验证前提假设。")
    if lean_results:
        summary += f" Lean 形式化：{lean_pass}/{len(lean_results)} 个证明完整通过。"
    return {"ok": True, "project": proj, "stage": state["stage"], "derivation": rec, "summary": summary,
            "next_action": (
                f"请为假设 {hid} 设计对照/基线实验（design 写明自变量、因变量、基线、样本量/随机种子、指标），"
                "调用 research_experiment；有数据时传 data 可直接算出 p 值与假设判定。")}


# ───────────────────────── 4. 实验测试 ─────────────────────────

def _run_stats(data: dict, test: str, paired: bool) -> tuple[dict, dict]:
    """执行统计检验，返回 (stats_dict, groups_means)。"""
    test_norm = (test or "auto").strip().lower()
    if not isinstance(data, dict) or not data:
        return {"ok": False, "error": "data 须为非空 dict（{组名: [数值, ...]}，相关检验为 {x: [...], y: [...]}）"}, {}
    clean = {str(k): [float(v) for v in vals if isinstance(v, (int, float)) and not isinstance(v, bool)]
             for k, vals in data.items() if isinstance(vals, list)}
    clean = {k: v for k, v in clean.items() if v}
    if test_norm in ("correlation", "pearson", "pearsonr"):
        vals = list(clean.values())
        r = _pearson(vals[0], vals[1]) if len(vals) >= 2 else {"ok": False, "error": "相关检验需要 x/y 两组"}
        means = {k: round(sum(v) / len(v), 4) for k, v in clean.items() if v}
        return r, means
    if test_norm in ("anova", "anova_oneway", "oneway") or (test_norm == "auto" and len(clean) >= 3):
        r = _an.anova_oneway(clean)
        r = {**r, "test": "anova"}
    else:
        vals = list(clean.values())
        if len(vals) < 2:
            return {"ok": False, "error": "t 检验需要 2 组数值（多组请用 test='anova'）"}, {}
        is_paired = paired or test_norm in ("paired", "paired_t")
        r = _an.t_test(vals[0], vals[1], paired=is_paired)
        r = {**r, "test": "paired_t" if is_paired else "t_test", "group_order": list(clean.keys())}
    means = {k: round(sum(v) / len(v), 4) for k, v in clean.items()}
    return r, means


def _judge(stats: dict, means: dict, direction: int, alpha: float, test_kind: str, test_name: str) -> tuple[str, str]:
    """返回 (verdict: supported|refuted|inconclusive, reason)。"""
    p = stats.get("p")
    if p is None:
        return "inconclusive", "统计检验未返回 p 值，无法判定"
    sig = p < alpha
    if test_kind == "anova":
        if sig:
            return ("supported" if direction >= 0 else "inconclusive",
                    f"ANOVA 组间差异显著（F={stats.get('F')}，p={p:.4g}）；多组方向请用成对对比确认")
        return "inconclusive", f"ANOVA 组间差异未达显著（F={stats.get('F')}，p={p:.4g}）"
    if test_kind == "correlation":
        effect = stats.get("r", 0.0)
        label = f"r={effect}"
    else:
        if "mean_diff" in stats:
            diff = stats["mean_diff"]
        else:
            keys = list(means)
            # 与 t_test 的 t = mean(a) - mean(b) 对齐：第一组减第二组
            diff = (means[keys[0]] - means[keys[1]]) if len(keys) == 2 else 0.0
        effect = diff
        label = f"均值差={diff:.4g}, Cohen's d={stats.get('cohens_d')}"
    if direction == 0:
        if sig:
            return "supported", f"差异显著（{label}，p={p:.4g} < {alpha}），效应方向与数值已记录"
        return "inconclusive", f"差异未达统计显著（{label}，p={p:.4g} ≥ {alpha}）；不显著不等于证明无效"
    dir_sign = 1 if effect > 0 else (-1 if effect < 0 else 0)
    if not sig:
        return "inconclusive", f"预期{'正向' if direction > 0 else '负向'}效应未达统计显著（{label}，p={p:.4g}）"
    if dir_sign == direction:
        return "supported", f"显著且方向与预期一致（{label}，p={p:.4g} < {alpha}）"
    return "refuted", f"显著但方向与预期相反（{label}，预期{'+' if direction > 0 else '-'}，实测{dir_sign:+d}）"


def research_experiment(project: str, hypothesis_id: str, design: dict, data: dict | None = None,
                        test: str = "auto", name: str = "", workspace: str = "") -> dict:
    """按实验设计做实验测试并记录：关联假设 hid 入台账；给 data 则算精确 p 值并判定假设。"""
    proj = _slug(project)
    state = _load(proj, workspace)
    if state is None:
        return {"ok": False, "error": f"课题 {proj} 不存在，请先调用 research_start"}
    hid = str(hypothesis_id or "").strip()
    if hid not in state["hypotheses"]:
        return {"ok": False, "error": f"假设 {hid} 不存在（已有：{list(state['hypotheses'])}）"}
    if not isinstance(design, dict):
        return {"ok": False, "error": "design 须为 dict（如 {independent, dependent, baseline, sample_size, seeds}）"}

    n_th = len([e for e in state["experiments"] if e.get("hypothesis_id") == hid]) + 1
    exp_name = str(name or f"{proj}-{hid}-E{n_th}").strip()
    paired = bool(design.get("paired", False))
    stats: dict[str, Any] = {"ok": None}
    means: dict[str, float] = {}
    if data is not None:
        stats, means = _run_stats(data, test, paired)
        if not stats.get("ok"):
            return {"ok": False, "error": f"统计检验失败：{stats.get('error', '未知错误')}", "stats": stats}

    alpha = float(design.get("alpha", 0.05) or 0.05)
    kind = stats.get("test", "none") if data is not None else "none"
    direction = _expected_direction(state["hypotheses"][hid]["statement"])
    if data is not None:
        test_kind = "anova" if kind == "anova" else ("correlation" if kind == "pearson" else "t")
        verdict, reason = _judge(stats, means, direction, alpha, test_kind, exp_name)
    else:
        verdict, reason = "pending", "已记录实验设计与参数，尚未提供 data——请在跑完实验后再次调用并传入 data"

    # 提取对比指标（扁平标量，便于 experiment_compare 汇总）
    metrics = {}
    if stats.get("p") is not None:
        metrics["p"] = stats["p"]
    if stats.get("cohens_d") is not None:
        metrics["cohens_d"] = stats["cohens_d"]
    if means and kind != "pearson":
        for k, v in means.items():
            metrics[f"mean_{k}"] = round(v, 4)
    elif kind == "pearson" and stats.get("r") is not None:
        metrics["r"] = stats["r"]

    status_map = {"supported": "supported", "refuted": "refuted", "inconclusive": "testing", "pending": "testing"}
    rec = {"name": exp_name, "hypothesis_id": hid, "design": design, "test": kind,
           "verdict": verdict, "reason": reason, "metrics": metrics, "group_means": means,
           "stats": {k: v for k, v in stats.items() if k != "groups"}, "at": _now()}
    state["experiments"].append(rec)

    hyp = state["hypotheses"][hid]
    if verdict in ("supported", "refuted"):
        # 若已有 supported 证据，新 refuted 将其降为混合状态 testing 并记录（避免一次反例抹掉复现记录，反之亦然）
        others = [e for e in state["experiments"]
                  if e.get("hypothesis_id") == hid and e["name"] != exp_name]
        prior_supported = any(e.get("verdict") == "supported" for e in others)
        prior_refuted = any(e.get("verdict") == "refuted" for e in others)
        if prior_supported and verdict == "refuted":
            hyp["status"] = "testing"
            verdict = "mixed"
            reason = reason + "；注意该假设此前已有 supported 实验，本次为反例，结论需按 mixed 处理"
            rec["verdict"] = "mixed"
            rec["reason"] = reason
        elif prior_refuted and verdict == "supported":
            hyp["status"] = "testing"
            reason = reason + "；该假设此前有 refuted 记录，仍处 mixed/testing 状态"
            rec["reason"] = reason
        else:
            hyp["status"] = "supported" if verdict == "supported" else "refuted"
    else:
        if hyp["status"] == "proposed":
            hyp["status"] = "testing"
    hyp["evidence"].append({"text": f"实验 {exp_name}：{verdict}（{reason}）", "at": _now()})

    # 同步全局实验台账（带 hid 关联）
    try:
        lab_status = status_map.get(rec["verdict"], "testing")
        _lab.experiment_log(exp_name, params=design, result=reason[:400], metrics=metrics,
                            hid=f"{proj}.{hid}")
        _lab.hypothesis_update(hid=f"{proj}.{hid}", status=lab_status if verdict != "mixed" else "testing",
                               evidence=f"{exp_name}: {verdict}（{reason}）")
    except Exception:  # noqa: BLE001
        pass

    _touch_stage(state, "experiment")
    _save(proj, workspace, state)

    next_act = ("可继续测试其他假设/重复实验，或调用 research_conclude 汇总结论与证据链。")
    return {"ok": True, "project": proj, "stage": state["stage"], "experiment": rec,
            "hypothesis_status": hyp["status"], "verdict": verdict, "reason": reason,
            "stats": rec["stats"], "next_action": next_act}


# ───────────────────────── 5. 结论与证据核验 ─────────────────────────

def research_conclude(project: str, conclusion: str, claims: list | None = None, workspace: str = "") -> dict:
    """汇总结论，把每条主张对齐到实验证据（证据覆盖率 + 未支撑主张清单），写出 conclusion.md。"""
    proj = _slug(project)
    state = _load(proj, workspace)
    if state is None:
        return {"ok": False, "error": f"课题 {proj} 不存在，请先调用 research_start"}
    text = str(conclusion or "").strip()
    if not text:
        return {"ok": False, "error": "conclusion 不能为空"}

    raw_claims = list(claims) if claims else []
    if not raw_claims:
        extracted = _an.claims_extractor(text)
        raw_claims = [c["claim"] for c in extracted.get("claims", [])]
    if not raw_claims:
        raw_claims = [text[:200]]

    exps = state["experiments"]
    hyps = state["hypotheses"]
    checked, supported_n = [], 0
    for c in raw_claims:
        if isinstance(c, dict):
            ctext = str(c.get("text") or c.get("claim") or "")
            chid = str(c.get("hid") or c.get("hypothesis_id") or "").strip()
        else:
            ctext, chid = str(c), ""
        if not chid:
            m = re.search(r"\bH\d+\b", ctext, re.I)
            if m:
                chid = m.group(0).upper()
        # 关联假设：Jaccard（内容词重叠比例）≥ 0.35 才算同一主张。
        # 比 cosine 更严：只共享主语（如"睡眠不足"）而谓语不同的句子不会误配（推导前提 ≠ 已验证假设）。
        if not chid or chid not in hyps:
            ct = _tokens(ctext)
            best, best_score = None, 0.0
            for h_id, h in hyps.items():
                ht = _tokens(h.get("statement", ""))
                union = ct | ht
                score = len(ct & ht) / len(union) if union and ct and ht else 0.0
                if score > best_score:
                    best, best_score = h_id, score
            if best and best_score >= 0.35 and len(ct & _tokens(hyps[best]["statement"])) >= 2:
                chid = best
        linked = [e for e in exps if e.get("hypothesis_id") == chid] if chid else []
        sup_exps = [e["name"] for e in linked if e.get("verdict") == "supported"]
        ref_exps = [e["name"] for e in linked if e.get("verdict") in ("refuted", "mixed")]
        if chid and sup_exps and not ref_exps:
            cverdict = "supported"
            why = f"关联假设 {chid} 有支持实验：{', '.join(sup_exps)}"
            supported_n += 1
        elif chid and ref_exps:
            cverdict = "contradicted" if not sup_exps else "mixed"
            why = f"关联实验存在反例或不一致：{', '.join(ref_exps)}（支持：{', '.join(sup_exps) or '无'}）"
        elif chid and linked:
            cverdict = "inconclusive"
            why = f"关联假设 {chid} 的实验尚未给出显著支持/反驳（{len(linked)} 次实验）"
        else:
            cverdict = "unsupported"
            why = "未找到与该主张对应的实验证据"
        checked.append({"claim": ctext[:250], "hid": chid or None, "verdict": cverdict, "reason": why})

    coverage = round(supported_n / len(checked), 3)
    overall = ("supported" if coverage == 1.0 else
               "partially_supported" if coverage >= 0.5 else "unsupported")
    limitations = [f"{h_id}（{h['statement'][:40]}）状态为 {h['status']}"
                   for h_id, h in hyps.items() if h["status"] != "supported"]
    state["conclusion"] = {"text": text, "claims": checked, "evidence_coverage": coverage,
                           "verdict": overall, "limitations": limitations, "at": _now()}
    _touch_stage(state, "conclusion")
    _save(proj, workspace, state)

    pdir = _loop_dir(proj, workspace)
    md = [f"# {proj} 结论", "", text, "", "## 主张-证据核验", ""]
    md += [f"- [{c['verdict']}] {c['claim']} —— {c['reason']}" for c in checked]
    (pdir / "conclusion.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    return {"ok": True, "project": proj, "stage": state["stage"], "verdict": overall,
            "evidence_coverage": coverage, "claims": checked, "limitations": limitations,
            "conclusion_path": str(pdir / "conclusion.md"),
            "next_action": (
                "结论已核验。未支撑/矛盾的主张请勿写进论文结论；可调用 research_paper 生成论文草稿"
                "（也可先在 sections 里传入你撰写的摘要、引言、讨论段落，会自动合并实验数据）。")}


# ───────────────────────── 6. 论文成稿 ─────────────────────────

def _escape_tex(s: str) -> str:
    for a, b in (("\\", r"\textbackslash{}"), ("%", r"\%"), ("&", r"\&"), ("#", r"\#"),
                 ("_", r"\_"), ("{", r"\{"), ("}", r"\}"), ("~", r"\textasciitilde{}"), ("^", r"\textasciicircum{}")):
        s = s.replace(a, b)
    return s


def _md_to_tex_simple(md: str) -> str:
    """轻量 Markdown → 纯 LaTeX article 转换（标题/列表/表格/加粗，不依赖 pandoc）。"""
    out = [r"\documentclass[11pt]{article}", r"\usepackage{amsmath,amssymb}", r"\usepackage{geometry}",
           r"\usepackage{ctex}", r"\begin{document}"]
    in_item, in_tab = False, False
    for raw in md.splitlines():
        line = raw.rstrip()
        if line.startswith("|") and line.endswith("|"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            if all(set(c) <= set("-: ") for c in cells):
                continue
            if not in_tab:
                if in_item:
                    out.append(r"\end{itemize}")
                    in_item = False
                out.append(f"\\begin{{tabular}}{{{'l' * len(cells)}}}")
                in_tab = True
            out.append(" & ".join(_escape_tex(c) for c in cells) + r" \\")
            continue
        if in_tab:
            out.append(r"\end{tabular}")
            in_tab = False
        if line.startswith("- "):
            if not in_item:
                out.append(r"\begin{itemize}")
                in_item = True
            out.append(r"\item " + _escape_tex(re.sub(r"\*\*(.+?)\*\*", r"\textbf{\1}", line[2:])))
            continue
        if in_item:
            out.append(r"\end{itemize}")
            in_item = False
        if not line:
            out.append("")
        elif line.startswith("### "):
            out.append(r"\subsubsection{" + _escape_tex(line[4:]) + "}")
        elif line.startswith("## "):
            out.append(r"\section{" + _escape_tex(line[3:]) + "}")
        elif line.startswith("# "):
            out.append(r"\title{" + _escape_tex(line[2:]) + "}\n\\maketitle")
        else:
            tex = _escape_tex(re.sub(r"\*\*(.+?)\*\*", r"\1", line))
            tex = re.sub(r"\\\\textbf\{(.+?)\}", r"\\textbf{\1}", tex)
            out.append(tex)
    if in_tab:
        out.append(r"\end{tabular}")
    if in_item:
        out.append(r"\end{itemize}")
    out.append(r"\end{document}")
    return "\n".join(out) + "\n"


_STATUS_ZH = {"proposed": "待检验", "testing": "检验中", "supported": "获支持",
              "refuted": "被反驳", "inconclusive": "证据不足", "mixed": "证据不一", "pending": "待实验"}


def research_paper(project: str, sections: dict | None = None, format_target: str = "both",
                   workspace: str = "") -> dict:
    """把课题状态（问题/假设/推导/实验数据/结论）组装成真实论文草稿 paper.md 与 paper.tex。

    实验数字、p 值、假设检验状态由状态自动填入（真实数值，不留占位符）；
    agent 撰写的叙述段落通过 sections 传入（键：abstract/introduction/methods/discussion/limitations/conclusion 或中文节名）。
    """
    proj = _slug(project)
    state = _load(proj, workspace)
    if state is None:
        return {"ok": False, "error": f"课题 {proj} 不存在，请先调用 research_start"}
    secs_in = {str(k).lower(): str(v) for k, v in (sections or {}).items() if str(v or "").strip()}
    for k, zh in (("abstract", "摘要"), ("introduction", "引言"), ("methods", "方法"),
                  ("discussion", "讨论"), ("conclusion", "结论")):
        if zh in (sections or {}):
            secs_in[k] = str(sections[zh])
    title = secs_in.get("title") or state.get("title") or state.get("question", proj)[:60]
    hyps = state.get("hypotheses") or {}
    abs_auto = (f"本文围绕「{state.get('question', '')}」展开研究，提出并检验了 {len(hyps)} 个假设，"
                f"完成 {len(state.get('experiments') or [])} 次实验记录，其中 "
                f"{sum(1 for h in hyps.values() if h['status'] == 'supported')} 个假设获数据支持。")
    md = _clean_md_rebuild(title, state, secs_in, abs_auto, hyps)
    pdir = _loop_dir(proj, workspace)
    pdir.mkdir(parents=True, exist_ok=True)
    md_path = pdir / "paper.md"
    tex_path = pdir / "paper.tex"
    md_path.write_text(md, encoding="utf-8")
    ft = (format_target or "both").lower()
    tex_written = False
    if ft in ("both", "tex", "latex", "all"):
        tex_path.write_text(_md_to_tex_simple(md), encoding="utf-8")
        tex_written = True

    state["paper"] = {"md_path": str(md_path), "tex_path": str(tex_path) if tex_written else None,
                      "sections": [ln[3:] for ln in md.splitlines() if ln.startswith("## ")], "at": _now()}
    _touch_stage(state, "paper")
    _save(proj, workspace, state)
    filled = [k for k in ("abstract", "introduction", "discussion", "conclusion") if secs_in.get(k)]
    return {"ok": True, "project": proj, "stage": state["stage"],
            "md_path": str(md_path), "tex_path": str(tex_path) if tex_written else None,
            "sections": state["paper"]["sections"], "agent_written_sections": filled,
            "auto_filled": ["假设状态表", "实验设计与结果（含真实 p 值/效应量）", "推导链", "证据覆盖与局限"],
            "next_action": "论文草稿已生成（含真实实验数字）。请向用户展示论文文件路径与核心结论，可继续根据反馈修改章节。"}


def _derivation_md(state: dict) -> str:
    out = []
    for hid, d in (state.get("derivations") or {}).items():
        out.append(f"### 关于 {hid} 的推导（前提闭合：{'是' if d['premise_closure_ok'] else '否'}）")
        for i, st in enumerate(d["steps"], start=1):
            prem = f"（依据步骤 {', '.join(map(str, st['premises']))}）" if st["premises"] else ""
            meth = f"［方法：{st['method']}］" if st.get("method") else ""
            out.append(f"- 步骤 {i}：{st['statement']} {meth}{prem}")
        if d.get("assumptions"):
            out.append(f"- 依赖前提：{'；'.join(d['assumptions'])}")
        if d.get("weakest_links"):
            out.append(f"- 待验证薄弱环节：{'；'.join(d['weakest_links'])}")
        for lp in d.get("lean_results") or []:
            ok = "✓ 证明完整通过" if lp.get("proof_complete") else ("△ 编译通过但含 sorry" if lp.get("verified") else "✗ 未通过")
            out.append(f"- Lean 形式化 `{lp.get('name')}`：{ok}（{lp.get('message', '')}）")
        out.append("")
    return "\n".join(out)


def _clean_md_rebuild(title: str, state: dict, secs_in: dict, abs_auto: str, hyps: dict) -> str:
    """统一干净组装（与上面逻辑一致，集中渲染避免拼段混乱）。"""
    exps = state.get("experiments") or []
    concl = state.get("conclusion") or {}
    md = [f"# {title}", "", "## 摘要", secs_in.get("abstract", abs_auto), "",
          "## 研究问题", state.get("question", ""), ""]
    if secs_in.get("introduction"):
        md += ["## 引言", secs_in["introduction"], ""]
    md += ["## 假设与证伪判据", "", "| 编号 | 假设陈述 | 预期观测 | 证伪条件 | 当前状态 |", "|---|---|---|---|---|"]
    for h in hyps.values():
        st_zh = _STATUS_ZH.get(h.get("status"), h.get("status", ""))
        md.append(f"| {h['id']} | {h['statement']} | {h.get('predicted_observation') or '—'} | "
                  f"{h.get('falsifier') or '—'} | {st_zh} |")
    md.append("")
    deriv = _derivation_md(state).strip()
    if deriv:
        md += ["## 推导过程", deriv, ""]
    md += ["## 实验设计", ""]
    for e in exps:
        d = e.get("design") or {}
        kv = ", ".join(f"{k}={v}" for k, v in d.items() if not isinstance(v, (dict, list))) or "见 design"
        md.append(f"- **{e['name']}**：{kv}")
    md.append("")
    md += ["## 实验结果", "", "| 实验 | 关联假设 | 检验方法 | 判定 | 关键指标（含 p 值） |", "|---|---|---|---|---|"]
    for e in exps:
        kv = ", ".join(f"{k}={v}" for k, v in (e.get("metrics") or {}).items()) or "—"
        md.append(f"| {e['name']} | {e['hypothesis_id']} | {e.get('test', '—')} | {e['verdict']} | {kv} |")
    md.append("")
    for e in exps:
        kv = ", ".join(f"{k}={v}" for k, v in (e.get("metrics") or {}).items()) or "—"
        md.append(f"- **{e['name']}**（关联 {e['hypothesis_id']}，检验 {e.get('test', '—')}）：{e['verdict']}；"
                  f"{kv}。判定依据：{e.get('reason', '')}")
    md.append("")
    md += ["## 结论与讨论", concl.get("text") or secs_in.get("conclusion", "（尚未调用 research_conclude 汇总结论）"), ""]
    if secs_in.get("discussion"):
        md += [secs_in["discussion"], ""]
    if concl.get("limitations"):
        md += ["### 局限与未决问题", ""] + [f"- {x}" for x in concl["limitations"]] + [""]
    return "\n".join(md)


# ───────────────────────── 7. 状态查询 ─────────────────────────

def research_status(project: str = "", workspace: str = "") -> dict:
    """查询课题进度与证据链概览；project 为空时列出当前工作区的所有科研课题。"""
    if not project:
        root = _ws(workspace) / ".sciforge" / "research"
        items = []
        if root.is_dir():
            for p in sorted(root.glob("*/loop.json")):
                try:
                    import json
                    s = json.loads(p.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    continue
                items.append({"project": s.get("project"), "question": s.get("question"),
                              "stage": s.get("stage"), "stage_label": STAGE_LABEL.get(s.get("stage"), ""),
                              "n_hypotheses": len(s.get("hypotheses") or {}),
                              "n_experiments": len(s.get("experiments") or [])})
        return {"ok": True, "workspace": str(_ws(workspace)), "count": len(items), "projects": items,
                "next_action": "选一个课题名调用 research_status(project=...) 查看详情，或直接告诉我你想推进哪个问题。"}
    proj = _slug(project)
    s = _load(proj, workspace)
    if s is None:
        return {"ok": False, "error": f"课题 {proj} 不存在"}
    hyps = s.get("hypotheses") or {}
    by_status: dict[str, int] = {}
    for h in hyps.values():
        by_status[h["status"]] = by_status.get(h["status"], 0) + 1
    stage_next = {
        "question": "登记可证伪假设（research_hypotheses）",
        "hypothesis": "逐步推导并标明未验证前提（research_derive）",
        "derivation": "设计并执行实验测试（research_experiment）",
        "experiment": "汇总结论并做证据核验（research_conclude）",
        "conclusion": "生成论文草稿（research_paper）",
        "paper": "已完成论文草稿；可继续补充实验或打磨章节",
    }
    return {"ok": True, "project": proj, "question": s.get("question"), "stage": s.get("stage"),
            "stage_label": STAGE_LABEL.get(s.get("stage"), ""), "hypothesis_statuses": by_status,
            "n_hypotheses": len(hyps), "n_derivations": len(s.get("derivations") or {}),
            "n_experiments": len(s.get("experiments") or []), "has_conclusion": s.get("conclusion") is not None,
            "paper": s.get("paper"), "next_action": stage_next.get(s.get("stage"), "")}
