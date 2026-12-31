"""T55 写作诊断深化（论证结构层）：图表叙事 / 贡献-证据对齐 / 局限完备度 /
摘要-结论一致性 / 论证流评分。

与 analysis.py 中句法/格式层工具（abstract_structure_check、figure_inventory、
figure_caption_draft、structure_suggest…）互补：这里只看「论证是否成立」——
图有没有被正文用起来、每条贡献有没有证据托底、讨论章有没有按研究设计交代局限、
摘要有没有说过头、Intro→Methods→Results→Discussion 的链条是否闭合。

纯算法、零依赖（re / difflib / collections）；中英文双语关键词表；无 I/O、不联网、不调 LLM。
"""

from __future__ import annotations

import difflib
import re
from collections import Counter
from typing import Any

# ==================== 共享：分词 / 软匹配 ====================

_EN_STOP = set(
    """a an the and or but if then else of in on at to for with by from as that this these those
    it its is are was were be been being has have had do does did we our us you your they their he
    she his her not no nor so such than too very can could may might should would will shall there
    here which who whom whose what when where why how also both each either all any more most other
    some own same just only up out over under again further once during before after above below
    between through into onto per whereas while using used use via based respectively within across
    among however moreover therefore thus hence i e eg ie et al""".split()
)

_ZH_STOP_WORDS = (
    "我们 你们 他们 它们 这些 那些 以及 由于 通过 根据 基于 对于 关于 作为 可以 能够 应该 需要 "
    "进行 使用 采用 利用 一个 一些 之后 之前 之间 以上 以下 上述 其中 如果 但是 因为 所以 因此 "
    "然而 此外 同时 本文 本研究 本文中的 大多数 情况下 方面".split()
)

_ZH_STOP_CHARS = set("的了是在和与就都而及被把或并但也更又则若等该此们有无不未很最还且即")

_TOKEN_RE = re.compile(r"[a-z][a-z0-9\-]*|\d+(?:\.\d+)?%?|[\u4e00-\u9fff]+")


def _norm_refs(s: str) -> str:
    """小写 + 把 Figure/Fig/图 n 与 Table/Tab/表 n 统一成 fig n / tab n 记号，去掉千分位逗号。"""
    s = str(s or "").lower()
    s = re.sub(r"(?<![a-z0-9])(?:figures?|figs?\.?)\s*s?(\d+)", r"fig\1", s)
    s = re.sub(r"(?<![a-z0-9])(?:tables?|tabs?\.?)\s*(\d+)", r"tab\1", s)
    s = re.sub(r"图\s*(\d+)", r"fig\1", s)
    s = re.sub(r"(?<![代发报公课列外仪])表\s*(\d+)", r"tab\1", s)
    s = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", s)
    return s


def _tokens(s: str) -> list[str]:
    """内容词元：英文词（≥2 字符、去停用词）/ 数字 / 中文双字 bigram（去功能字）。"""
    out: list[str] = []
    for m in _TOKEN_RE.finditer(_norm_refs(s)):
        t = m.group(0)
        if "\u4e00" <= t[0] <= "\u9fff":
            run = t
            for w in _ZH_STOP_WORDS:
                run = run.replace(w, " ")
            run = "".join(" " if ch in _ZH_STOP_CHARS else ch for ch in run)
            for piece in run.split():
                if len(piece) == 2:
                    out.append(piece)
                elif len(piece) >= 3:
                    out.extend(piece[i:i + 2] for i in range(len(piece) - 1))
            continue
        if t[0].isdigit():
            out.append(t)
            continue
        if t in _EN_STOP or len(t) < 2:
            continue
        out.append(t)
    return out


def _plain(s: str) -> str:
    return re.sub(r"\s+", " ", str(s or "").lower()).strip()


def _clip(s: str, n: int = 80) -> str:
    s = _plain(str(s or ""))
    return s if len(s) <= n else s[:n] + "…"


def _is_numlike(t: str) -> bool:
    return t[0].isdigit() or bool(re.fullmatch(r"(?:fig|tab)\d+", t))


def _weight(t: str) -> float:
    if re.fullmatch(r"(?:fig|tab)\d+", t):
        return 2.5
    if t[0].isdigit():
        return 2.0
    return 1.0


def _soft_pairs(a: set[str], b: set[str]) -> list[tuple[str, str]]:
    """集合 a→b 的匹配对：先精确，再词干前缀（公共前缀≥4 且 ≥短词 60%）；数字/图表号只精确匹配。"""
    pairs: list[tuple[str, str]] = []
    used: set[str] = set()
    b_sorted = sorted(b, key=len, reverse=True)
    for x in sorted(a):
        if x in b and x not in used:
            pairs.append((x, x))
            used.add(x)
            continue
        if _is_numlike(x) or not x.isalpha():
            continue
        for y in b_sorted:
            if y in used or _is_numlike(y) or not y.isalpha():
                continue
            k = 0
            while k < min(len(x), len(y)) and x[k] == y[k]:
                k += 1
            if k >= 4 and k / min(len(x), len(y)) >= 0.6:
                pairs.append((x, y))
                used.add(y)
                break
    return pairs


def _sim(a_text: str, b_text: str, max_chars: int = 600) -> dict[str, Any]:
    """两段文本的相似度：加权软 Jaccard（关键词重叠）×0.7 + difflib 字符序列比 ×0.3。"""
    ta, tb = _tokens(a_text), _tokens(b_text)
    sa, sb = set(ta), set(tb)
    pairs = _soft_pairs(sa, sb)
    inter = sum(max(_weight(x), _weight(y)) for x, y in pairs)
    union = sum(_weight(t) for t in sa) + sum(_weight(t) for t in sb) - inter
    jac = inter / union if union else 0.0
    na, nb = _plain(a_text)[:max_chars], _plain(b_text)[:max_chars]
    seq = difflib.SequenceMatcher(None, na, nb).ratio() if na and nb else 0.0
    return {"jaccard": round(jac, 4), "seq_ratio": round(seq, 4),
            "shared": [x if x == y else f"{x}~{y}" for x, y in pairs][:12],
            "score": round(0.7 * jac + 0.3 * seq, 4)}


def _paragraphs(text: str) -> list[dict[str, Any]]:
    """→ [{idx, char, text}]：按空行切段；若只得一段且含换行，则按行切。"""
    text = str(text or "")
    parts = [(m.start() + len(m.group(0)) - len(m.group(0).lstrip()), m.group(0).strip())
             for m in re.finditer(r"\S.*?(?=\n\s*\n|\Z)", text, re.S)]
    if len(parts) <= 1 and "\n" in text.strip():
        parts = [(m.start(), m.group(0).strip()) for m in re.finditer(r"[^\n]+", text) if m.group(0).strip()]
    return [{"idx": i, "char": off, "text": t} for i, (off, t) in enumerate(parts)]


def _concat_sections(sections: dict) -> tuple[str, list[dict[str, Any]]]:
    """按给定顺序用空行拼接各节 → (全文, [{name, start, end}])。"""
    pieces: list[str] = []
    spans: list[dict[str, Any]] = []
    pos = 0
    for name, body in sections.items():
        body = str(body or "")
        spans.append({"name": str(name), "start": pos, "end": pos + len(body)})
        pieces.append(body)
        pos += len(body) + 2
    return "\n\n".join(pieces), spans


def _section_of(spans: list[dict[str, Any]], ch: int) -> str:
    for sp in spans:
        if sp["start"] <= ch <= sp["end"]:
            return sp["name"]
    return spans[-1]["name"] if spans else ""


def _para_index(paras: list[dict[str, Any]], ch: int) -> int:
    idx = 0
    for i, p in enumerate(paras):
        if p["char"] <= ch:
            idx = i
        else:
            break
    return idx


def _truthy(v: Any) -> bool:
    return v is True or v == 1 or (isinstance(v, str) and v.strip().lower() in {"true", "yes", "y", "1", "是"})


def _first_int(v: Any) -> int | None:
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return int(v)
    m = re.search(r"\d+", str(v))
    return int(m.group(0)) if m else None


def _first_float(v: Any) -> float | None:
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    m = re.search(r"\d+(?:\.\d+)?", str(v))
    return float(m.group(0)) if m else None


def _kw_hits(text: str, pattern: str, limit: int = 8) -> list[str]:
    return list(dict.fromkeys(m.group(0).lower() for m in re.finditer(pattern, text, re.I)))[:limit]


# ==================== 1. 图表叙事诊断 ====================

_LIST_TAIL = r"(?:\s*(?:,|，|、|and|&|–|—|-|to|至|到|和)\s*\d+)*"
_FIG_RE = re.compile(r"(?<![a-z])(?:figures?|figs?\.?)\s*s?(\d+)" + _LIST_TAIL + r"|图\s*(\d+)" + _LIST_TAIL, re.I)
_TAB_RE = re.compile(r"(?<![a-z])(?:tables?|tabs?\.?)\s*(\d+)" + _LIST_TAIL + r"|(?<![代发报公课列外仪])表\s*(\d+)" + _LIST_TAIL, re.I)
_CAPTION_RE = re.compile(
    r"^\s*(?:[#>_\s]|\*\*)*(?P<kind>figures?|figs?\.?|tables?|tabs?\.?|图|表)\s*(?P<num>\d+)[a-z]?\s*"
    r"(?:[.:：|—–]\s*(?:\*\*)?\s*\S|\*\*\s*\S|(?<=图\d)\s{1,3}(?!显示|给出|列出|展示|说明|汇总|总结|中|里|所示|和|与|及|至|到|~|～)"
    r"|(?<=表\d)\s{1,3}(?!显示|给出|列出|展示|说明|汇总|总结|中|里|所示|和|与|及|至|到|~|～))", re.I)
_CLAIM_RE = re.compile(
    r"\b(?:show(?:s|ed|n|ing)?|demonstrat(?:e|es|ed|ing)|reveal(?:s|ed|ing)?|indicat(?:e|es|ed|ing)|"
    r"significan(?:t|ce|tly)|improv(?:e|es|ed|ing)|increas(?:e|es|ed|ing)|decreas(?:e|es|ed|ing)|"
    r"reduc(?:e|es|ed|ing)|achiev(?:e|es|ed|ing)|outperform(?:s|ed|ing)?|confirm(?:s|ed|ing)?|"
    r"found|observ(?:e|es|ed|ing))\b|表明|显示|显著|提高|提升|降低|减少|优于|达到|证实|发现|观察到", re.I)
_SKIP_SECTION_RE = re.compile(
    r"abstract|摘要|reference|参考文献|bibliography|acknowledg|致谢|supplement|附录|appendix|caption|图注|表注|highlight|关键词|keyword", re.I)
_NEAR_CHARS = 400
_MIN_PARA = 25


def _mentions(text: str) -> list[dict[str, Any]]:
    """正文中的图表引用 → [{kind: fig|tab, number, char}]（按位置排序；"Figs. 2 and 3" 拆成两条）。"""
    out: list[dict[str, Any]] = []
    for rx in (_FIG_RE, _TAB_RE):
        for m in rx.finditer(text):
            head = re.match(r"[^\d]*(?:fig|tab)?[^\d]*", m.group(0).lower())
            kind = "tab" if re.search(r"tab|表", m.group(0)[:4].lower() + m.group(0)[:1]) else "fig"
            nums = re.findall(r"\d+", m.group(0))
            base = m.start() + (len(head.group(0)) if head else 0)
            for i, n in enumerate(nums):
                pos = text.find(n, base)
                out.append({"kind": kind, "number": int(n), "char": pos if pos >= 0 else m.start()})
                base = (pos + len(n)) if pos >= 0 else base
    return sorted(out, key=lambda d: d["char"])


def _caption_lines(text: str) -> list[dict[str, Any]]:
    """图表题注行（行首 Figure 1. / 图1 xxx 等）→ [{kind, number, char}]。"""
    out: list[dict[str, Any]] = []
    for m in re.finditer(r"[^\n]+", text):
        ln = m.group(0)
        cm = _CAPTION_RE.match(ln)
        if not cm:
            continue
        kind = "tab" if re.match(r"^\s*(?:[#>_\s]|\*\*)*(?:tables?|tabs?\.?|表)", ln, re.I) else "fig"
        out.append({"kind": kind, "number": int(cm.group("num")),
                    "char": m.start() + len(ln) - len(ln.lstrip()), "len": len(cm.group(0))})
    return out


def _parse_fig_id(fid: str) -> tuple[str, int | None]:
    """'Fig1'/'Figure 2a'/'图1'/'Table 3'/'T2' → (kind, number)；无法解析 → ('fig', None)。"""
    s = str(fid or "").strip().lower()
    m = re.match(r"^(?:table|tab|tbl|t)\.?\s*(\d+)", s) or re.search(r"表\s*(\d+)", s)
    if m:
        return "tab", int(m.group(1))
    m = re.match(r"^(?:figure|fig|f)\.?\s*(\d+)", s) or re.search(r"图\s*(\d+)", s)
    if m:
        return "fig", int(m.group(1))
    return "fig", None


def figure_narrative_diag(figure_refs: list, sections: dict) -> dict[str, Any]:
    """图表叙事诊断：图是否被正文引用、引用顺序是否合编号、图是否在首次引用附近、
    「有声称无图撑」的段落、孤儿图。

    figure_refs=[{id, caption?, first_mention_section?, mentioned_chars?}]；sections={节名: 文本}（按正文顺序）。
    正文引用以 sections 文本扫描为准；仅当文本扫不到时才用 mentioned_chars / first_mention_section 兜底。
    题注行（行首 "Figure 1. …"/"图1 …"）不算正文引用。

    返回键：
      ok, n_figures, figures[{id, kind, number, cited, mention_source, n_mentions, mention_chars,
        first_mention_char, first_mention_section, declared_section, sections_mentioned, caption_like_lines,
        proximity(near|far|no_declaration|declared_not_cited)}],
      order{fig|tab: {expected, observed, out_of_order, numbering_gaps}},
      per_section{节名: {paragraphs, claim_paragraphs, supported_paragraphs, figure_refs, unsupported_paragraphs}},
      issues[{type, severity(high|medium|low), location, suggestion}],
      summary{n_cited, n_orphan, n_out_of_order, n_far, n_unsupported_paragraphs, citation_rate, support_rate},
      verdict
    """
    refs = [r for r in (figure_refs or []) if isinstance(r, dict) and str(r.get("id") or "").strip()]
    secs = {str(k): str(v or "") for k, v in (sections or {}).items() if str(v or "").strip()}
    if not refs:
        return {"ok": False, "error": "figure_refs 为空"}
    if not secs:
        return {"ok": False, "error": "sections 为空"}
    full, spans = _concat_sections(secs)
    paras = _paragraphs(full)
    caps = _caption_lines(full)
    cap_spans = [(c["char"], c["char"] + c["len"]) for c in caps]
    cap_paras = {_para_index(paras, c["char"]) for c in caps}
    mentions = [m for m in _mentions(full) if not any(a <= m["char"] < b for a, b in cap_spans)]
    issues: list[dict[str, Any]] = []
    figures: list[dict[str, Any]] = []

    for r in refs:
        fid = str(r.get("id")).strip()
        kind, num = _parse_fig_id(fid)
        if num is not None:
            ms = [m for m in mentions if m["kind"] == kind and m["number"] == num]
        else:
            ms = [{"kind": kind, "number": None, "char": m.start()}
                  for m in re.finditer(re.escape(fid.lower()), full.lower())]
        source = "text"
        if not ms:
            provided = []
            for c in (r.get("mentioned_chars") or []):
                v = _first_int(c)
                if v is not None:
                    provided.append(v)
            if provided:
                ms = [{"kind": kind, "number": num, "char": c} for c in sorted(provided)]
                source = "provided"
        decls = [c for c in caps if c["kind"] == kind and (num is None or c["number"] == num)]
        first = ms[0] if ms else None
        declared = r.get("first_mention_section") or None
        first_sec = _section_of(spans, first["char"]) if first else declared
        sec_list = list(dict.fromkeys(_section_of(spans, m["char"]) for m in ms)) if ms else []
        if first and decls:
            dch = min(decls, key=lambda c: abs(c["char"] - first["char"]))["char"]
            same_para = _para_index(paras, dch) == _para_index(paras, first["char"])
            proximity = "near" if same_para or abs(dch - first["char"]) <= _NEAR_CHARS else "far"
        elif decls:
            proximity = "declared_not_cited"
        else:
            proximity = "no_declaration"
        figures.append({
            "id": fid, "kind": kind, "number": num, "cited": bool(ms), "mention_source": source,
            "n_mentions": len(ms), "mention_chars": [m["char"] for m in ms][:10],
            "first_mention_char": first["char"] if first else None,
            "first_mention_section": first_sec, "declared_section": declared,
            "sections_mentioned": sec_list, "caption_like_lines": len(decls), "proximity": proximity,
        })

    order: dict[str, Any] = {}
    for kind, label in (("fig", "Fig"), ("tab", "Table")):
        same = [f for f in figures if f["kind"] == kind and f["number"] is not None]
        cited = sorted((f for f in same if f["cited"]), key=lambda f: f["number"])
        out_of_order = [f["id"] for f in cited
                        if any(f["first_mention_char"] > g["first_mention_char"] for g in cited if g["number"] > f["number"])]
        nums = sorted(f["number"] for f in same)
        gaps = [n for n in range(nums[0], nums[-1] + 1) if n not in nums] if nums else []
        order[kind] = {"expected": [f["id"] for f in cited],
                       "observed": [f["id"] for f in sorted(cited, key=lambda f: f["first_mention_char"])],
                       "out_of_order": out_of_order, "numbering_gaps": gaps}
        for fid in out_of_order[:5]:
            issues.append({"type": "out_of_order", "severity": "medium", "location": fid,
                           "suggestion": "首次引用顺序与编号不一致：调整正文引用先后，或按出现顺序重排图号"})
        for n in gaps[:5]:
            issues.append({"type": "numbering_gap", "severity": "low", "location": f"{label}{n}",
                           "suggestion": f"编号不连续：清单里没有 {label}{n}，核对是否漏登记或编号错误"})

    per_section: dict[str, Any] = {}
    n_unsupported = 0
    for sp in spans:
        name = sp["name"]
        ps = [p for p in paras if sp["start"] <= p["char"] <= sp["end"]]
        info: dict[str, Any] = {"paragraphs": len(ps), "claim_paragraphs": 0, "supported_paragraphs": 0,
                                "figure_refs": [], "unsupported_paragraphs": []}
        ref_set: list[str] = []
        for p in ps:
            here = _mentions(p["text"])
            for m in here:
                lab = f"{'Fig' if m['kind'] == 'fig' else 'Table'}{m['number']}"
                if lab not in ref_set:
                    ref_set.append(lab)
            if len(p["text"]) < _MIN_PARA or p["idx"] in cap_paras or _SKIP_SECTION_RE.search(name):
                continue
            claims = sorted({m.group(0).lower() for m in _CLAIM_RE.finditer(p["text"])})
            if not claims:
                continue
            info["claim_paragraphs"] += 1
            if here:
                info["supported_paragraphs"] += 1
                continue
            info["unsupported_paragraphs"].append({"paragraph": p["idx"] + 1, "snippet": _clip(p["text"]),
                                                   "claim_words": claims[:5]})
        info["figure_refs"] = ref_set
        n_unsupported += len(info["unsupported_paragraphs"])
        per_section[name] = info
    for name, info in per_section.items():
        is_discussion = bool(re.search(r"discussion|conclusion|讨论|结论|总结", name, re.I))
        for u in info["unsupported_paragraphs"]:
            if sum(1 for i in issues if i["type"] == "unsupported_claim") >= 10:
                break
            issues.append({"type": "unsupported_claim", "severity": "low" if is_discussion else "medium",
                           "location": f"{name} ¶{u['paragraph']}",
                           "suggestion": (f"段落有结果声称（{', '.join(u['claim_words'][:3])}）但未引用任何图/表："
                                          + ("讨论/结论章重述结果时建议回指图号（如「Figure 2）」）" if is_discussion
                                             else "补「如图 n 所示」或删去无证据的声称"))})
        info["support_rate"] = round(info["supported_paragraphs"] / info["claim_paragraphs"], 3) if info["claim_paragraphs"] else None

    for f in figures:
        if not f["cited"]:
            issues.append({"type": "orphan_figure", "severity": "high", "location": f["id"],
                           "suggestion": ("图已在正文出现题注但从未被引用：在 Results 对应段落补引用"
                                          if f["proximity"] == "declared_not_cited"
                                          else "从未被正文引用（孤儿图）：在首次讨论该结果的段落引用它，或删除该图")})
        elif f["proximity"] == "far":
            issues.append({"type": "figure_far_from_mention", "severity": "medium", "location": f["id"],
                           "suggestion": "图（题注）离首次引用超过一段：把图移到首次引用的同段/邻段，或调整排版位置"})

    n_cited = sum(1 for f in figures if f["cited"])
    n_far = sum(1 for f in figures if f["proximity"] == "far")
    claim_total = sum(i["claim_paragraphs"] for i in per_section.values())
    sup_total = sum(i["supported_paragraphs"] for i in per_section.values())
    sev_rank = {"high": 0, "medium": 1, "low": 2}
    issues.sort(key=lambda i: sev_rank.get(i["severity"], 3))
    summary = {"n_cited": n_cited, "n_orphan": len(figures) - n_cited,
               "n_out_of_order": len(order["fig"]["out_of_order"]) + len(order["tab"]["out_of_order"]),
               "n_far": n_far, "n_unsupported_paragraphs": n_unsupported,
               "citation_rate": round(n_cited / len(figures), 3),
               "support_rate": round(sup_total / claim_total, 3) if claim_total else None}
    verdict = (f"{n_cited}/{len(figures)} 张被引用；孤儿图 {summary['n_orphan']}；"
               f"顺序错位 {summary['n_out_of_order']}；无图支撑的声称段 {n_unsupported}")
    return {"ok": True, "n_figures": len(figures), "figures": figures, "order": order,
            "per_section": per_section, "issues": issues, "summary": summary, "verdict": verdict}


# ==================== 2. 贡献-证据对齐 ====================

_STRONG = 0.30
_WEAK = 0.12


def _level(score: float) -> str:
    return "strong" if score >= _STRONG else "weak" if score >= _WEAK else "none"


def contribution_evidence_map(claims: list, evidence: list) -> dict[str, Any]:
    """贡献-证据对齐：用关键词重叠（软 Jaccard）+ difflib 序列比把每条 claim 匹配到证据。

    claims=[{id, text, section?}]；evidence=[{id, kind: figure|table|experiment|proof|citation, ref, summary}]。
    得分 = 0.7×加权软 Jaccard + 0.3×SequenceMatcher.ratio；数字与图表号权重加倍。
    coverage：strong ≥ 0.30，weak ≥ 0.12，否则 none。

    返回键：
      ok, thresholds{strong, weak},
      claims[{id, section, text, coverage, best{evidence_id, kind, ref, score, shared_keywords},
              matches[按分排序, ≥weak]}],
      orphan_evidence[{id, kind, ref, best_claim, best_score}], matrix{claim_id: {evidence_id: score}},
      coverage{strong, weak, none, n_claims, strong_rate, weighted_rate},
      issues[{type, severity, location, suggestion}], verdict
    """
    cl = [c for c in (claims or []) if isinstance(c, dict) and str(c.get("text") or "").strip()]
    ev = [e for e in (evidence or []) if isinstance(e, dict)
          and (str(e.get("summary") or "").strip() or str(e.get("ref") or "").strip())]
    if not cl:
        return {"ok": False, "error": "claims 为空"}
    if not ev:
        return {"ok": False, "error": "evidence 为空"}
    ev_text = [f"{e.get('ref', '')} {e.get('summary', '')}" for e in ev]
    ev_best = [0.0] * len(ev)
    ev_best_claim: list[Any] = [None] * len(ev)
    matrix: dict[str, Any] = {}
    rows: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    for c in cl:
        cid = c.get("id", len(rows))
        row: dict[str, Any] = {}
        matches: list[dict[str, Any]] = []
        for i, e in enumerate(ev):
            s = _sim(c["text"], ev_text[i])
            eid = e.get("id", i)
            row[str(eid)] = s["score"]
            if s["score"] >= _WEAK:
                matches.append({"evidence_id": eid, "kind": e.get("kind"), "ref": e.get("ref"),
                                "score": s["score"], "shared_keywords": s["shared"], "level": _level(s["score"])})
            if s["score"] > ev_best[i]:
                ev_best[i] = s["score"]
                ev_best_claim[i] = cid
        matches.sort(key=lambda m: -m["score"])
        best = matches[0] if matches else None
        cov = best["level"] if best else "none"
        matrix[str(cid)] = row
        rows.append({"id": cid, "section": c.get("section"), "text": _clip(c["text"], 100),
                     "coverage": cov, "best": best, "matches": matches[:3]})
        if cov == "none":
            issues.append({"type": "claim_without_evidence", "severity": "high", "location": str(cid),
                           "suggestion": "该贡献没有任何证据支撑（最高相似度 < %.2f）：补充实验/图/表或引用，或删弱该主张" % _WEAK})
        elif cov == "weak":
            issues.append({"type": "claim_weakly_supported", "severity": "medium", "location": str(cid),
                           "suggestion": f"最相近证据仅弱相关（{best['evidence_id']}，{best['score']:.2f}）：核对是否真能支撑，或补更直接的证据"})
    orphans = [{"id": e.get("id", i), "kind": e.get("kind"), "ref": e.get("ref"),
                "best_claim": ev_best_claim[i], "best_score": round(ev_best[i], 3)}
               for i, e in enumerate(ev) if ev_best[i] < _WEAK]
    for o in orphans:
        issues.append({"type": "orphan_evidence", "severity": "medium", "location": str(o["id"]),
                       "suggestion": "该证据没有被任何贡献使用：在 Results/贡献陈述中引用它，或移到附录"})
    cnt = Counter(r["coverage"] for r in rows)
    n = len(rows)
    coverage = {"strong": cnt["strong"], "weak": cnt["weak"], "none": cnt["none"], "n_claims": n,
                "strong_rate": round(cnt["strong"] / n, 3),
                "weighted_rate": round((cnt["strong"] + 0.5 * cnt["weak"]) / n, 3)}
    return {"ok": True, "thresholds": {"strong": _STRONG, "weak": _WEAK}, "claims": rows,
            "orphan_evidence": orphans, "matrix": matrix, "coverage": coverage, "issues": issues,
            "verdict": f"强支撑 {cnt['strong']}/{n}，弱 {cnt['weak']}，无证据 {cnt['none']}；孤儿证据 {len(orphans)}"}


# ==================== 3. 讨论章局限完备度 ====================

_DESIGN_PATTERNS: list[tuple[str, str]] = [
    ("rct", r"\brct\b|randomi[sz]ed|randomi[sz]ed controlled|clinical trial|\btrial\b|随机对照|随机分组|随机试验|随机化"),
    ("case-control", r"case[- ]control|病例对照"),
    ("cross-sectional", r"cross[- ]?sectional|横断面|现况调查|横断研究"),
    ("longitudinal", r"longitudinal|cohort|panel|follow[- ]up study|prospective|队列|纵向|随访研究"),
    ("meta-analysis", r"meta[- ]?analysis|systematic review|荟萃|meta分析|系统评价|系统综述"),
    ("quasi", r"quasi[- ]?experiment|pre[- ]?post|非随机对照|类实验|自身前后对照"),
    ("qualitative", r"qualitative|interview|focus group|访谈|定性研究|质性研究"),
    ("in_vitro", r"in vitro|cell[- ]?based|细胞实验|体外实验|体外"),
    ("in_silico", r"in silico|simulation study|computational|模拟研究|仿真|计算实验|数值实验"),
    ("case-series", r"case series|病例系列"),
]
_MODEL_PATTERNS: list[tuple[str, str]] = [
    ("in_silico", r"in[_ -]?silico|simulat|computational|计算|仿真|模拟"),
    ("animal", r"animal|mice|mouse|\brats?\b|rodent|primate|in vivo|动物|小鼠|大鼠|猴|犬|兔|在体|体内"),
    ("in_vitro", r"in vitro|cell|细胞|体外"),
    ("human", r"human|clinical|patient|participant|subject|volunteer|人|临床|患者|受试者|人群"),
]
_LIMIT_KW = r"limitation|limited by|caveat|shortcoming|局限|不足|缺陷|受限|欠缺"
_RULES: dict[str, dict[str, str]] = {
    "causal_inference": {"label": "因果推断局限", "severity": "high",
                         "kw": r"causal|causation|cannot (?:infer|establish|conclude|determine)|reverse caus|temporal(?:ity| order| relationship)|因果|不能推断|无法推断|反向因果|时序|时间顺序",
                         "suggest": "说明观察性设计不能做因果推断（如「cannot infer causality / 不能推断因果」）"},
    "confounding": {"label": "未测混杂", "severity": "medium",
                    "kw": r"confound|unmeasured|residual|混杂|未测量|未控制|残余",
                    "suggest": "提及未测量/残余混杂（confounding）"},
    "attrition": {"label": "失访/脱落", "severity": "medium",
                  "kw": r"attrition|drop[- ]?out|lost to follow|loss to follow|retention|失访|脱落|流失|保留率",
                  "suggest": "报告失访/脱落及其影响"},
    "adherence": {"label": "依从性", "severity": "medium",
                  "kw": r"adher|complian|fidelity|contamination|drop-in|依从|执行偏差|沾染",
                  "suggest": "提及依从性/执行偏差"},
    "rct_generalizability": {"label": "试验人群外推性", "severity": "medium",
                             "kw": r"generaliz|generalis|external validity|inclusion criteria|highly selected|representat|外推|推广|入组|代表性|外部效度|普适",
                             "suggest": "说明严格入组标准下结果向普通患者的外推性"},
    "recall_bias": {"label": "回忆偏倚", "severity": "medium",
                    "kw": r"recall bias|remember|memor|回忆偏倚|记忆偏倚|回忆",
                    "suggest": "病例对照设计应交代回忆偏倚"},
    "sample_size": {"label": "样本量/统计功效", "severity": "high",
                    "kw": r"power|underpower|sample size|small sample|limited sample|insufficient|功效|效能|样本量|样本较|样本有限|样本偏小|统计效力|检验效能",
                    "suggest": "说明样本量对统计功效/精度的影响"},
    "single_site": {"label": "单中心外推性", "severity": "high",
                    "kw": r"single[- ]cent|single[- ]site|single instit|one cent|generaliz|generalis|external validity|transportab|representat|单中心|单一中心|外推|推广|代表性|外部效度|普适",
                    "suggest": "单中心研究应说明外推性受限"},
    "generalizability_selection": {"label": "样本选择/外推性", "severity": "medium",
                                   "kw": r"convenience|volunteer|selection bias|self[- ]select|recruit|方便抽样|自愿|选择偏倚|招募|generaliz|外推|推广|代表性",
                                   "suggest": "说明方便抽样/自愿者带来的选择偏倚与外推性"},
    "blinding": {"label": "盲法缺失", "severity": "medium",
                 "kw": r"blind|performance bias|detection bias|expectancy|open[- ]label|盲|施盲|非盲|期望偏倚",
                 "suggest": "单盲/开放设计应提及绩效偏倚或期望效应"},
    "reporting_bias": {"label": "报告偏倚", "severity": "medium",
                       "kw": r"self[- ]?report|subjective|recall|social desirab|report(?:ing)? bias|misreport|overreport|underreport|自报|自我报告|自我评定|主观|报告偏倚|回忆偏倚|社会期望|漏报|多报",
                       "suggest": "自报数据应提及报告偏倚/主观性"},
    "translational": {"label": "转化局限", "severity": "high",
                      "kw": r"translat|translate|species|animal model|human patients|clinical setting|in vivo|转化|动物模型|物种|人体|临床应用|跨物种",
                      "suggest": "动物/体外研究应说明向人体转化的局限"},
    "simulation_reality": {"label": "模拟与真实差距", "severity": "high",
                           "kw": r"simulat|real[- ]world|empirical|benchmark|synthetic|assumption|simplif|模拟|仿真|真实世界|真实数据|实际|经验验证|假设|简化|合成数据",
                           "suggest": "计算/仿真研究应说明与真实世界数据的差距及经验验证需求"},
    "retrospective_data": {"label": "回顾性数据质量", "severity": "medium",
                           "kw": r"retrospect|missing data|data quality|chart|回顾性|数据质量|缺失|病历",
                           "suggest": "回顾性设计应提及数据缺失/质量"},
    "short_followup": {"label": "随访时长", "severity": "medium",
                       "kw": r"duration|short[- ]term|long[- ]term|follow[- ]up period|extended follow|随访时间|随访时长|随访期|长期|短期",
                       "suggest": "短期随访应说明长期效果未知"},
    "heterogeneity": {"label": "异质性/发表偏倚", "severity": "medium",
                      "kw": r"heterogen|publication bias|异质性|发表偏倚",
                      "suggest": "Meta 分析应提及异质性与发表偏倚"},
    "researcher_subjectivity": {"label": "研究者主观性", "severity": "medium",
                                "kw": r"subjectiv|reflexiv|interpret|researcher bias|coder|inter[- ]rater|主观|反思|解释|编码者|研究者偏倚|评分者",
                                "suggest": "定性研究应交代研究者主观性与解释偏差"},
}


def _match_first(s: str, patterns: list[tuple[str, str]]) -> str:
    for key, pat in patterns:
        if re.search(pat, s, re.I):
            return key
    return ""


def _design_facts(sd: dict) -> dict[str, Any]:
    design_raw = str(sd.get("design") or sd.get("study_design") or sd.get("type") or "")
    design = _match_first(design_raw.lower(), _DESIGN_PATTERNS)
    n = _first_int(sd.get("sample_size", sd.get("n", sd.get("n_participants"))))
    sites = _first_int(sd.get("n_sites", sd.get("sites", sd.get("n_centers", sd.get("n_centres")))))
    if sites is None and _truthy(sd.get("single_center")):
        sites = 1
    blinding = str(sd.get("blinding") or "").lower()
    double = _truthy(sd.get("double_blind")) or blinding in {"double", "double-blind", "triple"}
    single_blind = (not double) and (_truthy(sd.get("single_blind"))
                                     or blinding in {"single", "single-blind", "none", "open", "open-label", "unblinded"})
    self_report = _truthy(sd.get("self_report", sd.get("self_reported")))
    model = _match_first(str(sd.get("model") or "").lower(), _MODEL_PATTERNS)
    if not model:
        model = "in_silico" if design == "in_silico" else ("human" if design in {
            "rct", "cross-sectional", "longitudinal", "case-control", "case-series", "quasi", "meta-analysis", "qualitative"} else "")
    retrospective = _truthy(sd.get("retrospective"))
    convenience = _truthy(sd.get("convenience_sample"))
    duration = _first_float(sd.get("duration_weeks", sd.get("followup_weeks")))
    short_followup = _truthy(sd.get("short_followup")) or (
        duration is not None and duration < 12 and design in {"longitudinal", "rct"})
    return {"design": design, "design_raw": design_raw, "sample_size": n, "n_sites": sites,
            "single_blind": single_blind, "double_blind": double, "self_report": self_report,
            "model": model, "retrospective": retrospective, "convenience_sample": convenience,
            "duration_weeks": duration, "short_followup": short_followup}


def _expected_limitations(f: dict[str, Any]) -> list[dict[str, Any]]:
    d = f["design"]
    out: list[dict[str, Any]] = []
    seen: set[str] = set()

    def add(rid: str, trigger: str, severity: str | None = None) -> None:
        if rid in seen:
            return
        seen.add(rid)
        rule = dict(_RULES[rid])
        if severity:
            rule["severity"] = severity
        rule["id"] = rid
        rule["trigger"] = trigger
        out.append(rule)

    if d in {"cross-sectional", "case-control", "quasi", "in_vitro", "in_silico"}:
        add("causal_inference", f"设计为 {d}")
    if d in {"cross-sectional", "longitudinal", "case-control", "quasi", "case-series"}:
        add("confounding", f"观察性设计（{d}）")
    if d in {"longitudinal", "rct"}:
        add("attrition", f"纵向随访设计（{d}）")
    if d == "rct":
        add("adherence", "RCT 应交代依从性")
        add("rct_generalizability", "RCT 入组人群通常高度选择")
    if d == "case-control":
        add("recall_bias", "病例对照设计")
    if d == "meta-analysis":
        add("heterogeneity", "Meta 分析")
    if d == "qualitative":
        add("researcher_subjectivity", "定性研究")
        add("generalizability_selection", "定性研究样本通常小且目的性抽样")
    n = f["sample_size"]
    if n is not None:
        if n < 30:
            add("sample_size", f"样本量 n={n} < 30 → 统计功效不足", "high")
        elif n < 100:
            add("sample_size", f"样本量 n={n} 偏小 → 估计精度有限", "medium")
    if f["n_sites"] == 1:
        add("single_site", "单中心（n_sites=1）")
    if f["single_blind"]:
        add("blinding", "单盲/开放设计")
    if f["self_report"]:
        add("reporting_bias", "自报数据")
    if f["convenience_sample"]:
        add("generalizability_selection", "方便抽样")
    if f["model"] in {"animal", "in_vitro"}:
        add("translational", f"模型为 {f['model']} → 向人体转化")
    if f["model"] == "in_silico" or d == "in_silico":
        add("simulation_reality", "计算/仿真研究")
    if f["retrospective"]:
        add("retrospective_data", "回顾性数据")
    if f["short_followup"]:
        add("short_followup", "随访时长短（<12 周）")
    return out


def limitations_coverage(discussion_text: str, study_design: dict) -> dict[str, Any]:
    """讨论章局限完备度：按研究设计推出「应提及的局限类别」，与 discussion 文本做关键词匹配。

    study_design 支持：sample_size/n, design, n_sites/sites/single_center, single_blind/double_blind/blinding,
    self_report, model, retrospective, convenience_sample, duration_weeks, short_followup（值中英文皆可）。

    返回键：
      ok, has_limitations_statement, limitations_paragraph_found, design{...规范化后的设计事实},
      expected_n, covered[{id, label, severity, trigger, matched_keywords}],
      missing[{id, label, severity, trigger, suggest}], coverage(0-1；无可推类别时 None),
      issues[{type, severity, location, suggestion}], verdict
    """
    text = str(discussion_text or "")
    sd = study_design if isinstance(study_design, dict) else {}
    if not text.strip():
        return {"ok": False, "error": "discussion_text 为空"}
    if not sd:
        return {"ok": False, "error": "study_design 为空"}
    facts = _design_facts(sd)
    expected = _expected_limitations(facts)
    covered: list[dict[str, Any]] = []
    missing: list[dict[str, Any]] = []
    for rule in expected:
        hits = _kw_hits(text, rule["kw"])
        entry = {"id": rule["id"], "label": rule["label"], "severity": rule["severity"],
                 "trigger": rule["trigger"], "matched_keywords": hits}
        if hits:
            covered.append(entry)
        else:
            entry["suggest"] = rule["suggest"]
            missing.append(entry)
    limit_hits = _kw_hits(text, _LIMIT_KW)
    paras = _paragraphs(text)
    para_found = any(_kw_hits(p["text"], _LIMIT_KW) for p in paras)
    has_stmt = bool(limit_hits)
    issues: list[dict[str, Any]] = []
    if not has_stmt:
        issues.append({"type": "no_limitations_statement", "severity": "high", "location": "Discussion",
                       "suggestion": "讨论章没有任何 limitation/局限 字样：加一段明确的 Limitations 段落"})
    sev_rank = {"high": 0, "medium": 1, "low": 2}
    missing.sort(key=lambda m: sev_rank.get(m["severity"], 3))
    for m in missing:
        issues.append({"type": "missing_limitation", "severity": m["severity"], "location": m["id"],
                       "suggestion": f"{m['label']}（{m['trigger']}）：{m['suggest']}"})
    n = len(expected)
    cov = round(len(covered) / n, 3) if n else None
    verdict = ("未能从 study_design 推出任何局限类别，请补充 design/sample_size 等字段" if not n else
               "局限交代完备" if cov is not None and cov >= 0.8 else
               "部分局限未交代" if cov is not None and cov >= 0.5 else "局限严重缺失")
    return {"ok": True, "has_limitations_statement": has_stmt, "limitations_paragraph_found": para_found,
            "design": facts, "expected_n": n, "covered": covered, "missing": missing,
            "coverage": cov, "issues": issues, "verdict": verdict}


# ==================== 4. 摘要-结论一致性 ====================

_CITE_RE = re.compile(r"\[\d+(?:\s*[,–\-]\s*\d+)*\]")
_NUM_BODY_RE = re.compile(r"(?<![A-Za-z0-9.\-])(\d+(?:\.\d+)?)\s*-?\s*(%|fold|×|x\b|倍)?(?![A-Za-z0-9])")
_STRENGTH: list[tuple[int, str, str]] = [
    (3, "strong", r"\bprov(?:e|es|ed|en|ing)\b|\bproof\b|\bdemonstrat(?:e|es|ed|ing)\b|\bconfirm(?:s|ed|ing)?\b|"
                  r"\bestablish(?:es|ed|ing)?\b|\bdefinitiv(?:e|ely)\b|\bconclusiv(?:e|ely)\b|\bcertainly\b|\bundeniabl(?:y|e)\b|"
                  r"证明|证实|确证|确立|无疑|必然|毫无疑问"),
    (2, "medium", r"\bshow(?:s|ed|ing)?\b|\breveal(?:s|ed|ing)?\b|\bindicat(?:e|es|ed|ing)\b|\bfound\b|\bobtained\b|"
                  r"\bachiev(?:e|es|ed|ing)\b|\boutperform(?:s|ed|ing)?\b|表明|显示|揭示|发现|观察到|优于|达到"),
    (1, "weak", r"\bsuggest(?:s|ed|ing)?\b|\bmay\b|\bmight\b|\bcould\b|\bpossibl(?:y|e)\b|\blikely\b|\bpotentially\b|"
                r"\bappears? to\b|\bseems? to\b|\btends? to\b|\bpartial(?:ly)?\b|\bpreliminary\b|可能|提示|似乎|或许|倾向|一定程度|有望|或将|初步"),
]
_FUTURE_RE = re.compile(r"future|further (?:work|stud|research)|next step|limitation|caveat|未来|后续|进一步|展望|局限|不足", re.I)


def _fmt_num(raw: str) -> str:
    return f"{float(raw):.6g}"


def _numbers(text: str) -> list[dict[str, Any]]:
    """抽取正文数字（去引用/图表号/年份/单词内数字），→ [{raw, value, unit(%|fold|''), context}]。"""
    s = str(text or "")
    s = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", s)
    s = re.sub(r"(?<![a-z])(?:figures?|figs?\.?|tables?|tabs?\.?)\s*s?\d+[a-z]?", " ", s, flags=re.I)
    s = re.sub(r"[图表]\s*\d+[a-z]?", " ", s)
    s = _CITE_RE.sub(" ", s)
    out: list[dict[str, Any]] = []
    for m in _NUM_BODY_RE.finditer(s):
        raw, unit = m.group(1), (m.group(2) or "")
        if not unit and re.fullmatch(r"(?:19|20)\d{2}", raw):
            continue  # 裸年份
        unit_n = {"%": "%", "fold": "fold", "×": "fold", "x": "fold", "倍": "fold"}.get(unit.strip(), "")
        out.append({"raw": (raw + unit).strip(), "value": _fmt_num(raw), "unit": unit_n,
                    "context": s[max(0, m.start() - 30):m.end() + 30].strip()})
    return out


def _stance(text: str) -> dict[str, Any]:
    words: list[str] = []
    levels: list[int] = []
    per_level: dict[str, list[str]] = {"strong": [], "medium": [], "weak": []}
    for lvl, name, pat in _STRENGTH:
        hits = _kw_hits(text, pat, limit=20)
        per_level[name] = hits
        words.extend(hits)
        levels.extend([lvl] * len(hits))
    mx = max(levels) if levels else 0
    return {"max_level": mx, "max": round(mx / 3, 3), "mean": round(sum(levels) / len(levels) / 3, 3) if levels else 0.0,
            "words": words[:12], "by_level": per_level, "stance": ("strong" if mx == 3 else "medium" if mx == 2 else "weak" if mx == 1 else "none")}


def abstract_conclusion_consistency(abstract: str, conclusion: str, results_numbers: list = []) -> dict[str, Any]:
    """摘要-结论一致性：数字是否一致、结论强度词是否摘要≥结论（摘要不应更强）、结论是否含摘要没有的新主张。

    results_numbers（可选）：Results 中出现过的数字/百分比（数值或字符串），用于核对两段数字是否有据。

    返回键：
      ok, abstract_numbers[{raw, value, unit, context}], conclusion_numbers[...],
      number_mismatch{shared, abstract_only, conclusion_only, not_in_results(仅当给了 results_numbers)},
      strength{abstract:{max_level, max(0-1), mean, words, stance}, conclusion:{...}},
      strength_ok(bool), abstract_stronger(bool),
      new_claims[{sentence, overlap, n_keywords}], keyword_overlap,
      consistency_score(0-1), issues[{type, severity, location, suggestion}], verdict
    """
    ab, co = str(abstract or "").strip(), str(conclusion or "").strip()
    if not ab:
        return {"ok": False, "error": "abstract 为空"}
    if not co:
        return {"ok": False, "error": "conclusion 为空"}
    ab_nums, co_nums = _numbers(ab), _numbers(co)
    ab_vals = {n["value"] for n in ab_nums}
    co_vals = {n["value"] for n in co_nums}
    shared = sorted(ab_vals & co_vals, key=lambda v: float(v))
    ab_only = [n for n in ab_nums if n["value"] not in co_vals]
    co_only = [n for n in co_nums if n["value"] not in ab_vals]
    mismatch: dict[str, Any] = {"shared": shared, "abstract_only": ab_only, "conclusion_only": co_only}
    issues: list[dict[str, Any]] = []
    if results_numbers:
        res_vals: set[str] = set()
        for r in results_numbers:
            m = re.search(r"\d+(?:\.\d+)?", str(r))
            if m:
                res_vals.add(_fmt_num(m.group(0)))
        bad = [n for n in ab_nums + co_nums if n["value"] not in res_vals]
        mismatch["not_in_results"] = bad
        for n in bad[:8]:
            where = "abstract" if n in ab_nums else "conclusion"
            issues.append({"type": "number_not_in_results", "severity": "high", "location": f"{where}: {n['raw']}",
                           "suggestion": f"数字 {n['raw']} 在 Results 数字清单里找不到：核对是否抄错或 Results 漏报"})
    if co_only:
        issues.append({"type": "conclusion_new_numbers", "severity": "medium",
                       "location": "conclusion: " + ", ".join(n["raw"] for n in co_only[:5]),
                       "suggestion": "结论出现摘要没有的数字：结论不应引入摘要/结果未报告的新数值，核对是否与摘要数字矛盾"})
    if ab_only:
        issues.append({"type": "abstract_numbers_absent_in_conclusion", "severity": "low",
                       "location": "abstract: " + ", ".join(n["raw"] for n in ab_only[:5]),
                       "suggestion": "摘要中的数字未在结论重现（可接受，但若同一指标数值不同即为不一致）"})
    st_ab, st_co = _stance(ab), _stance(co)
    abstract_stronger = st_ab["max_level"] > st_co["max_level"]
    strength_ok = not abstract_stronger
    if abstract_stronger:
        issues.append({"type": "abstract_overclaims", "severity": "high", "location": "abstract",
                       "suggestion": f"摘要措辞（{', '.join(st_ab['words'][:3])}）强于结论（{', '.join(st_co['words'][:3]) or '无强度词'}）：摘要不应比结论更肯定，降级为 suggest/may/可能"})
    if st_co["max_level"] == 0:
        issues.append({"type": "conclusion_no_stance", "severity": "low", "location": "conclusion",
                       "suggestion": "结论没有任何强度词（prove/show/suggest…）：读者无法判断主张的确定程度"})
    elif st_ab["max_level"] - st_co["max_level"] >= 1 and st_ab["mean"] > st_co["mean"] + 0.3:
        issues.append({"type": "abstract_tone_stronger", "severity": "medium", "location": "abstract",
                       "suggestion": "摘要整体语气比结论更强：统一两处措辞"})
    ab_tokens = set(_tokens(ab))
    new_claims: list[dict[str, Any]] = []
    sents = [s.strip() for s in re.split(r"(?<=[.!?。！？])\s*", co) if len(s.strip()) >= 20]
    for s in sents:
        if _FUTURE_RE.search(s):
            continue
        toks = set(_tokens(s))
        if len(toks) < 4:
            continue
        pairs = _soft_pairs(toks, ab_tokens)
        inter = sum(max(_weight(x), _weight(y)) for x, y in pairs)
        union = sum(_weight(t) for t in toks) + sum(_weight(t) for t in ab_tokens) - inter
        jac = inter / union if union else 0.0
        if jac < 0.10:
            new_claims.append({"sentence": _clip(s, 120), "overlap": round(jac, 3), "n_keywords": len(toks)})
    for nc in new_claims[:5]:
        issues.append({"type": "conclusion_new_claim", "severity": "low", "location": "conclusion",
                       "suggestion": f"结论句与摘要几乎无关键词重叠（{nc['overlap']:.2f}）：“{_clip(nc['sentence'], 60)}” — 新主张应先在摘要或结果中出现"})
    kw_overlap = _sim(ab, co)
    score = 1.0
    score -= 0.4 if abstract_stronger else 0.0
    score -= 0.2 if co_only else 0.0
    score -= 0.1 if ab_only else 0.0
    score -= min(0.3, 0.1 * len(new_claims))
    if results_numbers and mismatch.get("not_in_results"):
        score -= 0.2
    score = round(max(0.0, min(1.0, score)), 3)
    sev_rank = {"high": 0, "medium": 1, "low": 2}
    issues.sort(key=lambda i: sev_rank.get(i["severity"], 3))
    verdict = ("一致" if score >= 0.9 and not abstract_stronger else
               "基本一致，见问题清单" if score >= 0.6 else "存在明显不一致")
    return {"ok": True, "abstract_numbers": ab_nums, "conclusion_numbers": co_nums, "number_mismatch": mismatch,
            "strength": {"abstract": st_ab, "conclusion": st_co}, "strength_ok": strength_ok,
            "abstract_stronger": abstract_stronger, "new_claims": new_claims, "keyword_overlap": kw_overlap,
            "consistency_score": score, "issues": issues, "verdict": verdict}


# ==================== 5. 论证流评分 ====================

_CORE_ROLES = ["intro", "methods", "results", "discussion"]
_ROLE_PATTERNS: list[tuple[str, str]] = [
    ("abstract", r"abstract|摘要"),
    ("intro", r"introduction|^intro\b|background|引言|前言|背景|绪论|导言"),
    ("methods", r"method|material|procedure|experimental design|study design|statistical analysis|dataset|数据来源|方法|材料|实验|研究设计|统计分析|数据集"),
    ("results", r"result|finding|结果|发现"),
    ("discussion", r"discussion|讨论"),
    ("conclusion", r"conclusion|concluding|结论|总结|结语"),
]
_RQ_RE = re.compile(
    r"\?|？|\bhypothes(?:is|es|ize|ized)\b|\bwe aim to\b|\baims? to\b|\bwe sought to\b|\bthe purpose of\b|\bwe ask whether\b|"
    r"\b(?:investigate|examine|test|study|explore|assess|determine) whether\b|\bresearch question|\bwe propose to\b|"
    r"\bour goal\b|\bobjective|本文旨在|本研究旨在|我们假设|本研究假设|研究目的|研究问题|拟解决|科学问题|本研究探讨|旨在|假设",
    re.I)
_RESTATE_RE = re.compile(
    r"\bwe found\b|\bour (?:results|findings|data|experiments|study|analysis)\b|\bin this (?:study|work|paper|article)\b|"
    r"\bthis (?:study|work|paper)\b|\bconsistent with\b|\bmain finding|\bkey finding|\bconfirm(?:s|ed)? (?:our|the) hypothesis|"
    r"我们发现|本研究发现|结果表明|本研究表明|主要发现|研究结果|实验结果|本文发现|验证了|与.{0,12}假设一致|本研究中|在本研究中", re.I)
_ANALYSIS_FAMILIES: list[tuple[str, str]] = [
    ("compare", r"\bcompar(?:e|ed|es|ing|ison)s?\b|比较|对比|相比"),
    ("regress", r"\bregress(?:ed|ion|ions|ing)?\b|回归"),
    ("cluster", r"\bcluster(?:ed|ing|s)?\b|聚类"),
    ("classify", r"\bclassif(?:y|ied|ication|ications|ying)\b|分类"),
    ("test", r"\btest(?:ed|ing)?\b|\bt-test|\banova\b|\bchi[- ]?square|wilcoxon|mann[- ]whitney|检验"),
    ("correlate", r"\bcorrelat(?:e|ed|ion|ions|ing)\b|相关(?:性|分析|系数)?"),
    ("fit", r"\bfit(?:ted|ting)?\b|拟合"),
    ("simulate", r"\bsimulat(?:e|ed|ion|ions|ing)\b|模拟|仿真"),
    ("predict", r"\bpredict(?:ed|ion|ions|ing|s)?\b|预测"),
    ("estimate", r"\bestimat(?:e|ed|ion|ions|ing)\b|估计"),
    ("validate", r"\bvalidat(?:e|ed|ion|ions|ing)\b|验证"),
    ("normalize", r"\bnormali[sz](?:e|ed|ation|ations)\b|归一化|标准化"),
    ("train", r"\btrain(?:ed|ing)?\b|训练"),
    ("evaluate", r"\bevaluat(?:e|ed|ion|ions|ing)\b|评估"),
    ("benchmark", r"\bbenchmark(?:ed|ing|s)?\b|基准"),
    ("bootstrap", r"\bbootstrap(?:ped|ping)?\b|自助法"),
    ("permutation", r"\bpermutation\b|置换检验"),
    ("cross_validate", r"cross[- ]validat|交叉验证"),
    ("ablation", r"\bablation\b|消融"),
    ("quantify", r"\bquantif(?:y|ied|ication|ying)\b|定量"),
    ("score", r"\bscor(?:e|ed|es|ing)\b|评分|打分"),
    ("rank", r"\brank(?:ed|ing|s)?\b|排序|排名"),
    ("annotate", r"\bannotat(?:e|ed|ion|ions|ing)\b|标注|注释"),
    ("sequence", r"\bsequenc(?:e|ed|ing)\b|测序"),
    ("detect", r"\bdetect(?:ed|ion|ing)?\b|检测"),
    ("extract", r"\bextract(?:ed|ion|ing)?\b|提取"),
    ("measure", r"\bmeasur(?:e|ed|ement|ements|ing)\b|测量|测定"),
    ("randomize", r"\brandomi[sz](?:e|ed|ation|ations)\b|随机分组|随机化"),
]
_HEADING_RE = re.compile(
    r"^\s*(?:#+\s*)?(?:\d+(?:\.\d+)+\.?|\d+\.\s+\S|[（(][一二三四五六七八九十]+[）)]|[一二三四五六七八九十]+[、.]|[IVXLC]+\.)\s*\S")
_STAT_RE = re.compile(r"\bp\s*[<=>≤≥]|\bCI\b|±|\d\s*%|置信区间|显著|效应量|\b(?:OR|HR|RR)\s*[=<>]")


def _clean_heading(name: str) -> str:
    s = str(name or "").strip().lower()
    s = re.sub(r"^\s*第[一二三四五六七八九十\d]+[章节部分]\s*", "", s)
    return re.sub(r"^\s*(?:\d+(?:\.\d+)*|[IVXLC]+|[一二三四五六七八九十])[\.、\s\)]*\s*", "", s)


def _roles_of(name: str) -> list[str]:
    s = _clean_heading(name)
    return [role for role, pat in _ROLE_PATTERNS if re.search(pat, s)]


def _subsections(text: str) -> list[dict[str, Any]]:
    """Results 内部切分：有编号/井号标题按标题切，否则按段落切 → [{name, text}]（text 不含标题行）。"""
    lines = str(text or "").split("\n")
    heads = [i for i, ln in enumerate(lines) if _HEADING_RE.match(ln) and len(ln.strip()) <= 80]
    units: list[dict[str, Any]] = []
    if not heads:
        return [{"name": f"¶{p['idx'] + 1}", "text": p["text"]} for p in _paragraphs(text)]
    pre = "\n".join(lines[:heads[0]]).strip()
    if len(pre) >= 20:
        units.append({"name": "(前言)", "text": pre})
    for j, hi in enumerate(heads):
        end = heads[j + 1] if j + 1 < len(heads) else len(lines)
        units.append({"name": lines[hi].strip("# ").strip(), "text": "\n".join(lines[hi + 1:end]).strip()})
    return units


def argument_flow_score(sections: dict) -> dict[str, Any]:
    """论证流评分：Intro 末是否有研究问题/假设；Methods 是否覆盖 Results 的分析动词；Results 每个子节是否有数字结果；
    Discussion 开头是否重述主要发现；节顺序是否 Intro→Methods→Results→Discussion。

    sections={节名: 文本}；节名中英文皆可（Introduction/引言、Methods/方法、Results/结果、Discussion/讨论、Conclusion/结论）。
    "Results and Discussion" 这类合并节同时归两个角色；无 Discussion 时用 Conclusion 代替重述检查。

    返回键：
      ok, roles{role: [节名]}, missing_roles, order_ok, order(角色出现顺序),
      dimensions{structure, research_question, methods_coverage, results_quantitative, discussion_restates:
        {score(0-1|None), weight, ...中间量}},
      total(0-1, 可用维度加权), grade(A/B/C/D), reasons[str], issues[{type, severity, location, suggestion}], verdict
    """
    secs = {str(k): str(v or "") for k, v in (sections or {}).items() if str(v or "").strip()}
    if not secs:
        return {"ok": False, "error": "sections 为空"}
    roles: dict[str, list[str]] = {}
    order: list[str] = []
    for name in secs:
        for role in _roles_of(name):
            roles.setdefault(role, []).append(name)
            if role not in order:
                order.append(role)
    missing = [r for r in _CORE_ROLES if r not in roles]
    core_seq = [r for r in order if r in _CORE_ROLES]
    order_ok = core_seq == sorted(core_seq, key=_CORE_ROLES.index)

    def text_of(role: str) -> str:
        return "\n\n".join(secs[n] for n in roles.get(role, []))

    dims: dict[str, Any] = {}
    issues: list[dict[str, Any]] = []
    reasons: list[str] = []
    present_frac = 1 - len(missing) / len(_CORE_ROLES)
    dims["structure"] = {"score": round(0.5 * present_frac + 0.5 * (1.0 if order_ok else 0.0), 3), "weight": 0.1,
                         "present": [r for r in _CORE_ROLES if r in roles], "missing": missing, "order_ok": order_ok}
    for r in missing:
        issues.append({"type": "missing_section", "severity": "medium", "location": r,
                       "suggestion": f"缺少 {_ROLE_LABEL[r]} 节（或节名无法识别）：补齐 IMRaD 结构"})
    if not order_ok:
        issues.append({"type": "section_order", "severity": "low", "location": " → ".join(core_seq),
                       "suggestion": "节顺序应为 Introduction → Methods → Results → Discussion"})

    if "intro" in roles:
        intro = text_of("intro")
        hits = [(m.start(), m.group(0)) for m in _RQ_RE.finditer(intro)]
        if hits:
            last_pos, _ = max(hits)
            frac = last_pos / max(1, len(intro))
            score = 1.0 if frac >= 0.6 else 0.6
            window = intro[max(0, last_pos - 120):last_pos + 120]
            sent = next((s.strip() for s in re.split(r"(?<=[.!?。！？])\s*", window) if any(h in s for h in {h[1] for h in hits})), window)
            evidence = _clip(sent, 140)
        else:
            frac, score, evidence = None, 0.0, ""
        dims["research_question"] = {"score": score, "weight": 0.2, "found": bool(hits), "position": round(frac, 2) if frac is not None else None,
                                     "markers": [h[1] for h in hits][:6], "evidence": evidence}
        if not hits:
            issues.append({"type": "no_research_question", "severity": "medium", "location": "Introduction",
                           "suggestion": "引言未检出研究问题/假设句（we hypothesize / we aim to / 本文旨在 / 假设…）：在引言末尾明确写出"})
            reasons.append("引言缺研究问题/假设句")
        elif score < 1.0:
            issues.append({"type": "research_question_not_at_end", "severity": "low", "location": "Introduction",
                           "suggestion": "研究问题/假设句不在引言末尾（位置 %.0f%%）：移到引言结尾，承接方法" % (frac * 100)})
            reasons.append(f"研究问题句偏早（{frac:.0%}）")
        else:
            reasons.append(f"引言末有研究问题/假设句（“{evidence[:40]}”）")

    if "results" in roles:
        res = text_of("results")
        found = [fam for fam, rx in _ANALYSIS_FAMILIES if re.search(rx, res, re.I)]
        if found:
            mtext = text_of("methods") if "methods" in roles else ""
            covered = [fam for fam, rx in _ANALYSIS_FAMILIES if fam in found and re.search(rx, mtext, re.I)]
            uncovered = [fam for fam in found if fam not in covered]
            score = round(len(covered) / len(found), 3)
            dims["methods_coverage"] = {"score": score, "weight": 0.3, "found": found, "covered": covered,
                                        "uncovered": uncovered, "methods_present": "methods" in roles}
            if uncovered:
                issues.append({"type": "analysis_not_in_methods", "severity": "medium",
                               "location": "Methods ← Results: " + ", ".join(uncovered[:6]),
                               "suggestion": f"Results 用到但 Methods 未交代的分析：{', '.join(uncovered[:6])} — 在 Methods 补对应方法描述"})
                reasons.append(f"Methods 未覆盖 Results 的分析动词 {len(uncovered)}/{len(found)}")
            else:
                reasons.append(f"Methods 覆盖了 Results 全部 {len(found)} 个分析动词")
        else:
            dims["methods_coverage"] = {"score": None, "weight": 0.3, "found": [], "covered": [], "uncovered": [],
                                        "methods_present": "methods" in roles}
            issues.append({"type": "results_no_analysis_verbs", "severity": "medium", "location": "Results",
                           "suggestion": "Results 未检出任何分析动词（compare/regress/test/比较/回归/检验…）：结果段应说明做了什么分析"})
            reasons.append("Results 未检出分析动词，方法覆盖无法评估")
        units = [u for u in _subsections(res) if len(u["text"]) >= 20]
        rows = []
        for u in units:
            nums = _numbers(u["text"])
            rows.append({"name": u["name"], "has_number": bool(nums), "has_stat": bool(_STAT_RE.search(u["text"])),
                         "numbers": [n["raw"] for n in nums][:5]})
        n_num = sum(1 for r in rows if r["has_number"])
        n_stat = sum(1 for r in rows if r["has_stat"])
        dims["results_quantitative"] = {"score": round(n_num / len(rows), 3) if rows else 0.0, "weight": 0.2,
                                        "subsections": rows, "with_numbers": n_num, "with_stats": n_stat}
        bare = [r["name"] for r in rows if not r["has_number"]]
        if bare:
            issues.append({"type": "results_subsection_without_numbers", "severity": "low",
                           "location": "Results: " + ", ".join(bare[:5]),
                           "suggestion": "这些结果子节没有数字结果：补具体数值/效应量/p 值"})
            reasons.append(f"{len(bare)}/{len(rows)} 个结果子节无数字")
        else:
            reasons.append(f"Results {len(rows)} 个子节均含数字结果" if rows else "Results 无可评估子节")

    if "results" in roles and ("discussion" in roles or "conclusion" in roles):
        disc = text_of("discussion") or text_of("conclusion")
        role_used = "discussion" if "discussion" in roles else "conclusion"
        dparas = _paragraphs(disc)
        opening = "\n\n".join(p["text"] for p in dparas[:2]) if dparas else disc[:1500]
        res_nums = {n["value"] for n in _numbers(res)}
        open_nums = {n["value"] for n in _numbers(opening)}
        num_overlap = sorted(res_nums & open_nums, key=lambda v: float(v))
        kw = _sim(opening, res)["jaccard"]
        marker_hits = _kw_hits(opening, _RESTATE_RE.pattern, limit=5)
        score = 1.0 if num_overlap else 0.7 if kw >= 0.12 else 0.4 if marker_hits else 0.0
        dims["discussion_restates"] = {"score": score, "weight": 0.2, "section_used": role_used,
                                       "number_overlap": num_overlap[:8], "keyword_overlap": kw,
                                       "restatement_markers": marker_hits, "opening": _clip(opening, 160)}
        if score >= 1.0:
            reasons.append(f"{_ROLE_LABEL[role_used]}开头重述了主要发现（共享数字 {', '.join(num_overlap[:3])}）")
        elif score >= 0.7:
            reasons.append("讨论开头以关键词方式重述结果，但未复述关键数字")
            issues.append({"type": "discussion_no_numbers", "severity": "low", "location": _ROLE_LABEL[role_used],
                           "suggestion": "讨论开头重述发现时带上关键数字，与 Results 呼应"})
        elif score >= 0.4:
            reasons.append("讨论开头仅有「we found」类套话，未实质重述发现")
            issues.append({"type": "discussion_weak_restatement", "severity": "medium", "location": _ROLE_LABEL[role_used],
                           "suggestion": "讨论开头应具体重述主要发现（含 Results 的关键数字/关键词）"})
        else:
            reasons.append("讨论开头未重述主要发现")
            issues.append({"type": "discussion_no_restatement", "severity": "medium", "location": _ROLE_LABEL[role_used],
                           "suggestion": "讨论开头应重述主要发现（We found that… / 本研究结果表明…），再展开解释"})
    else:
        dims["discussion_restates"] = {"score": None, "weight": 0.2,
                                       "reason": "需要 Results 与 Discussion/Conclusion 两节"}

    avail = [d for d in dims.values() if d.get("score") is not None]
    total = round(sum(d["weight"] * d["score"] for d in avail) / sum(d["weight"] for d in avail), 3) if avail else 0.0
    grade = "A" if total >= 0.85 else "B" if total >= 0.7 else "C" if total >= 0.5 else "D"
    for r in ("research_question", "methods_coverage", "results_quantitative", "discussion_restates"):
        if r not in dims:
            reasons.append(f"{_DIM_LABEL[r]}：缺对应节，未评估")
    return {"ok": True, "roles": roles, "missing_roles": missing, "order_ok": order_ok, "order": order,
            "dimensions": dims, "total": total, "grade": grade, "reasons": reasons, "issues": issues,
            "verdict": f"论证流 {total:.2f}（{grade}）；缺节 {len(missing)}；问题 {len(issues)}"}


_ROLE_LABEL = {"intro": "Introduction/引言", "methods": "Methods/方法", "results": "Results/结果",
               "discussion": "Discussion/讨论", "conclusion": "Conclusion/结论"}
_DIM_LABEL = {"research_question": "研究问题", "methods_coverage": "方法覆盖", "results_quantitative": "数字结果",
              "discussion_restates": "发现重述"}
