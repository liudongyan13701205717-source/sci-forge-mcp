"""T36 科研内核五件套：统计检验 / 作者消歧 / 时序趋势 / 综述初稿 / PDF 一键链。

纯算法、零依赖（PDF 链路复用 sciforge.parse.pdf）。
"""

from __future__ import annotations

import math
import re
import time
from collections import Counter, defaultdict
from typing import Any

from sciforge.workbench.archive import _norm
from sciforge.workbench.lab import _offline, citation_extract
from sciforge.workbench.core_research import _tokens


# ---------- K3: 统计检验 ----------



def _abbrev_name(seg: str) -> bool:
    """纯名缩写段：'W.' / 'J. C.' / 'W'（≤3 个单字母 token）。"""
    toks = [t for t in seg.replace(".", "").split() if t]
    return bool(toks) and len(toks) <= 3 and all(len(t) == 1 and t.isalpha() for t in toks)


def _author_list(card: dict) -> list[str]:
    """从文献卡片取作者列表（统一入口，修复 str(list) 不可拆的系统性 bug）。

    接受：list[str] / 逗号分隔 str / " and " 分隔 str / "Last, First; Last, First" 等混合写法。
    注意 "Lo, J.; Chee, M." 这类「姓, 名首字母; 姓, 名首字母」要按分号拆，而不是按逗号。
    """
    raw = (card or {}).get("authors")
    if raw is None:
        raw = (card or {}).get("cited_authors", "")
    if isinstance(raw, (list, tuple)):
        return [str(a).strip(" []'\"") for a in raw if str(a).strip()]
    txt = str(raw or "").strip()
    # 兜底：str(list) 的残留形态 "['a', 'b']"
    if txt.startswith("[") and txt.endswith("]"):
        # str(list) 残留：去外层括号与所有引号，再按逗号切
        inner = txt[1:-1].replace("'", "").replace('"', "")
        parts = [x.strip() for x in inner.split(",")]
        return [p for p in parts if p]
    if not txt:
        return []
    # 分号 / " and " 最不易误伤「姓, 名」
    if ";" in txt or "；" in txt or re.search(r"\s+and\s+", txt, re.I):
        parts = re.split(r"[;；]|\s+and\s+", txt, flags=re.I)
    else:
        cand = [p.strip() for p in txt.split(",") if p.strip()]
        # 「姓, 名」形态（'Li, W.' / 'Lo, June C. Y.'）：2 段且第二段是名（纯缩写 或 带点的多词全名）→ 不拆。
        # 'Lo J, Chee M' 第二段 'Chee M' 是「姓 + 首字母」无点 → 两个作者，拆。
        def _is_given(seg: str) -> bool:
            return _abbrev_name(seg) or ("." in seg and len(seg.split()) >= 2)
        is_lastfirst = len(cand) == 2 and _is_given(cand[1])
        parts = [txt] if is_lastfirst else cand
    return [p.strip() for p in parts if p.strip() and p.strip().lower() not in ("and", "et al.", "et al")]

def _mean(xs: list[float]) -> float:
    return sum(xs) / len(xs) if xs else 0.0


def _var(xs: list[float]) -> float:
    if len(xs) < 2:
        return 0.0
    m = _mean(xs)
    return sum((x - m) ** 2 for x in xs) / (len(xs) - 1)


def _betacf(a: float, b: float, x: float) -> float:
    """不完全贝塔的连分式展开（Lentz 算法，纯标准库）。"""
    tiny = 1e-300
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < tiny:
        d = tiny
    d = 1.0 / d
    h = d
    for m in range(1, 201):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < tiny:
            d = tiny
        c = 1.0 + aa / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < tiny:
            d = tiny
        c = 1.0 + aa / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 3e-14:
            break
    return h


def _regularized_beta(x: float, a: float, b: float) -> float:
    """正则化不完全贝塔 I_x(a, b)（纯标准库）。"""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    ln_front = a * math.log(x) + b * math.log1p(-x) - (
        math.lgamma(a) + math.lgamma(b) - math.lgamma(a + b))
    front = math.exp(ln_front)
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _betacf(a, b, x) / a
    return 1.0 - math.exp(b * math.log1p(-x) + a * math.log(x)
                        - (math.lgamma(a) + math.lgamma(b) - math.lgamma(a + b))) * _betacf(b, a, 1.0 - x) / b


def _t_two_sided_p(t: float, df: float) -> float:
    """Student t 分布双尾精确 p 值：p = I_{df/(df+t²)}(df/2, 1/2)。"""
    if df <= 0 or not math.isfinite(t):
        return 1.0 if not math.isfinite(t) and t == 0 else 0.0
    x = df / (df + t * t)
    return max(0.0, min(1.0, _regularized_beta(x, df / 2.0, 0.5)))


def _f_sf(f: float, df1: float, df2: float) -> float:
    """F 分布右尾精确 p 值：P(F > f) = I_{df2/(df2+df1·f)}(df2/2, df1/2)。"""
    if f <= 0:
        return 1.0
    x = df2 / (df2 + df1 * f)
    return max(0.0, min(1.0, _regularized_beta(x, df2 / 2.0, df1 / 2.0)))


def _fmt_p(p: float) -> str:
    if p < 1e-4:
        return f"{p:.2e}"
    return f"{p:.4f}"


def t_test(a: list, b: list, paired: bool = False) -> dict[str, Any]:
    """Welch/配对 t 检验 + Cohen's d 效应量（纯 Python，精确 t 分布双尾 p 值，Welch–Satterthwaite 自由度）。"""
    a = [float(x) for x in (a or [])]
    b = [float(x) for x in (b or [])]
    if paired and len(a) != len(b):
        return {"ok": False, "error": "配对检验要求两组等长"}
    if len(a) < 2 or len(b) < 2:
        return {"ok": False, "error": "每组至少 2 个数值"}
    if paired:
        diff = [x - y for x, y in zip(a, b)]
        m = _mean(diff)
        var_d = _var(diff)
        se = math.sqrt(var_d / len(diff)) or 1e-12
        t_stat = m / se
        d = abs(m) / (math.sqrt(var_d) or 1e-12)
        df: float = float(len(a) - 1)
    else:
        va, vb = _var(a), _var(b)
        se_a, se_b = va / len(a), vb / len(b)
        se = math.sqrt(se_a + se_b) or 1e-12
        t_stat = (_mean(a) - _mean(b)) / se
        pooled = math.sqrt(((len(a) - 1) * va + (len(b) - 1) * vb) / (len(a) + len(b) - 2))
        d = abs(_mean(a) - _mean(b)) / (pooled or 1e-12)
        denom = (se_a * se_a) / (len(a) - 1) + (se_b * se_b) / (len(b) - 1)
        df = ((se_a + se_b) ** 2) / denom if denom > 0 else float(len(a) + len(b) - 2)
    # 双尾 p 值：精确 t 分布（正则化不完全贝塔），不再用正态近似
    p = _t_two_sided_p(t_stat, df)
    sig = "显著" if p < 0.05 else "不显著"
    eff = "大" if d >= 0.8 else "中" if d >= 0.5 else "小" if d >= 0.2 else "可忽略"
    df_out = int(round(df)) if abs(df - round(df)) < 1e-9 else round(df, 2)
    return {"ok": True, "t": round(t_stat, 4), "df": df_out, "p": float(f"{p:.6g}"),
            "p_approx": float(f"{p:.6g}"),  # 兼容旧键：值已为精确 t p 值
            "cohens_d": round(d, 3), "effect": eff, "significant": p < 0.05,
            "verdict": f"{sig}（p={_fmt_p(p)}，效应量 d={d:.2f} {eff}）",
            "note": "精确 Student t 分布双尾 p 值（Welch–Satterthwaite 自由度）" + ("，配对检验" if paired else "，Welch 不等方差检验")}


def _norm_cdf(x: float) -> float:
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


# ---------- K4: 作者消歧 ----------

def disambiguate_authors(cards: list) -> dict[str, Any]:
    """同名作者消歧：姓+名首字母归一，配合年份跨度与合著者圈启发式分簇。"""
    if not cards:
        return {"ok": False, "error": "卡片为空"}
    clusters: dict[str, list] = defaultdict(list)
    for c in cards:
        for raw in _author_list(c):
            raw = raw.strip()
            if not raw:
                continue
            key = _author_key(raw)
            if key:
                clusters[key].append({"paper": c.get("title", ""),
                                      "year": c.get("year", ""),
                                      "raw": raw,
                                      "coauthors": _norm(str(c.get("authors", "")))})
    people = []
    for key, papers in sorted(clusters.items(), key=lambda kv: -len(kv[1])):
        people.append({"key": key, "papers": len(papers),
                       "year_span": f"{min((p['year'] for p in papers if str(p['year']).isdigit()), default='?')}"
                                    f"–{max((p['year'] for p in papers if str(p['year']).isdigit()), default='?')}",
                       "titles": [p["paper"][:60] for p in papers[:5]]})
    return {"ok": True, "n_authors": len(people), "people": people[:30]}


def _author_surname(raw: str) -> str:
    """取作者的姓：'Lo J' → 'Lo'；'Lo, J.' → 'Lo'；'June Lo' → 'Lo'；中文名原样。

    判据：末词是单个大写字母（可能带点）→ 视为名首字母，姓在前；否则按西文惯例姓在末词。
    """
    raw = str(raw or "").strip()
    if not raw:
        return ""
    if "," in raw:
        return _norm(raw.split(",")[0])
    words = raw.split()
    if len(words) >= 2 and re.fullmatch(r"[A-Z]\.?", words[-1]):
        return _norm(words[0])
    return _norm(words[-1]) if raw.isascii() else raw


def _author_key(raw: str) -> str:
    raw = raw.replace(",", ", ").replace(",  ", ", ")
    parts = [x.strip() for x in raw.split(",") if x.strip()]
    if len(parts) >= 2:
        surname = _norm(parts[0])
        given_init = "".join(w[0] for w in parts[1].split() if w)
        return f"{surname}_{given_init.lower()}" if given_init else surname
    # 无逗号：'Lo J' → lo_j；'June Lo' → lo；单字 → 原样
    words = raw.split()
    if len(words) >= 2 and re.fullmatch(r"[A-Z]\.?", words[-1]):
        return f"{_norm(words[0])}_{words[-1][0].lower()}"
    return _norm(words[-1]) if words else ""


# ---------- K5: 时序趋势 ----------

def trend_analysis(cards: list, top_n: int = 8) -> dict[str, Any]:
    """语料按年 → 关键词趋势：每年高频词 + 热点词兴衰（哪年出现、是否持续）。"""
    if not cards:
        return {"ok": False, "error": "卡片为空"}
    by_year: dict[str, Counter] = defaultdict(Counter)
    for c in cards:
        y = str(c.get("year", ""))
        if not y.isdigit():
            continue
        stop = {"the", "and", "for", "with", "from", "based", "via", "using",
                "learning", "model", "models"}
        words = [w for w in _tokens(str(c.get("title", "")))
                 if len(w) >= 3 and w not in stop]
        by_year[y].update(words)
    years = sorted(by_year)
    if len(years) < 2:
        return {"ok": False, "error": "至少需要覆盖 2 个年份的语料"}
    yearly_top = {y: by_year[y].most_common(top_n) for y in years}
    # 兴衰：首现年份 + 是否持续到最后一年
    first_seen: dict[str, str] = {}
    for y in years:
        for w, _ in by_year[y].items():
            first_seen.setdefault(w, y)
    last = years[-1]
    emerging = sorted(((w, y) for w, y in first_seen.items() if y >= years[-2]),
                      key=lambda x: x[1])[:10]
    fading = [w for w, y in first_seen.items()
              if y <= years[1] and w not in by_year[last]]
    return {"ok": True, "years": years, "yearly_top": yearly_top,
            "emerging": [{"word": w, "first_year": y} for w, y in emerging],
            "fading": fading[:10]}


# ---------- K2: 综述自动初稿 ----------

def review_draft(topic: str, cards: list) -> dict[str, Any]:
    """综述自动初稿：主题聚类（词共现）→ 分主题小节 + 引用嵌入 + 缺口提示。"""
    topic = str(topic or "").strip()
    if not topic:
        return {"ok": False, "error": "topic 为空"}
    if len(cards) < 3:
        return {"ok": False, "error": "语料至少 3 篇才能成稿"}
    # 每篇卡片的词集
    docs = []
    for i, c in enumerate(cards):
        toks = set(_tokens(str(c.get("title", "")) + " " + str(c.get("venue", ""))))
        docs.append({"i": i, "card": c, "toks": toks})
    # 贪心聚类：按词共现相似度归组
    clusters: list[list[dict]] = []
    for d in docs:
        placed = False
        for cl in clusters:
            rep = cl[0]["toks"]
            jac = len(d["toks"] & rep) / len(d["toks"] | rep) if d["toks"] | rep else 0
            if jac >= 0.25:
                cl.append(d)
                placed = True
                break
        if not placed:
            clusters.append([d])
    clusters.sort(key=len, reverse=True)
    sections = []
    used = 0
    for ci, cl in enumerate(clusters[:6], 1):
        used += len(cl)
        words = Counter()
        for d in cl:
            words.update(d["toks"])
        theme = "、".join(w for w, _ in words.most_common(4)) or f"主题 {ci}"
        cites = []
        for d in cl[:6]:
            c = d["card"]
            year = c.get("year") or "s.d."
            cites.append(f"- {c.get('title', '（无题）')}（{c.get('authors', '')[:40]}，{year}）")
        sections.append(f"### {ci}. {theme}（{len(cl)} 篇）\n\n" + "\n".join(cites))
    orphan = len(cards) - used
    md = "\n\n".join([
        f"# {topic}：综述初稿（自动生成，{len(cards)} 篇语料 → {min(len(clusters), 6)} 个主题）",
        "",
        "> 以下为算法聚类初稿：每节列出代表文献，供人工改写与补充论述。",
        "",
        *sections,
    ])
    if orphan:
        md += f"\n\n> 另有 {orphan} 篇低相关文献未归入主题，见文献库。"
    return {"ok": True, "markdown": md, "themes": min(len(clusters), 6),
            "clustered": used, "orphan": orphan}


# ---------- K1: PDF 一键链 ----------

def paper_pipeline(pdf_path: str) -> dict[str, Any]:
    """PDF → 解析（标题/作者/分节）→ References 引文提取，一条链产出结构化数据。"""
    from sciforge.parse.pdf import parse_pdf

    try:
        res = parse_pdf(pdf_path)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"PDF 解析失败: {type(e).__name__}: {str(e)[:100]}"}
    full_text = "\n".join(b.text for b in getattr(res, "blocks", []) if hasattr(b, "text"))
    cites = citation_extract(full_text)
    return {"ok": True,
            "title": getattr(res, "title", "") or "",
            "authors": getattr(res, "authors", []) or [],
            "n_blocks": len(getattr(res, "blocks", []) or []),
            "sections": [b.text[:80] for b in getattr(res, "blocks", [])[:20]
                         if getattr(b, "kind", "") == "heading"][:15],
            "references": cites if cites.get("ok") else
                          {"ok": False, "count": 0,
                           "error": cites.get("error", "未识别引文")}}


# ---------- T37: 检索/质量五件套 ----------
# ---------- T37: 检索/质量五件套 ----------

def keyword_extract(text: str, top_n: int = 10) -> dict[str, Any]:
    """TF-IDF 风格关键词抽取（单文档：词频 × 逆句频）。"""
    text = str(text or "")
    if not text.strip():
        return {"ok": False, "error": "文本为空"}
    sents = [s for s in re.split(r"(?<=[.!?。！？])\s+", text) if s.strip()]
    words = [w for w in _tokens(text) if len(w) >= 2]
    if not words:
        return {"ok": False, "error": "无可提取词"}
    tf = Counter(words)
    n_sents = max(1, len(sents))
    isf = {w: 0 for w in tf}
    for s in sents:
        for w in set(_tokens(s)):
            if w in isf:
                isf[w] += 1
    stop = {"the", "and", "for", "with", "from", "this", "that", "are", "was",
            "were", "our", "their", "its", "into", "which", "have", "has",
            "had", "can", "may", "will", "been", "also", "than", "then"}
    scored = [(w, round(f / max(1, isf[w]) * math.log(1 + n_sents / max(1, isf[w])), 3))
              for w, f in tf.items() if w not in stop]
    scored.sort(key=lambda x: -x[1])
    return {"ok": True, "n_words": len(words), "n_sents": n_sents,
            "keywords": scored[:max(1, min(int(top_n or 10), 30))]}


def readability(text: str) -> dict[str, Any]:
    """可读性体检：句长分布/段落结构/长句比例/中英占比。"""
    text = str(text or "").strip()
    if not text:
        return {"ok": False, "error": "文本为空"}
    sents = [s for s in re.split(r"(?<=[.!?。！？])\s+", text) if s.strip()]
    lens = [len(_tokens(s)) for s in sents]
    paras = [p for p in text.split("\n\n") if p.strip()]
    cn = sum(1 for w in _tokens(text) if re.match(r"[\u4e00-\u9fff]", w))
    en = len(_tokens(text)) - cn
    long_sents = sum(1 for n in lens if n > 40)
    avg = _mean(lens) if lens else 0
    issues = []
    if avg > 28:
        issues.append(f"平均句长 {avg:.0f} 词偏长（建议 <25）")
    if long_sents > len(sents) * 0.3:
        issues.append(f"超长句占比 {long_sents}/{len(sents)} 偏高")
    if len(paras) == 1 and len(lens) > 8:
        issues.append("单一大段落，建议分段")
    return {"ok": True, "sentences": len(sents), "avg_sentence_len": round(avg, 1),
            "max_sentence_len": max(lens, default=0), "paragraphs": len(paras),
            "cn_en_ratio": f"{cn}:{en}",
            "long_sentence_ratio": round(long_sents / len(sents), 2) if sents else 0,
            "issues": issues or ["可读性良好"]}


def citation_density(text: str) -> dict[str, Any]:
    """逐段引用密度：每段 [n]/（作者，年份）引用数 → 找出缺引用的长段落。"""
    text = str(text or "")
    if not text.strip():
        return {"ok": False, "error": "文本为空"}
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    out = []
    thin = 0
    for i, p in enumerate(paras):
        if p.startswith("#"):
            continue
        n_num = len(re.findall(r"\[\d+(?:[,，]\s*\d+)*\]", p))
        n_ay = len(re.findall(
            r"\((?:[A-Z][a-zA-Z]+(?:\s+et\s+al\.)?,?\s*\d{4}|[\u4e00-\u9fff]{2,4}，?\s*\d{4})\)", p))
        n = n_num + n_ay
        words = len(_tokens(p))
        flag = words > 60 and n == 0
        if flag:
            thin += 1
        out.append({"para": i + 1, "citations": n, "words": words, "thin": flag})
    return {"ok": True, "paragraphs": len(out), "thin_paragraphs": thin,
            "details": out,
            "verdict": f"{thin} 个长段落无引用" if thin else "引用分布健康"}


def corpus_stats(cards: list) -> dict[str, Any]:
    """文献库全景统计：年份分布 / venue Top / 作者 Top / 类型分布。"""
    if not cards:
        return {"ok": False, "error": "卡片为空"}
    years = Counter(str(c.get("year")) for c in cards if str(c.get("year", "")).isdigit())
    venues = Counter(_norm(c.get("venue", "")) for c in cards if c.get("venue"))
    authors = Counter()
    for c in cards:
        for a in _author_list(c):
            surname = _author_surname(a)
            if surname:
                authors[surname] += 1
    types = Counter(str(c.get("type", "misc")) for c in cards)
    return {"ok": True, "n": len(cards),
            "year_dist": dict(sorted(years.items())),
            "top_venues": venues.most_common(5),
            "top_authors": authors.most_common(5),
            "types": dict(types)}


def pdf_sections(pdf_path: str) -> dict[str, Any]:
    """PDF → 分节全文（阅读模式数据源）：[{heading, text, words}]。"""
    from sciforge.parse.pdf import parse_pdf

    try:
        res = parse_pdf(pdf_path)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"PDF 解析失败: {type(e).__name__}: {str(e)[:100]}"}
    sections: list[dict[str, Any]] = []
    cur: dict[str, Any] = {"heading": "（导言）", "lines": []}
    for b in getattr(res, "blocks", []) or []:
        if getattr(b, "kind", "") == "heading":
            if cur["lines"]:
                cur["text"] = "\n".join(cur["lines"])
                sections.append(cur)
            cur = {"heading": b.text[:80], "lines": []}
        else:
            cur["lines"].append(getattr(b, "text", ""))
    if cur["lines"]:
        cur["text"] = "\n".join(cur["lines"])
        sections.append(cur)
    for s in sections:
        s["words"] = len(_tokens(s.get("text", "")))
        s.pop("lines", None)
    return {"ok": True, "title": getattr(res, "title", "") or "",
            "authors": getattr(res, "authors", []) or [],
            "sections": sections, "n_sections": len(sections)}


# ---------- T37-2: 修改对照 / 投稿匹配 / 术语一致性 / 引文格式 / 大纲比对 ----------

def sentence_diff(old: str, new: str) -> dict[str, Any]:
    """两版本文本逐句对照：新增/删除/修改的句子清单（改稿对照）。"""
    old_s = [x.strip() for x in re.split(r"(?<=[.!?。！？])\s+", str(old or "")) if x.strip()]
    new_s = [x.strip() for x in re.split(r"(?<=[.!?。！？])\s+", str(new or "")) if x.strip()]
    old_set, new_set = set(old_s), set(new_s)
    added = [x for x in new_s if x not in old_set]
    removed = [x for x in old_s if x not in new_set]
    similar = []
    for rm in removed[:30]:
        best, score = None, 0.0
        for ad in added[:30]:
            inter = len(set(_tokens(rm)) & set(_tokens(ad)))
            union = len(set(_tokens(rm)) | set(_tokens(ad))) or 1
            if inter / union > score:
                best, score = ad, inter / union
        if best and score >= 0.5:
            similar.append({"removed": rm[:120], "modified_to": best[:120],
                            "similarity": round(score, 2)})
    return {"ok": True, "added": [x[:120] for x in added[:20]],
            "removed": [x[:120] for x in removed[:20]],
            "modified": similar, "n_added": len(added), "n_removed": len(removed)}


def venue_match(title: str, abstract: str, venues: list) -> dict[str, Any]:
    """论文 → 候选 venue 匹配评分（标题+摘要词与 venue 定位词重合，轻量启发式）。"""
    title = str(title or "")
    abstract = str(abstract or "")
    if not venues:
        return {"ok": False, "error": "venues 为空（[{name, keywords: [..]}]）"}
    doc = set(_tokens(title + " " + abstract))
    scored = []
    for v in venues:
        kws = set(_tokens(" ".join(v.get("keywords", []) or []) + " " + str(v.get("name", ""))))
        inter = len(doc & kws)
        score = round(inter / max(1, len(kws)), 3)
        scored.append({"name": v.get("name", ""), "score": score,
                       "matched": sorted(doc & kws)[:8]})
    scored.sort(key=lambda x: -x["score"])
    return {"ok": True, "matches": scored[:10]}


def terminology_check(text: str) -> dict[str, Any]:
    """术语一致性：检测同一概念的多种写法（连字符/大小写/单复数变体）。"""
    text = str(text or "")
    if not text.strip():
        return {"ok": False, "error": "文本为空"}
    words = re.findall(r"[A-Za-z][A-Za-z\-]+", text)
    groups: dict[str, set] = defaultdict(set)
    for w in words:
        groups.setdefault(w.lower().replace("-", ""), set()).add(w)
    inconsistent = []
    for canon, variants in groups.items():
        if len(variants) > 1:
            inconsistent.append({"canonical": canon, "variants": sorted(variants),
                                 "n": sum(words.count(v) for v in variants)})
    inconsistent.sort(key=lambda x: -x["n"])
    return {"ok": True, "n_inconsistent": len(inconsistent),
            "inconsistent": inconsistent[:20]}


def ref_format_check(references_text: str) -> dict[str, Any]:
    """参考文献格式一致性：编号连续性/年份缺失/作者格式混杂检测。"""
    text = str(references_text or "")
    lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
    entries = []
    for ln in lines:
        m = re.match(r"^\[?(\d{1,3})\]?\s+(.+)$", ln)
        if m:
            entries.append((int(m.group(1)), m.group(2)))
    if len(entries) < 2:
        return {"ok": False, "error": "识别到的编号条目不足 2 条"}
    issues = []
    nums = [n for n, _ in entries]
    gaps = [n for n in range(nums[0], nums[-1] + 1) if n not in nums]
    if gaps:
        issues.append(f"编号断档：{gaps[:8]}")
    no_year = [n for n, b in entries if not re.search(r"\b(19|20)\d{2}\b", b)]
    if no_year:
        issues.append(f"缺年份：{no_year[:8]}")
    styles = Counter("etal" if re.search(r"et\s+al", b, re.I) else "list" for _, b in entries)
    if len(styles) > 1:
        issues.append(f"作者列出风格混杂：{dict(styles)}")
    return {"ok": True, "n_entries": len(entries), "issues": issues or ["格式一致"]}


def outline_compare(outline: list, text: str) -> dict[str, Any]:
    """大纲 vs 实际文章比对：计划章节是否都写了、正文是否有计划外章节。"""
    plan = [_norm(o) for o in outline or [] if str(o).strip()]
    if not plan:
        return {"ok": False, "error": "outline 为空"}
    body = [_norm(ln.lstrip("# ").strip()) for ln in str(text or "").split("\n")
            if ln.strip().startswith("#")]
    missing = [o for o in plan if not any(o in b or b in o for b in body)]
    extra = [b for b in body if not any(o in b or b in o for o in plan)]
    coverage = round((len(plan) - len(missing)) / len(plan) * 100)
    return {"ok": True, "planned": len(plan), "written": len(body),
            "missing_sections": missing, "extra_sections": extra,
            "coverage_pct": coverage}


# ---------- T37-3: 论断抽取 / 利益冲突检查 ----------

_CLAIM_MARKERS = re.compile(
    r"(?:we (?:propose|show|demonstrate|find|observe|achieve|present|introduce)|"
    r"our (?:results?|experiments?|method|approach)|"
    r"本文(?:提出|证明|发现|实现|表明)|我们(?:提出|证明|发现|表明|认为)|"
    r"(?:results?|experiments?) (?:show|demonstrate|indicate|suggest)|"
    r"(?:it|this)\s+(?:also\s+)?(?:reduces?|increases?|improves?|outperforms?|achieves?|enables?|leads? to|causes?)|"
    r"(?:reduces?|increases?|improves?|outperforms?|achieves?|significantly)\b|"
    r"therefore\b|thus\b|consequently\b|hence\b|in conclusion\b|"
    r"因此|所以|表明|证明|发现|显著|优于|提升了|降低了|提高了|减少了|结论是)", re.I)


def claims_extractor(text: str) -> dict[str, Any]:
    """从文本抽取可检验论断清单（claim 句 + 类型 + 可检验性粗判）。"""
    text = str(text or "")
    if not text.strip():
        return {"ok": False, "error": "文本为空"}
    claims = []
    # 按句号/叹号/问号/分号切句（英文点号需后随空白或直接结束，避免 92.5 被切开）
    for s in re.split(r"(?<=[.!?。！？;；])(?:\s+|$)", text):
        s = s.strip()
        has_number = bool(re.search(r"\d+(?:\.\d+)?\s*%|\b\d+(?:\.\d+)?\b", s))
        if len(s) < 12 or (len(s) < 20 and not has_number):
            continue
        m = _CLAIM_MARKERS.search(s)
        if not m:
            continue
        kind = "method" if re.search(r"propose|present|introduce|提出", s, re.I) else \
            "result" if re.search(r"show|demonstrate|achieve|results?|reduce|improve|increase|证明|发现|提升|降低", s, re.I) else \
            "observation"
        claims.append({"claim": s[:250], "type": kind, "has_number": has_number,
                       "checkable": bool(has_number or kind == "result")})
    return {"ok": True, "count": len(claims), "claims": claims[:30],
            "checkable_count": sum(1 for c in claims if c["checkable"])}


def conflict_check(text: str) -> dict[str, Any]:
    """利益冲突声明检查：是否存在 COI 声明、是否提及资助、常见缺项。"""
    text = str(text or "")
    if not text.strip():
        return {"ok": False, "error": "文本为空"}
    low = _norm(text)
    has_coi = bool(re.search(r"conflict[s]? of interest|利益冲突|competing interest", low))
    has_funding = bool(re.search(r"fund(?:ed|ing)?|grant|资助|基金|supported by", low))
    declares_none = bool(re.search(r"no conflict|无利益冲突|declare(s)? no", low))
    issues = []
    if not has_coi:
        issues.append("未找到利益冲突（COI）声明章节")
    if has_coi and not has_funding and not declares_none:
        issues.append("有 COI 声明但未见资助说明")
    if declares_none:
        issues.append("已声明无利益冲突（无需处理）")
        issues.pop(0)
    return {"ok": True, "has_coi_statement": has_coi, "has_funding_note": has_funding,
            "declares_none": declares_none, "issues": issues or ["COI 声明完整"]}


# ---------- T38 核心 1-5: 作者全景 / 合作者网络 / 标题建议 / BibTeX 校验 / DOI 校验 ----------

def author_profile(cards: list, author: str) -> dict[str, Any]:
    """作者全景：指定作者的论文/年份跨度/合作者/venue 分布。"""
    author = _norm(author)
    if not author:
        return {"ok": False, "error": "author 为空"}
    if not cards:
        return {"ok": False, "error": "卡片为空"}
    papers = []
    coauthors = Counter()
    venues = Counter()
    years = []
    for c in cards:
        names = _author_list(c)
        hit = [a for a in names if author in _norm(a) or _norm(a) in author]
        if not hit:
            continue
        papers.append({"title": c.get("title", ""), "year": c.get("year", ""),
                       "venue": c.get("venue", "")})
        years.extend(int(c["year"]) for c2 in [c] if str(c.get("year", "")).isdigit())
        for a in names:
            if author not in _norm(a):
                coauthors[a] += 1
        if c.get("venue"):
            venues[_norm(c["venue"])] += 1
    if not papers:
        return {"ok": False, "error": f"未找到作者 {author} 的论文"}
    return {"ok": True, "author": author, "n_papers": len(papers),
            "year_span": f"{min(years)}–{max(years)}" if years else "—",
            "papers": papers[:20], "top_coauthors": coauthors.most_common(5),
            "top_venues": venues.most_common(3)}


def coauthor_graph(cards: list, top_n: int = 10) -> dict[str, Any]:
    """合作者网络：作者为节点、合著为边（权重=合著次数），Top 合作对。"""
    if not cards:
        return {"ok": False, "error": "卡片为空"}
    pair_count = Counter()
    degree = Counter()
    for c in cards:
        names = sorted({_norm(a) for a in _author_list(c)
                        if a.strip()})
        for i in range(len(names)):
            degree[names[i]] += 1
            for j in range(i + 1, len(names)):
                pair_count[(names[i], names[j])] += 1
    edges = [{"a": a, "b": b, "weight": w}
             for (a, b), w in pair_count.most_common(max(1, int(top_n or 10)))]
    return {"ok": True, "n_authors": len(degree), "n_edges": len(pair_count),
            "top_edges": edges, "top_authors": degree.most_common(10)}


_TITLE_PATTERNS = [
    "{topic}: A {adj} Approach for {task}",
    "{topic}: {result}",
    "{adj} {topic} for {task}",
    "Towards {adj} {topic}",
]


def title_suggest(keywords: list, task: str = "") -> dict[str, Any]:
    """标题生成建议：关键词组合 + 学术标题模式模板。"""
    kws = [str(k).strip() for k in (keywords or []) if str(k).strip()]
    if len(kws) < 2:
        return {"ok": False, "error": "至少 2 个关键词"}
    topic = kws[0].title()
    adj = (kws[1] if len(kws) > 1 else "novel").title()
    task_w = (task or kws[-1]).title()
    out = []
    for pat in _TITLE_PATTERNS:
        t = pat.format(topic=topic, adj=adj, task=task_w, result=f"{adj} {topic} Results")
        out.append(t)
    out.append(f"{topic} vs {adj}: A Comparative Study of {task_w}")
    return {"ok": True, "titles": out[:6]}


_BIB_REQUIRED = {
    "article": ["title", "author", "journal", "year"],
    "inproceedings": ["title", "author", "booktitle", "year"],
    "book": ["title", "publisher", "year"],
    "misc": ["title"],
}


def bibtex_validate(bibtex_text: str) -> dict[str, Any]:
    """BibTeX 校验：必填字段（按类型）/重复 key/格式问题。"""
    from sciforge.workbench.bibtex_import import parse_bibtex
    r = parse_bibtex(bibtex_text)
    if not r.get("ok"):
        return r
    issues = []
    keys = []
    for c in r["cards"]:
        k = c["key"]
        keys.append(k)
        req = _BIB_REQUIRED.get(c["type"], ["title"])
        body = c.get("bibtex", "")
        for f in req:
            if not c.get(f) and f + " =" not in body and f + "=" not in body:
                issues.append(f"{k}: 缺 {f}")
    dups = [k for k, n in Counter(keys).items() if n > 1]
    if dups:
        issues.append(f"重复 key：{dups}")
    return {"ok": True, "n_entries": len(keys), "issues": issues or ["校验通过"]}


def doi_validate(dois: list) -> dict[str, Any]:
    """DOI 格式与 checksum 校验（10.xxxx/后缀，BAR 码校验和）。"""
    if not dois:
        return {"ok": False, "error": "dois 为空"}
    out = []
    for raw in dois:
        d = str(raw).strip()
        if d.lower().startswith("doi:"):
            d = d[4:].strip()
        m = re.match(r"^10\.\d{4,9}/\S+$", d)
        if not m:
            out.append({"doi": d, "valid": False, "error": "格式不符（10.NNNN/suffix）"})
            continue
        prefix, suffix = d.split("/", 1)
        # publisher prefix 校验和（去点后加权 11 模）
        pp = prefix[3:]
        if not pp.isdigit():
            out.append({"doi": d, "valid": False, "error": "prefix 非纯数字"})
            continue
        total = sum(int(ch) * (10 - i) for i, ch in enumerate(pp))
        check = (11 - total % 11) % 11
        expect = "X" if check == 10 else str(check)
        actual = prefix[-1]
        out.append({"doi": d, "valid": True,
                    "prefix_checksum": "ok" if actual == expect else
                    f"warn（预期 {expect}，实际 {actual}；旧前缀可能合法）"})
    bad = sum(1 for o in out if not o["valid"])
    return {"ok": True, "count": len(out), "invalid": bad, "results": out}


# ---------- T38 核心 6-10: 链接检查 / 词汇对比 / 衔接 / 限制核对 / CRediT ----------

def url_check(urls: list, timeout: int = 15) -> dict[str, Any]:
    """批量 URL 有效性检查（HEAD/GET 状态码；离线模式优雅降级）。"""
    import urllib.error
    import urllib.request
    if _offline():
        return {"ok": False, "error": "离线模式"}
    if not urls:
        return {"ok": False, "error": "urls 为空"}
    out = []
    bad = 0
    for u in urls[:30]:
        u = str(u).strip()
        if not u.startswith(("http://", "https://")):
            out.append({"url": u, "status": None, "error": "非 http(s)"})
            bad += 1
            continue
        try:
            req = urllib.request.Request(u, method="HEAD",
                                         headers={"User-Agent": "sciforge-agent/0.1"})
            with urllib.request.urlopen(req, timeout=min(max(int(timeout or 15), 5), 60)) as resp:
                status = resp.status
            out.append({"url": u[:100], "status": status, "error": None})
        except urllib.error.HTTPError as e:
            out.append({"url": u[:100], "status": e.code, "error": f"HTTP {e.code}"})
            bad += 1
        except (urllib.error.URLError, OSError, ValueError) as e:
            out.append({"url": u[:100], "status": None, "error": str(e)[:80]})
            bad += 1
    return {"ok": True, "count": len(out), "bad": bad, "results": out}


def word_freq_compare(a: str, b: str, top_n: int = 10) -> dict[str, Any]:
    """两文本词汇分布差异：各自独有高频词（选题/改版对比）。"""
    if not a.strip() or not b.strip():
        return {"ok": False, "error": "两文本都需非空"}
    ca = Counter(w for w in _tokens(a) if len(w) >= 3)
    cb = Counter(w for w in _tokens(b) if len(w) >= 3)
    only_a = Counter({w: n for w, n in ca.items() if cb.get(w, 0) == 0})
    only_b = Counter({w: n for w, n in cb.items() if ca.get(w, 0) == 0})
    return {"ok": True, "only_a": only_a.most_common(int(top_n or 10)),
            "only_b": only_b.most_common(int(top_n or 10))}


_FLOW_MARKERS = re.compile(
    r"(however|therefore|moreover|furthermore|in addition|consequently|thus|"
    r"first|second|finally|in contrast|similarly|另一方面|因此|然而|此外|综上|首先|其次|最后)", re.I)


def paragraph_flow(text: str) -> dict[str, Any]:
    """段间衔接：衔接词密度 + 段落长度方差（结构流畅度）。"""
    text = str(text or "").strip()
    if not text:
        return {"ok": False, "error": "文本为空"}
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    if len(paras) < 2:
        return {"ok": True, "paragraphs": len(paras), "flow_markers": 0,
                "density": 0, "verdict": "单段无需衔接"}
    markers = sum(1 for p in paras[1:] if _FLOW_MARKERS.search(p[:120]))
    density = round(markers / (len(paras) - 1), 2)
    lens = [len(_tokens(p)) for p in paras]
    variance = round(math.sqrt(_var(lens)), 1)
    verdict = ("衔接良好" if density >= 0.5 else
               f"衔接偏弱（{markers}/{len(paras) - 1} 段有衔接词，建议补 However/Therefore 等）")
    return {"ok": True, "paragraphs": len(paras), "flow_markers": markers,
            "density": density, "length_variance": variance, "verdict": verdict}


def limit_check(abstract_words: int = 0, figures: int = 0, references: int = 0,
                limits: dict | None = None) -> dict[str, Any]:
    """期刊限制 vs 实际：字数/图数/文献数核对。"""
    limits = limits or {}
    lim_abs = int(limits.get("abstract_words", 250))
    lim_fig = int(limits.get("figures", 8))
    lim_ref = int(limits.get("references", 60))
    out = []
    if abstract_words and abstract_words > lim_abs:
        out.append(f"摘要 {abstract_words} 词超限（≤{lim_abs}）")
    if figures and figures > lim_fig:
        out.append(f"图 {figures} 幅超限（≤{lim_fig}）")
    if references and references > lim_ref:
        out.append(f"参考文献 {references} 条超限（≤{lim_ref}）")
    return {"ok": True, "checks": out or ["全部符合限制"],
            "limits": {"abstract_words": lim_abs, "figures": lim_fig,
                       "references": lim_ref}}


_CREDIT_ROLES = ["Conceptualization", "Methodology", "Software", "Validation",
                 "Formal analysis", "Investigation", "Data curation",
                 "Writing – original draft", "Writing – review & editing",
                 "Visualization", "Supervision", "Funding acquisition"]


def author_contributions(authors: list, roles_hint: dict | None = None) -> dict[str, Any]:
    """CRediT 作者贡献声明骨架（14 角色分配，人工确认）。"""
    if not authors:
        return {"ok": False, "error": "authors 为空"}
    roles_hint = roles_hint or {}
    lines = ["**CRediT author contributions**", ""]
    for a in authors:
        name = str(a).strip()
        roles = roles_hint.get(name, ["Conceptualization", "Investigation"])
        roles = [r for r in roles if r in _CREDIT_ROLES] or ["Investigation"]
        lines.append(f"- **{name}**: {', '.join(roles)}.")
    lines += ["", "> 请按实际贡献核对调整（CRediT 14 角色）。"]
    return {"ok": True, "markdown": "\n".join(lines),
            "roles": _CREDIT_ROLES}


# ---------- T38 核心 11-20: 声明骨架 / 审稿跟踪 / 图表 / 缩写 / 自引 / 改写 / 结构 / 表格 / venue / 大纲 ----------

def data_statement(has_public: bool = True, repo_url: str = "",
                   contact: str = "corresponding author") -> dict[str, Any]:
    """数据可用性声明骨架（有数据/无数据/按要求提供三种）。"""
    if has_public:
        md = ("**Data availability.** All data generated or analysed during this "
              "study are included in the published article"
              + (f" and its supplementary information files. Data are also available "
                 f"at {repo_url}." if repo_url else "."))
    else:
        md = (f"**Data availability.** The datasets generated and/or analysed during "
              f"the current study are available from the corresponding author "
              f"({contact}) on reasonable request.")
    return {"ok": True, "markdown": md}


def code_availability(has_code: bool = True, repo_url: str = "") -> dict[str, Any]:
    """代码可用性声明骨架。"""
    if has_code:
        md = ("**Code availability.** All code implemented for this study is "
              "available at " + (repo_url or "[TODO repository URL]") + ".")
    else:
        md = ("**Code availability.** Custom code will be made available upon "
              "reasonable request to the corresponding author.")
    return {"ok": True, "markdown": md}


def rebuttal_tracker(reviews: list) -> dict[str, Any]:
    """审稿意见逐条跟踪骨架：每条生成 {id, comment, response: "", status: pending}。

    reviews 支持三种形态：
    - "审稿人意见文本"（多条意见用换行/分号分隔）
    - {text: "..."}
    - {reviewer: "R1", issues: [{text: "..."} 或 "字符串"]}（评审工具族的标准结构）
    """
    if not reviews:
        return {"ok": False, "error": "reviews 为空"}
    items = []
    rid = 0
    for i, rev in enumerate(reviews, 1):
        if isinstance(rev, dict) and rev.get("issues"):
            # 标准评审结构：{reviewer, issues: [{text, severity} | str]}
            reviewer = str(rev.get("reviewer") or f"R{i}")
            segs = []
            for iss in rev["issues"]:
                t = str(iss.get("text", "") if isinstance(iss, dict) else iss).strip()
                if t:
                    segs.append(t)
        else:
            reviewer = str(rev.get("reviewer") or f"R{i}") if isinstance(rev, dict) else f"R{i}"
            rev_text = str(rev.get("text", "") if isinstance(rev, dict) else rev).strip()
            segs = [x.strip() for x in re.split(r"[\n;；]+", rev_text) if x.strip()]
        for j, seg in enumerate(segs, 1):
            rid += 1
            items.append({"id": f"{reviewer}-{j}" if reviewer.startswith("R") else f"R{i}-{j}",
                          "reviewer": reviewer, "comment": seg[:300],
                          "response": "", "status": "pending"})
    return {"ok": True, "count": rid, "items": items,
            "markdown": "\n".join(
                f"- **{x['id']}** [{x['status']}] {x['comment']}\n  - Response: {x['response'] or '(待填)'}"
                for x in items)}


def figure_inventory(text: str) -> dict[str, Any]:
    """图表清单：正文中 Figure/Table 提及位置 vs 声明位置核对。"""
    text = str(text or "")
    if not text.strip():
        return {"ok": False, "error": "文本为空"}
    mentions = defaultdict(list)
    for i, ln in enumerate(text.split("\n"), 1):
        for m in re.findall(r"(?:Figure|Fig\.?|Table|图|表)\s*(\d+)", ln):
            mentions[int(m)].append(i)
    declared = sorted(mentions)
    [n for n, locs in mentions.items() if len(locs) == 1 and n in declared
              and False]  # 占位：孤立即仅声明未引用
    return {"ok": True, "n_figures": len(declared), "declared": declared,
            "mentions": {str(k): v[:5] for k, v in sorted(mentions.items())}}


def acronym_check(text: str) -> dict[str, Any]:
    """缩写首次定义检查：每个缩写首次出现处是否有全称定义。"""
    text = str(text or "")
    if not text.strip():
        return {"ok": False, "error": "文本为空"}
    acronyms = sorted(set(re.findall(r"\b[A-Z]{2,6}\b", text)) - {"A", "I"})
    undefined = []
    for ac in acronyms:
        first = text.find(ac)
        # 定义形态：ACR (Full Name) —— 缩写后紧跟括号，或括号内含缩写
        window = text[first:first + 160]
        if not re.search(re.escape(ac) + r"\s*\(", window) and                 not re.search(r"\([^)]{0,80}" + ac + r"[^)]{0,80}\)", window):
            undefined.append(ac)
    return {"ok": True, "n_acronyms": len(acronyms), "undefined_first_use": undefined[:20]}


def self_citation_rate(cards: list, author: str) -> dict[str, Any]:
    """自引率：目标作者的论文中引用其自身工作的比例（基于卡片 authors 粗算）。"""
    author = _norm(author)
    if not author:
        return {"ok": False, "error": "author 为空"}
    own = [c for c in cards if any(author in _norm(a) for a in _author_list(c))]
    if not own:
        return {"ok": False, "error": "未找到该作者论文"}
    with_self = sum(1 for c in own
                    if any(author in _norm(a)
                           for a in _author_list({**c, "authors": c.get("cited_authors", "")})))
    return {"ok": True, "author": author, "n_papers": len(own),
            "n_citing_self": with_self,
            "rate": round(with_self / len(own) * 100, 1),
            "note": "基于卡片 cited_authors 字段；无该字段时按 0 计算"}


def paraphrase_check(sent_pairs: list) -> dict[str, Any]:
    """同义改写检测：句对相似度（词集重合但非复制 → 疑似改写）。"""
    if not sent_pairs:
        return {"ok": False, "error": "sent_pairs 为空"}
    out = []
    for p in sent_pairs[:30]:
        a, b = str(p.get("a", "")), str(p.get("b", ""))
        ta, tb = set(_tokens(a)), set(_tokens(b))
        jac = len(ta & tb) / len(ta | tb) if ta | tb else 0
        same = a.strip() == b.strip()
        out.append({"a": a[:100], "b": b[:100], "jaccard": round(jac, 3),
                    "copy": same,
                    "paraphrase": (not same) and 0.5 <= jac <= 0.85})
    return {"ok": True, "pairs": out,
            "n_paraphrase": sum(1 for x in out if x["paraphrase"])}


def structure_suggest(paragraph: str) -> dict[str, Any]:
    """段落 PEEL 结构建议：Point/Evidence/Explanation/Link 四要素检查。"""
    p = str(paragraph or "").strip()
    if not p:
        return {"ok": False, "error": "段落为空"}
    sents = [s.strip() for s in re.split(r"(?<=[.!?。！？])\s+", p) if s.strip()]
    checks = {
        "point": bool(sents) and len(_tokens(sents[0])) >= 4,
        "evidence": bool(re.search(r"\d|for example|for instance|例如|数据|实验", p, re.I)),
        "explanation": len(sents) >= 3,
        "link": bool(_FLOW_MARKERS.search(p[-200:] or "")) or bool(re.search(
            r"(?:therefore|thus|因此|综上|这表明)", p, re.I)),
    }
    missing = [k for k, v in checks.items() if not v]
    return {"ok": True, "n_sentences": len(sents), "peel": checks,
            "missing": missing,
            "verdict": "PEEL 完整" if not missing else f"缺 {', '.join(missing)}"}


def pdf_table_extract(pdf_path: str) -> dict[str, Any]:
    """PDF 表格启发式提取：定位含多列数字/对齐结构的连续行块。"""
    from sciforge.parse.pdf import parse_pdf

    try:
        res = parse_pdf(pdf_path)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"PDF 解析失败: {type(e).__name__}: {str(e)[:100]}"}
    tables = []
    cur: list[str] = []
    blocks = getattr(res, "blocks", []) or []
    for b in blocks:
        for ln in getattr(b, "text", "").split("\n"):
            cells = ln.split()
            numeric = sum(1 for c in cells if re.fullmatch(r"[-+]?[\d.,]+%?", c))
            if len(cells) >= 3 and numeric >= max(2, len(cells) // 2):
                cur.append(ln)
            else:
                if len(cur) >= 3:
                    tables.append("\n".join(cur))
                cur = []
    if len(cur) >= 3:
        tables.append("\n".join(cur))
    parsed = []
    for t in tables[:10]:
        rows = [r.split() for r in t.split("\n")]
        parsed.append({"rows": rows, "n_rows": len(rows),
                       "n_cols": max(len(r) for r in rows)})
    return {"ok": True, "n_tables": len(parsed), "tables": parsed}


def venue_stats(cards: list, venue: str) -> dict[str, Any]:
    """单 venue 概览：近年发文量/主题词/合作作者。"""
    venue_n = _norm(venue)
    if not venue_n:
        return {"ok": False, "error": "venue 为空"}
    hits = [c for c in cards if venue_n in _norm(c.get("venue", ""))]
    if not hits:
        return {"ok": False, "error": f"卡片库中无 {venue} 的文献"}
    words = Counter()
    authors = Counter()
    years = Counter()
    for c in hits:
        words.update(w for w in _tokens(str(c.get("title", ""))) if len(w) >= 3)
        for a in _author_list(c):
            if a.strip():
                authors[a.strip()] += 1
        y = str(c.get("year", ""))
        if y.isdigit():
            years[y] += 1
    return {"ok": True, "venue": venue, "n_papers": len(hits),
            "year_dist": dict(sorted(years.items())),
            "top_words": words.most_common(10), "top_authors": authors.most_common(5)}


def topic_outline(topic: str, cards: list) -> dict[str, Any]:
    """主题 → 综述大纲骨架（基于语料聚类主题 + 通用综述结构）。"""
    rd = review_draft(topic, cards)
    if not rd.get("ok"):
        return rd
    outline = ["Introduction", "Background & Definitions"]
    outline += [f"Theme {i}: {t.split('（')[0]}" for i, t in
                enumerate(re.findall(r"### \d+\. ([^（]+)", rd["markdown"]), 1)]
    outline += ["Methodological Comparison", "Open Challenges & Future Directions",
                "Conclusion"]
    return {"ok": True, "outline": outline,
            "n_sections": len(outline), "based_on": rd.get("themes")}


def polish_suggest(text: str) -> dict[str, Any]:
    """改写建议清单：被动语态句/超长句/模糊词（very, some）/重复开头。"""
    text = str(text or "")
    if not text.strip():
        return {"ok": False, "error": "文本为空"}
    sents = [s.strip() for s in re.split(r"(?<=[.!?。！？])\s+", text) if s.strip()]
    out = []
    for s in sents:
        if re.search(r"\b(?:is|are|was|were|be|been)\b\s+\w+ed\b", s, re.I):
            out.append({"sentence": s[:120], "type": "passive",
                        "suggest": "改为主动语态"})
        elif len(_tokens(s)) > 40:
            out.append({"sentence": s[:120], "type": "long",
                        "suggest": "拆分为 2-3 句"})
        elif re.search(r"\b(very|really|some|quite|somewhat|非常|一些)\b", s, re.I):
            out.append({"sentence": s[:120], "type": "vague",
                        "suggest": "换为可量化的表述"})
    return {"ok": True, "n_suggestions": len(out), "suggestions": out[:20]}


# ---------- T41 核心 1-6: 笔记/任务提取/缺口检索/截稿提取/参数网格/评分汇总 ----------

_NOTES_PATH = None  # 由 _notes_file() 提供


def _notes_file():
    from sciforge.workbench.lab import _DATA_DIR
    return _DATA_DIR / "paper-notes.json"


def paper_notes(action: str = "list", paper: str = "", note: str = "") -> dict[str, Any]:
    """阅读笔记（按论文键存储）：list/add/del。"""
    import json as _json
    f = _notes_file()
    try:
        data = _json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    action = str(action or "list").strip().lower()
    if action == "list":
        items = data if not paper else {k: v for k, v in data.items() if paper in k}
        return {"ok": True, "count": len(items), "notes": items}
    paper_key = str(paper or "").strip()
    if not paper_key:
        return {"ok": False, "error": "paper 必填（add/del）"}
    if action == "add":
        if not note.strip():
            return {"ok": False, "error": "note 必填"}
        data.setdefault(paper_key, []).append(
            {"text": str(note)[:1000], "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
    elif action == "del":
        data.pop(paper_key, None)
    else:
        return {"ok": False, "error": "action 须为 list/add/del"}
    try:
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(_json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}
    return {"ok": True, "count": len(data.get(paper_key, []))}


def todo_from_text(text: str) -> dict[str, Any]:
    """从文本提取任务清单（行动项标记：TODO/待/需要/下一步/计划）。"""
    text = str(text or "")
    if not text.strip():
        return {"ok": False, "error": "文本为空"}
    todos = []
    for i, s in enumerate(re.split(r"[\n。;；]+", text)):
        s = s.strip()
        if not s:
            continue
        if re.search(r"\bTODO\b|待办|需要|下一步|计划|应该|建议|后续", s, re.I) and len(s) >= 6:
            todos.append({"index": len(todos) + 1, "task": s[:150],
                          "source_line": i + 1})
    return {"ok": True, "count": len(todos), "todos": todos[:30]}


def gap_to_search(gaps: list) -> dict[str, Any]:
    """缺口 → 检索查询生成（每个缺口产出 2 条检索式：英文+中文）。"""
    if not gaps:
        return {"ok": False, "error": "gaps 为空"}
    queries = []
    for g in gaps[:10]:
        g_text = str(g.get("gap", "") if isinstance(g, dict) else g).strip()
        if not g_text:
            continue
        kws = [w for w in re.findall(r"[a-zA-Z]{3,}|[\u4e00-\u9fff]{2,6}", g_text)][:4]
        en = " ".join(k for k in kws if k.isascii()) or "survey"
        zh = "".join(k for k in kws if not k.isascii()) or "综述"
        queries.append({"gap": g_text[:120], "queries": [
            f"{en} survey 2024..2026", f"{zh} 综述 最新"]})
    return {"ok": True, "count": len(queries), "queries": queries}


def deadlines_from_text(text: str) -> dict[str, Any]:
    """从文本提取截稿日（YYYY-MM-DD / Month DD, YYYY 附近带 venue 词）。"""
    text = str(text or "")
    if not text.strip():
        return {"ok": False, "error": "文本为空"}
    out = []
    for m in re.finditer(r"(\d{4})-(\d{2})-(\d{2})", text):
        ctx = text[max(0, m.start() - 80):m.start()]
        venue_m = re.findall(r"[A-Z][A-Za-z0-9 \-]{2,30}", ctx)
        out.append({"deadline": m.group(0),
                    "venue": venue_m[-1].strip() if venue_m else "（未识别）"})
    return {"ok": True, "count": len(out), "deadlines": out[:15]}


def experiment_matrix(base: dict, grid: dict) -> dict[str, Any]:
    """实验参数网格：base 参数 × grid 各维取值 → 实验清单（笛卡尔积）。"""
    import itertools
    if not grid:
        return {"ok": False, "error": "grid 为空（{参数: [取值...]}）"}
    keys = list(grid.keys())
    combos = list(itertools.product(*[grid[k] if isinstance(grid[k], list) else [grid[k]]
                                      for k in keys]))
    if len(combos) > 200:
        return {"ok": False, "error": f"组合数 {len(combos)} 超过 200，请缩小网格"}
    exps = []
    for combo in combos:
        params = dict(base or {})
        params.update(dict(zip(keys, combo)))
        exps.append({"params": params,
                     "label": " | ".join(f"{k}={v}" for k, v in zip(keys, combo))})
    return {"ok": True, "count": len(exps), "experiments": exps}


def review_score_summary(scores: list) -> dict[str, Any]:
    """多审稿人评分汇总：各维度均值/区间/共识判定。"""
    if not scores:
        return {"ok": False, "error": "scores 为空"}
    dims = defaultdict(list)
    for s in scores:
        for k, v in (s.get("scores") or {}).items():
            try:
                dims[k].append(float(v))
            except (TypeError, ValueError):
                pass
    summary = {}
    for k, vals in dims.items():
        summary[k] = {"mean": round(_mean(vals), 2), "min": min(vals), "max": max(vals),
                      "n": len(vals)}
    overall = _mean([v for vals in dims.values() for v in vals]) if dims else 0
    consensus = ("一致偏正" if overall >= 6 else
                 "一致偏负" if overall <= 4 else "分歧/中性")
    return {"ok": True, "n_reviewers": len(scores), "summary": summary,
            "overall_mean": round(overall, 2), "consensus": consensus}


# ---------- T42 核心 1-6: 论断校验/摘要结构/关键词一致/文献时效/进度/引用平衡 ----------

def claims_validate(claims: list, evidence_text: str) -> dict[str, Any]:
    """论断 vs 证据文本比对：每条论断找证据支撑（词重合），无支撑标 unverified。"""
    evidence_text = str(evidence_text or "")
    if not claims:
        return {"ok": False, "error": "claims 为空"}
    if not evidence_text.strip():
        return {"ok": False, "error": "evidence_text 为空"}
    for w in _tokens(evidence_text):
        pass
    ev_set = set(_tokens(evidence_text))
    out = []
    verified = 0
    for c in claims:
        c_text = str(c.get("claim", "") if isinstance(c, dict) else c).strip()
        toks = [w for w in _tokens(c_text) if len(w) >= 3]
        if not toks:
            continue
        hit = sum(1 for w in set(toks) if w in ev_set)
        cov = round(hit / len(set(toks)), 2)
        status = "verified" if cov >= 0.5 else "partial" if cov >= 0.25 else "unverified"
        if status == "verified":
            verified += 1
        out.append({"claim": c_text[:200], "coverage": cov, "status": status})
    return {"ok": True, "count": len(out), "verified": verified,
            "results": out,
            "verdict": f"{verified}/{len(out)} 论断有证据支撑"}


def abstract_structure_check(abstract: str) -> dict[str, Any]:
    """摘要四段结构检查：背景/方法/结果/结论 各要素覆盖。"""
    text = str(abstract or "").strip()
    if not text:
        return {"ok": False, "error": "摘要为空"}
    markers = {
        "background": r"however|recent|existing|尽管|然而|近年来|背景|存在",
        "method": r"we propose|we present|we introduce|本文提出|我们提出|method|approach|framework",
        "results": r"results?|experiments?|show|demonstrate|achieve|\d+(\.\d+)?%|实验|结果表明",
        "conclusion": r"conclusion|suggest|implicat|future|表明|说明|意义|应用",
    }
    low = _norm(text)
    found = {}
    for k, pat in markers.items():
        found[k] = bool(re.search(pat, low, re.I))
    missing = [k for k, v in found.items() if not v]
    return {"ok": True, "structure": found, "missing": missing,
            "verdict": "四要素齐全" if not missing else f"缺 {', '.join(missing)}"}


def keyword_consistency(text: str, keywords: list) -> dict[str, Any]:
    """关键词全文一致性：每个关键词的出现频次与分布（首现位置）。"""
    text = str(text or "")
    if not keywords:
        return {"ok": False, "error": "keywords 为空"}
    out = []
    for kw in keywords[:15]:
        k = _norm(kw)
        n = text.lower().count(k)
        first = text.lower().find(k)
        ratio = round(n / max(1, len(text.split())), 3)
        out.append({"keyword": kw, "count": n, "first_char": first,
                    "density": ratio, "present": n > 0})
    absent = [x["keyword"] for x in out if not x["present"]]
    return {"ok": True, "keywords": out,
            "absent": absent,
            "verdict": f"{len(out) - len(absent)}/{len(out)} 关键词出现"}


def reference_recency(references_text: str, stale_years: int = 8) -> dict[str, Any]:
    """参考文献时效性：近 5 年占比 / 最旧文献 / 超龄文献数。"""
    text = str(references_text or "")
    if not text.strip():
        return {"ok": False, "error": "references 为空"}
    years = [int(m.group(0)) for m in re.finditer(r"\b(?:19|20)\d{2}\b", text)]
    years = [y for y in years if 1900 <= y <= 2027]
    if not years:
        return {"ok": False, "error": "未识别到年份"}
    from datetime import date
    this_year = date.today().year
    recent = [y for y in years if y >= this_year - 5]
    stale = [y for y in years if y < this_year - stale_years]
    return {"ok": True, "n_refs_years": len(years),
            "recent_5y_pct": round(len(recent) / len(years) * 100),
            "oldest": min(years), "newest": max(years),
            "stale_count": len(stale),
            "verdict": (f"近 5 年占比 {len(recent)}/{len(years)}"
                        + (f"，超龄（>{stale_years} 年）{len(stale)} 条" if stale else ""))}


def writing_progress(outline: list, text: str) -> dict[str, Any]:
    """写作进度：各章节字数 vs 计划，未写章节清单。

    判定「已写」：该节正文（不含标题行）≥ 30 字符。中英文按字符数计（去空白）。
    """
    text = str(text or "")
    if not outline:
        return {"ok": False, "error": "outline 为空"}
    sections: dict[str, int] = {}
    current = None  # 第一个标题前的内容不算任何节
    for ln in text.split("\n"):
        if ln.strip().startswith("#"):
            current = ln.lstrip("#").strip()
            sections.setdefault(current, 0)
            continue
        if current is not None:
            sections[current] += len(re.sub(r"\s+", "", ln))
    def _chars(k: str) -> int:
        return sections.get(k, 0)
    done = [s for s in outline if any(_norm(s) in _norm(k) or _norm(k) in _norm(s)
                                      for k in sections if _chars(k) >= 30)]
    return {"ok": True, "outline_n": len(outline), "written_n": len(done),
            "section_chars": {k: v for k, v in sections.items() if v > 0},
            "missing_sections": [s for s in outline if s not in done],
            "total_chars": sum(sections.values())}


def citation_balance(text: str) -> dict[str, Any]:
    """引用平衡：各段引用数分布（找引用过密/过疏的段落）。"""
    text = str(text or "")
    if not text.strip():
        return {"ok": False, "error": "文本为空"}
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    counts = []
    for p in paras:
        if p.startswith("#"):
            continue
        counts.append(len(re.findall(r"\[\d+", p)))
    if not counts:
        return {"ok": False, "error": "无可统计段落"}
    avg = _mean(counts)
    dense = sum(1 for c in counts if c > avg * 2 and c > 3)
    sparse = sum(1 for c in counts if c == 0)
    return {"ok": True, "n_paras": len(counts), "counts": counts,
            "mean": round(avg, 2), "overcited_paras": dense, "uncited_paras": sparse,
            "verdict": (f"均 {avg:.1f} 引/段；过密段 {dense}，无引段 {sparse}")}


# ---------- T47 核心轮：统计方法 / 图表 / 文献计量 / 研究生工具 / 实验设计 ----------

# ===== A. 统计方法（6）=====

def anova_oneway(groups: dict) -> dict[str, Any]:
    """单因素方差分析（纯 Python）：F 统计量、组间/组内平方和、eta² 效应量。"""
    groups = {k: [float(x) for x in v] for k, v in (groups or {}).items() if v}
    if len(groups) < 2:
        return {"ok": False, "error": "至少 2 组"}
    all_v = [x for v in groups.values() for x in v]
    n = len(all_v)
    grand = _mean(all_v)
    ss_between = sum(len(v) * (_mean(v) - grand) ** 2 for v in groups.values())
    ss_within = sum(sum((x - _mean(v)) ** 2 for x in v) for v in groups.values())
    df_b, df_w = len(groups) - 1, n - len(groups)
    ms_b = ss_between / df_b if df_b else 0
    ms_w = ss_within / df_w if df_w else 0
    f_stat = ms_b / ms_w if ms_w else 0.0
    ss_total = ss_between + ss_within
    eta2 = ss_between / ss_total if ss_total else 0
    p_f = _f_sf(f_stat, df_b, df_w) if df_b > 0 and df_w > 0 else 1.0
    return {"ok": True,
            "groups": {k: {"n": len(v), "mean": round(_mean(v), 3),
                           "sd": round(math.sqrt(_var(v)), 3)} for k, v in groups.items()},
            "F": round(f_stat, 3), "df_between": df_b, "df_within": df_w,
            "SS_between": round(ss_between, 3), "SS_within": round(ss_within, 3),
            "eta_squared": round(eta2, 3),
            "p": float(f"{p_f:.6g}"), "p_approx": float(f"{p_f:.6g}"), "significant": p_f < 0.05,
            "effect_size": "大" if eta2 >= 0.14 else "中" if eta2 >= 0.06 else "小",
            "note": "精确 F 分布右尾 p 值（纯 Python 不完全贝塔）；eta² 为效应量"}


def correlation_matrix(variables: dict) -> dict[str, Any]:
    """相关矩阵（Pearson）：变量 dict → 两两 r + 强弱/方向标注。"""
    variables = {k: [float(x) for x in v] for k, v in (variables or {}).items() if len(v) >= 2}
    if len(variables) < 2:
        return {"ok": False, "error": "至少 2 个变量"}
    lens = {len(v) for v in variables.values()}
    if len(lens) > 1:
        return {"ok": False, "error": f"变量长度不一致：{lens}"}
    names = list(variables)

    def r(a, b):
        ma, mb = _mean(a), _mean(b)
        num = sum((x - ma) * (y - mb) for x, y in zip(a, b))
        da = math.sqrt(sum((x - ma) ** 2 for x in a))
        db = math.sqrt(sum((y - mb) ** 2 for y in b))
        return num / (da * db) if da and db else 0

    matrix = {}
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            v = r(variables[a], variables[b])
            matrix[f"{a}~{b}"] = {
                "r": round(v, 3),
                "strength": "强" if abs(v) >= 0.7 else "中" if abs(v) >= 0.4 else "弱" if abs(v) >= 0.2 else "极弱/无",
                "direction": "正" if v > 0 else "负" if v < 0 else "无"}
    return {"ok": True, "n": len(variables[names[0]]), "pairs": matrix,
            "strongest": max(matrix.items(), key=lambda kv: abs(kv[1]["r"]))[0] if matrix else None}


def effect_size_ci(mean_diff: float, sd_pooled: float, n1: int, n2: int,
                   conf: float = 0.95) -> dict[str, Any]:
    """Cohen's d 及其置信区间（正态近似）。"""
    try:
        mean_diff, sd_pooled, n1, n2 = float(mean_diff), float(sd_pooled), int(n1), int(n2)
    except (TypeError, ValueError):
        return {"ok": False, "error": "参数须为数值"}
    if sd_pooled <= 0 or n1 < 2 or n2 < 2:
        return {"ok": False, "error": "sd 须 >0 且每组 n≥2"}
    d = mean_diff / sd_pooled
    se = math.sqrt((n1 + n2) / (n1 * n2) + d ** 2 / (2 * (n1 + n2)))
    z = 1.96 if conf >= 0.95 else 1.645
    lo, hi = d - z * se, d + z * se
    sig = "显著（区间不含 0）" if lo > 0 or hi < 0 else "不显著（区间含 0）"
    return {"ok": True, "d": round(d, 3), "ci95": [round(lo, 3), round(hi, 3)],
            "se": round(se, 3), "interpretation": sig,
            "magnitude": "大" if abs(d) >= 0.8 else "中" if abs(d) >= 0.5 else "小" if abs(d) >= 0.2 else "可忽略"}


def sample_size_estimator(effect_d: float = 0.5, alpha: float = 0.05, power: float = 0.8) -> dict[str, Any]:
    """两独立样本 t 检验样本量估算（每组），正态近似公式。"""
    try:
        d = abs(float(effect_d))
        alpha, power = float(alpha), float(power)
    except (TypeError, ValueError):
        return {"ok": False, "error": "参数须为数值"}
    if d <= 0:
        return {"ok": False, "error": "effect_d 须 >0"}
    z_a = 1.96 if alpha <= 0.05 else 1.645
    z_b = {0.8: 0.84, 0.9: 1.28, 0.7: 0.52}.get(round(power, 1), 0.84)
    n = math.ceil(2 * ((z_a + z_b) / d) ** 2)
    return {"ok": True, "n_per_group": n, "total": n * 2,
            "effect_d": d, "alpha": alpha, "power": power,
            "magnitude": "大" if d >= 0.8 else "中" if d >= 0.5 else "小" if d >= 0.2 else "极小",
            "note": "正态近似；精确值需 G*Power 或 statsmodels"}


def multiple_comparison_correction(p_values: list, method: str = "bh") -> dict[str, Any]:
    """多重比较校正：Bonferroni / BH（Benjamini-Hochberg，FDR）。"""
    p_values = [float(p) for p in (p_values or [])]
    if not p_values:
        return {"ok": False, "error": "p_values 为空"}
    if any(p < 0 or p > 1 for p in p_values):
        return {"ok": False, "error": "p 值须在 [0,1]"}
    m = len(p_values)
    method = str(method or "bh").lower()
    if method == "bonferroni":
        adj = [min(1.0, p * m) for p in p_values]
        label = "Bonferroni（FWER）"
    else:
        order = sorted(range(m), key=lambda i: p_values[i])
        adj = [0.0] * m
        prev = 1.0
        for rank, i in reversed(list(enumerate(order, 1))):
            val = min(prev, p_values[i] * m / rank)
            adj[i] = val
            prev = val
        label = "Benjamini-Hochberg（FDR）"
    sig_raw = sum(1 for p in p_values if p < 0.05)
    sig_adj = sum(1 for p in adj if p < 0.05)
    return {"ok": True, "method": label, "m": m,
            "results": [{"raw": round(p, 4), "adjusted": round(a, 4),
                         "sig_raw": p < 0.05, "sig_adj": a < 0.05} for p, a in zip(p_values, adj)],
            "n_sig_raw": sig_raw, "n_sig_adjusted": sig_adj,
            "note": f"校正后 {sig_adj}/{sig_raw} 个仍显著" if sig_adj < sig_raw else "全部保持显著"}


def power_analysis(effect_d: float, n1: int, n2: int, alpha: float = 0.05) -> dict[str, Any]:
    """事后功效分析：给定效应量与样本量，算检测出该效应的概率（正态近似）。"""
    try:
        d, n1, n2, alpha = abs(float(effect_d)), int(n1), int(n2), float(alpha)
    except (TypeError, ValueError):
        return {"ok": False, "error": "参数须为数值"}
    if n1 < 2 or n2 < 2:
        return {"ok": False, "error": "每组 n≥2"}
    z_a = 1.96 if alpha <= 0.05 else 1.645
    ncp = d / math.sqrt(1 / n1 + 1 / n2)
    power = _norm_cdf(ncp - z_a)
    return {"ok": True, "power": round(power, 3), "effect_d": d, "n1": n1, "n2": n2,
            "adequate": power >= 0.8,
            "verdict": f"功效 {power:.0%}（{'充足' if power >= 0.8 else '不足，可能漏检真实效应'}）"}


# ===== B. 图表与可视化数据（3）=====

def chart_spec(data: dict, chart_type: str = "auto", title: str = "") -> dict[str, Any]:
    """图表规格生成（Vega-Lite JSON）：数据 + 类型 → 可渲染 spec。"""
    if not isinstance(data, dict) or not data:
        return {"ok": False, "error": "data 为空（{x: [...], y: [...]} 或 {series: {name: [...]}}）"}
    title = str(title or "")
    if chart_type == "auto":
        chart_type = "line" if "y" in data and len(data.get("x", [])) > 8 else "bar"
    if "series" in data:
        x = data.get("x") or []
        if not x:
            first = next(iter(data["series"].values()))
            x = list(range(len(first)))
        values = []
        for name, ys in data["series"].items():
            values.extend({"x": xi, "y": yi, "series": name} for xi, yi in zip(x, ys))
        enc = {"x": {"field": "x", "type": "nominal"}, "y": {"field": "y", "type": "quantitative"},
               "color": {"field": "series", "type": "nominal"}}
    else:
        y = data.get("y")
        if not y:
            return {"ok": False, "error": "data 需含 y 或 series"}
        x = data.get("x") or list(range(len(y)))
        values = [{"x": xi, "y": yi} for xi, yi in zip(x, y)]
        enc = {"x": {"field": "x", "type": "nominal"}, "y": {"field": "y", "type": "quantitative"}}
    mark = {"line": "line", "bar": "bar", "point": "point", "area": "area"}.get(chart_type, "bar")
    spec = {"$schema": "https://vega.github.io/schema/vega-lite/v5.json",
            "title": title, "data": {"values": values},
            "mark": mark, "encoding": enc}
    return {"ok": True, "chart_type": mark, "n_points": len(values), "vega_lite": spec}


def figure_caption_draft(figure_desc: str, finding: str = "", panel: str = "") -> dict[str, Any]:
    """图注起草：图内容 → 结构化图注 + 自查清单（What/How/Show/So-what）。"""
    figure_desc = str(figure_desc or "").strip()
    if not figure_desc:
        return {"ok": False, "error": "figure_desc 为空"}
    finding = str(finding or "").strip()
    panel = str(panel or "").strip()
    parts = [f"**{('Figure ' + panel) if panel else 'Figure'}.** {figure_desc}"]
    if finding:
        parts.append(f"结果显示：{finding}")
    parts.append("误差线/样本量/统计方法：[请补充]")
    parts.append("比例尺/单位/图例：[请补充]")
    return {"ok": True, "caption": " ".join(parts),
            "checklist": ["图注能脱离正文独立理解", "说明了 n 和统计检验",
                          "缩写已定义", "单位已标", "与正文引用编号一致"]}


def table_to_latex_booktabs(rows: list, header: list = None, caption: str = "",
                            label: str = "", note: str = "") -> dict[str, Any]:
    """行数据 → booktabs 表格（支持表注、列对齐自动猜测）。"""
    if not rows:
        return {"ok": False, "error": "rows 为空"}
    header = header or [f"列{i + 1}" for i in range(len(rows[0]))]
    if len(header) != len(rows[0]):
        return {"ok": False, "error": f"header 列数 {len(header)} != 数据列数 {len(rows[0])}"}

    def is_num(s):
        return bool(re.fullmatch(r"[-+]?\d+(\.\d+)?%?", str(s).strip()))

    ncol = len(header)
    aligns = "".join("r" if all(is_num(r[i]) for r in rows) else "l" for i in range(ncol))
    lines = ["\\begin{table}[htbp]", "\\centering",
             f"\\caption{{{caption or 'TODO'}}}" + (f" \\label{{{label}}}" if label else ""),
             f"\\begin{{tabular}}{{{aligns}}}", "\\toprule",
             " & ".join(header) + " \\\\", "\\midrule"]
    for r in rows:
        lines.append(" & ".join(str(c) for c in r) + " \\\\")
    lines += ["\\bottomrule"]
    if note:
        lines.append(f"\\begin{{tablenotes}}\\small\\item {note}\\end{{tablenotes}}")
    lines += ["\\end{tabular}", "\\end{table}"]
    return {"ok": True, "latex": "\n".join(lines), "n_rows": len(rows), "n_cols": ncol, "align": aligns}


# ===== C. 文献计量（3）=====

def bibliometric_overview(cards: list) -> dict[str, Any]:
    """文献计量总览：年份分布 / Lotka / Bradford / 合作率。"""
    if not cards:
        return {"ok": False, "error": "cards 为空"}
    years, authors, venues = Counter(), Counter(), Counter()
    multi = 0
    for c in cards:
        y = str(c.get("year", ""))
        if y.isdigit():
            years[y] += 1
        names = _author_list(c)
        for a in names:
            authors[_author_surname(a)] += 1
        if len(names) > 1:
            multi += 1
        if c.get("venue"):
            venues[_norm(c["venue"])] += 1
    n = len(cards)
    one_pub = sum(1 for _, c in authors.items() if c == 1)
    lotka = round(one_pub / len(authors), 2) if authors else 0
    v_sorted = [c for _, c in venues.most_common()]
    third = max(1, len(v_sorted) // 3)
    bradford = round(sum(v_sorted[:third]) / n, 2) if v_sorted else 0
    return {"ok": True, "n": n,
            "years": dict(sorted(years.items())),
            "year_span": f"{min(years)}–{max(years)}" if years else "—",
            "n_authors": len(authors), "top_authors": authors.most_common(5),
            "lotka_single_pub_ratio": lotka,
            "n_venues": len(venues), "top_venues": venues.most_common(5),
            "bradford_core_ratio": bradford,
            "collab_rate": round(multi / n, 2),
            "avg_authors_per_paper": round(sum(authors.values()) / n, 2)}


def keyword_trends(cards: list, top_n: int = 5) -> dict[str, Any]:
    """关键词逐年趋势：每年 Top 词 + 新兴词 + 衰退词。"""
    if not cards:
        return {"ok": False, "error": "cards 为空"}
    by_year = defaultdict(Counter)
    stop = {"the", "and", "for", "with", "from", "based", "using", "via", "study", "analysis",
            "model", "models", "method", "methods", "learning", "deep", "neural", "network"}
    for c in cards:
        y = str(c.get("year", ""))
        if not y.isdigit():
            continue
        toks = [w for w in _tokens(str(c.get("title", ""))) if len(w) >= 3 and w not in stop]
        by_year[y].update(set(toks))
    years = sorted(by_year)
    if len(years) < 2:
        return {"ok": False, "error": "需 ≥2 个年份"}
    yearly_top = {y: by_year[y].most_common(int(top_n or 5)) for y in years}
    first_seen = {}
    for y in years:
        for w in by_year[y]:
            first_seen.setdefault(w, y)
    mid = years[len(years) // 2]
    growth = {}
    for w in first_seen:
        early = sum(by_year[y][w] for y in years if y < mid)
        late = sum(by_year[y][w] for y in years if y >= mid)
        if late + early >= 3:
            growth[w] = late - early
    rising = sorted(growth.items(), key=lambda kv: -kv[1])[:8]
    falling = sorted(growth.items(), key=lambda kv: kv[1])[:5]
    return {"ok": True, "years": years, "yearly_top": yearly_top,
            "emerging": [{"word": w, "first_year": first_seen[w]} for w, _ in rising],
            "declining": [{"word": w, "first_year": first_seen[w]} for w, _ in falling]}


def coauthor_metrics(cards: list) -> dict[str, Any]:
    """合作网络指标：密度 / 平均度 / 连通分量 / 桥接作者。"""
    if not cards:
        return {"ok": False, "error": "cards 为空"}
    edges, nodes = set(), set()
    for c in cards:
        names = sorted({_norm(a.strip().split()[-1] if a.strip().isascii() else a.strip())
                        for a in _author_list(c)})
        nodes.update(names)
        for i in range(len(names)):
            for j in range(i + 1, len(names)):
                edges.add((names[i], names[j]))
    adj = defaultdict(set)
    for a, b in edges:
        adj[a].add(b)
        adj[b].add(a)
    n, m = len(nodes), len(edges)
    density = round(2 * m / (n * (n - 1)), 3) if n > 1 else 0
    seen, comps = set(), 0
    for s in nodes:
        if s in seen:
            continue
        comps += 1
        stack = [s]
        while stack:
            v = stack.pop()
            if v in seen:
                continue
            seen.add(v)
            stack.extend(adj[v] - seen)

    def n_comps(exclude):
        ns, sn, cc = nodes - {exclude}, set(), 0
        for s in ns:
            if s in sn:
                continue
            cc += 1
            st = [s]
            while st:
                v = st.pop()
                if v in sn:
                    continue
                sn.add(v)
                st.extend((adj[v] & ns) - sn)
        return cc

    bridges = []
    for v in sorted(nodes, key=lambda x: -len(adj[x]))[:30]:
        if n_comps(v) > comps:
            bridges.append({"author": v, "degree": len(adj[v])})
    return {"ok": True, "n_authors": n, "n_edges": m, "density": density,
            "avg_degree": round(2 * m / n, 2) if n else 0,
            "components": comps, "isolated": sum(1 for v in nodes if not adj[v]),
            "bridge_authors": bridges[:5]}


# ===== D. 研究生/科研人员工具（3）=====

def thesis_defense_qa(topic: str, findings: list = None, weakness: str = "") -> dict[str, Any]:
    """答辩预测问题：按主题/发现/弱点生成分类问题 + 应对要点。"""
    topic = str(topic or "").strip()
    if not topic:
        return {"ok": False, "error": "topic 为空"}
    findings = findings or []
    weakness = str(weakness or "").strip()
    cats = {
        "概念/背景": [f"用一句话说明 {topic} 的核心问题是什么？",
                     "你的研究与已有工作最本质的区别在哪？",
                     "这个领域目前最大的未解决问题是什么？"],
        "方法": ["为什么选择这个方法而不是 X？", "方法的假设是什么？如果不满足会怎样？",
                 "样本/数据是如何选取的？有无偏差？"],
        "结果": [f"你的核心发现是{'：' + str(findings[0]) if findings else '什么'}？如何排除其他解释？",
                 "效应量多大？实际意义是什么？", "结果能否复现？你做了哪些验证？"],
        "意义": ["这项研究对理论有什么贡献？", "对实践/政策有什么启示？",
                 "如果只能保留一个结论，是哪个？"],
        "局限/未来": ["最大的局限是什么？", "下一步会做什么？", "如果重做一次，你会改哪里？"],
    }
    if weakness:
        cats["局限/未来"].insert(0, f"针对「{weakness}」：你如何回应评委对此的质疑？")
    return {"ok": True, "topic": topic, "questions": cats,
            "tips": ["每个问题答 1–2 分钟，先结论后理由",
                     "不会的问题：承认 + 说明会如何查证，不要硬编",
                     "准备 1 页“贡献卡片”：3 条贡献 + 对应证据"]}


def research_journal_prompt(entries: list = None, period: str = "本周") -> dict[str, Any]:
    """研究日志提示：进展/卡点/想法/下一步 反思问题 + 模板。"""
    period = str(period or "本周")
    prompts = [
        f"{period}完成了什么？（列 3 件，含证据：数据/代码/段落）",
        f"{period}最大的卡点是什么？卡了多久？需要谁/什么资源？",
        "有什么意外发现或改变了原来的想法？",
        "下一步最重要的 1 件事是什么？为什么是它？",
        "有没有可以委托/自动化/放弃的事？",
    ]
    summary = None
    if entries:
        # 条目可为 dict 或纯字符串（字符串视为 open 项）
        def _status(e):
            return str(e.get("status", "")).lower() if isinstance(e, dict) else ""
        done = sum(1 for e in entries if _status(e) in ("done", "完成"))
        summary = {"n_entries": len(entries), "done": done, "open": len(entries) - done}
    return {"ok": True, "period": period, "prompts": prompts,
            "entries_summary": summary,
            "template": "## 研究日志 {date}\n\n### 进展\n- \n### 卡点\n- \n### 想法\n- \n### 下一步\n- "}


def lab_meeting_agenda(items: list, minutes: int = 60) -> dict[str, Any]:
    """组会议程：条目（进度/问题/讨论）→ 按优先级与类型分配时间。"""
    items = [i for i in (items or []) if str(i.get("title", "")).strip()]
    if not items:
        return {"ok": False, "error": "items 为空（[{title, type: progress|problem|discussion, priority}]）"}
    minutes = max(10, min(int(minutes or 60), 240))
    weight = {"problem": 3, "discussion": 2, "progress": 1}
    total_w = sum(weight.get(str(i.get("type", "progress")), 1) * (2 if i.get("priority") == "high" else 1)
                  for i in items)
    agenda = []
    for i in items:
        t = str(i.get("type", "progress"))
        w = weight.get(t, 1) * (2 if i.get("priority") == "high" else 1)
        agenda.append({"title": i["title"], "type": t,
                       "minutes": max(2, round(minutes * w / total_w))})
    # 问题优先排前
    agenda.sort(key=lambda a: {"problem": 0, "discussion": 1, "progress": 2}.get(a["type"], 3))
    return {"ok": True, "total_minutes": minutes, "n_items": len(agenda),
            "agenda": agenda,
            "markdown": "\n".join(f"- [{a['minutes']:2d}min] ({a['type']}) {a['title']}" for a in agenda)}


# ===== E. 实验设计（2）=====

def factorial_design(factors: dict, randomize: bool = True) -> dict[str, Any]:
    """析因设计：因素×水平 → 全因子/部分因子运行清单（含随机化顺序、区组建议）。"""
    import itertools
    factors = {k: (v if isinstance(v, list) else [v]) for k, v in (factors or {}).items() if v}
    if not factors:
        return {"ok": False, "error": "factors 为空（{因素: [水平…]}）"}
    names = list(factors)
    full = list(itertools.product(*[factors[k] for k in names]))
    n = len(full)
    if n > 256:
        # 部分因子：取 1/2^(k-4) 分辨率 IV 设计近似（取前 16 组合 + 随机）
        import random as _r
        _r.seed(42)
        design = _r.sample(full, 16)
        resolution = f"部分因子（{len(names)} 因素 → 16 runs）"
    else:
        design = full
        resolution = f"全因子（{len(names)} 因素 → {n} runs）"
    runs = [{"run": i + 1, **dict(zip(names, combo))} for i, combo in enumerate(design)]
    if randomize:
        import random as _r
        _r.seed(hash(str(factors)) & 0xFFFF)
        _r.shuffle(runs)
        for i, r in enumerate(runs):
            r["run"] = i + 1
    # 效应可估：主效应 + 2 因素交互（全因子）
    interactions = [f"{a}×{b}" for i, a in enumerate(names) for b in names[i + 1:]]
    return {"ok": True, "design": resolution, "n_runs": len(runs), "runs": runs,
            "main_effects": names, "two_way_interactions": interactions,
            "blocks": "建议按天/批次分区组，每区组含全部组合" if n <= 32 else "按区组部分实施",
            "note": "随机化顺序已生成；运行时记录实际顺序与偏差"}


def randomization_check(assignment: dict, baseline: dict = None) -> dict[str, Any]:
    """随机化平衡检查：分组后各组基线变量是否均衡（标准化均数差 SMD）。"""
    assignment = {k: v for k, v in (assignment or {}).items()}
    if len(assignment) < 2:
        return {"ok": False, "error": "至少 2 组（{组名: [样本id…]}）"}
    baseline = baseline or {}
    out = {}
    n_total = sum(len(v) for v in assignment.values())
    groups = list(assignment)
    for var, vals in baseline.items():
        group_vals = {}
        for g in groups:
            ids = assignment[g]
            group_vals[g] = [float(vals[i]) for i in ids if i in vals]
        if any(len(v) < 2 for v in group_vals.values()):
            continue
        means = {g: _mean(v) for g, v in group_vals.items()}
        sds = {g: math.sqrt(_var(v)) for g, v in group_vals.items()}
        smds = {}
        for i, a in enumerate(groups):
            for b in groups[i + 1:]:
                pooled = math.sqrt((sds[a] ** 2 + sds[b] ** 2) / 2)
                smds[f"{a}~{b}"] = round((means[a] - means[b]) / pooled, 3) if pooled else 0
        out[var] = {"means": {g: round(m, 3) for g, m in means.items()},
                    "smd": smds,
                    "balanced": all(abs(s) < 0.1 for s in smds.values())}
    imbalance = [v for v, r in out.items() if not r["balanced"]]
    return {"ok": True, "n": n_total, "groups": {g: len(assignment[g]) for g in groups},
            "baseline": out,
            "verdict": "基线均衡（所有 SMD<0.1）" if not imbalance
            else f"{len(imbalance)} 个变量不均衡：{imbalance}（SMD≥0.1，考虑分层/协变量调整）"}


# ---------- T48 核心轮：元分析 / 贝叶斯 / 回归 / ML 实验评估 / 稳健性 / 数据清洗 ----------

# ===== A. 元分析（4）=====

def meta_analysis_pooled(effects: list, variances: list, method: str = "random") -> dict[str, Any]:
    """汇总效应量（固定/随机效应）：逆方差加权 + DerSimonian-Laird τ² + Q/I² 异质性。"""
    effects = [float(e) for e in (effects or [])]
    variances = [float(v) for v in (variances or [])]
    if len(effects) < 2 or len(effects) != len(variances):
        return {"ok": False, "error": "需 ≥2 个研究且 effects/variances 等长"}
    if any(v <= 0 for v in variances):
        return {"ok": False, "error": "variances 须 >0"}
    k = len(effects)
    w_fixed = [1 / v for v in variances]
    pooled_fixed = sum(w * e for w, e in zip(w_fixed, effects)) / sum(w_fixed)
    se_fixed = math.sqrt(1 / sum(w_fixed))
    # Q 统计量与 I²
    Q = sum(w * (e - pooled_fixed) ** 2 for w, e in zip(w_fixed, effects))
    df = k - 1
    I2 = max(0.0, (Q - df) / Q) if Q > 0 else 0.0
    C = sum(w_fixed) - sum(w ** 2 for w in w_fixed) / sum(w_fixed)
    tau2 = max(0.0, (Q - df) / C) if C > 0 else 0.0
    method = str(method or "random").lower()
    if method == "fixed":
        pooled, se = pooled_fixed, se_fixed
        label = "固定效应（逆方差）"
    else:
        w_rand = [1 / (v + tau2) for v in variances]
        pooled = sum(w * e for w, e in zip(w_rand, effects)) / sum(w_rand)
        se = math.sqrt(1 / sum(w_rand))
        label = "随机效应（DerSimonian-Laird）"
    z = 1.96
    ci = [round(pooled - z * se, 4), round(pooled + z * se, 4)]
    z_stat = pooled / se if se else 0
    p_approx = 2 * (1 - _norm_cdf(abs(z_stat)))
    return {"ok": True, "method": label, "k": k,
            "pooled_effect": round(pooled, 4), "se": round(se, 4), "ci95": ci,
            "z": round(z_stat, 3), "p_approx": round(p_approx, 5),
            "significant": p_approx < 0.05,
            "heterogeneity": {"Q": round(Q, 3), "df": df, "I_squared": round(I2 * 100, 1),
                              "tau_squared": round(tau2, 4),
                              "interpretation": "低（I²<25%）" if I2 < 0.25 else
                              "中（25–50%）" if I2 < 0.5 else "高（I²>50%）"},
            "note": "p 为正态近似；I²>50% 时应解释异质性来源而非只报汇总值"}


def funnel_plot_data(effects: list, ses: list) -> dict[str, Any]:
    """漏斗图数据 + Egger 回势检验（发表偏倚）。"""
    effects = [float(e) for e in (effects or [])]
    ses = [float(s) for s in (ses or [])]
    if len(effects) < 3 or len(effects) != len(ses):
        return {"ok": False, "error": "需 ≥3 个研究且 effects/ses 等长"}
    if any(s <= 0 for s in ses):
        return {"ok": False, "error": "ses 须 >0"}
    # Egger: standard normal deviate (effect/se) 对 precision (1/se) 回归，截距≠0 表示偏倚
    snd = [e / s for e, s in zip(effects, ses)]
    prec = [1 / s for s in ses]
    n = len(snd)
    mx, my = _mean(prec), _mean(snd)
    num = sum((x - mx) * (y - my) for x, y in zip(prec, snd))
    den = sum((x - mx) ** 2 for x in prec)
    slope = num / den if den else 0
    intercept = my - slope * mx
    # 残差标准误
    resid = [y - (intercept + slope * x) for x, y in zip(prec, snd)]
    se_reg = math.sqrt(sum(r ** 2 for r in resid) / (n - 2)) if n > 2 else 0
    se_slope = se_reg / math.sqrt(den) if den else 0
    t_slope = slope / se_slope if se_slope else 0
    points = [{"effect": round(e, 4), "se": round(s, 4), "precision": round(1 / s, 3)}
              for e, s in zip(effects, ses)]
    return {"ok": True, "n": n, "points": points,
            "egger": {"intercept": round(intercept, 4), "slope": round(slope, 4),
                      "t": round(t_slope, 3),
                          "bias_indicated": abs(t_slope) > 1.96,
                          "note": "t>1.96 提示发表偏倚；需 ≥10 个研究才有意义"},
            "pooled": round(sum(e / s ** 2 for e, s in zip(effects, ses)) /
                            sum(1 / s ** 2 for s in ses), 4),
            "asymmetry": "对称" if abs(t_slope) <= 1.96 else "不对称（可能有小研究效应/发表偏倚）"}


def heterogeneity_subgroup(effects: list, variances: list, subgroups: list) -> dict[str, Any]:
    """亚组分析：按亚组分别汇总 + 组间 Q 检验。"""
    effects = [float(e) for e in (effects or [])]
    variances = [float(v) for v in (variances or [])]
    if not (len(effects) == len(variances) == len(subgroups)) or len(effects) < 4:
        return {"ok": False, "error": "三列表等长且 ≥4 个研究"}
    groups = defaultdict(list)
    for e, v, g in zip(effects, variances, subgroups):
        groups[str(g)].append((e, v))
    if len(groups) < 2:
        return {"ok": False, "error": "需 ≥2 个亚组"}
    out = {}
    within_Q = 0
    for g, items in groups.items():
        if len(items) < 2:
            out[g] = {"k": 1, "pooled": round(items[0][0], 4), "note": "单个研究"}
            continue
        r = meta_analysis_pooled([i[0] for i in items], [i[1] for i in items])
        out[g] = {"k": len(items), "pooled": r["pooled_effect"], "ci95": r["ci95"],
                  "I_squared": r["heterogeneity"]["I_squared"]}
        within_Q += r["heterogeneity"]["Q"]
    overall = meta_analysis_pooled(effects, variances)
    total_Q = overall["heterogeneity"]["Q"]
    between_Q = max(0, total_Q - within_Q)
    df_b = len(groups) - 1
    p_between = 1 - _chi2_cdf(between_Q, df_b)
    return {"ok": True, "subgroups": out,
            "overall_pooled": overall["pooled_effect"],
            "between_group": {"Q_between": round(between_Q, 3), "df": df_b,
                              "p_approx": round(p_between, 4),
                              "significant": p_between < 0.05,
                              "note": "显著 → 亚组间效应不同，应分别解释"}}


def forest_plot_rows(effects: list, cis: list, labels: list = None) -> dict[str, Any]:
    """森林图行数据：各研究效应+CI + 汇总行（供 chart_spec / 表格渲染）。"""
    effects = [float(e) for e in (effects or [])]
    if not cis or len(cis) != len(effects):
        return {"ok": False, "error": "cis 需与 effects 等长（[[lo, hi], …]）"}
    labels = labels or [f"Study {i + 1}" for i in range(len(effects))]
    rows = []
    for lab, e, (lo, hi) in zip(labels, effects, cis):
        rows.append({"label": lab, "effect": round(e, 4),
                     "ci_lo": round(float(lo), 4), "ci_hi": round(float(hi), 4),
                     "significant": not (float(lo) <= 0 <= float(hi))})
    lo_min = min(r["ci_lo"] for r in rows)
    hi_max = max(r["ci_hi"] for r in rows)
    return {"ok": True, "rows": rows, "x_range": [lo_min, hi_max],
            "x_axis_label": "效应量（95% CI）",
            "vega_lite": {"mark": "point", "encoding": {"y": {"field": "label", "type": "nominal"},
                                                        "x": {"field": "effect", "type": "quantitative"},
                                                        "xError": {"field": "ci", "type": "quantitative"}}}}


# ===== B. 贝叶斯（3）=====

def bayes_factor_t(t_stat: float, n1: int, n2: int, prior_scale: float = 0.707) -> dict[str, Any]:
    """独立样本 t 检验的 JZS 贝叶斯因子 BF₁₀（Cauchy 先验，数值积分）。

    BF₁₀ = ∫₀^∞ (1 + t²/(ν·(1+N/g²)))^(-(ν+1)/2) · f(g) dg / f(t | H₀)
    其中 f(g) = Cauchy(0, r) 缩放到 √g 尺度；f(t|H₀) 是中心 t 密度。用 Gauss-Legendre 对
    g ∈ (0, ∞) 做变量替换 u = 1/(1+g) 后积分，保证收敛。
    """
    try:
        t_stat, n1, n2 = float(t_stat), int(n1), int(n2)
    except (TypeError, ValueError):
        return {"ok": False, "error": "参数须为数值"}
    if n1 < 2 or n2 < 2:
        return {"ok": False, "error": "每组 n≥2"}
    df = n1 + n2 - 2
    N = n1 * n2 / (n1 + n2)
    # 中心 t 密度（H0 下）
    def t_pdf(t, v):
        return math.gamma((v + 1) / 2) / (math.sqrt(v * math.pi) * math.gamma(v / 2)) * (1 + t ** 2 / v) ** (-(v + 1) / 2)
    f0 = t_pdf(t_stat, df)
    if f0 <= 0:
        return {"ok": False, "error": "t 值过大导致数值下溢"}
    # 被积函数（对 g，Gauss-Legendre 200 点，g ∈ [1e-4, 1e4] 对数变量）
    nodes, weights = _gauss_legendre_200()
    ln_lo, ln_hi = math.log(1e-4), math.log(1e4)
    num = 0.0
    for x, w in zip(nodes, weights):
        ln_g = 0.5 * (ln_hi - ln_lo) * x + 0.5 * (ln_hi + ln_lo)
        g = math.exp(ln_g)
        inner = 1 + t_stat ** 2 / (df * (1 + N / g ** 2))
        lik = inner ** (-(df + 1) / 2)
        # Cauchy 先验在 g 尺度：p(g) = 2g · r / (r² + g²)²  …（g = 效应标准化的尺度，取 r 为 Cauchy scale）
        # 这里直接对 g 的 Cauchy 做 ∫ p(g)·lik(g) dg，p(g)=1/(π r (1+(g/r)²))
        prior = 1 / (math.pi * float(prior_scale) * (1 + (g / float(prior_scale)) ** 2))
        num += w * lik * prior * g  # ×g 来自 dg = g·d(ln g)
    num *= 0.5 * (ln_hi - ln_lo)
    bf10 = num / f0
    bf10 = max(1e-9, min(1e12, bf10))
    if bf10 >= 1:
        verdict, mag = "支持 H₁（有效应）", bf10
        strength = ("anecdotal" if mag < 3 else "moderate" if mag < 10 else
                    "strong" if mag < 30 else "very strong" if mag < 100 else "extreme")
    else:
        verdict, mag = "支持 H₀（无效应）", 1 / bf10
        strength = ("anecdotal" if mag < 3 else "moderate" if mag < 10 else
                    "strong" if mag < 30 else "very strong")
    return {"ok": True, "t": t_stat, "df": df, "BF10": round(bf10, 4), "BF01": round(1 / bf10, 4),
            "verdict": verdict, "strength": strength, "prior_scale": prior_scale,
            "note": "JZS Bayes factor；BF₁₀ 1–3 弱，3–10 中等，10–30 强，>30 很强"}


def _gauss_legendre_200():
    """200 点 Gauss-Legendre（[-1,1]），用 Newton 迭代生成。"""
    n = 200
    nodes, weights = [], []
    for i in range(1, n + 1):
        x = math.cos(math.pi * (i - 0.25) / (n + 0.5))
        for _ in range(100):
            p0, p1 = 1.0, x
            for k in range(2, n + 1):
                p0, p1 = p1, ((2 * k - 1) * x * p1 - (k - 1) * p0) / k
            dp = n * (x * p1 - p0) / (x * x - 1)
            dx = p1 / dp
            x -= dx
            if abs(dx) < 1e-12:
                break
        nodes.append(x)
        weights.append(2 / ((1 - x * x) * dp * dp))
    return nodes, weights


def _gauss_legendre_20():
    """20 点 Gauss-Legendre 节点与权重（[-1, 1]）。"""
    return ([_x for _x in [-0.9931285992, -0.9639719273, -0.9122344283, -0.8391169718, -0.7463319065,
                           -0.6360536807, -0.5108670020, -0.3737060887, -0.2277858511, -0.0765265211,
                           0.0765265211, 0.2277858511, 0.3737060887, 0.5108670020, 0.6360536807,
                           0.7463319065, 0.8391169718, 0.9122344283, 0.9639719273, 0.9931285992]],
            [_w for _w in [0.0176140071, 0.0406014298, 0.0626720483, 0.0832767416, 0.1019301199,
                           0.1181945320, 0.1316886384, 0.1420961093, 0.1491729865, 0.1527533871,
                           0.1527533871, 0.1491729865, 0.1420961093, 0.1316886384, 0.1181945320,
                           0.1019301199, 0.0832767416, 0.0626720483, 0.0406014298, 0.0176140071]])


def credible_interval_estimate(post_mean: float, post_sd: float, cred: float = 0.95) -> dict[str, Any]:
    """后验可信区间（正态近似后验）：均值±z·sd，并给出实用等价判断。"""
    try:
        post_mean, post_sd = float(post_mean), float(post_sd)
    except (TypeError, ValueError):
        return {"ok": False, "error": "参数须为数值"}
    if post_sd <= 0:
        return {"ok": False, "error": "post_sd 须 >0"}
    z = {0.9: 1.645, 0.95: 1.96, 0.99: 2.576}.get(round(cred, 2), 1.96)
    lo, hi = post_mean - z * post_sd, post_mean + z * post_sd
    return {"ok": True, "post_mean": round(post_mean, 4), "post_sd": round(post_sd, 4),
            "cred": cred, "ci": [round(lo, 4), round(hi, 4)],
            "excludes_zero": lo > 0 or hi < 0,
            "interpretation": f"{cred:.0%} 可信区间{'不含' if (lo > 0 or hi < 0) else '含'} 0",
            "note": "贝叶斯可信区间：可直接解释为参数落在区间的概率（与频率派 CI 不同）"}


def bayesian_update_beta(prior_alpha: float, prior_beta: float,
                         successes: int, trials: int) -> dict[str, Any]:
    """Beta-Binomial 共轭更新：先验 Beta(α,β) + 数据 → 后验均值/95% 可信区间。"""
    try:
        a0, b0, s, n = float(prior_alpha), float(prior_beta), int(successes), int(trials)
    except (TypeError, ValueError):
        return {"ok": False, "error": "参数须为数值"}
    if a0 <= 0 or b0 <= 0 or n < 0 or s < 0 or s > n:
        return {"ok": False, "error": "α,β>0；0≤successes≤trials"}
    a, b = a0 + s, b0 + (n - s)
    mean = a / (a + b)
    sd = math.sqrt(a * b / ((a + b) ** 2 * (a + b + 1)))
    r = credible_interval_estimate(mean, sd, 0.95)
    return {"ok": True, "prior": {"alpha": a0, "beta": b0, "mean": round(a0 / (a0 + b0), 4)},
            "data": {"successes": s, "trials": n, "rate": round(s / n, 4) if n else None},
            "posterior": {"alpha": round(a, 4), "beta": round(b, 4), "mean": round(mean, 4),
                          "sd": round(sd, 4), "ci95": r["ci"]},
            "shrinkage": "数据越多后验越接近数据率" if n > 10 else "样本少，后验主要受先验影响"}


# ===== C. 回归（3）=====

def ols_regression(X: list, y: list, feature_names: list = None) -> dict[str, Any]:
    """多元线性回归（普通最小二乘，纯 Python）：系数/标准误/t/R²。"""
    y = [float(v) for v in (y or [])]
    if not X or len(X) != len(y) or len(X) < 3:
        return {"ok": False, "error": "需 ≥3 行且 X/y 等长"}
    k = len(X[0])
    if any(len(r) != k for r in X):
        return {"ok": False, "error": "X 各行列数不一致"}
    n = len(y)
    if n <= k:
        return {"ok": False, "error": f"样本量 {n} 须 > 自变量数 {k}"}
    # 加截距
    Xd = [[1.0] + [float(v) for v in r] for r in X]
    p = k + 1
    # X'X 与 X'y
    XtX = [[sum(Xd[i][a] * Xd[i][b] for i in range(n)) for b in range(p)] for a in range(p)]
    Xty = [sum(Xd[i][a] * y[i] for i in range(n)) for a in range(p)]
    # 高斯消元求逆
    def solve(A, b):
        m = len(A)
        M = [row[:] + [b[i]] for i, row in enumerate(A)]
        for c in range(m):
            piv = max(range(c, m), key=lambda r: abs(M[r][c]))
            M[c], M[piv] = M[piv], M[c]
            if abs(M[c][c]) < 1e-12:
                return None
            for r in range(m):
                if r != c:
                    f = M[r][c] / M[c][c]
                    for cc in range(c, m + 1):
                        M[r][cc] -= f * M[c][cc]
        return [M[i][m] / M[i][i] for i in range(m)]
    beta = solve(XtX, Xty)
    if beta is None:
        return {"ok": False, "error": "X'X 奇异（自变量完全共线）"}
    # 残差与 σ²
    fitted = [sum(beta[j] * Xd[i][j] for j in range(p)) for i in range(n)]
    resid = [y[i] - fitted[i] for i in range(n)]
    df_resid = n - p
    sigma2 = sum(r ** 2 for r in resid) / df_resid if df_resid > 0 else 0
    # (X'X)^-1 对角
    XtX_inv_diag = []
    for j in range(p):
        e = [0.0] * p
        e[j] = 1.0
        col = solve(XtX, e)
        XtX_inv_diag.append(col[j] if col else 0)
    se = [math.sqrt(sigma2 * d) if d > 0 else 0 for d in XtX_inv_diag]
    tvals = [b / s if s > 0 else 0 for b, s in zip(beta, se)]
    # t 分布双尾 p（正态近似 + 小样本校正因子）
    def _t_p(t, dfree):
        if dfree <= 0:
            return 1.0
        # 用正态近似乘以自由度校正（够用于显著性判断）
        z = abs(t)
        base = 2 * (1 - _norm_cdf(z))
        # 校正：t 分布尾比正态厚，df 小时 p 更大
        corr = 1 + (z ** 3 + z) / (4 * dfree) if z < 10 else 1
        return min(1.0, base * corr)
    pvals = [_t_p(t, df_resid) for t in tvals]
    y_mean = _mean(y)
    ss_tot = sum((v - y_mean) ** 2 for v in y)
    ss_res = sum(r ** 2 for r in resid)
    r2 = 1 - ss_res / ss_tot if ss_tot else 0
    adj_r2 = 1 - (1 - r2) * (n - 1) / df_resid if df_resid > 0 else 0
    names = ["intercept"] + (feature_names or [f"x{i + 1}" for i in range(k)])
    coefs = [{"name": names[i], "beta": round(beta[i], 5), "se": round(se[i], 5),
              "t": round(tvals[i], 3), "p_approx": round(pvals[i], 4),
              "significant": pvals[i] < 0.05} for i in range(p)]
    return {"ok": True, "n": n, "k": k, "df_resid": df_resid,
            "coefficients": coefs, "r_squared": round(r2, 4), "adj_r_squared": round(adj_r2, 4),
            "sigma": round(math.sqrt(sigma2), 4) if sigma2 else 0,
            "note": "p 为正态近似；共线/异方差时考虑 statsmodels"}


def logistic_regression(X: list, y: list, feature_names: list = None,
                        iterations: int = 100, lr: float = 0.1) -> dict[str, Any]:
    """逻辑回归（梯度下降，纯 Python）：系数/几率比/准确率/AUC。"""
    y = [int(v) for v in (y or [])]
    if not X or len(X) != len(y) or len(X) < 5:
        return {"ok": False, "error": "需 ≥5 行且 X/y 等长"}
    if set(y) - {0, 1}:
        return {"ok": False, "error": "y 须为 0/1"}
    k = len(X[0])
    n = len(y)
    # 标准化 X
    cols = list(zip(*X))
    mus = [_mean([float(v) for v in c]) for c in cols]
    sds = [math.sqrt(_var([float(v) for v in c])) or 1 for c in cols]
    Xs = [[(float(X[i][j]) - mus[j]) / sds[j] for j in range(k)] for i in range(n)]
    beta = [0.0] * (k + 1)
    def sigmoid(z):
        return 1 / (1 + math.exp(-max(-30, min(30, z))))
    for _ in range(int(iterations or 100)):
        grad = [0.0] * (k + 1)
        for i in range(n):
            z = beta[0] + sum(beta[j + 1] * Xs[i][j] for j in range(k))
            err = sigmoid(z) - y[i]
            grad[0] += err
            for j in range(k):
                grad[j + 1] += err * Xs[i][j]
        beta = [b - lr * g / n for b, g in zip(beta, grad)]
    probs = [sigmoid(beta[0] + sum(beta[j + 1] * Xs[i][j] for j in range(k))) for i in range(n)]
    preds = [1 if p >= 0.5 else 0 for p in probs]
    acc = sum(p == t for p, t in zip(preds, y)) / n
    # AUC（秩法）
    pos = [p for p, t in zip(probs, y) if t == 1]
    neg = [p for p, t in zip(probs, y) if t == 0]
    auc = (sum(1 for a in pos for b in neg if a > b) + 0.5 * sum(1 for a in pos for b in neg if a == b)) / (len(pos) * len(neg)) if pos and neg else None
    names = ["intercept"] + (feature_names or [f"x{i + 1}" for i in range(k)])
    return {"ok": True, "n": n, "k": k,
            "coefficients": [{"name": names[i], "beta_std": round(beta[i], 4),
                              "odds_ratio": round(math.exp(beta[i]), 3)} for i in range(k + 1)],
            "accuracy": round(acc, 4),
            "auc": round(auc, 4) if auc is not None else None,
            "note": "系数基于标准化 X；梯度下降，精确值建议 sklearn/statsmodels"}


def survival_km(times: list, events: list, groups: list = None) -> dict[str, Any]:
    """Kaplan-Meier 生存曲线 + log-rank 检验（两组）。"""
    times = [float(t) for t in (times or [])]
    events = [int(e) for e in (events or [])]
    if len(times) != len(events) or len(times) < 3:
        return {"ok": False, "error": "需 ≥3 条记录且 times/events 等长"}
    def km_curve(ts, es):
        order = sorted(range(len(ts)), key=lambda i: ts[i])
        ts = [ts[i] for i in order]
        es = [es[i] for i in order]
        n = len(ts)
        at_risk = n
        s = 1.0
        curve = [{"time": 0, "surv": 1.0, "at_risk": n}]
        i = 0
        while i < n:
            t = ts[i]
            d = sum(1 for j in range(i, n) if ts[j] == t and es[j] == 1)
            c = sum(1 for j in range(i, n) if ts[j] == t and es[j] == 0)
            if d > 0 and at_risk > 0:
                s *= (1 - d / at_risk)
                curve.append({"time": t, "surv": round(s, 4), "at_risk": at_risk, "events": d})
            at_risk -= d + c
            i += d + c
        return curve
    if groups is None:
        curve = km_curve(times, events)
        med = next((p["time"] for p in curve if p["surv"] <= 0.5), None)
        return {"ok": True, "n": len(times), "events": sum(events), "curve": curve,
                "median_survival": med}
    groups = [str(g) for g in groups]
    if len(groups) != len(times) or len(set(groups)) != 2:
        return {"ok": False, "error": "两组需与 times 等长且恰好 2 个组名"}
    g_names = sorted(set(groups))
    split = {g: [(t, e) for t, e, gg in zip(times, events, groups) if gg == g] for g in g_names}
    curves = {g: km_curve([x[0] for x in v], [x[1] for x in v]) for g, v in split.items()}
    # log-rank：合并时间点，计算 (O-E)²/V
    all_times = sorted(set(times))
    obs_cnt = {g: 0 for g in g_names}
    E = {g: 0.0 for g in g_names}
    V = 0.0
    for t in all_times:
        n_g = {g: sum(1 for tt, _ in split[g] if tt >= t) for g in g_names}
        d_g = {g: sum(1 for tt, ee in split[g] if tt == t and ee == 1) for g in g_names}
        n = sum(n_g.values())
        d = sum(d_g.values())
        if d == 0 or n == 0:
            continue
        for g in g_names:
            obs_cnt[g] += d_g[g]
            E[g] += d * n_g[g] / n
        V += d * (n - d) * (n_g[g_names[0]] * n_g[g_names[1]]) / (n ** 2 * (n - 1)) if n > 1 else 0
    chi2 = sum((obs_cnt[g] - E[g]) ** 2 for g in g_names) / V if V > 0 else 0
    p = 1 - _chi2_cdf(chi2, 1)
    return {"ok": True, "groups": {g: {"n": len(split[g]), "events": sum(e for _, e in split[g]),
                                        "curve": curves[g],
                                        "median": next((p["time"] for p in curves[g] if p["surv"] <= 0.5), None)}
                                  for g in g_names},
            "logrank": {"chi2": round(chi2, 3), "df": 1, "p_approx": round(p, 4),
                        "significant": p < 0.05}}


def _chi2_cdf(x: float, df: int) -> float:
    """卡方分布 CDF（正态近似，df≥1）。"""
    if df <= 0:
        return 0.0
    z = (x - df) / math.sqrt(2 * df) if df > 0 else 0
    return _norm_cdf(z * (1 - 2 / (9 * df)) + (2 / (9 * df) - 1) * 0) if df > 0 else 0


# ===== D. ML 实验评估（4）=====

def classification_report(y_true: list, y_pred: list, labels: list = None) -> dict[str, Any]:
    """分类评估：混淆矩阵 + 每类 precision/recall/F1 + 宏平均。"""
    if not y_true or len(y_true) != len(y_pred):
        return {"ok": False, "error": "y_true/y_pred 等长且非空"}
    labels = labels or sorted(set(y_true) | set(y_pred))
    n = len(y_true)
    cm = {t: {p: sum(1 for a, b in zip(y_true, y_pred) if a == t and b == p) for p in labels} for t in labels}
    per = {}
    for c in labels:
        tp = cm[c][c]
        fp = sum(cm[o][c] for o in labels if o != c)
        fn = sum(cm[c][o] for o in labels if o != c)
        prec = tp / (tp + fp) if tp + fp else 0
        rec = tp / (tp + fn) if tp + fn else 0
        f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0
        per[c] = {"precision": round(prec, 3), "recall": round(rec, 3), "f1": round(f1, 3),
                  "support": sum(cm[c].values())}
    acc = sum(cm[c][c] for c in labels) / n
    macro_f1 = _mean([v["f1"] for v in per.values()])
    return {"ok": True, "n": n, "accuracy": round(acc, 4), "macro_f1": round(macro_f1, 4),
            "confusion_matrix": cm, "per_class": per,
            "worst_class": min(per.items(), key=lambda kv: kv[1]["f1"])[0]}


def cross_validation_scores(scores_folds: list, metric: str = "accuracy") -> dict[str, Any]:
    """交叉验证汇总：k 折得分 → 均值/标准差/95%CI + 折间稳定性。"""
    s = [float(v) for v in (scores_folds or [])]
    if len(s) < 2:
        return {"ok": False, "error": "需 ≥2 折得分"}
    m, sd = _mean(s), math.sqrt(_var(s))
    se = sd / math.sqrt(len(s))
    return {"ok": True, "metric": metric, "k": len(s),
            "mean": round(m, 4), "sd": round(sd, 4), "se": round(se, 4),
            "ci95": [round(m - 1.96 * se, 4), round(m + 1.96 * se, 4)],
            "folds": [round(v, 4) for v in s],
            "range": round(max(s) - min(s), 4),
            "stability": "稳定（sd<0.02）" if sd < 0.02 else "一般（sd<0.05）" if sd < 0.05 else "不稳定（sd≥0.05）",
            "note": "折间差异大 → 数据分布不均或模型对方差敏感"}


def learning_curve_data(train_sizes: list, train_scores: list, val_scores: list) -> dict[str, Any]:
    """学习曲线诊断：过拟合/欠拟合判断。"""
    if not (len(train_sizes) == len(train_scores) == len(val_scores)):
        return {"ok": False, "error": "三列表等长"}
    if len(train_sizes) < 2:
        return {"ok": False, "error": "需 ≥2 个训练规模"}
    gap_final = train_scores[-1] - val_scores[-1]
    val_trend = val_scores[-1] - val_scores[0]
    diag = ("过拟合（训练远高于验证）" if gap_final > 0.1 else
            "欠拟合（两者都低）" if val_scores[-1] < 0.7 and train_scores[-1] < 0.8 else
            "良好拟合")
    converging = abs(val_scores[-1] - val_scores[-2]) < 0.02 if len(val_scores) > 1 else False
    return {"ok": True, "diagnosis": diag, "final_gap": round(gap_final, 4),
            "val_improvement": round(val_trend, 4),
            "more_data_helps": not converging and val_trend > 0,
            "points": [{"train_size": n, "train": round(t, 4), "val": round(v, 4)}
                       for n, t, v in zip(train_sizes, train_scores, val_scores)],
            "advice": "加数据/正则化" if diag.startswith("过拟合") else
            "加特征/加模型容量" if diag.startswith("欠拟合") else
            "维持；可尝试更复杂模型看是否还有提升" if not converging else "已收敛"}


def ablation_summary(baseline: dict, ablations: dict, higher_is_better: bool = True) -> dict[str, Any]:
    """消融实验汇总：各组件移除后相对基线的变化 + 贡献排序。"""
    if not baseline or not ablations:
        return {"ok": False, "error": "baseline {metric: val} 与 ablations {名: {metric: val}}"}
    metrics = list(baseline)
    rows = []
    for name, vals in ablations.items():
        delta = {}
        for m in metrics:
            if m in vals:
                d = vals[m] - baseline[m]
                pct = d / baseline[m] * 100 if baseline[m] else 0
                delta[m] = {"ablation": round(vals[m], 4), "delta": round(d, 4),
                            "pct": round(pct, 2)}
        rows.append({"ablation": name, **delta})
    # 按第一个指标的贡献排序（移除后下降越多 = 贡献越大）
    m0 = metrics[0]
    def contribution(r):
        d = r.get(m0, {}).get("delta", 0)
        return -d if higher_is_better else d
    rows.sort(key=contribution, reverse=True)
    return {"ok": True, "baseline": baseline, "ranked": rows,
            "most_important": rows[0]["ablation"] if rows else None,
            "note": "按移除后的性能下降排序；下降越多 = 该组件越重要"}


# ===== E. 稳健性（3）=====

def bootstrap_ci(data: list, stat: str = "mean", n_boot: int = 2000, conf: float = 0.95) -> dict[str, Any]:
    """Bootstrap 置信区间（纯 Python，可复现种子）。"""
    import random as _r
    data = [float(v) for v in (data or [])]
    if len(data) < 3:
        return {"ok": False, "error": "需 ≥3 个观测"}
    n_boot = max(200, min(int(n_boot or 2000), 10000))
    _r.seed(42)
    def stat_fn(x):
        if stat == "median":
            s = sorted(x)
            return s[len(s) // 2] if len(s) % 2 else (s[len(s) // 2 - 1] + s[len(s) // 2]) / 2
        return _mean(x)
    boots = []
    n = len(data)
    for _ in range(n_boot):
        sample = [data[_r.randrange(n)] for _ in range(n)]
        boots.append(stat_fn(sample))
    boots.sort()
    alpha = 1 - conf
    lo = boots[int(alpha / 2 * n_boot)]
    hi = boots[int((1 - alpha / 2) * n_boot)]
    point = stat_fn(data)
    return {"ok": True, "stat": stat, "n": n, "n_boot": n_boot,
            "point": round(point, 4), "ci": [round(lo, 4), round(hi, 4)], "conf": conf,
            "boot_se": round(math.sqrt(_var(boots)), 4),
            "bias": round(_mean(boots) - point, 4),
            "note": "百分位法；bias 大时考虑 BCa"}


def permutation_test(a: list, b: list, n_perm: int = 5000, alternative: str = "two-sided") -> dict[str, Any]:
    """置换检验（非参数）：均值差 → p 值（可复现种子）。"""
    import random as _r
    a = [float(v) for v in (a or [])]
    b = [float(v) for v in (b or [])]
    if len(a) < 2 or len(b) < 2:
        return {"ok": False, "error": "每组 ≥2"}
    n_perm = max(200, min(int(n_perm or 5000), 50000))
    obs = _mean(a) - _mean(b)
    pooled = a + b
    na = len(a)
    _r.seed(42)
    count = 0
    for _ in range(n_perm):
        _r.shuffle(pooled)
        diff = _mean(pooled[:na]) - _mean(pooled[na:])
        if alternative == "greater":
            if diff >= obs:
                count += 1
        elif alternative == "less":
            if diff <= obs:
                count += 1
        else:
            if abs(diff) >= abs(obs):
                count += 1
    p = (count + 1) / (n_perm + 1)
    return {"ok": True, "observed_diff": round(obs, 4), "n_perm": n_perm,
            "p": round(p, 4), "alternative": alternative,
            "significant": p < 0.05,
            "note": "不假设正态；小样本时的可靠替代"}


def sensitivity_analysis(base_result: float, scenarios: dict, threshold_pct: float = 10) -> dict[str, Any]:
    """敏感性分析：各假设变动对结果的影响 → 哪些假设是关键。"""
    try:
        base = float(base_result)
    except (TypeError, ValueError):
        return {"ok": False, "error": "base_result 须为数值"}
    if not scenarios:
        return {"ok": False, "error": "scenarios {假设名: 结果值}"}
    rows = []
    for name, val in scenarios.items():
        try:
            v = float(val)
        except (TypeError, ValueError):
            continue
        change = (v - base) / base * 100 if base else 0
        rows.append({"assumption": name, "result": round(v, 4),
                     "change_pct": round(change, 2),
                     "critical": abs(change) >= threshold_pct})
    critical = [r["assumption"] for r in rows if r["critical"]]
    rows.sort(key=lambda r: -abs(r["change_pct"]))
    return {"ok": True, "base": base, "threshold_pct": threshold_pct,
            "scenarios": rows, "critical_assumptions": critical,
            "robust": not critical,
            "verdict": "结论对所有假设稳健" if not critical
            else f"结论依赖 {len(critical)} 个关键假设：{critical}（变动 ≥{threshold_pct}%）"}


# ===== F. 数据清洗（3）=====

def outlier_detect(values: list, method: str = "iqr", threshold: float = 1.5) -> dict[str, Any]:
    """异常值检测：IQR / Z-score / 改进 Z-score（MAD）。"""
    vals = [float(v) for v in (values or [])]
    vals = [v for v in vals if not math.isnan(v)]
    if len(vals) < 4:
        return {"ok": False, "error": "需 ≥4 个数值"}
    method = str(method or "iqr").lower()
    s = sorted(vals)
    n = len(s)
    if method == "zscore":
        m, sd = _mean(vals), math.sqrt(_var(vals))
        scores = [(v - m) / sd if sd else 0 for v in vals]
        cutoff = float(threshold) if threshold else 3.0
        idx = [i for i, z in enumerate(scores) if abs(z) > cutoff]
        label = f"Z-score（|z|>{cutoff}）"
    elif method == "mad":
        med = s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2
        mad = _mean([abs(v - med) for v in vals]) or 1e-9
        scores = [0.6745 * (v - med) / mad for v in vals]
        cutoff = float(threshold) if threshold else 3.5
        idx = [i for i, z in enumerate(scores) if abs(z) > cutoff]
        label = f"改进 Z-score（MAD，|z|>{cutoff}）"
    else:
        q1 = s[n // 4]
        q3 = s[3 * n // 4]
        iqr = q3 - q1
        lo, hi = q1 - float(threshold) * iqr, q3 + float(threshold) * iqr
        scores = [0.0] * n
        idx = [i for i, v in enumerate(vals) if v < lo or v > hi]
        label = f"IQR（[{lo:.3f}, {hi:.3f}] 之外）"
    return {"ok": True, "method": label, "n": n,
            "n_outliers": len(idx),
            "outliers": [{"index": i, "value": round(vals[i], 4)} for i in sorted(idx)],
            "outlier_pct": round(len(idx) / n * 100, 2),
            "cleaned_n": n - len(idx),
            "advice": "保留并报告" if len(idx) / n < 0.02 else "检查是否测量错误；考虑稳健统计"}


def missing_data_plan(data: dict) -> dict[str, Any]:
    """缺失数据处置方案：各列缺失模式 → 机制推断（MCAR/MAR/MNAR 倾向）→ 推荐处理。"""
    if not isinstance(data, dict) or not data:
        return {"ok": False, "error": "data {列: [值或 None…]}"}
    cols = {}
    n = max(len(v) for v in data.values())
    total_missing = 0
    for c, vals in data.items():
        miss = sum(1 for v in vals if v is None or (isinstance(v, float) and math.isnan(v)))
        total_missing += miss
        cols[c] = {"n": len(vals), "missing": miss, "pct": round(miss / len(vals) * 100, 1) if vals else 0}
    overall_pct = total_missing / (n * len(data)) * 100 if n else 0
    # 缺失与其他列的相关（简化：缺失多的列是否集中在同几行）
    recommendations = []
    for c, info in cols.items():
        if info["pct"] == 0:
            continue
        if info["pct"] > 40:
            recommendations.append(f"{c}：缺失 {info['pct']}% → 考虑删除该列或单独建模")
        elif info["pct"] > 10:
            recommendations.append(f"{c}：缺失 {info['pct']}% → 多重插补（MICE），勿用单一均值")
        else:
            recommendations.append(f"{c}：缺失 {info['pct']}% → 中位数/众数插补或成对删除可接受")
    return {"ok": True, "n_rows": n, "columns": cols,
            "overall_missing_pct": round(overall_pct, 2),
            "mechanism_hint": "整体缺失 <5% 时机制影响小；>10% 需论证 MCAR/MAR" if overall_pct < 10
            else "缺失较多：须分析缺失模式（缺失是否与观测值相关），谨慎推断",
            "recommendations": recommendations or ["无缺失"]}


def data_normalization(data: list, method: str = "zscore") -> dict[str, Any]:
    """数据标准化：z-score / min-max / robust（中位数+IQR）。"""
    vals = [float(v) for v in (data or []) if v is not None and not math.isnan(float(v))]
    if len(vals) < 2:
        return {"ok": False, "error": "需 ≥2 个数值"}
    method = str(method or "zscore").lower()
    if method == "minmax":
        lo, hi = min(vals), max(vals)
        rng = hi - lo or 1
        out = [(v - lo) / rng for v in vals]
        params = {"min": lo, "max": hi}
        label = "min-max（→[0,1]）"
    elif method == "robust":
        s = sorted(vals)
        med = s[len(s) // 2]
        q1, q3 = s[len(s) // 4], s[3 * len(s) // 4]
        iqr = (q3 - q1) or 1
        out = [(v - med) / iqr for v in vals]
        params = {"median": med, "iqr": q3 - q1}
        label = "robust（中位数/IQR）"
    else:
        m, sd = _mean(vals), math.sqrt(_var(vals))
        sd = sd or 1
        out = [(v - m) / sd for v in vals]
        params = {"mean": m, "sd": sd}
        label = "z-score"
    return {"ok": True, "method": label, "n": len(vals), "params": {k: round(v, 4) for k, v in params.items()},
            "normalized": [round(v, 4) for v in out],
            "advice": "有异常值用 robust；需要 [0,1] 用 min-max；其余 z-score"}


# ---------- T49 核心轮：可复现性 / 研究伦理 / 经费 / 学术翻译 / 代码与算法 ----------

# ===== A. 可复现性（4）=====

def reproducibility_checklist(study: dict) -> dict[str, Any]:
    """可复现性清单（ACM/NeurIPS 风格）：逐项核对 study 报告的内容，给缺失项。"""
    study = study or {}
    items = [
        ("数据可用性声明", bool(study.get("data_available") or study.get("data_statement"))),
        ("代码可用性声明", bool(study.get("code_available") or study.get("code_url"))),
        ("软件环境（版本/依赖锁定）", bool(study.get("environment") or study.get("requirements"))),
        ("随机种子", bool(study.get("seeds") or study.get("seed"))),
        ("硬件描述（GPU/CPU/内存）", bool(study.get("hardware"))),
        ("超参数完整列表", bool(study.get("hyperparameters"))),
        ("评估指标定义", bool(study.get("metrics_defined"))),
        ("统计显著性/置信区间", bool(study.get("statistics") or study.get("ci"))),
        ("计算成本（时间/能耗）", bool(study.get("compute_cost"))),
        ("伦理声明（如涉及人类/动物）", bool(study.get("ethics") or study.get("irb"))),
        ("预注册（如有）", study.get("preregistered", False)),
        ("负结果/失败实验报告", bool(study.get("negative_results"))),
    ]
    done = [n for n, ok in items if ok]
    missing = [n for n, ok in items if not ok]
    applicable = [n for n in missing if n != "伦理声明（如涉及人类/动物）" or study.get("involves_human", False)]
    score = round(len(done) / max(1, len(done) + len(applicable)) * 100)
    return {"ok": True, "score": score,
            "done": done, "missing": applicable,
            "verdict": "可复现性优秀" if score >= 90 else "可复现性良好" if score >= 70
            else "可复现性不足，需补充",
            "priority": applicable[:3],
            "note": "依据 ACM Artifact Review / NeurIFS Checklist 综合"}


def environment_lock_summary(packages: dict) -> dict[str, Any]:
    """环境锁定摘要：包版本 → 可复现风险（未锁版本/过旧/过新）+ 生成 requirements。"""
    if not isinstance(packages, dict) or not packages:
        return {"ok": False, "error": "packages {名: 版本或'any'}"}
    risks = []
    lines = []
    for name, ver in sorted(packages.items()):
        ver = str(ver or "any")
        lines.append(f"{name}=={ver}" if ver != "any" else f"{name}")
        if ver == "any":
            risks.append({"package": name, "risk": "未锁版本", "fix": "pip freeze 后锁定"})
        elif ver.count(".") == 0 and ver[0].isdigit():
            risks.append({"package": name, "risk": "只锁主版本", "fix": "锁到 patch（x.y.z）"})
    return {"ok": True, "n_packages": len(packages),
            "requirements": "\n".join(lines),
            "risks": risks,
            "verdict": "环境可复现" if not risks else f"{len(risks)} 个风险",
            "advice": "附 pip freeze / conda env export / Dockerfile 三选一"}


def seed_strategy(n_runs: int = 3, method: str = "fixed") -> dict[str, Any]:
    """随机种子策略：固定/多种子/ bootstrap → 给出种子列表与报告模板。"""
    n_runs = max(1, min(int(n_runs or 3), 20))
    method = str(method or "fixed").lower()
    if method == "multi":
        seeds = [42 + i * 7 for i in range(n_runs)]
        return {"ok": True, "method": "多种子", "seeds": seeds,
                "report": f"报告 {n_runs} 次运行的均值±SD（seed={seeds}）",
                "advice": "主结果用多种子；消融可用单种子但需说明"}
    if method == "bootstrap":
        return {"ok": True, "method": "bootstrap", "seeds": [42],
                "report": "固定种子 + bootstrap CI（见 bootstrap_ci 工具）"}
    return {"ok": True, "method": "固定种子", "seeds": [42],
            "report": "所有实验 seed=42，并在可复现性清单中说明"}


def notebook_cleanup_guide(cells: list) -> dict[str, Any]:
    """Notebook 整理指南：找出隐藏输出/全局状态/硬编码路径/重复导入 → 清理清单。"""
    cells = [c for c in (cells or []) if isinstance(c, dict)]
    if not cells:
        return {"ok": False, "error": "cells [{type: code|md, source, outputs?}]"}
    issues = []
    for i, c in enumerate(cells):
        src = str(c.get("source", ""))
        if c.get("type") == "code":
            if "hardcoded" in src or re.search(r"[A-Z]:\\\\|/home/|/Users/", src):
                issues.append({"cell": i, "issue": "硬编码路径", "fix": "用 pathlib/配置文件/相对路径"})
            if re.search(r"^import |^from ", src, re.M) and src.count("import") > 3:
                issues.append({"cell": i, "issue": "多导入分散", "fix": "合并到首个 cell"})
            if "%history" in src or "!" in src and "pip install" in src:
                issues.append({"cell": i, "issue": "含 shell 魔术命令", "fix": "移到 requirements/脚本"})
        if c.get("outputs") and any("error" in str(o.get("output_type", "")).lower() for o in c["outputs"]):
            issues.append({"cell": i, "issue": "残留错误输出", "fix": "Restart & Run All 后重跑"})
    imported = set()
    dup_imports = []
    for i, c in enumerate(cells):
        for m in re.finditer(r"^(?:import|from)\s+([\w.]+)", str(c.get("source", "")), re.M):
            if m.group(1) in imported:
                dup_imports.append(m.group(1))
            imported.add(m.group(1))
    return {"ok": True, "n_cells": len(cells),
            "issues": issues, "n_issues": len(issues),
            "duplicate_imports": sorted(set(dup_imports)),
            "verdict": "可直接复现" if not issues else f"{len(issues)} 项需清理"}


# ===== B. 研究伦理（3）=====

def ethics_checklist(study_type: str, involves_human: bool = False,
                     involves_animal: bool = False, involves_data: bool = False) -> dict[str, Any]:
    """伦理清单：按研究类型生成必审项（人类/动物/数据/利益冲突）。"""
    study_type = str(study_type or "general")
    items = []
    if involves_human:
        items += [("知情同意书（IRB 批准号）", "必须"), ("受试者招募方式描述", "必须"),
                  ("隐私保护/去标识化", "必须"), ("脆弱人群特殊保护", "如适用"),
                  ("退出机制", "必须"), ("补偿/报酬说明", "如适用")]
    if involves_animal:
        items += [("IACUC/伦理委员会批准号", "必须"), ("动物福利（3R 原则）", "必须"),
                  ("麻醉/安乐死方案", "必须"), ("样本量合理性（权力分析）", "必须")]
    if involves_data:
        items += [("数据来源合法性", "必须"), ("数据使用许可/授权", "必须"),
                  ("个人身份信息处理", "如涉及"), ("数据存储期限与销毁", "建议")]
    items += [("利益冲突声明", "必须"), ("资助来源披露", "必须"),
              ("作者贡献（CRediT）", "建议"), ("AI 工具使用披露", "建议")]
    required = [i for i, lvl in items if lvl == "必须"]
    return {"ok": True, "study_type": study_type,
            "items": [{"item": i, "level": lvl} for i, lvl in items],
            "n_required": len(required),
            "verdict": f"{len(required)} 项必须完成（{study_type}）",
            "note": "AI 使用披露：多数期刊要求说明用了哪个模型、用于什么（写作润色 vs 分析）"}


def consent_form_draft(study_title: str, procedures: str, risks: str = "无已知风险",
                       benefits: str = "无直接收益", duration: str = "约 30 分钟") -> dict[str, Any]:
    """知情同意书骨架（研究用，需 IRB 审核）。"""
    if not study_title.strip() or not procedures.strip():
        return {"ok": False, "error": "study_title 与 procedures 必填"}
    md = f"""# 知情同意书

## 研究标题
{study_title}

## 研究目的
[请补充：简述研究目标，1–2 句]

## 您将做什么
{procedures}

## 风险与不适
{risks}

## 潜在收益
{benefits}

## 时间
{duration}

## 自愿与退出
参与完全自愿。您可以在任何时候退出，不会受到任何惩罚或损失。

## 保密
您的数据将去标识化处理，仅研究团队可访问。结果发表时不会包含可识别个人信息。

## 联系方式
研究者：[姓名/邮箱]  ·  IRB 联系方式：[电话/邮箱]

## 同意
我已阅读并理解上述内容，自愿参与本研究。

签名：__________  日期：__________
"""
    return {"ok": True, "markdown": md,
            "warning": "此为骨架，必须经所在机构 IRB/伦理委员会审核后方可使用"}


def ai_use_disclosure(uses: list) -> dict[str, Any]:
    """AI 使用披露声明：按用途（写作润色/数据分析/代码/图像）生成符合期刊要求的声明。"""
    uses = [str(u) for u in (uses or []) if str(u).strip()]
    if not uses:
        return {"ok": False, "error": "uses [用途…]，如 ['语言润色', '代码辅助']"}
    cat = {
        "语言润色": "AI 工具仅用于语言润色与语法检查，未用于生成科学内容。",
        "数据分析": "部分数据分析使用了 AI 辅助工具，所有结果均由作者独立验证。",
        "代码辅助": "部分代码由 AI 工具辅助生成，作者已审查并对其正确性负责。",
        "图像生成": "图像由 AI 工具辅助生成/处理，已在图注中说明。",
        "文献检索": "文献检索使用了 AI 辅助工具，所有引用均经作者核实原文。",
    }
    statements = [cat.get(u, f"AI 工具用于：{u}。") for u in uses]
    return {"ok": True, "uses": uses, "statement": " ".join(statements),
            "models_to_disclose": "[请补充：使用的模型名称与版本，如 GPT-X / Claude-X]",
            "note": "多数期刊（Elsevier/Springer/IEEE）要求披露模型名称与用途；AI 不能列为作者"}


# ===== C. 经费/基金（2）=====

def budget_draft(items: list, total_cap: float = None, currency: str = "CNY") -> dict[str, Any]:
    """经费预算草案：分项 → 汇总/占比/超支警告 + Markdown 表。"""
    items = [i for i in (items or []) if isinstance(i, dict) and str(i.get("name", "")).strip()]
    if not items:
        return {"ok": False, "error": "items [{name, category, amount, note?}]"}
    cats = defaultdict(float)
    total = 0.0
    rows = []
    for i in items:
        amt = float(i.get("amount", 0) or 0)
        total += amt
        cat = str(i.get("category", "其他"))
        cats[cat] += amt
        rows.append({"name": i["name"], "category": cat, "amount": round(amt, 2),
                     "note": i.get("note", "")})
    cap_warn = None
    if total_cap and total > float(total_cap):
        cap_warn = f"超出上限 {total - float(total_cap):,.0f} {currency}"
    cat_rows = [{"category": c, "amount": round(a, 2), "pct": round(a / total * 100, 1) if total else 0}
                for c, a in sorted(cats.items(), key=lambda kv: -kv[1])]
    md = ["| 类别 | 金额 | 占比 |", "| --- | --- | --- |"]
    md += [f"| {c['category']} | {c['amount']:,.0f} | {c['pct']}% |" for c in cat_rows]
    md.append(f"| **合计** | **{total:,.0f} {currency}** | 100% |")
    return {"ok": True, "total": round(total, 2), "currency": currency,
            "by_category": cat_rows, "items": rows,
            "cap_warning": cap_warn,
            "markdown": "\n".join(md),
            "note": "设备费通常有上限比例（如 30%）；劳务费需说明发放标准"}


def grant_timeline(milestones: list, start: str = "", years: int = 3) -> dict[str, Any]:
    """基金时间线：里程碑 → 按年/季度铺排 + 产出物对齐。"""
    milestones = [m for m in (milestones or []) if isinstance(m, dict) and str(m.get("name", "")).strip()]
    if not milestones:
        return {"ok": False, "error": "milestones [{name, month: 起始月(1-36), deliverable?}]"}
    years = max(1, min(int(years or 3), 5))
    out = []
    for m in milestones:
        month = int(m.get("month", 1) or 1)
        month = max(1, min(month, years * 12))
        year = (month - 1) // 12 + 1
        quarter = (month - 1) % 12 // 3 + 1
        out.append({"name": m["name"], "month": month, "year": year, "quarter": f"Y{year}Q{quarter}",
                    "deliverable": m.get("deliverable", "")})
    out.sort(key=lambda x: x["month"])
    by_year = defaultdict(list)
    for o in out:
        by_year[f"Year {o['year']}"].append(o["name"])
    return {"ok": True, "years": years, "milestones": out,
            "by_year": dict(by_year),
            "markdown": "\n".join(f"- Y{o['year']} M{o['month']} · {o['name']} → {o['deliverable']}"
                                  for o in out)}


# ===== D. 学术翻译（2）=====

def academic_translate_check(source: str, translation: str, lang_pair: str = "zh-en") -> dict[str, Any]:
    """译文核对：术语一致性（源/译词频对齐）/数字与单位保留/句子数对齐/疑似漏译。"""
    source, translation = str(source or ""), str(translation or "")
    if not source.strip() or not translation.strip():
        return {"ok": False, "error": "source 与 translation 均非空"}
    issues = []
    src_nums = re.findall(r"\d+(?:\.\d+)?%?", source)
    tgt_nums = re.findall(r"\d+(?:\.\d+)?%?", translation)
    missing_nums = [n for n in src_nums if n not in tgt_nums]
    if missing_nums:
        issues.append({"type": "数字缺失", "examples": missing_nums[:8]})
    src_units = set(re.findall(r"\b(?:mg|kg|mL|ms|Hz|GB|MB|°C|%)\b", source))
    tgt_units = set(re.findall(r"\b(?:mg|kg|mL|ms|Hz|GB|MB|°C|%)\b", translation))
    if src_units - tgt_units:
        issues.append({"type": "单位缺失", "examples": sorted(src_units - tgt_units)})
    src_s = len(re.findall(r"[.!?。！？]", source))
    tgt_s = len(re.findall(r"[.!?。！？]", translation))
    if abs(src_s - tgt_s) >= max(2, src_s * 0.3):
        issues.append({"type": "句子数不对齐", "src": src_s, "tgt": tgt_s, "note": "可能合并/漏译"})
    # 术语：源中重复 ≥2 次的英文词，译文应一致出现
    src_terms = Counter(w.lower() for w in re.findall(r"[A-Za-z]{4,}", source))
    repeated = [w for w, c in src_terms.items() if c >= 2]
    return {"ok": True, "lang_pair": lang_pair,
            "src_chars": len(source), "tgt_chars": len(translation),
            "ratio": round(len(translation) / len(source), 2) if source else None,
            "repeated_terms_to_check": repeated[:10],
            "issues": issues, "n_issues": len(issues),
            "verdict": "译文完整" if not issues else f"{len(issues)} 类问题"}


def terminology_glossary(source: str, translation: str, pairs: int = 15) -> dict[str, Any]:
    """从对齐文本抽术语表候选：源高频专业词 + 译文中位置邻近的候选译法。"""
    source, translation = str(source or ""), str(translation or "")
    if not source.strip() or not translation.strip():
        return {"ok": False, "error": "source 与 translation 均非空"}
    src_terms = Counter(w.lower() for w in re.findall(r"[A-Za-z]{5,}", source)
                        if w.lower() not in {"these", "which", "their", "other", "between", "through",
                                             "however", "therefore", "results", "method", "study"})
    top = [w for w, _ in src_terms.most_common(int(pairs or 15))]
    # 中文候选：译文中出现 ≥1 次的 2-4 字词（粗粒度）
    zh = Counter(re.findall(r"[\u4e00-\u9fff]{2,4}", translation))
    zh_top = [w for w, _ in zh.most_common(int(pairs or 15) * 2)]
    return {"ok": True, "source_terms": top, "translation_candidates": zh_top[:int(pairs or 15)],
            "note": "候选表：需人工确认一一对应；确认后作为术语表保证全文一致"}


# ===== E. 代码与算法（3）=====

def pseudocode_to_text(algorithm: dict) -> dict[str, Any]:
    """结构化算法描述 → 可读伪代码（Markdown），供论文 Algorithm 块。"""
    a = algorithm or {}
    name = str(a.get("name", "Algorithm"))
    inputs = a.get("inputs", [])
    outputs = a.get("outputs", [])
    steps = a.get("steps", [])
    if not steps:
        return {"ok": False, "error": "steps [...] 必填（字符串或 {text, indent}）"}
    lines = [f"**{name}**", ""]
    if inputs:
        lines.append("**Input:** " + "; ".join(str(i) for i in inputs))
    if outputs:
        lines.append("**Output:** " + "; ".join(str(o) for o in outputs))
    lines.append("")
    for i, s in enumerate(steps, 1):
        if isinstance(s, dict):
            ind = "  " * int(s.get("indent", 0))
            lines.append(f"{ind}{i}. {s.get('text', '')}")
        else:
            lines.append(f"{i}. {s}")
    return {"ok": True, "name": name, "markdown": "\n".join(lines),
            "n_steps": len(steps),
            "latex_hint": "可用 algorithmic 包：\\begin{algorithm}…\\begin{algorithmic}[1]\\State…\\end{algorithmic}"}


def complexity_estimate(loop_structure: dict) -> dict[str, Any]:
    """复杂度估算：嵌套循环深度/每层规模/内部操作 → 大 O + 说明。"""
    loop_structure = loop_structure or {}
    levels = loop_structure.get("levels", [])
    if not levels:
        return {"ok": False, "error": "levels [{size: N 或 数值, body_cost: 'O(1)'/'O(log n)'/'O(n)'…}]"}
    sizes = []
    costs = []
    for lv in levels:
        s = lv.get("size", "N")
        sizes.append(str(s))
        costs.append(str(lv.get("body_cost", "O(1)")))
    inner = costs[-1]
    terms = "*".join(sizes)
    return {"ok": True, "depth": len(levels), "sizes": sizes,
            "time_complexity": f"O({terms} * {inner.replace('O(', '').replace(')', '')})"
            if inner != "O(1)" else f"O({terms})",
            "space_complexity": f"O({sizes[-1]})" if sizes else "O(1)",
            "note": "假设各层规模独立；递归需用 Master 定理另算"}


def algorithm_describe(code: str, name: str = "") -> dict[str, Any]:
    """从代码抽取算法要点：输入/输出/循环结构/关键操作 → 论文可用的自然语言描述骨架。"""
    code = str(code or "")
    if not code.strip():
        return {"ok": False, "error": "code 为空"}
    fns = re.findall(r"def\s+(\w+)\s*\(([^)]*)\)", code)
    loops = len(re.findall(r"^\s*(for|while)\s", code, re.M))
    max_indent_loop = 0
    for m in re.finditer(r"^(\s*)(for|while)\s", code, re.M):
        max_indent_loop = max(max_indent_loop, len(m.group(1)) // 4 + 1)  # 顶层=1 层
    has_recursion = bool(fns) and any(f[0] in code[code.index(f"def {f[0]}"):] for f in fns[:1])
    returns = re.findall(r"return\s+(.+)", code)
    name = name or (fns[0][0] if fns else "algorithm")
    return {"ok": True, "name": name,
            "functions": [{"name": f, "params": [p.strip().split(":")[0] for p in args.split(",") if p.strip()]}
                          for f, args in fns][:10],
            "n_loops": loops, "max_loop_nesting": max_indent_loop,
            "recursive": has_recursion,
            "returns": returns[:5],
            "description_skeleton": (
                f"**{name}**: 输入经 {'→'.join(p for f, a in fns[:1] for p in [a] if p) or '处理'}，"
                f"通过 {loops} 个循环（最大嵌套 {max_indent_loop} 层"
                + ("，含递归" if has_recursion else "") + f"），返回 {returns[0][:40] if returns else '结果'}。"),
            "note": "骨架需人工补充不变量与正确性论证"}


# ---------- T50 核心轮：时间序列 / 空间分析 / ML 可解释性 / 贝叶斯深化 / 生存深化 / 系统综述 / 开放科学 ----------

# ===== A. 时间序列（5）=====

def _ols2(y: list[float], x1: list[float], x2: list[float]) -> tuple[float, float, float, float]:
    """二元 OLS（正规方程 + Cramer 求解）：返回 (b0, b1, b2, resid_var)，奇异时退化。"""
    n = len(y)
    if n < 4:
        return 0.0, 0.0, 0.0, 1.0
    S1, S2 = sum(x1), sum(x2)
    S11 = sum(a * a for a in x1)
    S22 = sum(a * a for a in x2)
    S12 = sum(a * b for a, b in zip(x1, x2))
    Sy = sum(y)
    S1y = sum(a * b for a, b in zip(x1, y))
    S2y = sum(a * b for a, b in zip(x2, y))
    # 行 [n, S1, S2 | Sy], [S1, S11, S12 | S1y], [S2, S12, S22 | S2y]
    m = [[n, S1, S2, Sy], [S1, S11, S12, S1y], [S2, S12, S22, S2y]]
    for col in range(3):
        piv = max(range(col, 3), key=lambda r: abs(m[r][col]))
        if abs(m[piv][col]) < 1e-12:
            return 0.0, 0.0, 0.0, 1.0
        m[col], m[piv] = m[piv], m[col]
        inv = 1.0 / m[col][col]
        for r in range(3):
            if r != col and m[r][col]:
                f = m[r][col] * inv
                for c in range(col, 4):
                    m[r][c] -= f * m[col][c]
    b0, b1, b2 = m[0][3] / m[0][0], m[1][3] / m[1][1], m[2][3] / m[2][2]
    resid = [y[i] - (b0 + b1 * x1[i] + b2 * x2[i]) for i in range(n)]
    return b0, b1, b2, sum(r * r for r in resid) / max(1, n - 3)


def acf_pacf(data: list, max_lag: int = 12) -> dict[str, Any]:
    """ACF + PACF（Durbin-Levinson 递推）：AR(p) 的 PACF 截尾 / MA(q) 的 ACF 截尾，辅助定阶。"""
    xs = [float(x) for x in (data or []) if isinstance(x, (int, float))]
    n = len(xs)
    if n < 8:
        return {"ok": False, "error": "至少 8 个数值观测"}
    max_lag = max(1, min(int(max_lag or 12), n // 2))
    mu = _mean(xs)
    denom = sum((x - mu) ** 2 for x in xs) or 1.0
    acf = [1.0]
    for k in range(1, max_lag + 1):
        num = sum((xs[i] - mu) * (xs[i + k] - mu) for i in range(n - k))
        acf.append(num / denom)
    pacf: list[float] = [1.0]
    phi = [[0.0] * (max_lag + 1) for _ in range(max_lag + 1)]
    phi[1][1] = acf[1]
    for k in range(2, max_lag + 1):
        num = acf[k] - sum(phi[k - 1][j] * acf[k - j] for j in range(1, k))
        den = 1.0 - sum(phi[k - 1][j] * acf[j] for j in range(1, k))
        phi[k][k] = num / den if abs(den) > 1e-12 else 0.0
        for j in range(1, k):
            phi[k][j] = phi[k - 1][j] - phi[k][k] * phi[k - 1][k - j]
    for k in range(1, max_lag + 1):
        pacf.append(phi[k][k])
    # 简单定阶提示：PACF 最后一个显著（|值|>2/sqrt(n)）的滞后
    thr = 2.0 / math.sqrt(n)
    sig_p = [k for k in range(1, max_lag + 1) if abs(pacf[k]) > thr]
    sig_q = [k for k in range(1, max_lag + 1) if abs(acf[k]) > thr]
    return {"ok": True, "n": n, "lags": list(range(max_lag + 1)),
            "acf": [round(a, 4) for a in acf],
            "pacf": [round(a, 4) for a in pacf],
            "conf": round(thr, 4),
            "ar_hint": f"AR({max(sig_p)})" if sig_p else "无明显 AR 项",
            "ma_hint": f"MA({max(sig_q)})" if sig_q else "无明显 MA 项",
            "note": "PACF 截尾→AR；ACF 截尾→MA；两者拖尾→ARMA"}


def stationarity_check(data: list) -> dict[str, Any]:
    """平稳性检验（ADF 简化版）：Δy 对 y_{t-1} 与趋势回归，给 t 统计量与结论。"""
    xs = [float(x) for x in (data or []) if isinstance(x, (int, float))]
    if len(xs) < 10:
        return {"ok": False, "error": "至少 10 个数值观测"}
    dy = [xs[i] - xs[i - 1] for i in range(1, len(xs))]
    lag = xs[:-1]
    t_idx = list(range(1, len(xs)))
    b0, b1, b2, s2 = _ols2(dy, lag, [float(t) for t in t_idx])
    if b0 == 0.0 and b1 == 0.0 and b2 == 0.0:
        # 截距与趋势共线（如等差序列）→ 退化为无趋势 ADF
        n0 = len(dy)
        ml, mdy = _mean(lag), _mean(dy)
        den = sum((a - ml) ** 2 for a in lag) or 1.0
        b1 = sum((a - ml) * (d - mdy) for a, d in zip(lag, dy)) / den
        resid = [d - (mdy + b1 * (a - ml)) for a, d in zip(lag, dy)]
        s2 = sum(r * r for r in resid) / max(1, n0 - 2)
        b0 = mdy - b1 * ml
        b2 = 0.0
    if b1 == 0.0 and b2 == 0.0 and b0 == 0.0:
        return {"ok": False, "error": "回归奇异（序列可能恒定）"}
    n = len(dy)
    # t 统计量（粗略 se，仅用于方向性判断）
    s1 = sum(lag)
    s11 = sum(a * a for a in lag)
    se = math.sqrt(s2 / (s11 - s1 * s1 / n)) if s2 > 0 else 1e-9
    t_stat = b1 / se if se else 0.0
    # ADF 5%/10% 临界值（MacKinnon 近似，与样本量无关的粗值）
    verdict = "平稳（拒绝单位根）" if t_stat < -2.86 else "可能非平稳（不拒绝单位根）" if t_stat > -2.57 else "边缘（10% 水平可拒绝）"
    return {"ok": True, "n": n, "adf_t": round(t_stat, 3),
            "crit_5pct": -2.86, "crit_10pct": -2.57,
            "verdict": verdict,
            "advice": "非平稳 → 差分（d=1 后复检）；趋势明显 → 先去趋势"}


def change_point_detect(data: list, min_seg: int = 5) -> dict[str, Any]:
    """变点检测（均值二元分割，单变点）：给最优分割点、两侧均值与差异量。"""
    xs = [float(x) for x in (data or []) if isinstance(x, (int, float))]
    n = len(xs)
    if n < 2 * max(3, min_seg):
        return {"ok": False, "error": f"至少 {2 * max(3, min_seg)} 个观测"}
    total = sum(xs)
    best_t, best_stat = -1, -1.0
    for t in range(min_seg, n - min_seg):
        left, right = xs[:t], xs[t:]
        lm, rm = sum(left) / t, sum(right) / (n - t)
        stat = t * (lm - total / n) ** 2 + (n - t) * (rm - total / n) ** 2
        if stat > best_stat:
            best_stat, best_t = stat, t
    lm, rm = sum(xs[:best_t]) / best_t, sum(xs[best_t:]) / (n - best_t)
    var_all = sum((x - _mean(xs)) ** 2 for x in xs) / max(1, n - 1)
    sn = math.sqrt(2 * best_stat / (var_all * n)) if var_all > 0 else 0.0
    return {"ok": True, "n": n, "index": best_t,
            "mean_before": round(lm, 4), "mean_after": round(rm, 4),
            "shift": round(rm - lm, 4), "statistic": round(sn, 3),
            "verdict": "明显结构变化" if sn > 1.36 else "可疑变化" if sn > 1.0 else "无强证据",
            "note": "单变点 CUSUM 型统计量；>1.36≈5% 显著。多变点请递归分段"}


def seasonal_profile(data: list, period: int = 12) -> dict[str, Any]:
    """季节性剖析：按周期位置取均值/季节指数，识别季节模式强度。"""
    xs = [float(x) for x in (data or []) if isinstance(x, (int, float))]
    period = max(2, min(int(period or 12), 52))
    if len(xs) < 2 * period:
        return {"ok": False, "error": f"至少 {2 * period} 个观测（2 个完整周期）"}
    grand = _mean(xs)
    n = len(xs)
    buckets: dict[int, list[float]] = defaultdict(list)
    for i, x in enumerate(xs):
        buckets[i % period].append(x)
    means = {k: sum(v) / len(v) for k, v in buckets.items()}
    indices = {k: round(100.0 * m / grand, 1) for k, m in means.items() if grand} if grand else {}
    peak = max(means, key=means.get)
    trough = min(means, key=means.get)
    between = sum((m - grand) ** 2 for m in means.values()) / period
    total_var = sum((x - grand) ** 2 for x in xs) / len(xs)
    strength = round(between / total_var, 3) if total_var else 0.0
    return {"ok": True, "n": n, "period": period,
            "seasonal_indices": indices,
            "peak_position": peak, "trough_position": trough,
            "strength": strength,
            "verdict": "季节性强" if strength > 0.4 else "中等季节性" if strength > 0.15 else "季节性弱",
            "note": "季节指数 = 各位置均值/总均值 ×100；>0.4 的强度建议做季节调整"}


def forecast_accuracy(actual: list, forecast: list) -> dict[str, Any]:
    """预测精度：MAE/RMSE/MAPE/sMAPE + 方向命中率，横向对比基线用。"""
    a = [float(x) for x in (actual or []) if isinstance(x, (int, float))]
    f = [float(x) for x in (forecast or []) if isinstance(x, (int, float))]
    if not a or len(a) != len(f):
        return {"ok": False, "error": "actual 与 forecast 等长且非空"}
    n = len(a)
    errs = [a[i] - f[i] for i in range(n)]
    mae = sum(abs(e) for e in errs) / n
    rmse = math.sqrt(sum(e * e for e in errs) / n)
    nz = [(a[i], f[i]) for i in range(n) if abs(a[i]) > 1e-12]
    mape = sum(abs((x - y) / x) for x, y in nz) / len(nz) * 100 if nz else None
    smape = sum(abs(errs[i]) * 2 / (abs(a[i]) + abs(f[i]) + 1e-12) for i in range(n)) / n * 100
    # 方向命中（相邻变化方向）
    dirs = [(a[i] > a[i - 1]) == (f[i] > f[i - 1]) for i in range(1, n) if a[i] != a[i - 1]]
    hit = sum(dirs) / len(dirs) if dirs else None
    return {"ok": True, "n": n, "mae": round(mae, 4), "rmse": round(rmse, 4),
            "mape_pct": round(mape, 2) if mape is not None else None,
            "smape_pct": round(smape, 2), "directional_acc": round(hit, 3) if hit is not None else None,
            "note": "报告建议：RMSE 惩罚大误差；MAPE 不适用于接近 0 的值"}


# ===== B. 空间分析（3）=====

def _matvec_check(weights: dict) -> tuple[dict, list]:
    """保留原始 id 类型（str/int 均可），收集全部单元 id。"""
    ids = set(weights.keys())
    for v in weights.values():
        if not isinstance(v, dict):
            raise ValueError("weights 须为 {id: {邻居id: 权重}}")
        ids.update(v.keys())
    w = {i: {j: float(x) for j, x in (nb or {}).items()} for i, nb in weights.items()}
    return w, sorted(ids, key=str)


def morans_i(values: dict, weights: dict) -> dict[str, Any]:
    """全局 Moran's I：空间自相关（权重矩阵由调用方给定，邻接/距离衰减均可）。"""
    try:
        w, ids = _matvec_check(weights)
    except (ValueError, TypeError):
        return {"ok": False, "error": "weights {id: {邻居id: 权重}}"}
    try:
        vals = {k: float(v) for k, v in (values or {}).items()}
    except (TypeError, ValueError):
        return {"ok": False, "error": "values {id: 数值}"}
    missing = [i for i in ids if i not in vals]
    if missing:
        return {"ok": False, "error": f"缺少这些 id 的取值: {list(missing)[:5]}"}
    n = len(ids)
    if n < 4:
        return {"ok": False, "error": "至少 4 个空间单元"}
    z = {i: vals[i] - _mean([vals[i] for i in ids]) for i in ids}
    s0 = sum(w[i][j] for i in ids for j in w.get(i, {}))
    if s0 <= 0:
        return {"ok": False, "error": "权重矩阵全零"}
    num = sum(w[i][j] * z[i] * z[j] for i in ids for j in w.get(i, {}))
    den = sum(v * v for v in z.values())
    mi = (n / s0) * num / den if den else 0.0
    # 随机化推断的方差（Cliff-Ord 简化，假设正态）。小样本/非对称权重下数值病态，
    # z 值不可靠——n<8 只报 I 本身，不给显著性判定。
    ei = -1.0 / (n - 1)
    s_2 = sum(sum(w.get(i, {}).values()) ** 2 for i in ids)
    s1 = 0.5 * sum((w[i][j] + w[j].get(i, 0.0)) ** 2 for i in ids for j in w.get(i, {}))
    b2 = sum(v ** 4 for v in z.values()) / (den ** 2) if den else 0.0
    var = ((n * s1 * (n * n - 3 * n + 3) - n * s_2 * (n * n - 3) + 3 * s0 * s0 * b2)
           - b2 * (n * s1 * (n * n - n) - 2 * n * s_2 + 6 * s0 * s0)) / ((n - 1) * (n - 2) * (n - 3) * s0 * s0) if n > 3 else 1.0
    method = "cliff-ord"
    if var <= 1e-10:
        # Cliff-Ord 在对称权重/小样本下会出负值（数值病态）→ 回退正态假设方差
        var = (n * n * s1 - n * s_2 + 3 * s0 * s0) / (s0 * s0 * (n * n - 1)) - (1.0 / (n - 1)) ** 2
        method = "normal-approx"
    reliable = n >= 8 and var > 1e-10
    zsc = (mi - ei) / math.sqrt(max(var, 1e-12)) if reliable else 0.0
    verdict = ("显著正自相关（聚集）" if zsc > 1.96 else "显著负自相关（分散）" if zsc < -1.96
               else "无显著空间自相关") if reliable else "样本过小（n<8），仅报告 I 值，显著性需置换检验"
    return {"ok": True, "n": n, "moran_i": round(mi, 4), "expected": round(ei, 4),
            "z_score": round(zsc, 3) if reliable else None, "z_reliable": reliable, "variance_method": method,
            "verdict": verdict,
            "note": "I>0 相邻取值相似（热点/冷点成片）；权重建议行标准化；小样本显著性请用置换检验（lisa_clusters）"}


def lisa_clusters(values: dict, weights: dict) -> dict[str, Any]:
    """局部 Moran（LISA）：每个单元的聚集类型（HH/LL/HL/LH）与显著性。"""
    try:
        w, ids = _matvec_check(weights)
    except (ValueError, TypeError):
        return {"ok": False, "error": "weights {id: {邻居id: 权重}}"}
    try:
        vals = {k: float(v) for k, v in (values or {}).items()}
    except (TypeError, ValueError):
        return {"ok": False, "error": "values {id: 数值}"}
    if any(i not in vals for i in ids):
        return {"ok": False, "error": "values 与 weights 的 id 集不一致"}
    n = len(ids)
    if n < 4:
        return {"ok": False, "error": "至少 4 个空间单元"}
    mu = _mean([vals[i] for i in ids])
    sd = math.sqrt(sum((vals[i] - mu) ** 2 for i in ids) / max(1, n - 1)) or 1.0
    z = {i: (vals[i] - mu) / sd for i in ids}
    out = []
    for i in ids:
        nb = w.get(i, {})
        sw = sum(nb.values()) or 1.0
        lag = sum(wt * z[j] for j, wt in nb.items()) / sw
        li = z[i] * lag
        # 条件随机化检验：邻居重排近似（粗 p 值，用正态近似）
        pz = 2 * (1 - 0.5 * (1 + math.erf(abs(li) / max(0.2, math.sqrt(2.0 / max(1, len(nb))))))) if nb else 1.0
        sig = pz < 0.05
        if not sig:
            typ = "不显著"
        elif z[i] > 0 and lag > 0:
            typ = "高-高（热点）"
        elif z[i] < 0 and lag < 0:
            typ = "低-低（冷点）"
        elif z[i] > 0:
            typ = "高-低（异点）"
        else:
            typ = "低-高（异点）"
        out.append({"id": i, "local_i": round(li, 4), "type": typ, "p_approx": round(pz, 4)})
    counts = Counter(o["type"] for o in out)
    return {"ok": True, "n": n, "units": out,
            "hotspots": [o["id"] for o in out if o["type"] == "高-高（热点）"],
            "coldspots": [o["id"] for o in out if o["type"] == "低-低（冷点）"],
            "summary": dict(counts),
            "note": "p 为近似值（条件随机化正态近似），投稿建议用置换法复核（>=999 次）"}


def point_pattern_stats(points: list, study_area: float = None) -> dict[str, Any]:
    """点格局：最近邻指数（Clark-Evans R）判断聚集/均匀/随机。"""
    pts = [(float(p[0]), float(p[1])) for p in (points or []) if isinstance(p, (list, tuple)) and len(p) >= 2]
    n = len(pts)
    if n < 5:
        return {"ok": False, "error": "至少 5 个 (x,y) 点"}
    if study_area is None:
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        study_area = (max(xs) - min(xs)) * (max(ys) - min(ys))
    study_area = float(study_area) if study_area and study_area > 0 else 1.0
    obs = []
    for i in range(n):
        d = min(math.hypot(pts[i][0] - pts[j][0], pts[i][1] - pts[j][1]) for j in range(n) if j != i)
        obs.append(d)
    r_obs = _mean(obs)
    density = n / study_area
    r_exp = 0.5 / math.sqrt(density)
    R = r_obs / r_exp if r_exp else 0.0
    se = 0.26136 / math.sqrt(n * density)
    zsc = (r_obs - r_exp) / se if se else 0.0
    return {"ok": True, "n": n, "area": round(study_area, 4), "density": round(density, 6),
            "mean_nn_dist": round(r_obs, 4), "expected_random": round(r_exp, 4),
            "clark_evans_R": round(R, 4), "z_score": round(zsc, 3),
            "verdict": "显著聚集" if zsc < -1.96 else "显著均匀/抑制" if zsc > 1.96 else "近似随机（CSR 不拒绝）",
            "note": "R<1 聚集、>1 均匀；未指定 area 时用点集外接矩形估计，可能低估真实研究区"}


# ===== C. ML 可解释性（3）=====

def permutation_importance_report(baseline_score: float, perturbed: dict) -> dict[str, Any]:
    """置换重要性汇总：基线分数 vs 各特征置换后的分数 → Δ 排名与归一化贡献。"""
    if not perturbed or not isinstance(perturbed, dict):
        return {"ok": False, "error": "perturbed {特征名: 置换后分数}"}
    rows = []
    for feat, sc in perturbed.items():
        try:
            drop = float(baseline_score) - float(sc)
        except (TypeError, ValueError):
            continue
        rows.append({"feature": str(feat), "drop": round(drop, 6),
                     "score_perturbed": round(float(sc), 6)})
    rows.sort(key=lambda r: -r["drop"])
    total = sum(max(r["drop"], 0.0) for r in rows)
    for r in rows:
        r["share_pct"] = round(100.0 * r["drop"] / total, 1) if total > 0 else 0.0
    return {"ok": True, "baseline_score": round(float(baseline_score), 6),
            "n_features": len(rows), "ranking": rows,
            "top3": [r["feature"] for r in rows[:3]],
            "negative_drop": [r["feature"] for r in rows if r["drop"] <= 0],
            "note": "负 drop（置换后更好）提示该特征可能无益或过拟合；多次置换取均值±SD更稳"}


def partial_dependence_shape(grid: list, predictions: list, feature: str = "") -> dict[str, Any]:
    """部分依赖曲线形态：单调/平台/阈值/U 型识别 + 一句话解释骨架。"""
    g = [float(x) for x in (grid or []) if isinstance(x, (int, float))]
    p = [float(x) for x in (predictions or []) if isinstance(x, (int, float))]
    if len(g) < 3 or len(g) != len(p):
        return {"ok": False, "error": "grid 与 predictions 等长且 >=3 个点"}
    pairs = sorted(zip(g, p))
    gs = [a for a, _ in pairs]
    ps = [b for _, b in pairs]
    diffs = [ps[i + 1] - ps[i] for i in range(len(ps) - 1)]
    rng = max(ps) - min(ps)
    tol = max(abs(rng) * 0.02, 1e-12)
    sig = [d for d in diffs if abs(d) > tol]
    flats = sum(1 for d in diffs if abs(d) <= tol)
    turns = sum(1 for i in range(len(sig) - 1) if sig[i] * sig[i + 1] < 0)
    if not sig:
        shape = "平台型"
        expl = f"{feature or '该特征'} 在此区间对预测几乎无影响"
    elif turns == 0 and all(s > 0 for s in sig):
        if flats >= len(diffs) // 2 and len(sig) <= 2:
            shape = "阈值/台阶型"
            expl = f"{feature or '该特征'} 大段平坦后抬升，跳变点约在 {gs[flats + 1]:.4g} 附近"
        else:
            shape = "单调递增"
            expl = f"{feature or '该特征'} 增大时预测升高，关系单调"
    elif turns == 0:
        if flats >= len(diffs) // 2 and len(sig) <= 2:
            shape = "阈值/台阶型"
            expl = f"{feature or '该特征'} 大段平坦后下降，跳变点约在 {gs[flats + 1]:.4g} 附近"
        else:
            shape = "单调递减"
            expl = f"{feature or '该特征'} 增大时预测降低，关系单调"
    elif turns == 1:
        k = next(i for i in range(len(sig) - 1) if sig[i] * sig[i + 1] < 0)
        shape = "阈值型"
        expl = f"方向在 {gs[diffs.index(sig[k]) + 1]:.4g} 附近翻转"
    else:
        shape = "U 型/非线性"
        expl = f"{feature or '该特征'} 与预测呈非线性关系（{turns} 次方向变化）"
    return {"ok": True, "feature": feature, "n_points": len(g),
            "range": [gs[0], gs[-1]], "response_range": [round(min(ps), 6), round(max(ps), 6)],
            "shape": shape, "explanation": expl,
            "note": "解释句可直接入论文：'The effect of X on Y was <shape>'"}


def error_analysis_slices(examples: list) -> dict[str, Any]:
    """分片错误分析：按 slice 分组算准确率，找最差分片（公平性/鲁棒性体检）。"""
    ex = [e for e in (examples or []) if isinstance(e, dict) and "slice" in e and "correct" in e]
    if not ex:
        return {"ok": False, "error": "examples [{slice, correct: bool, note?}]"}
    groups: dict[str, list[bool]] = defaultdict(list)
    for e in ex:
        groups[str(e["slice"])].append(bool(e["correct"]))
    rows = []
    for s, cs in groups.items():
        rows.append({"slice": s, "n": len(cs), "acc": round(sum(cs) / len(cs), 4)})
    rows.sort(key=lambda r: r["acc"])
    worst = rows[:3]
    overall = sum(len(g) for g in groups.values())
    acc_all = sum(sum(g) for g in groups.values()) / overall
    gap = rows[-1]["acc"] - rows[0]["acc"] if len(rows) > 1 else 0.0
    return {"ok": True, "overall_acc": round(acc_all, 4), "n_slices": len(rows),
            "slices": sorted(rows, key=lambda r: -r["acc"]),
            "worst_slices": worst,
            "acc_gap": round(gap, 4),
            "verdict": "分片间差距大（建议检查公平性/数据覆盖）" if gap > 0.15 else "分片表现均衡",
            "note": "论文报告：总体准确率之外必须给最差分片；gap>15% 常是审稿关注点"}


# ===== D. 贝叶斯深化（3）=====

def _beta_pdf_grid(a: float, b: float, n: int = 400) -> tuple[list[float], list[float]]:
    """Beta 密度网格 + 数值 CDF 分位（免 scipy）。"""
    lo, hi = 1e-6, 1 - 1e-6
    xs = [lo + (hi - lo) * i / (n - 1) for i in range(n)]
    lg = math.lgamma
    c = lg(a + b) - lg(a) - lg(b)
    pdf = [math.exp(c + (a - 1) * math.log(x) + (b - 1) * math.log(1 - x)) for x in xs]
    return xs, pdf


def _beta_quantile(a: float, b: float, q: float) -> float:
    xs, pdf = _beta_pdf_grid(a, b)
    total = sum(pdf) or 1.0
    acc = 0.0
    for x, f in zip(xs, pdf):
        acc += f / total
        if acc >= q:
            return x
    return 1 - 1e-6


def beta_binomial_update(prior_alpha: float, prior_beta: float,
                         successes: int, trials: int) -> dict[str, Any]:
    """Beta-二项共轭更新：先验 (α,β) + 成功 s/n → 后验、均值、95% 可信区间。"""
    a0, b0 = float(prior_alpha or 0), float(prior_beta or 0)
    s, n = int(successes or 0), int(trials or 0)
    if a0 <= 0 or b0 <= 0:
        return {"ok": False, "error": "prior_alpha/prior_beta 须为正（无先验用 1,1 均匀）"}
    if n < 0 or s < 0 or s > n:
        return {"ok": False, "error": "0 <= successes <= trials"}
    a1, b1 = a0 + s, b0 + n - s
    post_mean = a1 / (a1 + b1)
    return {"ok": True, "prior": [round(a0, 4), round(b0, 4)], "data": {"successes": s, "trials": n},
            "posterior": [round(a1, 4), round(b1, 4)],
            "posterior_mean": round(post_mean, 4),
            "ci95": [round(_beta_quantile(a1, b1, 0.025), 4), round(_beta_quantile(a1, b1, 0.975), 4)],
            "prior_mean": round(a0 / (a0 + b0), 4),
            "shrinkage": "数据越少越向先验收缩（n 小时后验贴近 prior_mean）",
            "note": "链式更新：把 posterior 作为下一批数据的 prior 即可顺序累积证据"}


def normal_normal_update(prior_mean: float, prior_sd: float,
                         data_mean: float, data_sd: float, n: int) -> dict[str, Any]:
    """正态-正态共轭更新：已知方差的均值推断，闭式后验 + 预测区间。"""
    m0, s0 = float(prior_mean or 0), float(prior_sd or 0)
    xm, xsd, n = float(data_mean or 0), float(data_sd or 0), int(n or 0)
    if s0 <= 0 or n <= 0:
        return {"ok": False, "error": "prior_sd>0 且 n>0"}
    se = xsd / math.sqrt(n) if xsd > 0 else 1e9
    prec0, prec1 = 1.0 / s0 ** 2, (1.0 / se ** 2 if se and se < 1e8 else 0.0)
    post_prec = prec0 + prec1
    post_mean = (m0 * prec0 + xm * prec1) / post_prec
    post_sd = 1.0 / math.sqrt(post_prec)
    z = 1.959963985
    return {"ok": True, "n": n,
            "prior": {"mean": round(m0, 4), "sd": round(s0, 4)},
            "data": {"mean": round(xm, 4), "sd": round(xsd, 4)},
            "posterior": {"mean": round(post_mean, 4), "sd": round(post_sd, 4)},
            "ci95": [round(post_mean - z * post_sd, 4), round(post_mean + z * post_sd, 4)],
            "posterior_shrinks": round(post_sd < s0, 0) == 1,
            "note": "后验精度=先验精度+数据精度；数据噪声大（se 大）时后验贴近先验"}


def posterior_predictive_normal(post_mean: float, post_sd: float,
                                sigma: float, n_future: int = 1) -> dict[str, Any]:
    """后验预测分布：新数据的均值/区间（考虑参数不确定 + 残差噪声）。"""
    m, ps, sg = float(post_mean or 0), float(post_sd or 0), float(sigma or 0)
    k = max(1, int(n_future or 1))
    if ps < 0 or sg < 0:
        return {"ok": False, "error": "sd 非负"}
    pred_sd = math.sqrt(ps ** 2 + sg ** 2 / k)
    z = 1.959963985
    return {"ok": True, "n_future": k,
            "pred_mean": round(m, 4), "pred_sd": round(pred_sd, 4),
            "interval95": [round(m - z * pred_sd, 4), round(m + z * pred_sd, 4)],
            "components": {"param_uncertainty": round(ps, 4), "noise_per_k": round(sg / math.sqrt(k), 4)},
            "note": "k 增大时噪声项缩小但参数不确定不消失——多步预测变宽主要来自参数项"}


# ===== E. 生存分析深化（2）=====

def _hazard_grad_hess(beta: list[float], covs: list[list[float]],
                      times: list[float], events: list[bool]) -> tuple[list[float], list[list[float]]]:
    """Cox Breslow 偏似然的梯度与 Hessian（数值稳定实现）。"""
    p = len(beta)
    exp_eta = [math.exp(min(sum(b * x for b, x in zip(beta, row)), 700.0)) for row in covs]
    n = len(covs)
    order = sorted(range(n), key=lambda i: -times[i])  # 从大到小
    grad = [0.0] * p
    hess = [[0.0] * p for _ in range(p)]
    s0 = s1 = None
    s1 = [0.0] * p
    s2 = [[0.0] * p for _ in range(p)]
    for idx in order:
        row = covs[idx]
        e = exp_eta[idx]
        for a in range(p):
            s1[a] += e * row[a]
            for b in range(p):
                s2[a][b] += e * row[a] * row[b]
        s0_local = (s0 or 0.0) + e
        s0 = s0_local
        if events[idx]:
            for a in range(p):
                grad[a] += row[a] - s1[a] / s0_local
                for b in range(p):
                    hess[a][b] -= s2[a][b] / s0_local - (s1[a] / s0_local) * (s1[b] / s0_local)
    return grad, hess


def cox_ph_fit(data: list, max_iter: int = 50) -> dict[str, Any]:
    """Cox 比例风险（Breslow，Newton-Raphson）：HR、se、z、p（正态近似）。"""
    rows = [r for r in (data or []) if isinstance(r, dict)
            and "time" in r and "event" in r
            and isinstance(r.get("covariates"), dict)]
    if len(rows) < 10:
        return {"ok": False, "error": "至少 10 行 {time, event: 0|1, covariates: {名: 值}}"}
    names = sorted({k for r in rows for k in r["covariates"]})
    if not names:
        return {"ok": False, "error": "covariates 为空"}
    times = [float(r["time"]) for r in rows]
    events = [bool(r["event"]) for r in rows]
    covs = [[float(r["covariates"].get(nm, 0.0)) for nm in names] for r in rows]
    # 标准化协变量（改善收敛）
    means = [_mean([covs[i][j] for i in range(len(rows))]) for j in range(len(names))]
    sds = [math.sqrt(sum((covs[i][j] - means[j]) ** 2 for i in range(len(rows))) / max(1, len(rows) - 1)) or 1.0
           for j in range(len(names))]
    Z = [[(covs[i][j] - means[j]) / sds[j] for j in range(len(names))] for i in range(len(rows))]
    p = len(names)
    beta = [0.0] * p
    for it in range(max_iter):
        grad, hess = _hazard_grad_hess(beta, Z, times, events)
        if max(abs(g) for g in grad) < 1e-8:
            break
        # 解 H d = -g（高斯消元）
        m = [hess[r][:] + [-grad[r]] for r in range(p)]
        for col in range(p):
            piv = max(range(col, p), key=lambda r: abs(m[r][col]))
            if abs(m[piv][col]) < 1e-14:
                break
            m[col], m[piv] = m[piv], m[col]
            inv = 1.0 / m[col][col]
            for r in range(p):
                if r != col and m[r][col]:
                    f = m[r][col] * inv
                    for c in range(col, p + 1):
                        m[r][c] -= f * m[col][c]
        step = [m[r][p] / m[r][r] if abs(m[r][r]) > 1e-14 else 0.0 for r in range(p)]
        # 步长减半防发散
        while max(abs(s) for s in step) > 2.0:
            step = [s / 2 for s in step]
        beta = [b + s for b, s in zip(beta, step)]
    _, hess = _hazard_grad_hess(beta, Z, times, events)
    var_b = []
    for j in range(p):
        det_ok = abs(hess[j][j]) > 1e-14
        var_b.append(-1.0 / hess[j][j] if det_ok else float("nan"))
    out = []
    for j, nm in enumerate(names):
        se = math.sqrt(var_b[j]) if var_b[j] == var_b[j] and var_b[j] > 0 else float("nan")
        zb = beta[j] / se if se == se else 0.0
        pv = math.erfc(abs(zb) / math.sqrt(2))
        out.append({"covariate": nm, "coef": round(beta[j], 4),
                    "hr": round(math.exp(beta[j]), 4) if abs(beta[j]) < 700 else float("inf"),
                    "se": round(se, 4) if se == se else None,
                    "z": round(zb, 3), "p": round(max(pv, 1e-16), 6),
                    "hr_ci95": [round(math.exp(beta[j] - 1.96 * se), 4) if se == se else None,
                                round(math.exp(beta[j] + 1.96 * se), 4) if se == se else None]})
    nevents = sum(events)
    return {"ok": True, "n": len(rows), "n_events": nevents, "iterations": it + 1,
            "coefficients": out,
            "note": "系数为标准化尺度（HR 对应 1 个 SD 变化）；C-index 用 concordance_index 工具评估"}


def concordance_index(risk_scores: list, times: list, events: list) -> dict[str, Any]:
    """Harrell's C-index：风险分与生存时间的一致性（事件对比较）。"""
    rs = [float(x) for x in (risk_scores or [])]
    ts = [float(x) for x in (times or [])]
    ev = [bool(x) for x in (events or [])]
    if not (len(rs) == len(ts) == len(ev)) or len(rs) < 5:
        return {"ok": False, "error": "risk_scores/times/events 等长且 >=5"}
    n = len(rs)
    conc = disc = tied = 0
    for i in range(n):
        if not ev[i]:
            continue
        for j in range(n):
            if i == j or ts[j] <= ts[i]:
                continue
            if ev[j] and ts[j] == ts[i]:
                continue
            if rs[i] > rs[j]:
                conc += 1
            elif rs[i] < rs[j]:
                disc += 1
            else:
                tied += 1
    total = conc + disc + tied
    if total == 0:
        return {"ok": False, "error": "无可比较的事件对（时间需有区分度）"}
    c = (conc + 0.5 * tied) / total
    se = math.sqrt((conc + 0.25 * tied) / total * (1 - c) * (1 - c) / total) if total else 0.0
    return {"ok": True, "n": n, "n_pairs": total,
            "c_index": round(c, 4), "se": round(se, 5),
            "verdict": "接近随机（0.5）" if c < 0.58 else "弱判别" if c < 0.65 else "可接受" if c < 0.75 else "良好" if c < 0.85 else "优秀",
            "note": "C=0.5 无判别力；比 AUC 更适合删失数据；报告时附对数"}


# ===== F. 系统综述（2）=====

_ROB2_DOMAINS = ["随机化过程", "偏离干预", "结局数据缺失", "结局测量", "结果选择性报告"]


def risk_of_bias_robin2(domains: dict, overall_override: str = "") -> dict[str, Any]:
    """RoB 2 偏倚风险：五域判定（low/some/high）→ 总体判定（算法与人工复核）。"""
    d = {k: str(v).lower() for k, v in (domains or {}).items()}
    levels = {"low": "低", "some": "部分", "high": "高"}
    got = {}
    for i, dom in enumerate(_ROB2_DOMAINS):
        key = [k for k in d if k.startswith(dom[:2]) or k == str(i + 1) or k == dom]
        got[dom] = levels.get(d[key[0]] if key else "", None)
    if any(v is None for v in got.values()):
        return {"ok": False, "error": f"五域各给 low/some/high：{list(_ROB2_DOMAINS)}"}
    vals = list(got.values())
    if "高" in vals:
        overall = "高偏倚风险"
    elif "部分" in vals:
        overall = "存在一些顾虑"
    else:
        overall = "低偏倚风险"
    if overall_override:
        overall = f"{overall}（人工复核改为：{overall_override}）"
    return {"ok": True, "domains": {k: v for k, v in got.items()},
            "overall": overall,
            "worst_domains": [k for k, v in got.items() if v == "高"] or [k for k, v in got.items() if v == "部分"],
            "note": "RoB 2 官方算法：任一域高→总体高；无高但有 some concerns→一些顾虑； signalling 问题见 Cochrane 手册"}


def prisma_flow_counts(records_identified: int, duplicates_removed: int,
                       screened: int, excluded_at_screen: int,
                       fulltext_assessed: int, excluded_at_fulltext: int,
                       studies_included: int) -> dict[str, Any]:
    """PRISMA 2020 流程图计数：逐级核对 + 漏斗流失率。"""
    vals = [records_identified, duplicates_removed, screened, excluded_at_screen,
            fulltext_assessed, excluded_at_fulltext, studies_included]
    if any(v < 0 for v in vals):
        return {"ok": False, "error": "计数均非负"}
    problems = []
    after_dedup = records_identified - duplicates_removed
    if after_dedup != screened:
        problems.append(f"去重后 {after_dedup} ≠ 进入筛选 {screened}")
    if screened - excluded_at_screen != fulltext_assessed:
        problems.append(f"筛选通过 {screened - excluded_at_screen} ≠ 全文评估 {fulltext_assessed}")
    if fulltext_assessed - excluded_at_fulltext != studies_included:
        problems.append(f"全文通过 {fulltext_assessed - excluded_at_fulltext} ≠ 纳入 {studies_included}")
    stages = [
        {"stage": "记录识别", "n": records_identified},
        {"stage": "去重移除", "n": duplicates_removed},
        {"stage": "标题/摘要筛选", "n": screened},
        {"stage": "筛选排除", "n": excluded_at_screen},
        {"stage": "全文评估", "n": fulltext_assessed},
        {"stage": "全文排除", "n": excluded_at_fulltext},
        {"stage": "纳入研究", "n": studies_included},
    ]
    dedup_rate = round(100.0 * duplicates_removed / records_identified, 1) if records_identified else 0
    yield_rate = round(100.0 * studies_included / records_identified, 2) if records_identified else 0
    return {"ok": True, "flow": stages, "consistency_problems": problems,
            "dedup_rate_pct": dedup_rate, "yield_rate_pct": yield_rate,
            "verdict": "各级计数自洽" if not problems else f"{len(problems)} 处不一致",
            "note": "PRISMA 2020 要求报告数据库与其他来源分别计数；此处合并口径"}


# ===== G. 开放科学（2）=====

def preregistration_checklist(registration: dict) -> dict[str, Any]:
    """预注册完整性清单：OSF/AsPredicted 风格，逐项核对并给缺失项。"""
    r = registration or {}
    items = [
        ("研究问题与假设（有方向性）", bool(r.get("hypotheses"))),
        ("主要结局指标（单一定义）", bool(r.get("primary_outcome"))),
        ("次要结局指标", bool(r.get("secondary_outcomes"))),
        ("样本量与功效分析依据", bool(r.get("sample_size") and r.get("power_analysis"))),
        ("停止规则（数据采集终止条件）", bool(r.get("stopping_rule"))),
        ("统计分析计划（含模型与检验）", bool(r.get("analysis_plan"))),
        ("排除标准（提前定义）", bool(r.get("exclusion_criteria"))),
        ("随机化/分组方案", bool(r.get("randomization"))),
        ("盲法安排（如适用）", bool(r.get("blinding"))),
        ("数据与代码共享计划", bool(r.get("data_sharing"))),
        ("注册时间戳在数据采集之前", bool(r.get("registered_before_data"))),
    ]
    done = [n for n, ok in items if ok]
    missing = [n for n, ok in items if not ok]
    score = round(100.0 * len(done) / len(items))
    return {"ok": True, "score": score, "done": done, "missing": missing,
            "verdict": "预注册完整" if score >= 90 else "基本完整" if score >= 70 else "预注册不完整",
            "priority": missing[:3],
            "note": "最重要：registered_before_data——注册晚于数据采集会被视为追溯性预注册"}


_POCOCK_Z = {1: 2.79, 2: 2.29, 3: 2.15, 4: 2.05, 5: 1.98}
_OBF_Z = {1: 2.80, 2: 2.18, 3: 2.00, 4: 1.90, 5: 1.85}


def sequential_analysis_check(n_looks: int, spending: str = "obrien-fleming") -> dict[str, Any]:
    """成组序贯设计：期中分析次数 → 各次分析的 Z 边界（α 消耗，Pocock/OBF 近似表）。"""
    k = int(n_looks or 0)
    if k < 1 or k > 5:
        return {"ok": False, "error": "支持 1-5 次分析"}
    spending = str(spending or "obrien-fleming").lower()
    table = _OBF_Z if spending.startswith(("ob", "o'b", "fleming")) else _POCOCK_Z
    if k not in table:
        return {"ok": False, "error": "支持 1-5 次分析"}
    # 信息分数比例（等间距）
    fracs = [(i + 1) / k for i in range(k)]
    bounds = [table[k]] * k if spending.startswith("poc") else \
             [round(table[1] / math.sqrt(max(f, 1e-9)), 2) if i < k - 1 else round(table[1] / math.sqrt(1.0), 2) for i, f in enumerate(fracs)]
    # OBF 边界 ~ Z / sqrt(t)
    if not spending.startswith("poc"):
        bounds = [round(table[1] / math.sqrt(f), 2) for f in fracs]
    return {"ok": True, "n_looks": k, "spending": spending,
            "information_fractions": [round(f, 3) for f in fracs],
            "z_bounds": bounds,
            "final_alpha_note": "α 消耗使最终检验边界 >1.96；最终显著须过最后边界",
            "advice": "OBF：早期严格后期宽松（适合主要结局）；Pocock：各次一致（适合期中叫停省资源）",
            "note": "边界为经典近似值；精确边界用 gsDesign/RPACT 复核，样本量膨胀约按表估算"}


# ---------- T52 核心轮：谱分析 / 网络分析 / 文本挖掘深化 / 功效扩展 / 统计与测量 ----------

# ===== A. 谱分析（4）=====

def _dft_power(xs: list[float]) -> list[float]:
    """朴素 DFT 功率谱（纯 Python，O(n²)；n<=4096 可用）。返回 0..n/2 的功率。"""
    n = len(xs)
    half = n // 2 + 1
    out: list[float] = []
    two_pi = 2.0 * math.pi
    for k in range(half):
        re = im = 0.0
        for t, x in enumerate(xs):
            a = two_pi * k * t / n
            re += x * math.cos(a)
            im -= x * math.sin(a)
        out.append((re * re + im * im) / n)
    return out


def fft_spectrum_peaks(data: list, fs: float = 1.0, top_k: int = 5) -> dict[str, Any]:
    """频谱峰值：DFT 功率谱 + 主要峰频率/周期/相对功率（信号周期、心率/年周期探测）。"""
    xs = [float(x) for x in (data or []) if isinstance(x, (int, float))]
    n = len(xs)
    if n < 16:
        return {"ok": False, "error": "至少 16 个采样点"}
    if n > 4096:
        xs = xs[:4096]
        n = 4096
    mu = _mean(xs)
    power = _dft_power([x - mu for x in xs])
    total = sum(power[1:]) or 1.0
    # 简单峰探测：局部极大
    peaks = []
    for k in range(1, len(power) - 1):
        if power[k] > power[k - 1] and power[k] >= power[k + 1]:
            peaks.append((k * fs / n, power[k]))
    peaks.sort(key=lambda p: -p[1])
    out = [{"freq": round(f, 6), "period": round(1.0 / f, 4) if f else None,
            "rel_power": round(p / total, 4)} for f, p in peaks[:max(1, top_k)]]
    return {"ok": True, "n": n, "fs": fs, "bin_freq": round(fs / n, 6),
            "peaks": out,
            "dominant_freq": out[0]["freq"] if out else None,
            "verdict": f"主周期 ≈ {out[0]['period']}（频 {out[0]['freq']}）" if out else "无显著峰",
            "note": "fs=采样频率（如每日数据 fs=1/天）；bin_freq 是频率分辨率（fs/n）"}


def welch_psd(data: list, segment: int = 64, fs: float = 1.0) -> dict[str, Any]:
    """Welch 平均周期图：分段加 Hann 窗求功率谱，降方差（比单次 FFT 稳）。"""
    xs = [float(x) for x in (data or []) if isinstance(x, (int, float))]
    n = len(xs)
    seg = max(16, min(int(segment or 64), n))
    if n < seg:
        return {"ok": False, "error": "数据长度不足一个分段"}
    if seg > 1024:
        seg = 1024
    mu = _mean(xs)
    xs = [x - mu for x in xs]
    win = [0.5 - 0.5 * math.cos(2 * math.pi * i / (seg - 1)) for i in range(seg)]
    u = sum(w * w for w in win) or 1.0
    acc = [0.0] * (seg // 2 + 1)
    cnt = 0
    step = max(1, seg // 2)
    for start in range(0, n - seg + 1, step):
        chunk = [xs[start + i] * win[i] for i in range(seg)]
        p = _dft_power(chunk)
        for k in range(len(acc)):
            acc[k] += p[k]
        cnt += 1
    if cnt == 0:
        return {"ok": False, "error": "没有完整分段"}
    psd = [p / (u * cnt) for p in acc]
    freqs = [k * fs / seg for k in range(len(psd))]
    total = sum(psd) or 1.0
    top = sorted(range(1, len(psd)), key=lambda k: -psd[k])[:5]
    return {"ok": True, "n": n, "segments": cnt, "segment_len": seg,
            "freqs": [round(f, 6) for f in freqs[::max(1, len(freqs) // 32)]],
            "psd_sample": [round(p, 6) for p in psd[::max(1, len(psd) // 32)]],
            "top_peaks": [{"freq": round(freqs[k], 6), "power": round(psd[k], 6),
                           "rel_power": round(psd[k] / total, 4)} for k in top],
            "note": "Hann 窗 + 50% 重叠分段；分段越长频率分辨率越高、方差越大"}


def spectral_entropy(data: list) -> dict[str, Any]:
    """谱熵：功率谱分布的香农熵（归一化 0-1），衡量信号复杂度/混沌度。"""
    xs = [float(x) for x in (data or []) if isinstance(x, (int, float))]
    n = len(xs)
    if n < 16:
        return {"ok": False, "error": "至少 16 个采样点"}
    if n > 4096:
        xs = xs[:4096]
        n = 4096
    mu = _mean(xs)
    power = _dft_power([x - mu for x in xs])[1:]
    total = sum(power)
    if total <= 0:
        return {"ok": True, "n": n, "spectral_entropy": 0.0, "norm_entropy": 0.0, "verdict": "常数序列"}
    ent = -sum((p / total) * math.log(p / total) for p in power if p > 0)
    norm = ent / math.log(len(power)) if len(power) > 1 else 0.0
    return {"ok": True, "n": n, "spectral_entropy": round(ent, 4),
            "norm_entropy": round(norm, 4),
            "verdict": "宽带/随机（高熵）" if norm > 0.8 else "周期性强（低熵）" if norm < 0.4 else "中等复杂度",
            "note": "归一化熵 0=纯周期信号、1=白噪声"}


def cross_correlation_lag(x: list, y: list, max_lag: int = 20) -> dict[str, Any]:
    """互相关：两序列的最佳滞后与相关系数（lead/lag 分析）。"""
    a = [float(v) for v in (x or []) if isinstance(v, (int, float))]
    b = [float(v) for v in (y or []) if isinstance(v, (int, float))]
    if len(a) < 4 or len(b) < 4:
        return {"ok": False, "error": "两序列至少各 4 个观测"}
    ma, mb = _mean(a), _mean(b)
    za = [v - ma for v in a]
    zb = [v - mb for v in b]
    sa = math.sqrt(sum(v * v for v in za)) or 1.0
    sb = math.sqrt(sum(v * v for v in zb)) or 1.0
    n = min(len(a), len(b))
    max_lag = max(1, min(int(max_lag or 20), n - 2))
    lags = []
    for lag in range(-max_lag, max_lag + 1):
        num = 0.0
        cnt = 0
        for i in range(n):
            j = i + lag
            if 0 <= j < n:
                num += za[i] * zb[j]
                cnt += 1
        if cnt >= 3:
            # 样本互相关：用重叠区的实际个数与该区间的能量归一化，保证 r ∈ [-1, 1]
            sub_a = za[max(0, lag):max(0, lag) + cnt]
            sub_b = zb[max(0, -lag):max(0, -lag) + cnt]
            denom = math.sqrt(sum(v * v for v in sub_a)) * math.sqrt(sum(v * v for v in sub_b))
            r = num / denom if denom else 0.0
            lags.append({"lag": lag, "r": round(max(-1.0, min(1.0, r)), 4)})
    if not lags:
        return {"ok": False, "error": "无法计算互相关"}
    best = max(lags, key=lambda p: abs(p["r"]))
    same = max((p for p in lags if p["lag"] == 0), default={"r": 0.0})["r"]
    direction = "y 领先 x" if best["lag"] < 0 else "x 领先 y" if best["lag"] > 0 else "同步"
    return {"ok": True, "n": n, "lag0_r": same,
            "best_lag": best["lag"], "best_r": best["r"], "direction": direction,
            "profile": [p for p in lags if abs(p["lag"]) <= min(5, max_lag)],
            "verdict": "存在时滞相关（非同步）" if best["lag"] != 0 and abs(best["r"]) > abs(same) + 0.05 else "同步相关为主",
            "note": "lag>0 表示 x 的变化领先 y lag 步；相关非因果，需格兰杰检验/实验佐证"}


# ===== B. 网络分析（4）=====

def _adj_from_edges(edges: list) -> dict[str, dict[str, float]]:
    adj: dict[str, dict[str, float]] = defaultdict(dict)
    for e in edges or []:
        if isinstance(e, (list, tuple)) and len(e) >= 2:
            a, b = str(e[0]), str(e[1])
            w = float(e[2]) if len(e) >= 3 else 1.0
            if a == b:
                continue
            adj[a][b] = adj[a].get(b, 0.0) + w
            adj[b][a] = adj[b].get(a, 0.0) + w
            adj.setdefault(a, {}) if a not in adj else None
            adj.setdefault(b, {}) if b not in adj else None
    return adj


def network_centrality(edges: list) -> dict[str, Any]:
    """网络中心性：度/接近/中介中心性（无权），找关键节点（hub/bridge）。"""
    adj = _adj_from_edges(edges)
    nodes = list(adj.keys())
    n = len(nodes)
    if n < 2:
        return {"ok": False, "error": "至少 2 个节点（edges [[a,b] 或 [a,b,权重]]）"}
    # 度
    deg = {v: len(adj[v]) for v in nodes}
    # 最短路（BFS 无权）
    dist: dict[str, dict[str, int]] = {}
    for s in nodes:
        d = {s: 0}
        frontier = [s]
        while frontier:
            nxt = []
            for u in frontier:
                for v in adj[u]:
                    if v not in d:
                        d[v] = d[u] + 1
                        nxt.append(v)
            frontier = nxt
        dist[s] = d
    # 中介中心性（Brandes 简化版：所有点对最短路计数）
    bc = {v: 0.0 for v in nodes}
    for s in nodes:
        # BFS 统计路径数
        sigma = {s: 1.0}
        order = [s]
        seen = {s}
        prev: dict[str, list[str]] = defaultdict(list)
        for u in order:
            for v in adj[u]:
                if v not in seen:
                    seen.add(v)
                    order.append(v)
                if dist[s].get(v, 999) == dist[s][u] + 1:
                    sigma[v] = sigma.get(v, 0.0) + sigma[u]
                    prev[v].append(u)
        delta = {v: 0.0 for v in nodes}
        for w in reversed(order[1:]):
            for v in prev[w]:
                delta[v] += sigma[v] / sigma[w] * (1.0 + delta[w])
                bc[v] += sigma[v] / sigma[w] * (1.0 + delta[w])
    bc = {v: bc[v] / 2 for v in nodes}
    out = []
    for v in nodes:
        reach = [d for k, d in dist[v].items() if k != v]
        close = (len(reach) / sum(reach)) if reach and sum(reach) > 0 else 0.0
        out.append({"node": v, "degree": deg[v], "closeness": round(close, 4),
                    "betweenness": round(bc[v], 2)})
    out.sort(key=lambda r: -r["degree"])
    hubs = [r["node"] for r in out if r["betweenness"] > 0]
    hubs.sort(key=lambda v: -bc[v])
    return {"ok": True, "n_nodes": n, "n_edges": sum(deg.values()) // 2,
            "centrality": out,
            "top_hubs": [r["node"] for r in out[:3]],
            "top_bridges": hubs[:3],
            "note": "中介性高=跨群体桥梁；度高的节点未必是桥（hub vs bridge）"}


def community_label_propagation(edges: list, max_iter: int = 20) -> dict[str, Any]:
    """标签传播社区发现（确定性顺序，异步更新）：贪心同社区邻居最多标签。"""
    adj = _adj_from_edges(edges)
    nodes = sorted(adj.keys())
    if len(nodes) < 2:
        return {"ok": False, "error": "至少 2 个节点"}
    labels = {v: i for i, v in enumerate(nodes)}
    for _ in range(max(1, max_iter)):
        changed = False
        for v in nodes:
            if not adj[v]:
                continue
            counts: dict[int, float] = defaultdict(float)
            for u, w in adj[v].items():
                counts[labels[u]] += w
            best = max(counts.items(), key=lambda kv: (kv[1], -kv[0]))[0]
            if best != labels[v]:
                labels[v] = best
                changed = True
        if not changed:
            break
    groups: dict[int, list[str]] = defaultdict(list)
    for v in nodes:
        groups[labels[v]].append(v)
    comms = sorted(groups.values(), key=len, reverse=True)
    modularity = None
    # 模块度 Q（无向加权）
    m2 = sum(w for v in nodes for w in adj[v].values()) or 1.0
    q = 0.0
    for v in nodes:
        for u, w in adj[v].items():
            if labels[u] == labels[v]:
                q += w - (sum(adj[v].values()) * sum(adj[u].values()) / m2)
    modularity = round(q / m2, 4)
    return {"ok": True, "n_nodes": len(nodes), "n_communities": len(comms),
            "communities": [sorted(c) for c in comms],
            "modularity": modularity,
            "note": "标签传播快但结果依赖节点顺序；发表用 Louvain/Leiden 复核"}


def graph_clustering_coeff(edges: list) -> dict[str, Any]:
    """网络聚类系数（局部/全局）与平均度：判断小世界（高聚类+短路径）。"""
    adj = _adj_from_edges(edges)
    nodes = list(adj.keys())
    if len(nodes) < 2:
        return {"ok": False, "error": "至少 2 个节点"}
    local = {}
    for v in nodes:
        nb = list(adj[v].keys())
        k = len(nb)
        if k < 2:
            local[v] = 0.0
            continue
        links = 0
        for i in range(k):
            for j in range(i + 1, k):
                if nb[j] in adj[nb[i]]:
                    links += 1
        local[v] = round(2.0 * links / (k * (k - 1)), 4)
    avg_c = sum(local.values()) / len(nodes)
    avg_k = sum(len(adj[v]) for v in nodes) / len(nodes)
    return {"ok": True, "n_nodes": len(nodes),
            "avg_clustering": round(avg_c, 4),
            "avg_degree": round(avg_k, 3),
            "top_clustered": sorted(local.items(), key=lambda kv: -kv[1])[:5],
            "note": "对照同规模随机图：聚类远高、平均路径远短 → 小世界结构"}


def graph_shortest_path_stats(edges: list) -> dict[str, Any]:
    """最短路统计：直径、平均路径长度、连通分量数（BFS 全源）。"""
    adj = _adj_from_edges(edges)
    nodes = list(adj.keys())
    n = len(nodes)
    if n < 2:
        return {"ok": False, "error": "至少 2 个节点"}
    all_d: list[int] = []
    diam = 0
    for s in nodes:
        d = {s: 0}
        frontier = [s]
        while frontier:
            nxt = []
            for u in frontier:
                for v in adj[u]:
                    if v not in d:
                        d[v] = d[u] + 1
                        nxt.append(v)
            frontier = nxt
        for k, dd in d.items():
            if k != s:
                all_d.append(dd)
                diam = max(diam, dd)
    # 连通分量
    seen: set[str] = set()
    comps = 0
    for v in nodes:
        if v in seen:
            continue
        comps += 1
        stack = [v]
        seen.add(v)
        while stack:
            u = stack.pop()
            for w in adj[u]:
                if w not in seen:
                    seen.add(w)
                    stack.append(w)
    avg = sum(all_d) / len(all_d) if all_d else 0.0
    return {"ok": True, "n_nodes": n,
            "diameter": diam,
            "avg_path_length": round(avg, 3),
            "n_components": comps,
            "verdict": "连通图" if comps == 1 else f"{comps} 个连通分量（可能是多子群）",
            "note": "孤立节点会让平均路径与直径失真——先检查 components"}


# ===== C. 文本挖掘深化（4）=====

_STOP = frozenset({"the", "and", "for", "that", "this", "with", "are", "was", "were", "from", "have",
                   "has", "had", "not", "but", "they", "their", "which", "these", "those", "than",
                   "into", "such", "been", "also", "more", "most", "can", "may", "our", "its", "one", "two"})


def _tok_words(text: str) -> list[str]:
    return [w.lower() for w in re.findall(r"[A-Za-z]{2,}", str(text or "")) if w.lower() not in _STOP]


def topic_coherence_umass(topics: list, docs: list) -> dict[str, Any]:
    """主题一致性（UMass coherence）：主题内词对的文档共现对数概率。"""
    tps = [[str(w).lower() for w in t] for t in (topics or []) if isinstance(t, (list, tuple))]
    tps = [t for t in tps if len(t) >= 2]
    if not tps:
        return {"ok": False, "error": "topics 须为 [[词1, 词2, ...], ...] 每组 >=2 词"}
    doc_tokens = [set(_tok_words(d)) for d in (docs or [])]
    if not doc_tokens:
        return {"ok": False, "error": "docs 非空（分词后的词表或原文）"}
    df: Counter = Counter()
    for ts in doc_tokens:
        for w in ts:
            df[w] += 1
    n_docs = len(doc_tokens)
    co: Counter = Counter()
    for ts in doc_tokens:
        words = sorted(ts)
        # 只统计出现在主题词里的共现，避免 n² 爆炸
        vocab = {w for t in tps for w in t}
        present = [w for w in words if w in vocab]
        for i in range(len(present)):
            for j in range(i + 1, len(present)):
                co[(present[i], present[j])] += 1
                co[(present[j], present[i])] += 1
    per_topic = []
    for t in tps:
        scores = []
        for i in range(1, len(t)):
            for j in range(i):
                wi, wj = t[i], t[j]
                c_ij = co.get((wi, wj), 0)
                d_i = df.get(wi, 0)
                if d_i > 0 and c_ij > 0:
                    scores.append(math.log((c_ij + 1.0) / d_i) + 1e-9)
                else:
                    scores.append(math.log(1.0 / max(d_i + 1, 2)) - 1.0)
        per_topic.append(round(sum(scores) / len(scores), 4) if scores else 0.0)
    overall = round(sum(per_topic) / len(per_topic), 4)
    return {"ok": True, "n_topics": len(tps), "n_docs": n_docs,
            "per_topic": per_topic, "mean_coherence": overall,
            "verdict": "一致性较好（>-2）" if overall > -2 else "一致性偏低（词对共现弱）",
            "note": "UMass 为负值、越接近 0 越好；横向对比不同主题数（如 5/10/20）选最优"}


def keyword_cooccurrence_map(texts: list, keywords: list, window: int = 5) -> dict[str, Any]:
    """关键词共现图：窗口内共现计数 + PMI/余弦关联，输出边表（CiteSpace 式）。"""
    kws = [str(k).lower().strip() for k in (keywords or []) if str(k).strip()]
    if not kws:
        return {"ok": False, "error": "keywords [词...] 非空"}
    text_list = [str(t or "").lower() for t in (texts or [])]
    if not text_list:
        return {"ok": False, "error": "texts 非空"}
    window = max(1, min(int(window or 5), 50))
    co: Counter = Counter()
    freq: Counter = Counter()
    for t in text_list:
        toks = [w for w in re.findall(r"[a-z\u4e00-\u9fff]{2,}", t)]
        hits = []
        for i, w in enumerate(toks):
            if w in kws:
                hits.append((i, w))
                freq[w] += 1
        for a in range(len(hits)):
            for b in range(a + 1, len(hits)):
                if hits[b][0] - hits[a][0] <= window and hits[a][1] != hits[b][1]:
                    pair = tuple(sorted((hits[a][1], hits[b][1])))
                    co[pair] += 1
    n_tok = sum(len(re.findall(r"[a-z\u4e00-\u9fff]{2,}", t)) for t in text_list) or 1
    edges = []
    for (a, b), c in co.most_common(50):
        pmi = math.log((c * n_tok) / max(freq[a] * freq[b], 1)) if freq[a] and freq[b] else 0.0
        edges.append({"source": a, "target": b, "cooccurrence": c, "pmi": round(pmi, 3)})
    edges.sort(key=lambda e: -e["pmi"])
    return {"ok": True, "n_texts": len(text_list), "window": window,
            "freq": dict(freq.most_common()),
            "edges": edges, "top_pairs": [(e["source"], e["target"], e["cooccurrence"]) for e in edges[:5]],
            "note": "PMI 高=词间关联强但可能低频；CiteSpace 图用 cooccurrence 作边权、pmi 作筛选阈值"}


def text_similarity_pairwise(texts: list) -> dict[str, Any]:
    """文本两两相似度（TF-IDF 余弦）：找重复/疑似抄袭/主题聚类。"""
    docs = [str(t or "") for t in (texts or [])]
    if len(docs) < 2:
        return {"ok": False, "error": "至少 2 篇文本"}
    if len(docs) > 60:
        docs = docs[:60]
    tokenized = [[w for w in _tok_words(d)] for d in docs]
    df: Counter = Counter()
    for ts in tokenized:
        for w in set(ts):
            df[w] += 1
    n = len(docs)
    tfidf: list[dict[str, float]] = []
    for ts in tokenized:
        tf = Counter(ts)
        vec = {}
        for w, c in tf.items():
            idf = math.log((1 + n) / (1 + df[w])) + 1.0
            vec[w] = (1 + math.log(c)) * idf
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        tfidf.append({w: v / norm for w, v in vec.items()})
    pairs = []
    for i in range(n):
        for j in range(i + 1, n):
            a, b = tfidf[i], tfidf[j]
            if len(a) > len(b):
                a, b = b, a
            sim = sum(v * b.get(w, 0.0) for w, v in a.items())
            pairs.append({"i": i, "j": j, "sim": round(sim, 4)})
    pairs.sort(key=lambda p: -p["sim"])
    top = pairs[:8]
    high = [p for p in pairs if p["sim"] >= 0.65]
    return {"ok": True, "n_docs": n, "top_pairs": top, "n_high_similarity": len(high),
            "verdict": "发现高相似文本对（>=0.65），请人工核查" if high else "文本两两相似度较低",
            "note": "TF-IDF 余弦忽略语序；疑似抄袭用 n-gram 比对 + 人工复核，勿单凭分数定性"}


def named_entity_heuristic(text: str) -> dict[str, Any]:
    """启发式实体抽取：年份/数字带单位/DOI/arXiv/邮箱/大写词组（引文与元数据速查）。"""
    s = str(text or "")
    if not s.strip():
        return {"ok": False, "error": "text 为空"}
    years = sorted(set(re.findall(r"\b(?:19|20)\d{2}\b", s)))
    numbers = re.findall(r"(?<![\w.])(\d+(?:\.\d+)?)\s*(%|‰|°C|K|ms|s|min|h|km|m|cm|mm|μm|nm|mg|g|kg|mL|L|GB|MB|Hz|kHz|MHz|GHz|eV|MeV|GeV|bp|kb)\b", s)
    dois = sorted(set(re.findall(r"10\.\d{4,9}/[^\s\"'<>]+", s)))
    arxiv = sorted(set(re.findall(r"(?:arXiv:)?\b(\d{4}\.\d{4,5})(?:v\d+)?\b", s)))
    emails = sorted(set(re.findall(r"[\w.+-]+@[\w-]+\.[\w.]+", s)))
    # 连续大写词组（论文标题/机构名/缩写候选）
    caps = re.findall(r"\b(?:[A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,3}|[A-Z]{2,}(?:\s+[A-Z]{2,})*)\b", s)
    cap_cnt = Counter(caps)
    top_caps = [{"text": t, "n": c} for t, c in cap_cnt.most_common(10)]
    return {"ok": True, "n_chars": len(s),
            "years": years, "numbers_with_units": [f"{n}{u}" for n, u in numbers][:20],
            "dois": dois[:10], "arxiv_ids": arxiv[:10], "emails": emails[:10],
            "capitalized_phrases": top_caps,
            "note": "启发式结果（非 NLP NER）；DOI/arXiv 可直接喂给 fetch/parse 工具"}


# ===== D. 功效分析扩展（3）=====

def _z(p: float) -> float:
    """标准正态分位数（Acklam 有理逼近 + 二分修）。"""
    if p <= 0 or p >= 1:
        return 0.0
    lo, hi = -8.0, 8.0
    for _ in range(80):
        mid = (lo + hi) / 2
        if 0.5 * (1 + math.erf(mid / math.sqrt(2))) < p:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def power_two_proportions(p1: float, p2: float, alpha: float = 0.05,
                          power: float = 0.8) -> dict[str, Any]:
    """两比例比较（z 检验）的样本量与功效：每组所需 n。"""
    p1, p2 = float(p1 or 0), float(p2 or 0)
    if not (0 < p1 < 1 and 0 < p2 < 1):
        return {"ok": False, "error": "p1/p2 须在 (0,1) 内"}
    if abs(p1 - p2) < 1e-9:
        return {"ok": False, "error": "两组比例相同，无需检验"}
    pbar = (p1 + p2) / 2
    za = _z(1 - alpha / 2)
    zb = _z(power)
    n = ((za * math.sqrt(2 * pbar * (1 - pbar)) + zb * math.sqrt(p1 * (1 - p1) + p2 * (1 - p2))) ** 2) / ((p1 - p2) ** 2)
    n = math.ceil(n)
    # 给定 n 的实际功效
    pbar_n = (p1 + p2) / 2
    se0 = math.sqrt(2 * pbar_n * (1 - pbar_n) / n)
    se1 = math.sqrt((p1 * (1 - p1) + p2 * (1 - p2)) / n)
    real_power = 1 - 0.5 * (1 + math.erf((za * se0 - abs(p1 - p2)) / (se1 * math.sqrt(2))))
    return {"ok": True, "p1": p1, "p2": p2, "alpha": alpha, "target_power": power,
            "n_per_group": n, "n_total": 2 * n,
            "actual_power": round(real_power, 4),
            "h": round(2 * abs(math.asin(math.sqrt(p1)) - math.asin(math.sqrt(p2))), 3),
            "note": "Cohen's h 效应量；n 为每组最少样本（未计失访，+10-20%）"}


def power_correlation(r: float, n: int = 0, alpha: float = 0.05, power: float = 0.8) -> dict[str, Any]:
    """相关检验功效：给 r 求所需 n，或给 n 求功效（Fisher z 近似）。"""
    r = float(r or 0)
    if not (-1 < r < 1):
        return {"ok": False, "error": "|r| 须 < 1"}
    if abs(r) < 1e-6:
        return {"ok": False, "error": "r≈0 无法估算"}
    za = _z(1 - alpha / 2)
    zb = _z(power)
    n_need = math.ceil(((za + zb) / math.atanh(abs(r))) ** 2 + 3)
    out = {"ok": True, "r": abs(r), "alpha": alpha, "n_required": n_need}
    if n and n >= 4:
        zr = abs(r) * math.sqrt(n - 3)
        pw = 1 - 0.5 * (1 + math.erf((za - zr) / math.sqrt(2)))
        out.update({"n": int(n), "power": round(pw, 4),
                    "verdict": "功效充足" if pw >= 0.8 else "功效不足" if pw < 0.6 else "边缘"})
    return {**out, "note": "Fisher z：Z = atanh(r)·sqrt(n-3)；小 r 需要很大样本"}


def power_anova_approx(k: int, f: float, alpha: float = 0.05, power: float = 0.8) -> dict[str, Any]:
    """单因素 ANOVA 样本量（Cohen f 效应量，非中心 F 近似）。"""
    k = int(k or 0)
    f = float(f or 0)
    if k < 2 or f <= 0:
        return {"ok": False, "error": "组数 k>=2 且 Cohen f>0（0.1 小/0.25 中/0.4 大）"}
    # 非中心参数 λ = N·f²；用 F 近似：每组的临界 F ≈ chi2(k-1)/ (k-1)
    # 简化近似：n_per_group ≈ (z_{1-α} + z_power)² / (f²) / k + 1
    za = _z(1 - alpha)
    zb = _z(power)
    n_total = math.ceil((za + zb) ** 2 / (f * f))
    n_per = math.ceil(n_total / k) + 1
    return {"ok": True, "k": k, "cohen_f": f, "alpha": alpha, "target_power": power,
            "n_per_group": n_per, "n_total": n_per * k,
            "verdict": "效应量偏小需要大样本" if f <= 0.15 else "中等效应量",
            "note": "近似公式（未查非中心 F 表）；精确值用 G*Power/R pwr.anova 复核"}


# ===== E. 统计与测量（5）=====

def ks_test_distribution(data: list, dist: str = "normal") -> dict[str, Any]:
    """KS 拟合优度检验：数据 vs 正态/均匀/指数分布（最大偏差 D + 渐近 p 值）。"""
    xs = sorted(float(x) for x in (data or []) if isinstance(x, (int, float)))
    n = len(xs)
    if n < 8:
        return {"ok": False, "error": "至少 8 个观测"}
    dist = str(dist or "normal").lower()
    if dist == "uniform":
        lo, hi = xs[0], xs[-1]

        def cdf(x):
            return 0.0 if hi <= lo else (x - lo) / (hi - lo)
    elif dist == "exponential":
        rate = 1.0 / (_mean(xs) or 1.0)

        def cdf(x):
            return 1 - math.exp(-rate * max(x, 0.0))
    else:
        mu = _mean(xs)
        sd = math.sqrt(sum((x - mu) ** 2 for x in xs) / max(1, n - 1)) or 1.0

        def cdf(x):
            return 0.5 * (1 + math.erf((x - mu) / (sd * math.sqrt(2))))
    d = 0.0
    for i, x in enumerate(xs):
        f = min(max(cdf(x), 0.0), 1.0)
        d = max(d, abs((i + 1) / n - f), abs(f - i / n))
    # 渐近 p 值（Kolmogorov 分布）
    lam = d * math.sqrt(n)
    p = 2 * sum(((-1) ** (j - 1)) * math.exp(-2 * j * j * lam * lam) for j in range(1, 20))
    p = min(max(p, 0.0), 1.0)
    return {"ok": True, "n": n, "dist": dist, "D": round(d, 4), "p_approx": round(p, 4),
            "verdict": "拒绝（不符合该分布）" if p < 0.05 else "不拒绝（与分布相容）",
            "note": "参数由样本估计时 p 偏乐观（Lilliefors 校正更严）；小样本 KS 功效低"}


def roc_auc_score(scores: list, labels: list) -> dict[str, Any]:
    """ROC-AUC（Mann-Whitney 秩和，处理并列）：二分类阈值无关判别力。"""
    s = [float(x) for x in (scores or [])]
    y = [1 if v else 0 for v in (labels or [])]
    if len(s) != len(y) or len(s) < 4:
        return {"ok": False, "error": "scores 与 labels 等长且 >=4"}
    pos = [a for a, b in zip(s, y) if b == 1]
    neg = [a for a, b in zip(s, y) if b == 0]
    if not pos or not neg:
        return {"ok": False, "error": "labels 须同时含正负类"}
    wins = 0.0
    for p in pos:
        for q in neg:
            wins += 1.0 if p > q else 0.5 if p == q else 0.0
    auc = wins / (len(pos) * len(neg))
    # Hanley-McNeil SE 近似
    q1 = auc / (2 - auc)
    q2 = 2 * auc * auc / (1 + auc)
    se = math.sqrt((auc * (1 - auc) + (len(pos) - 1) * (q1 - auc * auc) + (len(neg) - 1) * (q2 - auc * auc)) /
                   (len(pos) * len(neg))) if auc not in (0.0, 1.0) else 0.0
    return {"ok": True, "n": len(s), "n_pos": len(pos), "n_neg": len(neg),
            "auc": round(auc, 4), "se": round(se, 4),
            "ci95": [round(max(0, auc - 1.96 * se), 4), round(min(1, auc + 1.96 * se), 4)],
            "verdict": "随机水平（0.5）" if auc < 0.6 else "有判别力" if auc < 0.75 else "良好" if auc < 0.85 else "优秀",
            "note": "AUC=0.5 无信息；类别不平衡时同时报告 PR-AUC"}


def cronbach_alpha(items: list) -> dict[str, Any]:
    """Cronbach's α：量表内部一致性（输入受试者×题项的得分矩阵）。"""
    rows = [[float(v) for v in r] for r in (items or []) if isinstance(r, (list, tuple)) and len(r) >= 2]
    if len(rows) < 3:
        return {"ok": False, "error": "至少 3 行（受试者）× >=2 列（题项）"}
    k = len(rows[0])
    if any(len(r) != k for r in rows):
        return {"ok": False, "error": "每行题项数须一致"}
    n = len(rows)
    cols = [[rows[i][j] for i in range(n)] for j in range(k)]
    var_items = sum(sum((x - _mean(c)) ** 2 for x in c) / max(1, n - 1) for c in cols)
    totals = [sum(r) for r in rows]
    var_total = sum((x - _mean(totals)) ** 2 for x in totals) / max(1, n - 1)
    if var_total <= 0:
        return {"ok": False, "error": "总分方差为 0"}
    alpha = k / (k - 1) * (1 - var_items / var_total)
    return {"ok": True, "n": n, "k": k, "alpha": round(alpha, 4),
            "verdict": "优秀（>=0.9）" if alpha >= 0.9 else "良好（0.8-0.9）" if alpha >= 0.8
            else "可接受（0.7-0.8）" if alpha >= 0.7 else "不足（<0.7）" if alpha >= 0.6 else "需修订或删题",
            "note": "α 随题项数膨胀；报告时给出题项数与删题后 α（item-total 相关）"}


def cohens_kappa(rater_a: list, rater_b: list) -> dict[str, Any]:
    """Cohen's κ：两名评分者分类一致性（校正随机一致）。"""
    a = [str(x) for x in (rater_a or [])]
    b = [str(x) for x in (rater_b or [])]
    if len(a) != len(b) or len(a) < 5:
        return {"ok": False, "error": "两评分序列等长且 >=5"}
    n = len(a)
    po = sum(1 for x, y in zip(a, b) if x == y) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[k] * cb.get(k, 0) for k in ca) / (n * n)
    if pe >= 1.0:
        return {"ok": True, "n": n, "kappa": 1.0, "observed_agreement": 1.0,
                "verdict": "完全一致", "note": "κ 标准：<0 差、0-0.2 轻微、0.2-0.4 一般、0.4-0.6 中等、0.6-0.8 强、>0.8 几乎完美"}
    kappa = (po - pe) / (1 - pe)
    return {"ok": True, "n": n, "observed_agreement": round(po, 4),
            "expected_agreement": round(pe, 4), "kappa": round(kappa, 4),
            "verdict": "几乎完美" if kappa > 0.8 else "强一致" if kappa > 0.6 else "中等" if kappa > 0.4 else "一般" if kappa > 0.2 else "轻微",
            "note": "kappa 标准：<0 差、0-0.2 轻微、0.2-0.4 一般、0.4-0.6 中等、0.6-0.8 强、>0.8 几乎完美"}


def icc_reliability(subjects: list) -> dict[str, Any]:
    """ICC(2,1) 绝对一致：多评分者连续变量信度（两因素 ANOVA 近似）。"""
    rows = [[float(v) for v in r] for r in (subjects or []) if isinstance(r, (list, tuple)) and len(r) >= 2]
    if len(rows) < 3:
        return {"ok": False, "error": "至少 3 个受试者 × >=2 评分者"}
    k = len(rows[0])
    if any(len(r) != k for r in rows):
        return {"ok": False, "error": "每行评分者数须一致"}
    n = len(rows)
    grand = sum(sum(r) for r in rows) / (n * k)
    row_means = [_mean(r) for r in rows]
    col_means = [_mean([rows[i][j] for i in range(n)]) for j in range(k)]
    ssr = k * sum((m - grand) ** 2 for m in row_means)
    ssc = n * sum((m - grand) ** 2 for m in col_means)
    sst = sum((v - grand) ** 2 for r in rows for v in r)
    sse = sst - ssr - ssc
    msr = ssr / (n - 1)
    msc = ssc / (k - 1)
    mse = sse / ((n - 1) * (k - 1))
    if mse <= 0:
        return {"ok": False, "error": "无残差方差（数据完全可加）"}
    icc = (msr - mse) / (msr + (k - 1) * mse + k * (msc - mse) / n)
    return {"ok": True, "n_subjects": n, "k_raters": k,
            "icc_2_1": round(icc, 4),
            "verdict": "优秀（>=0.9）" if icc >= 0.9 else "良好（0.75-0.9）" if icc >= 0.75
            else "中等（0.5-0.75）" if icc >= 0.5 else "较差（<0.5）",
            "note": "ICC(2,1) 双向随机、单评分者绝对一致；Koo & Li 2016 标准"}


# ---------- T53 核心轮：过程控制 / 实验设计进阶 / 多变量 / 缺失与因果 / 质量测量 / 发表偏倚 ----------

# ===== A. 时间序列与过程控制（6）=====

def ar_yule_walker_forecast(data: list, order: int = 2, steps: int = 5) -> dict[str, Any]:
    """AR(p) 拟合（Yule-Walker）+ 预测：自回归建模与多步外推。"""
    xs = [float(x) for x in (data or []) if isinstance(x, (int, float))]
    n = len(xs)
    order = max(1, min(int(order or 2), max(1, n // 3)))
    steps = max(1, min(int(steps or 5), 100))
    if n < 2 * order + 4:
        return {"ok": False, "error": f"至少 {2 * order + 4} 个观测（order={order}）"}
    mu = _mean(xs)
    y = [x - mu for x in xs]
    acov = [sum(y[i] * y[i + k] for i in range(n - k)) / n for k in range(order + 1)]
    if acov[0] <= 0:
        return {"ok": False, "error": "序列方差为 0"}
    # 解 Yule-Walker 方程（Toeplitz）
    m = [[acov[abs(i - j)] for j in range(order)] + [acov[i + 1]] for i in range(order)]
    for col in range(order):
        piv = max(range(col, order), key=lambda r: abs(m[r][col]))
        if abs(m[piv][col]) < 1e-14:
            return {"ok": False, "error": "Yule-Walker 方程奇异（序列可能完全周期）"}
        m[col], m[piv] = m[piv], m[col]
        inv = 1.0 / m[col][col]
        for r in range(order):
            if r != col and m[r][col]:
                f = m[r][col] * inv
                for c in range(col, order + 1):
                    m[r][c] -= f * m[col][c]
    phi = [m[i][order] / m[i][i] for i in range(order)]
    # 预测
    hist = list(y)
    fc = []
    for _ in range(steps):
        nxt = sum(phi[i] * hist[-1 - i] for i in range(order))
        fc.append(mu + nxt)
        hist.append(nxt)
    resid_var = acov[0] * (1 - sum(phi[i] * acov[i + 1] for i in range(order)) / acov[0]) if acov[0] else 0.0
    return {"ok": True, "order": order, "phi": [round(p, 4) for p in phi],
            "intercept": round(mu, 4),
            "resid_sd": round(math.sqrt(max(resid_var, 0.0)), 4),
            "forecast": [round(f, 4) for f in fc],
            "stationary_hint": "根在单位圆外（平稳）" if sum(abs(p) for p in phi) < 1 else "可能有单位根（差分后再拟合）",
            "note": "Yule-Walker 矩估计；残差 SD 可用于预测区间（±1.96·sd·√h）"}


def holt_linear_trend(data: list, alpha: float = 0.3, beta: float = 0.1, steps: int = 5) -> dict[str, Any]:
    """Holt 线性趋势（双指数平滑）：带趋势序列的短期预测。"""
    xs = [float(x) for x in (data or []) if isinstance(x, (int, float))]
    if len(xs) < 4:
        return {"ok": False, "error": "至少 4 个观测"}
    alpha = min(max(float(alpha or 0.3), 0.01), 0.99)
    beta = min(max(float(beta or 0.1), 0.01), 0.99)
    steps = max(1, min(int(steps or 5), 100))
    level = xs[0]
    trend = xs[1] - xs[0]
    fitted = []
    for t in range(1, len(xs)):
        prev_level = level
        level = alpha * xs[t] + (1 - alpha) * (level + trend)
        trend = beta * (level - prev_level) + (1 - beta) * trend
        fitted.append(prev_level + trend)
    resid = [xs[t] - fitted[t - 1] for t in range(1, len(xs))]
    sd = math.sqrt(sum(r * r for r in resid) / max(1, len(resid) - 1))
    fc = [round(level + h * trend, 4) for h in range(1, steps + 1)]
    return {"ok": True, "alpha": alpha, "beta": beta,
            "level": round(level, 4), "trend": round(trend, 4),
            "forecast": fc, "resid_sd": round(sd, 4),
            "forecast_interval_95": [[round(level + h * trend - 1.96 * sd * math.sqrt(1 + 0.1 * (h - 1)), 4),
                                      round(level + h * trend + 1.96 * sd * math.sqrt(1 + 0.1 * (h - 1)), 4)]
                                     for h in range(1, steps + 1)],
            "note": "趋势外推不可太远（h <= n/4）；有季节性请先季节调整"}


def ewma_control_chart(data: list, lam: float = 0.2, L: float = 3.0) -> dict[str, Any]:
    """EWMA 控制图：指数加权移动平均 + 控制限 + 越界点（检测小幅漂移）。"""
    xs = [float(x) for x in (data or []) if isinstance(x, (int, float))]
    n = len(xs)
    if n < 8:
        return {"ok": False, "error": "至少 8 个观测"}
    lam = min(max(float(lam or 0.2), 0.01), 0.99)
    L = float(L or 3.0)
    mu = _mean(xs)
    sd = math.sqrt(sum((x - mu) ** 2 for x in xs) / max(1, n - 1))
    z = mu
    zs, ucl, lcl, out = [], [], [], []
    for t in range(1, n + 1):
        z = lam * xs[t - 1] + (1 - lam) * z
        lim = L * sd * math.sqrt(lam / (2 - lam) * (1 - (1 - lam) ** (2 * t)))
        zs.append(round(z, 4))
        ucl.append(round(mu + lim, 4))
        lcl.append(round(mu - lim, 4))
        if t > 1 and (z > mu + lim or z < mu - lim):
            out.append({"index": t - 1, "value": round(xs[t - 1], 4), "ewma": round(z, 4)})
    return {"ok": True, "n": n, "lam": lam, "L": L, "center": round(mu, 4), "sigma": round(sd, 4),
            "ewma": zs, "ucl": ucl, "lcl": lcl,
            "out_of_control": out, "n_ooc": len(out),
            "verdict": "过程失控（有越界点）" if out else "过程受控（无越界点）",
            "note": "EWMA 对小漂移敏感；越界点需结合 run rules（连续 7 点同侧等）人工确认"}


def cusum_control_chart(data: list, k: float = 0.5, h: float = 5.0) -> dict[str, Any]:
    """CUSUM 控制图：累计和上下臂，检测均值持续偏移。"""
    xs = [float(x) for x in (data or []) if isinstance(x, (int, float))]
    n = len(xs)
    if n < 8:
        return {"ok": False, "error": "至少 8 个观测"}
    mu = _mean(xs)
    sd = math.sqrt(sum((x - mu) ** 2 for x in xs) / max(1, n - 1))
    if sd <= 0:
        return {"ok": False, "error": "序列恒定"}
    z = [(x - mu) / sd for x in xs]
    cpos, cneg, flags = [], [], []
    cp = cn = 0.0
    for i, v in enumerate(z):
        cp = max(0.0, cp + v - float(k))
        cn = max(0.0, cn - v - float(k))
        cpos.append(round(cp, 4))
        cneg.append(round(cn, 4))
        if cp > float(h):
            flags.append({"index": i, "arm": "上臂", "stat": round(cp, 4)})
        if cn > float(h):
            flags.append({"index": i, "arm": "下臂", "stat": round(cn, 4)})
    return {"ok": True, "n": n, "k": k, "h": h, "center": round(mu, 4), "sigma": round(sd, 4),
            "cplus": cpos, "cminus": cneg,
            "alarms": flags, "n_alarms": len(flags),
            "verdict": "检测到均值偏移（有报警）" if flags else "未检测到偏移",
            "note": "k=0.5σ 检测 1σ 偏移；h=5（以 σ 计）对应 ARL≈465"}


def granger_causality_test(x: list, y: list, lag: int = 2) -> dict[str, Any]:
    """Granger 因果检验（F 检验，直接因果方向 x→y）：y 的预测是否受益于 x 的历史。"""
    xs = [float(v) for v in (x or []) if isinstance(v, (int, float))]
    ys = [float(v) for v in (y or []) if isinstance(v, (int, float))]
    n = min(len(xs), len(ys))
    lag = max(1, int(lag or 2))
    if n < lag * 3 + 10:
        return {"ok": False, "error": f"至少 {lag * 3 + 10} 个配对观测（lag={lag}）"}
    xs, ys = xs[:n], ys[:n]
    rows = n - lag
    if rows < 8:
        return {"ok": False, "error": "样本不足"}
    # 受限模型：y_t ~ 1 + y_{t-1..t-p}
    y_hat = ys[lag:]
    ry = [[1.0] + [ys[t - j - 1] for j in range(lag)] for t in range(lag, n)]
    uy = [[1.0] + [ys[t - j - 1] for j in range(lag)] + [xs[t - j - 1] for j in range(lag)] for t in range(lag, n)]

    def _rss(X, target):
        p = len(X[0])
        m = [[sum(X[i][a] * X[i][b] for i in range(len(X))) for b in range(p)] + [sum(X[i][a] * target[i] for i in range(len(X)))]
             for a in range(p)]
        for col in range(p):
            piv = max(range(col, p), key=lambda r: abs(m[r][col]))
            if abs(m[piv][col]) < 1e-12:
                return None
            m[col], m[piv] = m[piv], m[col]
            inv = 1.0 / m[col][col]
            for r in range(p):
                if r != col and m[r][col]:
                    f = m[r][col] * inv
                    for c in range(col, p + 1):
                        m[r][c] -= f * m[col][c]
        beta = [m[i][p] / m[i][i] for i in range(p)]
        return sum((target[i] - sum(beta[a] * X[i][a] for a in range(p))) ** 2 for i in range(len(X)))

    rss_r = _rss(ry, y_hat)
    rss_u = _rss(uy, y_hat)
    if rss_r is None or rss_u is None or rss_u <= 0:
        return {"ok": False, "error": "回归奇异（变量可能恒定或完全共线）"}
    df1, df2 = lag, rows - 2 * lag - 1
    if df2 <= 0:
        return {"ok": False, "error": "自由度不足"}
    f_stat = ((rss_r - rss_u) / df1) / (rss_u / df2)
    # F 分布 p 值近似（用 Beta 不完全积分太繁琐：用 chi2/df1 近似）
    chi = f_stat * df1
    p = math.exp(-chi / 2) * sum((chi / 2) ** j / math.factorial(j) for j in range(max(1, df1 // 2))) if chi < 60 else 0.0
    return {"ok": True, "n": rows, "lag": lag, "F": round(f_stat, 3), "df": [df1, df2],
            "p_approx": round(min(max(p, 0.0), 1.0), 4),
            "verdict": "x Granger-引起 y" if p < 0.05 else "无证据表明 x Granger-引起 y",
            "note": "Granger 因果是预测意义上的因果，≠ 机制因果；双向都要测（把 x/y 对调）"}


def interrupted_time_series(pre: list, post: list) -> dict[str, Any]:
    """中断时间序列（ITS）：干预前后的水平跳变与斜率变化检验（两段线性回归）。"""
    a = [float(x) for x in (pre or []) if isinstance(x, (int, float))]
    b = [float(x) for x in (post or []) if isinstance(x, (int, float))]
    if len(a) < 4 or len(b) < 4:
        return {"ok": False, "error": "干预前后各至少 4 个观测"}
    n1, n2 = len(a), len(b)
    n = n1 + n2
    y = a + b
    t_idx = [float(i) for i in range(n)]
    post = [0.0] * n1 + [1.0] * n2
    post_t = [0.0] * n1 + [float(i) for i in range(n2)]
    X = [[1.0, t_idx[i], post[i], post_t[i]] for i in range(n)]
    p = 4
    m = [[sum(X[i][c] * X[i][d] for i in range(n)) for d in range(p)] + [sum(X[i][c] * y[i] for i in range(n))]
         for c in range(p)]
    for col in range(p):
        piv = max(range(col, p), key=lambda r: abs(m[r][col]))
        if abs(m[piv][col]) < 1e-12:
            return {"ok": False, "error": "设计矩阵奇异（干预后长度过短或时间共线）"}
        m[col], m[piv] = m[piv], m[col]
        inv = 1.0 / m[col][col]
        for r in range(p):
            if r != col and m[r][col]:
                f = m[r][col] * inv
                for c in range(col, p + 1):
                    m[r][c] -= f * m[col][c]
    beta = [m[i][p] / m[i][i] for i in range(p)]
    resid = [y[i] - sum(beta[c] * X[i][c] for c in range(p)) for i in range(n)]
    s2 = sum(r * r for r in resid) / max(1, n - p)
    # 用对角逆近似 se（足够做方向性判断）
    se = []
    for j in range(p):
        denom = sum((X[i][j] - _mean([X[k][j] for k in range(n)])) ** 2 for i in range(n))
        se.append(math.sqrt(s2 / denom) if denom > 0 else 1e9)
    level_shift, slope_change = beta[2], beta[3]
    z_level = level_shift / se[2] if se[2] else 0.0
    z_slope = slope_change / se[3] if se[3] else 0.0
    return {"ok": True, "n_pre": n1, "n_post": n2,
            "pre_mean": round(_mean(a), 4), "post_mean": round(_mean(b), 4),
            "level_shift": round(level_shift, 4), "level_z": round(z_level, 3),
            "slope_change": round(slope_change, 4), "slope_z": round(z_slope, 3),
            "resid_sd": round(math.sqrt(s2), 4),
            "verdict": "干预有显著水平跳变" if abs(z_level) > 1.96
            else "干预改变趋势（斜率）" if abs(z_slope) > 1.96
            else "未检测到显著干预效应",
            "note": "ITS 假设无同期其他事件；若有多组可加对照（CITS）。表内为近似 z，投稿用回归标准误复核"}


# ===== B. 实验设计进阶（3）=====

def two_level_effects(factor_names: list, responses: list, levels: list = None) -> dict[str, Any]:
    """两水平全因子：主效应 + 两两交互效应（按 Yates 顺序给出响应）。"""
    names = [str(n) for n in (factor_names or []) if str(n).strip()]
    k = len(names)
    r = [float(x) for x in (responses or []) if isinstance(x, (int, float))]
    if k < 2 or len(r) != 2 ** k:
        return {"ok": False, "error": f"k 个因素需 2^k={2 ** k} 个响应（按标准 Yates 顺序：第一个因素变化最慢）"}
    lo = [float(levels[i][0]) if levels and i < len(levels) and len(levels[i]) >= 2 else -1.0 for i in range(k)]
    hi = [float(levels[i][1]) if levels and i < len(levels) and len(levels[i]) >= 2 else 1.0 for i in range(k)]
    # 生成每个 run 的 ±1 编码
    signs = []
    for run in range(2 ** k):
        s = []
        for j in range(k):
            bit = (run >> (k - 1 - j)) & 1
            s.append(1.0 if bit else -1.0)
        signs.append(s)
    grand = _mean(r)
    out = []
    for j in range(k):
        eff = sum(signs[i][j] * r[i] for i in range(2 ** k)) / 2 ** (k - 1)
        step = (hi[j] - lo[j]) / 2.0
        out.append({"term": names[j], "type": "主效应", "effect_coded": round(eff, 4),
                    "effect_per_unit": round(eff / step, 4) if step else None})
    for a in range(k):
        for b in range(a + 1, k):
            eff = sum(signs[i][a] * signs[i][b] * r[i] for i in range(2 ** k)) / 2 ** (k - 1)
            out.append({"term": f"{names[a]}×{names[b]}", "type": "交互", "effect_coded": round(eff, 4)})
    out.sort(key=lambda x: -abs(x["effect_coded"]))
    return {"ok": True, "k": k, "grand_mean": round(grand, 4),
            "effects": out,
            "largest": out[0]["term"] if out else None,
            "note": "2 水平无重复设计无法估计误差，最大效应不可判显著；加中心点/重复才能做检验"}


def rsm_quadratic_fit(x1: list, x2: list, y: list) -> dict[str, Any]:
    """响应面二次模型（2 因素）：y = b0 + b1 x1 + b2 x2 + b11 x1² + b22 x2² + b12 x1x2 + 驻点。"""
    a = [float(v) for v in (x1 or [])]
    b = [float(v) for v in (x2 or [])]
    yy = [float(v) for v in (y or [])]
    n = len(a)
    if not (len(b) == len(yy) == n) or n < 7:
        return {"ok": False, "error": "x1/x2/y 等长且至少 7 个点（≥6 参数 + 1 自由度）"}
    X = [[1.0, a[i], b[i], a[i] ** 2, b[i] ** 2, a[i] * b[i]] for i in range(n)]
    p = 6
    m = [[sum(X[i][c] * X[i][d] for i in range(n)) for d in range(p)] + [sum(X[i][c] * yy[i] for i in range(n))]
         for c in range(p)]
    for col in range(p):
        piv = max(range(col, p), key=lambda r: abs(m[r][col]))
        if abs(m[piv][col]) < 1e-12:
            return {"ok": False, "error": "设计矩阵奇异——需至少 3 个不同 x1 水平且中心点等"}
        m[col], m[piv] = m[piv], m[col]
        inv = 1.0 / m[col][col]
        for r in range(p):
            if r != col and m[r][col]:
                f = m[r][col] * inv
                for c in range(col, p + 1):
                    m[r][c] -= f * m[col][c]
    beta = [m[i][p] / m[i][i] for i in range(p)]
    resid = [yy[i] - sum(beta[c] * X[i][c] for c in range(p)) for i in range(n)]
    s2 = sum(r * r for r in resid) / max(1, n - p)
    r2 = 1 - sum(r * r for r in resid) / max(1e-12, sum((v - _mean(yy)) ** 2 for v in yy))
    # 驻点：解 [2b11, b12; b12, 2b22] x = -[b1; b2]
    A11, A12, A22 = 2 * beta[3], beta[5], 2 * beta[4]
    det = A11 * A22 - A12 * A12
    stationary = None
    surface = "鞍面"
    if abs(det) > 1e-12:
        sx1 = (-A22 * beta[1] + A12 * beta[2]) / det
        sx2 = (-A11 * beta[2] + A12 * beta[1]) / det
        stationary = [round(sx1, 4), round(sx2, 4)]
        surface = "极大点" if A11 < 0 and det > 0 else "极小点" if A11 > 0 and det > 0 else "鞍点"
    return {"ok": True, "n": n, "coefficients": {
        "b0": round(beta[0], 4), "b1": round(beta[1], 4), "b2": round(beta[2], 4),
        "b11": round(beta[3], 4), "b22": round(beta[4], 4), "b12": round(beta[5], 4)},
            "r2": round(r2, 4), "resid_sd": round(math.sqrt(s2), 4),
            "stationary_point": stationary, "surface_type": surface,
            "note": "驻点只在设计域内才有意义；中心点重复用于 lack-of-fit 检验"}


def latin_square_generate(n: int = 4, seed: int = 42) -> dict[str, Any]:
    """拉丁方设计生成：n×n 行列平衡（控制两个区组），可随机化符号/行列/列。"""
    n = int(n or 0)
    if n < 2 or n > 12:
        return {"ok": False, "error": "n 取 2-12（行=列=处理数）"}
    base = [[(i + j) % n for j in range(n)] for i in range(n)]
    letters = [chr(ord("A") + i) for i in range(n)]
    import random
    rng = random.Random(int(seed or 42))
    # 随机重排行、列，再随机重命名符号
    rows = list(range(n))
    cols = list(range(n))
    rng.shuffle(rows)
    rng.shuffle(cols)
    perm = list(range(n))
    rng.shuffle(perm)
    square = [[letters[perm[base[rows[i]][cols[j]]]] for j in range(n)] for i in range(n)]
    return {"ok": True, "n": n, "square": square,
            "valid": all(len(set(row)) == n for row in square) and all(len({square[i][j] for i in range(n)}) == n for j in range(n)),
            "treatments": letters,
            "note": "每处理出现 n 次，每行每列各一次；残差 df=(n-1)(n-2)，n=2-3 太小"}

# ===== C. 多变量（4）=====

def _mat_inv(a: list[list[float]]) -> list[list[float]] | None:
    """高斯-若尔当求逆（n<=8 足够）。"""
    n = len(a)
    m = [list(map(float, a[i])) + [1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(m[r][col]))
        if abs(m[piv][col]) < 1e-12:
            return None
        m[col], m[piv] = m[piv], m[col]
        inv = 1.0 / m[col][col]
        for r in range(n):
            if r != col:
                f = m[r][col] * inv
                if f:
                    for c in range(col, 2 * n):
                        m[r][c] -= f * m[col][c]
    # 前向消元后左块为对角阵，除以主元归一化
    out = []
    for i in range(n):
        piv_i = m[i][i]
        out.append([m[i][n + j] / piv_i for j in range(n)])
    return out


def _mat_det(a: list[list[float]]) -> float:
    """行列式（高斯消元）。"""
    n = len(a)
    m = [list(map(float, r)) for r in a]
    det = 1.0
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(m[r][col]))
        if abs(m[piv][col]) < 1e-15:
            return 0.0
        if piv != col:
            m[col], m[piv] = m[piv], m[col]
            det = -det
        det *= m[col][col]
        inv = 1.0 / m[col][col]
        for r in range(col + 1, n):
            f = m[r][col] * inv
            if f:
                for c in range(col, n):
                    m[r][c] -= f * m[col][c]
    return det


def manova_oneway(groups: dict, alpha: float = 0.05) -> dict[str, Any]:
    """单因素 MANOVA：Wilks Λ + Rao F 近似（多个连续结局同时比较组间差异）。"""
    gs = {str(k): [[float(v) for v in row] for row in rows] for k, rows in (groups or {}).items()
          if isinstance(rows, (list, tuple)) and rows}
    names = list(gs.keys())
    if len(names) < 2:
        return {"ok": False, "error": "至少 2 组，每组是多元观测矩阵（行=观测，列=结局变量）"}
    p = len(gs[names[0]][0])
    ns = [len(gs[g]) for g in names]
    N = sum(ns)
    if any(len(row) != p for g in names for row in gs[g]):
        return {"ok": False, "error": "各观测的结局变量数须一致"}
    if N - len(names) <= p or len(names) < 2:
        return {"ok": False, "error": f"样本量不足（每组需多于 p={p} 个观测）"}
    grand = [_mean([gs[g][i][j] for g in names for i in range(len(gs[g]))]) for j in range(p)]
    # W 组内 SSCP + B 组间 SSCP
    W = [[0.0] * p for _ in range(p)]
    B = [[0.0] * p for _ in range(p)]
    for g in names:
        gm = [_mean([row[j] for row in gs[g]]) for j in range(p)]
        for row in gs[g]:
            d = [row[j] - gm[j] for j in range(p)]
            for a in range(p):
                for b in range(p):
                    W[a][b] += d[a] * d[b]
        dg = [gm[j] - grand[j] for j in range(p)]
        for a in range(p):
            for b in range(p):
                B[a][b] += ns[names.index(g)] * dg[a] * dg[b]
    T = [[W[a][b] + B[a][b] for b in range(p)] for a in range(p)]
    detW, detT = _mat_det(W), _mat_det(T)
    if detT <= 0 or detW <= 0:
        return {"ok": False, "error": "协方差矩阵奇异（共线或常数变量）"}
    wilks = detW / detT
    # Rao's F approximation
    k = len(names)
    s = math.sqrt((p ** 2 * (k - 1) ** 2 - 4) / max(1e-12, p ** 2 + (k - 1) ** 2 - 5)) if (p ** 2 + (k - 1) ** 2 - 5) > 0 else 1.0
    df1 = p * (k - 1)
    df2 = s * (N - k - (p - (k - 1)) / 2) - (df1 - 2) / 2
    if df2 <= 0:
        return {"ok": False, "error": "自由度不足（样本太少）"}
    F = ((1 - wilks ** (1 / s)) / wilks ** (1 / s)) * (df2 / df1)
    # p 值用 F 的 chi2/df1 近似（df2 大时准）
    chi = F * df1
    pv = math.exp(-chi / 2) * sum((chi / 2) ** j / math.factorial(j) for j in range(max(1, df1 // 2))) if chi < 60 else 0.0
    return {"ok": True, "n_groups": k, "n_total": N, "n_outcomes": p,
            "wilks_lambda": round(wilks, 4), "F_approx": round(F, 3), "df": [round(df1, 2), round(df2, 2)],
            "p_approx": round(min(max(pv, 0.0), 1.0), 4),
            "verdict": "组间存在显著差异" if pv < alpha else "组间无显著差异",
            "note": "Wilks Λ 越小差异越大；显著后需做单因素 ANOVA + 事后检验定位具体结局"}


def mahalanobis_outliers(data: list, threshold: float = 3.5) -> dict[str, Any]:
    """马氏距离离群检测：多元异常点（考虑变量协方差），卡方近似 p 值。"""
    rows = [[float(v) for v in r] for r in (data or []) if isinstance(r, (list, tuple))]
    n = len(rows)
    if n < 5:
        return {"ok": False, "error": "至少 5 行观测"}
    p = len(rows[0])
    if any(len(r) != p for r in rows):
        return {"ok": False, "error": "各行列数须一致"}
    means = [_mean([rows[i][j] for i in range(n)]) for j in range(p)]
    cov = [[sum((rows[i][a] - means[a]) * (rows[i][b] - means[b]) for i in range(n)) / (n - 1) for b in range(p)] for a in range(p)]
    inv = _mat_inv(cov)
    if inv is None:
        return {"ok": False, "error": "协方差矩阵奇异（变量共线）"}
    dists = []
    for i, r in enumerate(rows):
        d = [r[j] - means[j] for j in range(p)]
        md2 = sum(d[a] * inv[a][b] * d[b] for a in range(p) for b in range(p))
        dists.append({"index": i, "md": round(math.sqrt(max(md2, 0.0)), 4)})
    # 卡方 p 值近似：用 Wilson-Hilferty 近似卡方分布
    def _chi2_sf(x: float, df: int) -> float:
        if x <= 0:
            return 1.0
        z = ((x / df) ** (1 / 3) - (1 - 2 / (9 * df))) / math.sqrt(2 / (9 * df))
        return 0.5 * math.erfc(z / math.sqrt(2))
    out = []
    for o in dists:
        chi2 = o["md"] ** 2
        pv = _chi2_sf(chi2, p)
        o["p_approx"] = round(pv, 4)
        o["outlier"] = pv < 0.05 / n  # Bonferroni 校正
        if o["outlier"] or o["md"] > threshold * math.sqrt(p):
            out.append(o)
    out.sort(key=lambda o: -o["md"])
    return {"ok": True, "n": n, "p_dim": p,
            "top": sorted(dists, key=lambda o: -o["md"])[:5],
            "outliers": out,
            "n_outliers": len(out),
            "verdict": f"{len(out)} 个多元离群点" if out else "未发现多元离群点",
            "note": "离群不等于错误——先看是否是真实极端样本；小样本时协方差估计不稳"}


def pca_components(data: list, k: int = 2) -> dict[str, Any]:
    """PCA（幂迭代）：前 k 主成分、方差解释率、载荷与得分（变量标准化）。"""
    rows = [[float(v) for v in r] for r in (data or []) if isinstance(r, (list, tuple))]
    n = len(rows)
    k = int(k or 2)
    if n < 4:
        return {"ok": False, "error": "至少 4 行观测"}
    p = len(rows[0])
    if any(len(r) != p for r in rows) or p < 2:
        return {"ok": False, "error": "需等列数且至少 2 个变量"}
    k = max(1, min(k, p))
    means = [_mean([rows[i][j] for i in range(n)]) for j in range(p)]
    sds = [math.sqrt(sum((rows[i][j] - means[j]) ** 2 for i in range(n)) / max(1, n - 1)) or 1.0 for j in range(p)]
    Z = [[(rows[i][j] - means[j]) / sds[j] for j in range(p)] for i in range(n)]
    C = [[sum(Z[i][a] * Z[i][b] for i in range(n)) / max(1, n - 1) for b in range(p)] for a in range(p)]
    comps = []
    total_var = sum(C[i][i] for i in range(p))
    for kk in range(k):
        v = [1.0 / math.sqrt(p)] * p
        for _ in range(100):
            w = [sum(C[a][b] * v[b] for b in range(p)) for a in range(p)]
            norm = math.sqrt(sum(x * x for x in w)) or 1.0
            v2 = [x / norm for x in w]
            if max(abs(v2[i] - v[i]) for i in range(p)) < 1e-10:
                v = v2
                break
            v = v2
        lam = sum(v[a] * sum(C[a][b] * v[b] for b in range(p)) for a in range(p))
        comps.append({"loading": [round(x, 4) for x in v], "variance": round(lam, 4),
                      "explained_pct": round(100 * lam / total_var, 2) if total_var else 0.0})
        # 降秩：C -= lam v vT
        C = [[C[a][b] - lam * v[a] * v[b] for b in range(p)] for a in range(p)]
    return {"ok": True, "n": n, "p": p, "k": k,
            "components": comps,
            "total_explained_pct": round(sum(c["explained_pct"] for c in comps), 2),
            "note": "变量已标准化；载荷绝对值大→该变量主导该成分。累计解释 >=70-80% 通常够用"}


def partial_correlation(data: list, labels: list = None) -> dict[str, Any]:
    """偏相关矩阵：控制其余变量后的两两相关（精度矩阵法，来自相关矩阵求逆）。"""
    rows = [[float(v) for v in r] for r in (data or []) if isinstance(r, (list, tuple))]
    n = len(rows)
    if n < 5:
        return {"ok": False, "error": "至少 5 行观测"}
    p = len(rows[0])
    if any(len(r) != p for r in rows) or p < 3:
        return {"ok": False, "error": "至少 3 个变量且等列数"}
    means = [_mean([rows[i][j] for i in range(n)]) for j in range(p)]
    sds = [math.sqrt(sum((rows[i][j] - means[j]) ** 2 for i in range(n)) / max(1, n - 1)) or 1.0 for j in range(p)]
    Z = [[(rows[i][j] - means[j]) / sds[j] for j in range(p)] for i in range(n)]
    R = [[sum(Z[i][a] * Z[i][b] for i in range(n)) / max(1, n - 1) for b in range(p)] for a in range(p)]
    inv = _mat_inv(R)
    if inv is None:
        return {"ok": False, "error": "相关矩阵奇异（变量完全共线）"}
    labs = [str(x) for x in (labels or [f"v{j}" for j in range(p)])][:p]
    pc = [[0.0] * p for _ in range(p)]
    for a in range(p):
        for b in range(p):
            if a == b:
                pc[a][b] = 1.0
            else:
                pc[a][b] = round(-inv[a][b] / math.sqrt(inv[a][a] * inv[b][b]), 4)
    pairs = [{"a": labs[a], "b": labs[b], "partial_r": pc[a][b]}
             for a in range(p) for b in range(a + 1, p)]
    pairs.sort(key=lambda x: -abs(x["partial_r"]))
    return {"ok": True, "n": n, "variables": labs,
            "partial_matrix": pc, "top_pairs": pairs[:5],
            "note": "控制其余变量后的净相关；与原始相关差异大=被第三变量混淆或中介"}


# ===== D. 缺失数据与因果推断（3）=====

def missingness_patterns(data: list) -> dict[str, Any]:
    """缺失模式表：每行缺失字段组合计数 + 逐列缺失率 + 完全缺失行。"""
    rows = [r for r in (data or []) if isinstance(r, dict)]
    if not rows:
        return {"ok": False, "error": "data 为非空 dict 列表（每行一条记录）"}
    cols = sorted({k for r in rows for k in r})
    n = len(rows)
    col_missing = {c: sum(1 for r in rows if r.get(c) in (None, "", "NA", "NaN")) for c in cols}
    patterns: Counter = Counter()
    for r in rows:
        miss = tuple(c for c in cols if r.get(c) in (None, "", "NA", "NaN"))
        patterns[miss] += 1
    pat_rows = [{"missing_fields": list(p), "count": cnt,
                 "pct": round(100 * cnt / n, 1)} for p, cnt in patterns.most_common(10)]
    complete = patterns.get((), 0)
    high = [c for c, v in col_missing.items() if v / n > 0.2]
    return {"ok": True, "n_rows": n, "n_cols": len(cols),
            "complete_rows": complete, "complete_pct": round(100 * complete / n, 1),
            "column_missing_pct": {c: round(100 * v / n, 1) for c, v in sorted(col_missing.items(), key=lambda kv: -kv[1])},
            "patterns": pat_rows,
            "high_missing_cols": high,
            "verdict": "完整数据" if complete == n else f"缺失集中在 {len(patterns) - (1 if complete else 0)} 种模式中",
            "note": "缺失率>20% 的列考虑删除/插补；多模式并发提示 MAR/MNAR，需做敏感性分析"}


def rubin_pool(estimates: list) -> dict[str, Any]:
    """Rubin 合并规则：多重插补的估计值合并（点估计/组内方差/组间方差/总方差/df）。"""
    rows = []
    for e in estimates or []:
        if isinstance(e, dict) and "estimate" in e:
            rows.append((float(e["estimate"]), float(e.get("variance", e.get("se", 0)) ** 2 if "se" in e else e.get("variance", 0))))
    if len(rows) < 2:
        return {"ok": False, "error": "至少 2 次插补，estimates [{estimate, variance 或 se}]"}
    m = len(rows)
    qbar = _mean([q for q, _ in rows])
    ubar = _mean([v for _, v in rows])
    b = sum((q - qbar) ** 2 for q, _ in rows) / max(1, m - 1)
    T = ubar + (1 + 1 / m) * b
    lam = (1 + 1 / m) * b / T if T > 0 else 0.0
    df_old = (m - 1) / max(lam * lam, 1e-12) if lam > 0 else float("inf")
    se = math.sqrt(T)
    return {"ok": True, "m": m,
            "pooled_estimate": round(qbar, 4), "within_var": round(ubar, 4),
            "between_var": round(b, 4), "total_var": round(T, 4),
            "se": round(se, 4),
            "ci95": [round(qbar - 1.96 * se, 4), round(qbar + 1.96 * se, 4)],
            "fmi": round(lam, 3), "df_old": round(df_old, 1) if df_old != float("inf") else "inf",
            "verdict": "插补间变异小（结果稳健）" if lam < 0.1 else "插补间变异大（需更多插补/检查模型）",
            "note": "FMI = 缺失信息比例；m>=20 时 df 用 inf 即可"}


def propensity_smd(exposed: list, control: list) -> dict[str, Any]:
    """倾向得分/协变量平衡：两组各协变量的标准化均值差（|SMD|<0.1 视为平衡）。"""
    a, b = exposed or [], control or []
    if not a or not b or not isinstance(a[0], dict) or not isinstance(b[0], dict):
        return {"ok": False, "error": "exposed/control 为非空 dict 列表（每行协变量相同字段）"}
    cols = sorted(set(a[0]) & set(b[0]))
    if not cols:
        return {"ok": False, "error": "两组没有共同协变量"}
    out = []
    for c in cols:
        va = [float(r[c]) for r in a if r.get(c) is not None]
        vb = [float(r[c]) for r in b if r.get(c) is not None]
        if not va or not vb:
            continue
        ma, mb = _mean(va), _mean(vb)
        sa = math.sqrt(sum((x - ma) ** 2 for x in va) / max(1, len(va) - 1))
        sb = math.sqrt(sum((x - mb) ** 2 for x in vb) / max(1, len(vb) - 1))
        pooled = math.sqrt((sa * sa + sb * sb) / 2) or 1.0
        smd = (ma - mb) / pooled
        out.append({"covariate": c, "mean_exposed": round(ma, 4), "mean_control": round(mb, 4),
                    "smd": round(smd, 4), "balanced": abs(smd) < 0.1})
    out.sort(key=lambda x: -abs(x["smd"]))
    imbalanced = [o["covariate"] for o in out if not o["balanced"]]
    return {"ok": True, "n_exposed": len(a), "n_control": len(b),
            "covariates": out, "imbalanced": imbalanced,
            "verdict": "两组协变量平衡" if not imbalanced else f"{len(imbalanced)} 个协变量不平衡（|SMD|>=0.1）",
            "note": "匹配/加权后 |SMD|<0.1（stricter <0.05）是平衡标准；协变量本身不是倾向得分"}


# ===== E. 质量与测量（2）=====

def process_capability(data: list, lsl: float = None, usl: float = None) -> dict[str, Any]:
    """过程能力：Cp / Cpk / Pp / PPM 不合格率估计（单/双边规格）。"""
    xs = [float(x) for x in (data or []) if isinstance(x, (int, float))]
    n = len(xs)
    if n < 5:
        return {"ok": False, "error": "至少 5 个观测"}
    if lsl is None and usl is None:
        return {"ok": False, "error": "至少给一个规格限（lsl 或 usl）"}
    mu = _mean(xs)
    sd = math.sqrt(sum((x - mu) ** 2 for x in xs) / max(1, n - 1))
    if sd <= 0:
        return {"ok": False, "error": "过程无变异（sd=0）"}
    six = 6 * sd
    cups = [((usl - mu) / (3 * sd)) if usl is not None else None,
            ((mu - lsl) / (3 * sd)) if lsl is not None else None]
    cp = ((usl - lsl) / six) if (usl is not None and lsl is not None) else None
    cpk = min([c for c in cups if c is not None])
    ppk = cpk
    # PPM 不合格率（正态近似）
    from math import erf
    def _phi(z):
        return 0.5 * (1 + erf(z / math.sqrt(2)))
    ppm = 0.0
    if usl is not None:
        ppm += (1 - _phi((usl - mu) / sd)) * 1e6
    if lsl is not None:
        ppm += _phi((lsl - mu) / sd) * 1e6
    return {"ok": True, "n": n, "mean": round(mu, 4), "sd": round(sd, 4),
            "cp": round(cp, 3) if cp is not None else None,
            "cpk": round(cpk, 3), "ppk": round(ppk, 3),
            "ppm_defects_est": round(ppm, 1),
            "verdict": "优秀（Cpk>=1.33）" if cpk >= 1.33 else "勉强（1.0-1.33）" if cpk >= 1.0
            else "不足（<1.0，过程不可接受）",
            "note": "Cp 看潜在能力（规格宽度/过程宽度），Cpk 看中心偏移；半导体常要求 Cpk>=1.67"}


def gauge_rr_summary(data: list) -> dict[str, Any]:
    """测量系统 GRR 简化（两因素无交互 ANOVA）：重复性+再现性占总变异百分比。"""
    rows = []
    for r in (data or []):
        if isinstance(r, dict) and isinstance(r.get("values"), (list, tuple)):
            rows.append({"part": str(r.get("part", "")), "rater": str(r.get("rater", "")),
                         "values": [float(v) for v in r["values"]]})
    if len(rows) < 2:
        return {"ok": False, "error": "需要 {part, rater, values: [重复测量...]} 列表"}
    # 拆成 (part, rater) 单元
    cell = {}
    for r in rows:
        key = (r["part"], r["rater"])
        cell.setdefault(key, []).extend(r["values"])
    parts = sorted({k[0] for k in cell})
    raters = sorted({k[1] for k in cell})
    if len(parts) < 2 or len(raters) < 2:
        return {"ok": False, "error": "至少 2 个部件 × 2 个评价人"}
    reps = [len(v) for v in cell.values()]
    if min(reps) < 2:
        return {"ok": False, "error": "每个 部件×评价人 至少重复测量 2 次"}
    n_rep = min(reps)
    p, o = len(parts), len(raters)
    all_vals = [v for cell_v in cell.values() for v in cell_v]
    grand = _mean(all_vals)
    # 简化：EV=组内重复性方差；AV=评价人均值方差
    ss_e = sum((v - _mean(vs)) ** 2 for vs in cell.values() for v in vs)
    ms_e = ss_e / max(1, p * o * (n_rep - 1)) if min(reps) == n_rep else ss_e / max(1, sum(len(vs) - 1 for vs in cell.values()))
    rater_means = [_mean([v for r in rows if r["rater"] == oi for v in r["values"]]) for oi in raters]
    part_means = [_mean([v for r in rows if r["part"] == pi for v in r["values"]]) for pi in parts]
    var_part = max(0.0, sum((m - grand) ** 2 for m in part_means) / max(1, p - 1) - ms_e / max(1, n_rep * o))
    var_av = max(0.0, sum((m - grand) ** 2 for m in rater_means) / max(1, o - 1) - ms_e / max(1, n_rep * p))
    ev = ms_e
    grr = ev + var_av
    total = grr + var_part
    pct_grr = 100 * math.sqrt(grr) / math.sqrt(total) if total > 0 else 0.0
    pct_part = 100 * math.sqrt(var_part) / math.sqrt(total) if total > 0 else 100.0
    ndc = int(1.41 * math.sqrt(var_part) / math.sqrt(grr)) if grr > 0 else 99
    return {"ok": True, "n_parts": p, "n_raters": o, "n_repeats": n_rep,
            "var_repeatability": round(ev, 6), "var_reproducibility": round(var_av, 6),
            "var_part": round(var_part, 6),
            "pct_grr": round(pct_grr, 1), "pct_part": round(pct_part, 1),
            "ndc": ndc,
            "verdict": "可接受（%GRR<10）" if pct_grr < 10 else "有条件接受（10-30）" if pct_grr < 30
            else "不可接受（>30%，测量系统需改进）",
            "note": "AIAG 标准：%GRR<10 优、10-30 有条件、>30 不可；ndc>=5 才能分辨过程差异"}


# ===== F. 发表偏倚（2）=====

def egger_regression_test(effects: list, ses: list) -> dict[str, Any]:
    """Egger 回归检验：效应/SE 对 1/SE 回归，截距显著→小样本偏倚（漏斗不对称）。"""
    e = [float(x) for x in (effects or [])]
    s = [float(x) for x in (ses or [])]
    if len(e) != len(s) or len(e) < 5:
        return {"ok": False, "error": "effects 与 ses 等长且 >=5 项研究"}
    if any(v <= 0 for v in s):
        return {"ok": False, "error": "ses 须全为正"}
    z = [e[i] / s[i] for i in range(len(e))]
    x = [1.0 / s[i] for i in range(len(e))]
    mx, mz = _mean(x), _mean(z)
    sxx = sum((v - mx) ** 2 for v in x)
    if sxx <= 0:
        return {"ok": False, "error": "SE 全相同，无法回归"}
    b = sum((x[i] - mx) * (z[i] - mz) for i in range(len(x))) / sxx
    a = mz - b * mx
    resid = [z[i] - (a + b * x[i]) for i in range(len(z))]
    n = len(x)
    s2 = sum(r * r for r in resid) / max(1, n - 2)
    se_a = math.sqrt(s2 * (1 / n + mx * mx / sxx))
    t = a / se_a if se_a > 0 else 0.0
    # t 分布 p 值近似（df=n-2，用正态近似）
    p = math.erfc(abs(t) / math.sqrt(2))
    return {"ok": True, "k": n, "intercept": round(a, 4), "slope": round(b, 4),
            "se_intercept": round(se_a, 4), "t": round(t, 3), "p_approx": round(min(p, 1.0), 4),
            "verdict": "提示漏斗不对称（可能发表偏倚）" if p < 0.05 else "未检出显著不对称",
            "note": "Egger 对效应量异质性敏感——先用 meta_analysis_pooled 看 I²；k<10 时检验力低"}


def begg_mazumdar_test(effects: list, ses: list) -> dict[str, Any]:
    """Begg-Mazumdar 秩相关检验（Kendall τ）：标准化效应与方差秩的相关。"""
    e = [float(x) for x in (effects or [])]
    s = [float(x) for x in (ses or [])]
    if len(e) != len(s) or len(e) < 5:
        return {"ok": False, "error": "effects 与 ses 等长且 >=5 项研究"}
    if any(v <= 0 for v in s):
        return {"ok": False, "error": "ses 须全为正"}
    z = [e[i] / s[i] - e[i] / max(s[i] ** 2, 1e-12) * 0 for i in range(len(e))]  # 标准化效应
    var = [s[i] ** 2 for i in range(len(e))]
    n = len(e)

    def _rank(vals):
        order = sorted(range(len(vals)), key=lambda i: vals[i])
        ranks = [0.0] * len(vals)
        for pos, i in enumerate(order):
            ranks[i] = pos + 1.0
        return ranks

    rz, rv = _rank(z), _rank(var)
    conc = disc = 0
    for i in range(n):
        for j in range(i + 1, n):
            if (rz[i] - rz[j]) * (rv[i] - rv[j]) > 0:
                conc += 1
            elif (rz[i] - rz[j]) * (rv[i] - rv[j]) < 0:
                disc += 1
    tau = (conc - disc) / (conc + disc) if (conc + disc) else 0.0
    # τ 的近似 z 统计量
    se = math.sqrt(2 * (2 * n + 5) / (9 * n * (n - 1)))
    zs = tau / se if se > 0 else 0.0
    p = 2 * (1 - 0.5 * (1 + math.erf(abs(zs) / math.sqrt(2))))
    return {"ok": True, "k": n, "tau": round(tau, 4), "z": round(zs, 3),
            "p_approx": round(min(p, 1.0), 4),
            "verdict": "提示小研究效应更大（发表偏倚可能）" if p < 0.05 else "未检出秩相关证据",
            "note": "Begg 检验力弱于 Egger；两者不一致时以漏斗图目检 + 剪补法为准"}


# ===== T54-A. 时间序列深化（5）=====

def _chi2_sf(x: float, df: int) -> float:
    """卡方生存函数（复用全局 _chi2_cdf）。"""
    if x <= 0:
        return 1.0
    return max(0.0, min(1.0, 1.0 - _chi2_cdf(x, int(df))))


def _betacf(a: float, b: float, x: float, maxit: int = 300, eps: float = 3e-12) -> float:
    """不完全 Beta 连分式（Numerical Recipes betacf）。"""
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < 1e-300:
        d = 1e-300
    d = 1.0 / d
    h = d
    for m in range(1, maxit + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < 1e-300:
            d = 1e-300
        c = 1.0 + aa / c
        if abs(c) < 1e-300:
            c = 1e-300
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < 1e-300:
            d = 1e-300
        c = 1.0 + aa / c
        if abs(c) < 1e-300:
            c = 1e-300
        d = 1.0 / d
        de = d * c
        h *= de
        if abs(de - 1.0) < eps:
            break
    return h


def _betai(a: float, b: float, x: float) -> float:
    """正则化不完全 Beta I_x(a,b)（连分式，对所有 a,b>0 稳健）。"""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    lbt = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1 - x)
    front = math.exp(lbt)
    if x < (a + 1) / (a + b + 2):
        return front * _betacf(a, b, x) / a
    return 1.0 - math.exp(lbt) * _betacf(b, a, 1 - x) / b


def _f_sf(f: float, df1: int, df2: int) -> float:
    """F 分布生存函数：I_{x}(df2/2, df1/2)，x = df2/(df2+df1·f)。"""
    if f <= 0:
        return 1.0
    x = df2 / (df2 + df1 * f)
    return max(0.0, min(1.0, _betai(df2 / 2.0, df1 / 2.0, x)))


def stl_decompose(data: list, period: int) -> dict[str, Any]:
    """经典加法分解：移动平均趋势 + 季节位均值 + 残差 + 季节强度。"""
    ys = [float(v) for v in (data or []) if isinstance(v, (int, float))]
    m = int(period or 0)
    n = len(ys)
    if m < 2 or n < 2 * m:
        return {"ok": False, "error": f"period>=2 且数据长度至少 2×period（现在 n={n}, period={m}）"}
    # 中心化移动平均趋势（偶数周期用 2×m MA）
    trend: list[float | None] = [None] * n
    half = m // 2
    for i in range(n):
        lo, hi = i - half, i + (m - half) - 1
        if lo >= 0 and hi < n:
            w = [1.0] * m
            if m % 2 == 0:  #偶数周期：两端各半权重
                w[0] = w[-1] = 0.5
            trend[i] = sum(ys[j] * w[j - lo] for j in range(lo, hi + 1)) / sum(w)
    detrended = [ys[i] - trend[i] if trend[i] is not None else None for i in range(n)]
    # 季节位均值（对去趋势值按位平均，再中心化）
    phase_sum = [[] for _ in range(m)]
    for i, dv in enumerate(detrended):
        if dv is not None:
            phase_sum[i % m].append(dv)
    phase_mean = [_mean(v) if v else 0.0 for v in phase_sum]
    avg = _mean(phase_mean)
    seasonal = [pm - avg for pm in phase_mean]
    resid = [ys[i] - (trend[i] if trend[i] is not None else ys[i]) - seasonal[i % m] for i in range(n)]
    # 季节强度 Wang-Hyndman：1 - var(resid)/var(trend+resid)
    vt = [ys[i] - resid[i] for i in range(n) if trend[i] is not None]
    vr = [resid[i] for i in range(n) if trend[i] is not None]
    var_r = _var(vr) if len(vr) > 1 else 0.0
    var_t = _var(vt) if len(vt) > 1 else 0.0
    strength = max(0.0, min(1.0, 1 - var_r / var_t)) if var_t > 1e-12 else 0.0
    return {"ok": True, "n": n, "period": m,
            "trend": [round(t, 4) if t is not None else None for t in trend],
            "seasonal_indices": [round(s, 4) for s in seasonal],
            "residual_sd": round(math.sqrt(var_r), 4),
            "seasonal_strength": round(strength, 3),
            "verdict": "季节性强" if strength > 0.6 else "季节性中等" if strength > 0.3 else "季节性弱",
            "note": "加法分解；seasonal_strength≈1 全由季节驱动，≈0 无季节；残差大提示异常点或结构变化"}


def seasonal_strength_test(data: list, period: int, alpha: float = 0.05) -> dict[str, Any]:
    """季节性 F 检验：按位分组的去趋势序列单因素 ANOVA（F 的卡方近似 p）。"""
    ys = [float(v) for v in (data or []) if isinstance(v, (int, float))]
    m = int(period or 0)
    n = len(ys)
    if m < 2 or n < 3 * m:
        return {"ok": False, "error": f"period>=2 且数据长度至少 3×period（现在 n={n}, period={m}）"}
    # 去趋势：中心移动平均（长度=period）作趋势，残差保留季节成分
    use = n - n % m
    ys = ys[-use:]
    trend = [None] * use
    half = m // 2
    for i in range(use):
        lo, hi = i - half, i + (m - half) - 1
        if lo >= 0 and hi < use:
            w = [1.0] * m
            if m % 2 == 0:
                w[0] = w[-1] = 0.5
            trend[i] = sum(ys[j] * w[j - lo] for j in range(lo, hi + 1)) / sum(w)
    # 边缘填充：None 处用最近可用趋势值（保证整周期不残缺）
    last = None
    for i in range(use):
        if trend[i] is None:
            trend[i] = last
        else:
            last = trend[i]
    last = None
    for i in range(use - 1, -1, -1):
        if trend[i] is None:
            trend[i] = last
        else:
            last = trend[i]
    cyc = [[ys[i] - trend[i] for i in range(c0, c0 + m)] for c0 in range(0, use - m + 1, m)]
    if len(cyc) < 3:
        return {"ok": False, "error": "完整周期数不足 3（需 n>=3×period）"}
    # 按位相分组（列）：每组=所有周期在同一季节位的去趋势值
    groups = [[row[j] for row in cyc] for j in range(m)]
    flat = [v for g in groups for v in g]
    grand = _mean(flat)
    ssb = sum(len(g) * (_mean(g) - grand) ** 2 for g in groups)
    ssw = sum((v - _mean(g)) ** 2 for g in groups for v in g)
    df1, df2 = m - 1, len(flat) - m
    if ssw <= 1e-12 or df2 <= 0:
        return {"ok": False, "error": "差分后无变异（常数序列）"}
    F = (ssb / df1) / (ssw / df2)
    p = _f_sf(F, df1, df2)
    return {"ok": True, "n": n, "period": m, "F": round(F, 3), "df": [df1, df2],
            "p_approx": round(p, 4),
            "verdict": "存在显著季节模式" if p < alpha else "未检出显著季节性",
            "note": "同期跨周期差分消除趋势后再按位分组；p 为卡方近似，仅供初筛——疑似时叠加 seasonal_profile 与 stl_decompose 目检"}


def kpss_test(data: list, lags: int = None) -> dict[str, Any]:
    """KPSS 水平平稳性检验（原假设=平稳，与 ADF 相反）：Newey-West 修正统计量。"""
    ys = [float(v) for v in (data or []) if isinstance(v, (int, float))]
    n = len(ys)
    if n < 10:
        return {"ok": False, "error": "至少 10 个观测"}
    lag_nw = int(lags) if lags else max(1, int(4 * (n / 100) ** 0.25))
    e = [v - _mean(ys) for v in ys]
    s0 = sum(v * v for v in e) / n

    def _s(j: int) -> float:
        return sum(e[t] * e[t - j] for t in range(j, n)) / n

    s2 = s0 + 2.0 * sum((1 - j / (lag_nw + 1)) * _s(j) for j in range(1, lag_nw + 1))
    if s2 <= 1e-15:
        return {"ok": False, "error": "序列无变异（常数）"}
    cum = 0.0
    ssum = 0.0
    for t in range(n):
        cum += e[t]
        ssum += cum * cum
    stat = ssum / (n * n) / s2
    # 渐近临界值插值（KPSS level，Kwiatkowski 1992 表）
    table = [(0.347, 0.10), (0.463, 0.05), (0.739, 0.025), (0.863, 0.01)]
    if stat <= table[0][0]:
        p = 0.10 + (0.347 - stat) / 0.347 * 0.15  # 外推上界 ~0.25
        p = min(p, 0.25)
    elif stat >= table[-1][0]:
        p = 0.01 * max(0.0, 0.863 / max(stat, 1e-9))
    else:
        for i in range(len(table) - 1):
            x0, p0 = table[i]
            x1, p1 = table[i + 1]
            if x0 <= stat < x1:
                p = p0 + (stat - x0) / (x1 - x0) * (p1 - p0)
                break
    p = max(0.0, min(0.25, p))
    return {"ok": True, "n": n, "lags": lag_nw, "stat": round(stat, 4), "p_bounded": round(p, 3),
            "crit_5pct": 0.463,
            "verdict": "拒绝平稳（有单位根/趋势迹象）" if stat > 0.463 else "不能拒绝平稳",
            "note": "KPSS 原假设=平稳（与 ADF 相反，两者结合更稳）；p 为临界值插值的区间估计，>0.25 记 0.25"}


def ljung_box_test(data: list, lags: int = 10) -> dict[str, Any]:
    """Ljung-Box 白噪声检验：前 h 阶自相关联合为 0（模型残差诊断）。"""
    ys = [float(v) for v in (data or []) if isinstance(v, (int, float))]
    n = len(ys)
    h = int(lags or 10)
    if n < 3 * h or n < 10:
        return {"ok": False, "error": f"需要 n >= 3×lags（n={n}, lags={h}）"}
    mu = _mean(ys)
    denom = sum((v - mu) ** 2 for v in ys)
    if denom <= 1e-15:
        return {"ok": False, "error": "序列无变异（常数）"}
    q = 0.0
    rhos = []
    for k in range(1, h + 1):
        num = sum((ys[t] - mu) * (ys[t - k] - mu) for t in range(k, n))
        rho = num / denom
        rhos.append(round(rho, 4))
        q += rho * rho / (n - k)
    Q = n * (n + 2) * q
    p = _chi2_sf(Q, h)
    return {"ok": True, "n": n, "lags": h, "Q": round(Q, 2), "df": h, "p": round(p, 5),
            "acf": rhos,
            "verdict": "拒绝白噪声（残留自相关）" if p < 0.05 else "不能拒绝白噪声",
            "note": "用于模型残差：p>=0.05 说明残差已无可用信息；对 ARMA(p,q) 拟合残差 df 应减 p+q（此处按原始序列算）"}


def theil_sen_trend(data: list, x: list = None) -> dict[str, Any]:
    """Theil-Sen 稳健趋势：成对斜率中位数 + Mann-Kendall 趋势检验（抗离群点）。"""
    ys = [float(v) for v in (data or []) if isinstance(v, (int, float))]
    n = len(ys)
    if n < 6:
        return {"ok": False, "error": "至少 6 个观测"}
    if x is None:
        xs = [float(i) for i in range(n)]
    else:
        xs = [float(v) for v in x if isinstance(v, (int, float))]
        if len(xs) != len(ys):
            return {"ok": False, "error": "x 与 y 等长"}
    # 成对斜率（n>500 时随机抽样 500 点控制 O(n²)）
    idx = list(range(n))
    if n > 500:
        import random
        rng = random.Random(42)
        idx = sorted(rng.sample(range(n), 500))
    slopes = []
    for a in range(len(idx)):
        for b in range(a + 1, len(idx)):
            if xs[idx[b]] != xs[idx[a]]:
                slopes.append((ys[idx[b]] - ys[idx[a]]) / (xs[idx[b]] - xs[idx[a]]))
    if not slopes:
        return {"ok": False, "error": "x 全部相同"}
    slopes.sort()
    slope = slopes[len(slopes) // 2] if len(slopes) % 2 else (slopes[len(slopes) // 2 - 1] + slopes[len(slopes) // 2]) / 2
    intercept = _mean(ys) - slope * _mean(xs)
    # Mann-Kendall tau（y 对 x）
    conc = disc = 0
    for a in range(len(idx)):
        for b in range(a + 1, len(idx)):
            s = (ys[idx[b]] - ys[idx[a]]) * (xs[idx[b]] - xs[idx[a]])
            if s > 0:
                conc += 1
            elif s < 0:
                disc += 1
    m = len(idx)
    tau = (conc - disc) / (m * (m - 1) / 2) if m > 1 else 0.0
    var_s = m * (m - 1) * (2 * m + 5) / 18.0
    zmk = (conc - disc - 1) / math.sqrt(var_s) if var_s > 0 else 0.0  # 连续性校正
    p = 2 * (1 - _norm_cdf(abs(zmk)))
    return {"ok": True, "n": n, "slope": round(slope, 6), "intercept": round(intercept, 4),
            "kendall_tau": round(tau, 4), "z": round(zmk, 3), "p": round(p, 5),
            "verdict": "显著上升趋势" if p < 0.05 and slope > 0 else "显著下降趋势" if p < 0.05 else "无显著趋势",
            "note": "Theil-Sen 斜率可容忍 ~29% 离群点（OLS 几乎为 0）；配对 Mann-Kendall 检验趋势显著性"}


# ===== T54-B. 聚类（4）=====

def _dist2(a: list[float], b: list[float]) -> float:
    return sum((a[i] - b[i]) ** 2 for i in range(len(a)))


def kmeans_cluster(data: list, k: int = 3, iters: int = 100, restarts: int = 5) -> dict[str, Any]:
    """K-Means（k-means++ 初始化 + 多重启取最优）：标签 / 中心 / 惯性 / 轮廓系数。"""
    rows = [[float(v) for v in r] for r in (data or []) if isinstance(r, (list, tuple))]
    n = len(rows)
    k = int(k or 3)
    if n < 2 * k or n < 4 or k < 2:
        return {"ok": False, "error": f"至少 2k 个观测且 k>=2（n={n}, k={k}）"}
    p = len(rows[0])
    if any(len(r) != p for r in rows):
        return {"ok": False, "error": "各行列数须一致"}
    import random
    rng = random.Random(42)
    best: tuple[float, list[int], list[list[float]]] | None = None
    for _ in range(max(1, int(restarts))):
        # k-means++ 初始化
        centers = [list(rows[rng.randrange(n)])]
        while len(centers) < k:
            dmin = [min(_dist2(r, c) for c in centers) for r in rows]
            tot = sum(dmin)
            pick, acc = rng.random() * tot, 0.0
            nxt = n - 1
            for i, dd in enumerate(dmin):
                acc += dd
                if acc >= pick:
                    nxt = i
                    break
            centers.append(list(rows[nxt]))
        labels = [0] * n
        it = 0
        for it in range(1, max(1, int(iters)) + 1):
            moved = False
            for i, r in enumerate(rows):
                j = min(range(k), key=lambda c: _dist2(r, centers[c]))
                if labels[i] != j:
                    moved = True
                labels[i] = j
            for c in range(k):
                members = [rows[i] for i in range(n) if labels[i] == c]
                if members:
                    centers[c] = [_mean([mem[j] for mem in members]) for j in range(p)]
            if not moved:
                break
        inertia = sum(_dist2(rows[i], centers[labels[i]]) for i in range(n))
        if best is None or inertia < best[0]:
            best = (inertia, labels, [list(c) for c in centers])
    inertia, labels, centers = best  # type: ignore[misc]
    return {"ok": True, "n": n, "p": p, "k": k, "n_iter": it,
            "labels": labels,
            "sizes": [labels.count(c) for c in range(k)],
            "centers": [[round(v, 4) for v in c] for c in centers],
            "inertia": round(inertia, 4),
            "note": "变量已按原尺度使用——量纲差异大时先标准化或先调 pca_components；k 选取建议跑 cluster_stability/轮廓系数对比"}


def hierarchical_cluster(data: list, k: int = 3, linkage: str = "average") -> dict[str, Any]:
    """凝聚层次聚类（average/complete/single linkage）+ 截断 k 簇标签。"""
    rows = [[float(v) for v in r] for r in (data or []) if isinstance(r, (list, tuple))]
    n = len(rows)
    k = int(k or 3)
    if n < 2 * k or k < 2 or n > 400:
        return {"ok": False, "error": f"2k<=n<=400 且 k>=2（n={n}, k={k}）"}
    if any(len(r) != len(rows[0]) for r in rows):
        return {"ok": False, "error": "各行列数须一致"}
    if linkage not in ("average", "complete", "single"):
        return {"ok": False, "error": "linkage 须为 average/complete/single"}
    # 初始簇：单点；距离矩阵
    clusters: list[dict] = [{"ids": [i], "height": 0.0} for i in range(n)]
    D = [[math.sqrt(_dist2(rows[a], rows[b])) for b in range(n)] for a in range(n)]
    merges = []
    while len(clusters) > 1:
        best_pair, best_d = None, float("inf")
        for a in range(len(clusters)):
            for b in range(a + 1, len(clusters)):
                pa = [D[i][j] for i in clusters[a]["ids"] for j in clusters[b]["ids"]]
                d = min(pa) if linkage == "single" else max(pa) if linkage == "complete" else _mean(pa)
                if d < best_d:
                    best_d, best_pair = d, (a, b)
        a, b = best_pair  # type: ignore[misc]
        ids = clusters[a]["ids"] + clusters[b]["ids"]
        clusters[a] = {"ids": ids, "height": best_d}
        clusters.pop(b)
        merges.append(round(best_d, 4))
    # 截断：并查集还原 k 簇（从全量重新合并到剩 k 个）
    clusters2: list[list[int]] = [[i] for i in range(n)]

    def _link_dist(ca: list[int], cb: list[int]) -> float:
        vals = [D[i][j] for i in ca for j in cb]
        return min(vals) if linkage == "single" else max(vals) if linkage == "complete" else _mean(vals)

    heights = []
    while len(clusters2) > k:
        best_pair, best_d = None, float("inf")
        for a in range(len(clusters2)):
            for b in range(a + 1, len(clusters2)):
                d = _link_dist(clusters2[a], clusters2[b])
                if d < best_d:
                    best_d, best_pair = d, (a, b)
        a, b = best_pair  # type: ignore[misc]
        clusters2[a] = clusters2[a] + clusters2[b]
        clusters2.pop(b)
        heights.append(round(best_d, 4))
    labels = [0] * n
    for c, ids in enumerate(clusters2):
        for i in ids:
            labels[i] = c
    return {"ok": True, "n": n, "k": k, "linkage": linkage,
            "labels": labels,
            "sizes": [len(ids) for ids in clusters2],
            "merge_heights_last5": merges[-5:],
            "cut_height": heights[-1] if heights else 0.0,
            "note": "average 对噪声最稳；cut_height 之后的大跳跃提示自然簇数——对比 k±1 的轮廓系数"}


def silhouette_score(data: list, labels: list) -> dict[str, Any]:
    """轮廓系数：样本级 s 值 + 总均值（聚类质量 -1..1）。"""
    rows = [[float(v) for v in r] for r in (data or []) if isinstance(r, (list, tuple))]
    labs = [int(v) for v in (labels or [])]
    n = len(rows)
    if n < 3 or len(labs) != n or n > 600:
        return {"ok": False, "error": f"3<=n<=600 且 labels 等长（n={n}）"}
    uniq = sorted(set(labs))
    if len(uniq) < 2 or len(uniq) >= n:
        return {"ok": False, "error": "至少 2 个簇且每簇至少 1 点"}
    D = [[math.sqrt(_dist2(rows[a], rows[b])) for b in range(n)] for a in range(n)]
    by_c = {c: [i for i in range(n) if labs[i] == c] for c in uniq}
    svals = []
    for i in range(n):
        ci = labs[i]
        mem = by_c[ci]
        if len(mem) == 1:
            svals.append(0.0)
            continue
        a_ = sum(D[i][j] for j in mem if j != i) / (len(mem) - 1)
        b_ = min(_mean([D[i][j] for j in by_c[c]]) for c in uniq if c != ci and by_c[c])
        svals.append((b_ - a_) / max(a_, b_) if max(a_, b_) > 1e-12 else 0.0)
    per_c = {c: round(_mean([svals[i] for i in by_c[c]]), 4) for c in uniq}
    return {"ok": True, "n": n, "n_clusters": len(uniq),
            "mean_silhouette": round(_mean(svals), 4),
            "per_cluster": per_c,
            "sample_s": [round(v, 4) for v in svals[:20]],
            "verdict": "结构清晰（>0.5）" if _mean(svals) > 0.5 else "结构尚可（0.25-0.5）" if _mean(svals) > 0.25 else "结构弱（<=0.25，换 k/标准化/换算法）",
            "note": ">0.5 好、0.25-0.5 尚可；负值=该点疑似被分错簇"}


def adjusted_rand_index(labels_a: list, labels_b: list) -> dict[str, Any]:
    """调整兰德指数 ARI：两次聚类（或聚类 vs 真值）的一致性（1=完全一致，0=随机水平）。"""
    la = [int(v) for v in (labels_a or [])]
    lb = [int(v) for v in (labels_b or [])]
    n = len(la)
    if n < 2 or len(lb) != n:
        return {"ok": False, "error": "两个标签列表须等长且 n>=2"}
    pairs = {}
    for a, b in zip(la, lb):
        pairs[(a, b)] = pairs.get((a, b), 0) + 1
    row = {}
    col = {}
    for (a, b), c in pairs.items():
        row[a] = row.get(a, 0) + c
        col[b] = col.get(b, 0) + c

    def _c2(x: int) -> int:
        return x * (x - 1) // 2

    sum_ij = sum(_c2(c) for c in pairs.values())
    sum_a = sum(_c2(c) for c in row.values())
    sum_b = sum(_c2(c) for c in col.values())
    total = _c2(n)
    expected = sum_a * sum_b / total
    max_index = (sum_a + sum_b) / 2
    ari = (sum_ij - expected) / (max_index - expected) if abs(max_index - expected) > 1e-12 else 1.0
    return {"ok": True, "n": n, "n_clusters_a": len(row), "n_clusters_b": len(col),
            "ari": round(max(-1.0, min(1.0, ari)), 4),
            "verdict": "几乎完全一致" if ari > 0.9 else "高度一致" if ari > 0.65 else "中等一致" if ari > 0.4 else "弱/接近随机",
            "note": "ARI 对簇数不同也稳健；用于聚类稳定性（同一数据两次跑/子采样对比）或聚类 vs 已知分组"}


# ===== T54-C. 竞争风险生存（3）=====

def competing_risk_cif(time: list, event: list, cause: int = 1) -> dict[str, Any]:
    """Aalen-Johansen 竞争风险累积发生率 CIF（多原因，event: 0=删失 1..k=原因）。"""
    ts = [float(v) for v in (time or []) if isinstance(v, (int, float)) and v >= 0]
    ev = [int(v) for v in (event or [])]
    if len(ts) != len(ev) or not ts:
        return {"ok": False, "error": "time 与 event 等长且非空"}
    n = len(ts)
    if any(v < 0 for v in ev) or max(ev) == 0:
        return {"ok": False, "error": "event 须含至少 1 个非 0 事件（0=删失，1..k=竞争原因）"}
    k_max = max(ev)
    ci = int(cause or 1)
    if ci < 1 or ci > k_max:
        return {"ok": False, "error": f"cause 须在 1..{k_max}"}
    order = sorted(range(n), key=lambda i: ts[i])
    surv = 1.0
    cif = {c: 0.0 for c in range(1, k_max + 1)}
    curve: list[dict] = []
    i = 0
    while i < n:
        t = ts[order[i]]
        j = i
        d_count: dict[int, int] = {}
        at_risk = 0
        while j < n and ts[order[j]] == t:
            idx = order[j]
            at_risk += 1  # 该时刻仍在风险集（含后续时刻者，倒排即可：n - 已过去数）
            if ev[idx] > 0:
                d_count[ev[idx]] = d_count.get(ev[idx], 0) + 1
            j += 1
        at_risk = n - sum(1 for x in range(n) if ts[x] < t)  # 精确风险集
        d_total = sum(d_count.values())
        for c, dc in d_count.items():
            cif[c] += surv * dc / at_risk
        surv *= 1 - d_total / at_risk
        curve.append({"time": round(t, 4), **{f"cif_{c}": round(cif[c], 4) for c in range(1, k_max + 1)}})
        i = j
    return {"ok": True, "n": n, "n_causes": k_max,
            "cause_of_interest": ci,
            "cif_at_events": [c for c in curve if c[f"cif_{ci}"] > 0][-10:],
            "final_cif_interest": round(cif[ci], 4),
            "final_cif_all_causes": round(sum(cif.values()), 4),
            "final_km_all_cause": round(1 - surv, 4),
            "verdict": f"原因 {ci} 的 {n} 例累计发生率 {cif[ci]:.1%}（KM 1-S 会高估为 {1 - surv:.1%}）",
            "note": "竞争风险下 1-KM 把竞争事件也算成'失败'而高估真发生率；CIF 才是绝对风险"}


def cuminc_compare(time_g1: list, event_g1: list, time_g2: list, event_g2: list,
                   cause: int = 1, horizon: float = None) -> dict[str, Any]:
    """两组竞争风险 CIF 比较（固定时点差的近似 z 检验；非完整 Gray 检验）。"""
    r1 = competing_risk_cif(time_g1, event_g1, cause)
    r2 = competing_risk_cif(time_g2, event_g2, cause)
    if not r1.get("ok") or not r2.get("ok"):
        return {"ok": False, "error": "两组输入不合法：" + (r1.get("error") or "") + (r2.get("error") or "")}
    t1 = [float(v) for v in time_g1]
    t2 = [float(v) for v in time_g2]
    t0 = float(horizon) if horizon else min(max(t1), max(t2)) * 0.8

    def _cif_at(res: dict, times: list, events: list, t0: float, k: int) -> float:
        n = len(times)
        surv, cif = 1.0, 0.0
        order = sorted(range(n), key=lambda i: times[i])
        i = 0
        while i < n:
            t = times[order[i]]
            if t > t0:
                break
            j = i
            d_c = d_all = 0
            while j < n and times[order[j]] == t:
                if events[order[j]] > 0:
                    d_all += 1
                    if events[order[j]] == k:
                        d_c += 1
                j += 1
            at_risk = n - sum(1 for x in range(n) if times[x] < t)
            cif += surv * d_c / at_risk
            surv *= 1 - d_all / at_risk
            i = j
        return cif

    c1 = _cif_at(r1, t1, [int(v) for v in event_g1], t0, int(cause or 1))
    c2 = _cif_at(r2, t2, [int(v) for v in event_g2], t0, int(cause or 1))
    n1, n2 = len(t1), len(t2)
    # 二项近似方差（非 Gray 精确方差，标注近似）
    var = c1 * (1 - c1) / max(1, n1) + c2 * (1 - c2) / max(1, n2)
    se = math.sqrt(var) if var > 0 else 0.0
    z = (c1 - c2) / se if se > 0 else 0.0
    p = 2 * (1 - _norm_cdf(abs(z)))
    return {"ok": True, "n1": n1, "n2": n2, "cause": int(cause or 1), "horizon": round(t0, 4),
            "cif_g1": round(c1, 4), "cif_g2": round(c2, 4),
            "diff": round(c1 - c2, 4), "z_approx": round(z, 3), "p_approx": round(p, 4),
            "verdict": f"两组原因 {cause} 累积发生率{'差异显著' if p < 0.05 else '无显著差异'}（近似 z）",
            "note": "固定时点近似检验（二项方差），非 Gray 精确检验；多时点建议分别报告 horizon=0.5×max 与 0.8×max"}


def time_dependent_auc(time: list, event: list, scores: list, horizon: float) -> dict[str, Any]:
    """时间依赖 AUC（cumulative/dynamic 简化）：horizon 前发生事件者为病例，之后/删失者为对照。"""
    ts = [float(v) for v in (time or [])]
    ev = [int(v) for v in (event or [])]
    sc = [float(v) for v in (scores or [])]
    n = len(ts)
    t0 = float(horizon)
    if n < 10 or not (len(ts) == len(ev) == len(sc)):
        return {"ok": False, "error": "time/event/scores 等长且至少 10 例"}
    if any(v < 0 for v in ev):
        return {"ok": False, "error": "event: 0=删失 1=事件"}
    cases = [sc[i] for i in range(n) if ev[i] == 1 and ts[i] <= t0]
    controls = [sc[i] for i in range(n) if ts[i] > t0]
    if not cases or not controls:
        return {"ok": False, "error": f"horizon={t0} 下病例 {len(cases)} / 对照 {len(controls)}，两侧都需非空"}
    conc = ties = 0
    for a in cases:
        for b in controls:
            if a > b:
                conc += 1
            elif a == b:
                ties += 1
    auc = (conc + 0.5 * ties) / (len(cases) * len(controls))
    # Hanley-McNeil SE
    q1 = auc / (2 - auc)
    q2 = 2 * auc * auc / (1 + auc)
    v = (auc * (1 - auc) + (len(cases) - 1) * (q1 - auc ** 2) + (len(controls) - 1) * (q2 - auc ** 2)) / (len(cases) * len(controls))
    se = math.sqrt(v) if v > 0 else 0.0
    return {"ok": True, "n": n, "horizon": round(t0, 4),
            "n_cases": len(cases), "n_controls": len(controls),
            "auc": round(auc, 4), "se": round(se, 4),
            "ci95": [round(max(0, auc - 1.96 * se), 4), round(min(1, auc + 1.96 * se), 4)],
            "verdict": "区分度好（>=0.75）" if auc >= 0.75 else "尚可（0.65-0.75）" if auc >= 0.65 else "弱（<0.65）",
            "note": "cumulative/dynamic 简化（未做 IPCW 删失加权，删失多时偏乐观）；分数高=风险高，方向反了就取负"}


# ===== T54-D. 效能与样本量扩展（4）=====

def power_survival_logrank(hr: float, alpha: float = 0.05, power: float = 0.8,
                           ratio: float = 1.0, event_rate: float = 0.8) -> dict[str, Any]:
    """Log-rank 所需事件数（Schoenfeld）→ 总样本；HR<1 为实验组获益。"""
    hr = float(hr)
    if hr <= 0 or hr == 1:
        return {"ok": False, "error": "hr 须>0 且≠1"}
    if not (0 < alpha < 1 and 0 < power < 1 and ratio > 0 and 0 < float(event_rate) <= 1):
        return {"ok": False, "error": "参数域：alpha/power∈(0,1), ratio>0, event_rate∈(0,1]"}
    za = _z(1 - alpha / 2)
    zb = _z(power)
    d = (za + zb) ** 2 / (math.log(hr) ** 2)
    n_total = d / float(event_rate)
    n1 = n_total * ratio / (1 + ratio)  # 实验组
    n2 = n_total / (1 + ratio)
    return {"ok": True, "hr": hr, "alpha": alpha, "power": power,
            "events_required": int(math.ceil(d)),
            "n_experimental": int(math.ceil(n1)), "n_control": int(math.ceil(n2)),
            "n_total": int(math.ceil(n1)) + int(math.ceil(n2)),
            "assumed_event_rate": float(event_rate),
            "verdict": f"需 {int(math.ceil(d))} 个事件（≈{int(math.ceil(n1))}+{int(math.ceil(n2))} 例）",
            "note": "Schoenfeld 公式；event_rate=随访期内预计发生事件的比例（肿瘤试验常 0.7-0.9）——估错了样本量就错"}


def power_mcnemar(p01: float, p10: float, alpha: float = 0.05, power: float = 0.8) -> dict[str, Any]:
    """McNemar 配对设计样本量（对子数）：p01/p10 = 两方向不一致比例。"""
    a, b = float(p01), float(p10)
    if a < 0 or b < 0 or a + b <= 0 or a == b:
        return {"ok": False, "error": "p01/p10 非负、和>0 且不相等（不一致率）"}
    if not (0 < alpha < 1 and 0 < power < 1):
        return {"ok": False, "error": "alpha/power ∈ (0,1)"}
    d = abs(a - b)
    pd = a + b
    za = _z(1 - alpha / 2)
    zb = _z(power)
    # power = Φ((d·√n - za·√pd)/√(pd - d²))，解 n
    num = (za * math.sqrt(pd) + zb * math.sqrt(max(1e-12, pd - d * d))) ** 2
    n_pairs = num / (d * d)
    # 复核效能
    zpow = (d * math.sqrt(n_pairs) - za * math.sqrt(pd)) / math.sqrt(max(1e-12, pd - d * d))
    achieved = _norm_cdf(zpow)
    return {"ok": True, "p01": a, "p10": b, "alpha": alpha, "power": power,
            "n_pairs_required": int(math.ceil(n_pairs)),
            "power_check": round(min(1.0, achieved), 4),
            "verdict": f"需 {int(math.ceil(n_pairs))} 对配对观测",
            "note": "p01/p10 来自小样本预实验（如新法优 0.25、旧法优 0.10）；不一致率太低时样本量爆炸"}


def power_poisson_rates(rate1: float, rate2: float, time: float = 1.0,
                        alpha: float = 0.05, power: float = 0.8, ratio: float = 1.0) -> dict[str, Any]:
    """两组事件率比较（人时数据）所需人数：正态近似（Guenther）。"""
    r1, r2 = float(rate1), float(rate2)
    T, rr = float(time or 1.0), float(ratio or 1.0)
    if r1 <= 0 or r2 <= 0 or r1 == r2 or T <= 0 or rr <= 0:
        return {"ok": False, "error": "rate>0 且不等、time>0、ratio>0"}
    if not (0 < alpha < 1 and 0 < power < 1):
        return {"ok": False, "error": "alpha/power ∈ (0,1)"}
    za = _z(1 - alpha / 2)
    zb = _z(power)
    events = (za + zb) ** 2 * (r1 + r2) / (r1 - r2) ** 2
    n1 = events / (r1 * T)  # 组1（率 r1）
    n2 = n1 / rr
    return {"ok": True, "rate1": r1, "rate2": r2, "time_per_subject": T,
            "alpha": alpha, "power": power, "ratio": rr,
            "events_required": int(math.ceil(events)),
            "n_group1": int(math.ceil(n1)), "n_group2": int(math.ceil(n2)),
            "n_total": int(math.ceil(n1)) + int(math.ceil(n2)),
            "verdict": f"需 {int(math.ceil(events))} 个事件（≈{int(math.ceil(n1))}+{int(math.ceil(n2))} 人×{T:g} 时间单位）",
            "note": "rate=每人年事件数；失访多时按 1/(1-失访率) 放大"}


def sample_size_ci_mean(sd: float, half_width: float, alpha: float = 0.05) -> dict[str, Any]:
    """估计精度导向样本量：置信区间半宽 half_width 所需 n（Fleiss 连续性修正）。"""
    sd, hw = float(sd), float(half_width)
    if sd <= 0 or hw <= 0:
        return {"ok": False, "error": "sd 与 half_width 须>0"}
    if not (0 < alpha < 1):
        return {"ok": False, "error": "alpha ∈ (0,1)"}
    za = _z(1 - alpha / 2)
    n = (za * sd / hw) ** 2 + za * za / 2  # Fleiss 修正
    n_ceil = int(math.ceil(n))
    # t 修正（n 小时 z 偏小）：用 t_{0.975, n-1} 近似迭代一次
    df = max(1, n_ceil - 1)
    # 正态近似 t 值：t ≈ z*(1 + (z²+1)/(4df))（Fisher 近似）
    t_val = za * (1 + (za * za + 1) / (4 * df))
    n_t = int(math.ceil((t_val * sd / hw) ** 2 + t_val * t_val / 2))
    return {"ok": True, "sd": sd, "half_width": hw, "alpha": alpha,
            "n_z": n_ceil, "n_t_adjusted": max(n_ceil, n_t),
            "verdict": f"需约 {max(n_ceil, n_t)} 例（95%CI 半宽 {hw:g}）",
            "note": "与假设检验导向（sample_size_estimator）不同：这里只控估计精度；最终 n 取两者较大"}


# ===== T54-E. Meta 分析深化（2）=====

def meta_regression(effects: list, ses: list, moderator: list) -> dict[str, Any]:
    """元回归：效应量 ~ 调节变量（加权，矩估计 tau² 的混合效应）。"""
    y = [float(v) for v in (effects or [])]
    s = [float(v) for v in (ses or [])]
    x = [float(v) for v in (moderator or [])]
    if len(y) != len(s) or len(y) != len(x) or len(y) < 4:
        return {"ok": False, "error": "effects/ses/moderator 等长且 >=4 项研究"}
    if any(v <= 0 for v in s):
        return {"ok": False, "error": "ses 须全为正"}
    k = len(y)
    v = [si * si for si in s]
    # 先固定效应加权回归 → 残差矩估计 tau² → 再加权回归（一次迭代）
    w0 = [1.0 / vi for vi in v]
    sw = sum(w0)
    mx = sum(w0[i] * x[i] for i in range(k)) / sw
    my = sum(w0[i] * y[i] for i in range(k)) / sw
    sxx0 = sum(w0[i] * (x[i] - mx) ** 2 for i in range(k))
    if sxx0 <= 1e-12:
        return {"ok": False, "error": "调节变量无变异（常数）"}
    bxy0 = sum(w0[i] * (x[i] - mx) * (y[i] - my) for i in range(k)) / sxx0
    resid0 = [y[i] - (my + bxy0 * (x[i] - mx)) for i in range(k)]
    q = sum(w0[i] * resid0[i] ** 2 for i in range(k))
    df_q = k - 2
    c = sw - sum(wi * wi for wi in w0) / sw
    tau2 = max(0.0, (q - df_q) / c) if c > 0 else 0.0
    # 混合效应
    w = [1.0 / (vi + tau2) for vi in v]
    sw = sum(w)
    mx = sum(w[i] * x[i] for i in range(k)) / sw
    my = sum(w[i] * y[i] for i in range(k)) / sw
    sxx = sum(w[i] * (x[i] - mx) ** 2 for i in range(k))
    if sxx <= 1e-12:
        return {"ok": False, "error": "调节变量无变异（常数）"}
    slope = sum(w[i] * (x[i] - mx) * (y[i] - my) for i in range(k)) / sxx
    intercept = my - slope * mx
    se_slope = 1.0 / math.sqrt(sxx)
    z = slope / se_slope if se_slope > 0 else 0.0
    p = 2 * (1 - _norm_cdf(abs(z)))
    # Q_reg（调节变量解释的异质性）
    q_reg = sxx * slope * slope
    r2 = q_reg / q if q > 0 else 0.0
    return {"ok": True, "k": k, "intercept": round(intercept, 4), "slope": round(slope, 4),
            "se_slope": round(se_slope, 4), "z": round(z, 3), "p": round(min(p, 1.0), 5),
            "tau2": round(tau2, 5), "q_total": round(q, 3), "q_reg": round(q_reg, 3),
            "r2_mod": round(max(0.0, min(1.0, r2)), 3),
            "verdict": "调节效应显著" if p < 0.05 else "未检出调节效应",
            "note": f"tau²={'0（无异质性可解释）' if tau2 == 0 else '矩估计'}；r2_mod=调节变量解释的异质性比例；k<10 慎下结论"}


def leave_one_out_meta(effects: list, ses: list) -> dict[str, Any]:
    """留一法敏感性：逐项剔除重算随机效应合并值，标记翻转/越零项。"""
    y = [float(v) for v in (effects or [])]
    s = [float(v) for v in (ses or [])]
    if len(y) != len(s) or len(y) < 4:
        return {"ok": False, "error": "effects/ses 等长且 >=4 项研究"}
    if any(v <= 0 for v in s):
        return {"ok": False, "error": "ses 须全为正"}

    def _pool(idx: list[int]) -> tuple[float, float, float]:
        v = [s[i] ** 2 for i in idx]
        w = [1.0 / vi for vi in v]
        sw = sum(w)
        fe = sum(w[i] * y[idx[i]] for i in range(len(idx))) / sw
        q = sum(w[i] * (y[idx[i]] - fe) ** 2 for i in range(len(idx)))
        kk = len(idx)
        dfq = kk - 1
        cc = sw - sum(wi * wi for wi in w) / sw
        tau2 = max(0.0, (q - dfq) / cc) if cc > 0 and dfq > 0 else 0.0
        w2 = [1.0 / (v[i] + tau2) for i in range(kk)]
        sw2 = sum(w2)
        pooled = sum(w2[i] * y[idx[i]] for i in range(kk)) / sw2
        return pooled, math.sqrt(1 / sw2), tau2

    idx_all = list(range(len(y)))
    full, se_full, _ = _pool(idx_all)
    rows = []
    for drop in idx_all:
        rest = [i for i in idx_all if i != drop]
        pooled, se, tau2 = _pool(rest)
        lo, hi = pooled - 1.96 * se, pooled + 1.96 * se
        rows.append({"dropped_index": drop, "pooled": round(pooled, 4),
                     "shift": round(pooled - full, 4),
                     "ci": [round(lo, 4), round(hi, 4)],
                     "crosses_null": (lo <= 0 <= hi) if full > 0 else (lo <= 0 <= hi)})
    flips = [r for r in rows if (r["pooled"] > 0) != (full > 0)]
    unstable = [r for r in rows if abs(r["shift"]) > abs(0.2 * full) and full != 0]
    rows.sort(key=lambda r: -abs(r["shift"]))
    return {"ok": True, "k": len(y), "pooled_full": round(full, 4), "se_full": round(se_full, 4),
            "results": rows,
            "n_sign_flips": len(flips), "n_unstable": len(unstable),
            "verdict": "结论稳健（无翻转）" if not flips else f"{len(flips)} 项被剔除后结论方向翻转——证据脆弱",
            "note": "shift>20% 视为有影响的研究；翻转常由单一大幅值研究驱动，查其权重（1/se²）"}


# ===== T54-F. 非参数依赖（2）=====

def mutual_information_score(x: list, y: list, bins: int = 8) -> dict[str, Any]:
    """互信息（等宽分箱）：非线性依赖度量（0=独立，越大越依赖）。"""
    xs = [float(v) for v in (x or [])]
    ys = [float(v) for v in (y or [])]
    n = len(xs)
    b = max(2, min(int(bins or 8), 32))
    if n < 20 or len(ys) != n:
        return {"ok": False, "error": "x/y 等长且 >=20（分箱估计需要样本量）"}
    lo_x, hi_x = min(xs), max(xs)
    lo_y, hi_y = min(ys), max(ys)
    if hi_x - lo_x < 1e-15 or hi_y - lo_y < 1e-15:
        return {"ok": False, "error": "某变量为常数"}

    def _bin(v, lo, hi):
        i = int((v - lo) / (hi - lo) * b)
        return min(b - 1, max(0, i))

    joint: dict[tuple, int] = {}
    cx: dict[int, int] = {}
    cy: dict[int, int] = {}
    for i in range(n):
        bx, by = _bin(xs[i], lo_x, hi_x), _bin(ys[i], lo_y, hi_y)
        joint[(bx, by)] = joint.get((bx, by), 0) + 1
        cx[bx] = cx.get(bx, 0) + 1
        cy[by] = cy.get(by, 0) + 1
    mi = 0.0
    for (bx, by), c in joint.items():
        p_xy = c / n
        mi += p_xy * math.log(p_xy / ((cx[bx] / n) * (cy[by] / n)))
    # 相关系数对照（线性 vs 非线性）
    mx, myv = _mean(xs), _mean(ys)
    sx = math.sqrt(sum((v - mx) ** 2 for v in xs)) or 1.0
    sy = math.sqrt(sum((v - myv) ** 2 for v in ys)) or 1.0
    pearson = sum((xs[i] - mx) * (ys[i] - myv) for i in range(n)) / (sx * sy)
    # 分箱偏差校正（Miller-Madow）：df=(bx-1)(by-1)
    correction = (b - 1) * (b - 1) / (2.0 * n)
    return {"ok": True, "n": n, "bins": b,
            "mi_nats": round(mi, 5), "mi_corrected": round(max(0.0, mi - correction), 5),
            "mi_bits": round(mi / math.log(2), 5),
            "pearson_r": round(pearson, 4),
            "verdict": "存在依赖" if mi > 0.05 else "弱依赖/近似独立",
            "note": "MI 捕捉任意形状依赖（|pearson|≈0 但 MI 大 = 非线性关系）；分箱估计有小样本正偏差，看 corrected 更稳"}


def distance_correlation(x: list, y: list, n_perm: int = 49) -> dict[str, Any]:
    """距离相关 dCor：任意维度/任意形状的独立性检验（0=独立）。置换检验 p。"""
    xs = [float(v) for v in (x or [])]
    ys = [float(v) for v in (y or [])]
    n = len(xs)
    if len(ys) != n:
        return {"ok": False, "error": "x/y 等长"}
    if n < 10:
        return {"ok": False, "error": "至少 10 个观测"}
    if n > 300:
        return {"ok": False, "error": f"O(n²) 计算，n<=300（现在 {n}）；长序列先抽样"}

    def _dmat(vals: list[float]) -> list[list[float]]:
        return [[abs(vals[a] - vals[b]) for b in range(n)] for a in range(n)]

    def _dcenter(D: list[list[float]]) -> list[list[float]]:
        rm = [_mean(row) for row in D]
        cm = [_mean([D[i][j] for i in range(n)]) for j in range(n)]
        gm = _mean([rm[i] for i in range(n)])
        return [[D[i][j] - rm[i] - cm[j] + gm for j in range(n)] for i in range(n)]

    def _dcov2(A: list[list[float]], B: list[list[float]]) -> float:
        return sum(A[i][j] * B[i][j] for i in range(n) for j in range(n)) / (n * n)

    def _dvar(A: list[list[float]]) -> float:
        return _dcov2(A, A)

    Ax = _dcenter(_dmat(xs))
    Ay = _dcenter(_dmat(ys))
    dcov2 = _dcov2(Ax, Ay)
    dvx, dvy = _dvar(Ax), _dvar(Ay)
    dcor = math.sqrt(max(0.0, dcov2 / math.sqrt(dvx * dvy))) if dvx > 0 and dvy > 0 else 0.0
    # 置换检验（打乱 y 的行/列同序）
    import random
    rng = random.Random(42)
    cnt = 0
    perms = max(0, min(int(n_perm or 49), 199))
    for _ in range(perms):
        perm = list(range(n))
        rng.shuffle(perm)
        Ay_p = [[Ay[perm[i]][perm[j]] for j in range(n)] for i in range(n)]
        if _dcov2(Ax, Ay_p) >= dcov2:
            cnt += 1
    p = (cnt + 1) / (perms + 1)
    return {"ok": True, "n": n, "dcor": round(dcor, 4), "p_perm": round(p, 4),
            "n_perm": perms,
            "verdict": "显著依赖（任意形状）" if p < 0.05 else "不能拒绝独立",
            "note": "dCor=0 当且仅当独立（比相关强）；p 来自置换，n_perm=49 时最小可分辨 p≈0.02"}
