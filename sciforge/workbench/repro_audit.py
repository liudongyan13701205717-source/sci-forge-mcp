"""T55 可复现性与偏倚自检（repro_audit）：分析自由度盘点、p 值分布信号、预注册偏差、
多宇宙汇总、事后功效审视。

与 analysis.py 已有工具的边界（不重复）：
- reproducibility_checklist / preregistration_checklist 只核对「清单项是否填了」；
  本模块做「预注册 vs 实际报告」的逐项偏差比对（prereg_deviation_audit）。
- multiple_comparison_correction 只校正 p 值；本模块做 p 值分布形态诊断（p_hacking_risk_signals）。
- power_analysis(effect_d, n1, n2) 仅两独立组、正态近似、无 MDE；
  本模块覆盖四种检验（非中心 t 数值积分），给出 MDE / 所需 N，
  并显式警示事后功效的信息局限（effect_size_power_retro）。

全部纯函数、纯本地、无 I/O 副作用；不联网、不调 LLM。
"""

from __future__ import annotations

import difflib
import math
import re
from typing import Any

import numpy as np

_MAX_COMBINATIONS = 1_000_000      # 分析自由度组合总数的报告上限
_INT_STEPS = 601                   # 非中心 t 功效积分的 Gauss-Legendre 节点数
_LARGE_DF = 5000                   # 超过此自由度，t 分位数/分布改用渐近公式
_TEST_KINDS = ("two_sample", "one_sample", "correlated", "paired")
_DISCLAIMER = ("统计信号不等于不当行为：以下信号只描述数据形态，可能来自正当的探索性分析、"
               "多重结局设计或发表选择，需结合研究设计与分析计划判断。")

_GL_X, _GL_W = np.polynomial.legendre.leggauss(_INT_STEPS)
_PPF_CACHE: dict[tuple[int, float], float] = {}   # (df, p) → 分位数，纯记忆化


# ------------------------------------------------------------------
# 内部数值工具（标准库 math + numpy，无 scipy）
# ------------------------------------------------------------------

def _norm_cdf(x: float) -> float:
    """标准正态 CDF：Φ(x) = ½·[1 + erf(x/√2)]。"""
    return 0.5 * (1.0 + math.erf(float(x) / math.sqrt(2.0)))


def _norm_ppf(p: float) -> float:
    """标准正态分位数 Φ⁻¹(p)：Acklam 有理逼近 + 两次 Halley 修正（|误差| < 1e-12）。"""
    if not 0.0 < p < 1.0:
        raise ValueError("p 须在 (0,1) 内")
    a = (-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02,
         1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00)
    b = (-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02,
         6.680131188771972e+01, -1.283767507362980e+01)
    c = (-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00,
         -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00)
    d = (7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00,
         3.754408661907416e+00)
    plow = 0.02425
    if p < plow:
        q = math.sqrt(-2.0 * math.log(p))
        x = (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / \
            ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0)
    elif p <= 1.0 - plow:
        q = p - 0.5
        rr = q * q
        x = (((((a[0] * rr + a[1]) * rr + a[2]) * rr + a[3]) * rr + a[4]) * rr + a[5]) * q / \
            (((((b[0] * rr + b[1]) * rr + b[2]) * rr + b[3]) * rr + b[4]) * rr + 1.0)
    else:
        q = math.sqrt(-2.0 * math.log(1.0 - p))
        x = -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / \
            ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0)
    try:
        for _ in range(2):
            e = _norm_cdf(x) - p
            u = e * math.sqrt(2.0 * math.pi) * math.exp(x * x / 2.0)
            x = x - u / (1.0 + x * u / 2.0)
    except OverflowError:
        pass
    return x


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
    """正则化不完全 Beta I_x(a, b)（对称分支 + 连分式）。"""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    lbt = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1.0 - x)
    front = math.exp(lbt)
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _betacf(a, b, x) / a
    return 1.0 - math.exp(lbt) * _betacf(b, a, 1.0 - x) / b


def _t_pdf(t: float, df: int) -> float:
    """学生 t 密度：f(t) = Γ((ν+1)/2) / (√(νπ)·Γ(ν/2)) · (1 + t²/ν)^{−(ν+1)/2}。"""
    df = max(1, int(df))
    lg = math.lgamma((df + 1) / 2.0) - math.lgamma(df / 2.0) - 0.5 * math.log(df * math.pi)
    return math.exp(lg - (df + 1) / 2.0 * math.log1p(t * t / df))


def _t_cdf(t: float, df: int) -> float:
    """学生 t 的 CDF（双尾经正则化不完全 Beta）：
    x = ν/(ν+t²)；t ≤ 0 时 P(T≤t) = ½·I_x(ν/2, ½)；t > 0 时 = 1 − ½·I_x(ν/2, ½)。
    ν > _LARGE_DF 时用一阶渐近：P(T≤t) ≈ Φ(t − (t³+t)/(4ν))。"""
    df = max(1, int(df))
    t = float(t)
    if df > _LARGE_DF:
        return _norm_cdf(t - (t ** 3 + t) / (4.0 * df))
    half_tail = 0.5 * _betai(df / 2.0, 0.5, df / (df + t * t))
    return 1.0 - half_tail if t > 0 else half_tail


def _t_ppf(p: float, df: int) -> float:
    """学生 t 分位数：正态分位数起步 → 牛顿迭代；未收敛则二分。
    ν > _LARGE_DF 用 Cornish–Fisher 展开：z + (z³+z)/(4ν) + (5z⁵+16z³+3z)/(96ν²)。"""
    if not 0.0 < p < 1.0:
        raise ValueError("p 须在 (0,1) 内")
    df = max(1, int(df))
    z = _norm_ppf(p)
    if df > _LARGE_DF:
        return z + (z ** 3 + z) / (4.0 * df) + (5 * z ** 5 + 16 * z ** 3 + 3 * z) / (96.0 * df * df)
    x = z
    for _ in range(60):
        fx = _t_cdf(x, df) - p
        pdf = _t_pdf(x, df)
        if not math.isfinite(pdf) or pdf <= 0.0:
            break
        step = fx / pdf
        x -= step
        x = max(-1e7, min(1e7, x))
        if abs(step) < 1e-12 * max(1.0, abs(x)):
            return x
    lo, hi = -1.0, 1.0
    for _ in range(40):
        if _t_cdf(lo, df) <= p:
            break
        lo *= 2.0
    for _ in range(40):
        if _t_cdf(hi, df) >= p:
            break
        hi *= 2.0
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if _t_cdf(mid, df) < p:
            lo = mid
        else:
            hi = mid
        if hi - lo < 1e-10 * max(1.0, abs(hi)):
            break
    return 0.5 * (lo + hi)


def _gammainc_p(a: float, x: float) -> float:
    """正则化下不完全伽马 P(a, x)：x < a+1 用级数，否则用 Lentz 连分式（Numerical Recipes）。"""
    if x <= 0.0:
        return 0.0
    if x < a + 1.0:
        ap, s = a, 1.0 / a
        d = s
        for _ in range(10000):
            ap += 1.0
            d *= x / ap
            s += d
            if abs(d) < abs(s) * 1e-15:
                break
        return s * math.exp(-x + a * math.log(x) - math.lgamma(a))
    tiny = 1e-300
    b = x + 1.0 - a
    c = 1.0 / tiny
    d = 1.0 / b
    h = d
    for i in range(1, 10000):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < tiny:
            d = tiny
        c = b + an / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        de = d * c
        h *= de
        if abs(de - 1.0) < 1e-15:
            break
    return 1.0 - math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def _chi2_cdf(x: float, df: int) -> float:
    """卡方 CDF：P(χ²_ν ≤ x) = P(ν/2, x/2)。"""
    return _gammainc_p(df / 2.0, x / 2.0)


def _chi2_ppf(p: float, df: int) -> float:
    """卡方分位数：Wilson–Hilferty 近似起步，ν ≤ 20 时二分到精确值（基于 _chi2_cdf）。"""
    key = (int(df), round(float(p), 15))
    if key in _PPF_CACHE:
        return _PPF_CACHE[key]
    df = max(1, int(df))
    z = _norm_ppf(p)
    wh = df * (1.0 - 1.0 / (9.0 * df) + z * math.sqrt(1.0 / (9.0 * df))) ** 3
    if df > 20:
        _PPF_CACHE[key] = max(wh, 1e-12)
        return _PPF_CACHE[key]
    lo, hi = max(0.5 * wh, 1e-300), max(2.0 * wh, 1e-6)
    for _ in range(400):
        if _chi2_cdf(lo, df) <= p:
            break
        lo *= 0.5
    for _ in range(200):
        if _chi2_cdf(hi, df) >= p:
            break
        hi *= 2.0
    for _ in range(100):
        mid = 0.5 * (lo + hi)
        if _chi2_cdf(mid, df) < p:
            lo = mid
        else:
            hi = mid
        if hi <= lo * (1.0 + 1e-12) + 1e-300:
            break
    val = 0.5 * (lo + hi)
    _PPF_CACHE[key] = val
    return val


def _nc_t_power(lamb: float, df: int, alpha: float) -> float:
    """非中心 t 检验（双尾）功效的数值积分。
    T' = (Z + λ)/√(V/ν)，Z~N(0,1)，V~χ²_ν 独立；临界值 c = t_{1−α/2, ν}。
    功效 = E_V[1 − Φ(c·√(V/ν) − λ) + Φ(−c·√(V/ν) − λ)]。
    令 V = U²（消去 ν=1 时密度在 0 处的奇点），在 U ∈ [√Q_{1e-9}, √Q_{1−1e-9}] 上做
    Gauss–Legendre 求积，被积密度 g(u) = 2·u^{ν−1}·e^{−u²/2} / (2^{ν/2}·Γ(ν/2))。"""
    df = max(1, int(df))
    if lamb <= 0.0:
        return float(alpha)
    c = _t_ppf(1.0 - alpha / 2.0, df)
    u0 = math.sqrt(_chi2_ppf(1e-9, df))
    u1 = math.sqrt(_chi2_ppf(1.0 - 1e-9, df))
    k = df / 2.0
    us = (0.5 * (u1 - u0) * (_GL_X + 1.0) + u0)
    log_dens = (df - 1.0) * np.log(us) - 0.5 * us * us - (k - 1.0) * math.log(2.0) - math.lgamma(k)
    dens = np.exp(log_dens)
    cs = (us / math.sqrt(df) * c).tolist()
    inner = np.array([1.0 - _norm_cdf(v - lamb) + _norm_cdf(-v - lamb) for v in cs])
    val = 0.5 * (u1 - u0) * float(np.dot(_GL_W, dens * inner))
    return float(min(1.0, max(0.0, val)))


def _spearman(xs: list, ys: list) -> float:
    """Spearman 秩相关：ρ = 1 − 6Σdᵢ² / (k(k²−1))，dᵢ 为秩差（并列取平均秩）。"""
    def ranks(v):
        idx = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        i = 0
        while i < len(v):
            j = i
            while j + 1 < len(v) and v[idx[j + 1]] == v[idx[i]]:
                j += 1
            avg = (i + j) / 2.0 + 1.0
            for t in range(i, j + 1):
                r[idx[t]] = avg
            i = j + 1
        return r
    rx, ry = ranks(xs), ranks(ys)
    k = len(xs)
    d2 = sum((a_ - b_) ** 2 for a_, b_ in zip(rx, ry))
    den = k * (k * k - 1)
    return 1.0 - 6.0 * d2 / den if den else 0.0


def _as_options(vals: Any) -> list[str]:
    """把一个自由度的取值拍平成去重后的选项字符串列表（list→'a+b'，dict→name）。"""
    if vals is None:
        return []
    if isinstance(vals, (str, bytes)):
        vals = [vals]
    out: list[str] = []
    for v in vals:
        if isinstance(v, (list, tuple)):
            s = "+".join(str(x).strip() for x in v if x is not None and str(x).strip())
        elif isinstance(v, dict):
            s = str(v.get("name") or v.get("id") or "").strip()
        else:
            s = str(v).strip() if v is not None else ""
        if s and s not in out:
            out.append(s)
    return out


# ------------------------------------------------------------------
# 公开函数
# ------------------------------------------------------------------

def garden_of_forking_paths(analysis_plan: dict, outcomes: list) -> dict:
    """多宇宙 / 分析自由度盘点（Garden of Forking Paths，Gelman & Loken 2013）。

    算法：每个自由度的选项数为 n₁, n₂, …, n_k，合理组合总数 T = Π nᵢ（笛卡尔积）；
      自由度 i 的贡献：multiplier = nᵢ（它把结论空间放大的倍数），
      log_share = ln(nᵢ) / Σ ln(nⱼ)（各自由度在对数空间中的贡献占比，合计 1）。
      covariates_sets 的每一套视为一个选项（'a+b+c'），inclusion_criteria 的每一项视为一个备选样本定义。
    判据：T > 10⁶ 时截断并置 truncated=True；传入 outcomes 时，
      报告比例 = 已报告分析数 / T；「未探索的高影响自由度」= 选项数 ≥ 3 且任何选项文本
      都未在已报告 outcomes 中出现的自由度。

    参数:
      analysis_plan: {predictors:[...], outcomes:[...], covariates_sets:[[...],[...]],
                      inclusion_criteria:[{name,rule}], transforms:[...], models:[...]}（任一键可缺省）
      outcomes: 实际报告的分析列表（str 或 dict，dict 取其 values 作匹配文本）；None/[] 表示未提供。

    返回:
      ok: bool
      error: str（失败时）
      total_combinations: int，合理组合总数（截断后）
      truncated: bool，是否因超过 10⁶ 上限被截断
      n_degrees: int，有效自由度个数
      degrees: list[dict]，每个自由度 {name, n_options, multiplier, log_share, options(≤12 项)}
      reported_ratio: float|None，已报告分析数 / total_combinations
      unexplored: list[str]，未探索的高影响自由度名称
      warning: str，「同一数据可产生的结论空间」警示
      advice: str，处置建议
    """
    if not isinstance(analysis_plan, dict) or not analysis_plan:
        return {"ok": False, "error": "analysis_plan 须为非空 dict"}
    dims: list[tuple[str, list[str]]] = []
    for key in ("predictors", "outcomes", "transforms", "models", "covariates_sets", "inclusion_criteria"):
        opts = _as_options(analysis_plan.get(key))
        if opts:
            dims.append((key, opts))
    if not dims:
        return {"ok": False, "error": "analysis_plan 中无可识别的自由度（predictors/outcomes/transforms/models/covariates_sets/inclusion_criteria）"}
    total = 1
    for _, opts in dims:
        total *= len(opts)
    truncated = total > _MAX_COMBINATIONS
    if truncated:
        total = _MAX_COMBINATIONS
    log_total = sum(math.log(len(o)) for _, o in dims)
    degrees = [{"name": key, "n_options": len(opts), "multiplier": len(opts),
                "log_share": round(math.log(len(opts)) / log_total, 4),
                "options": opts[:12]} for key, opts in dims]

    reported_ratio = None
    unexplored: list[str] = []
    outcomes = outcomes or []
    if isinstance(outcomes, (str, bytes, dict)):
        outcomes = [outcomes]
    if outcomes:
        chunks: list[str] = []
        for o in outcomes:
            if isinstance(o, dict):
                chunks.extend(str(v) for v in o.values() if v is not None)
            else:
                chunks.append(str(o))
        blob = " ".join(chunks).lower()
        reported_ratio = round(min(1.0, len(outcomes) / max(1, total)), 6)
        for key, opts in dims:
            if len(opts) >= 3 and not any(o.lower() in blob for o in opts):
                unexplored.append(key)

    warning = (f"同一份数据在上述自由度下可产生约 {total:,} 种合理分析组合；"
               "若只报告其中显著者，结论空间远大于实际呈现（选择性报告 / forking paths 风险）。")
    if truncated:
        warning += "（组合数已按上限截断，实际空间更大）"
    if reported_ratio is not None:
        warning += f" 已报告比例 {reported_ratio:.2%}。"
    advice = ("建议：预注册主分析；对所有合理组合做多宇宙分析（multiverse analysis）并披露"
              "结论随自由度的分布；报告比例越低，越需说明为何选定该分析。")
    return {"ok": True, "total_combinations": total, "truncated": truncated,
            "n_degrees": len(degrees), "degrees": degrees,
            "reported_ratio": reported_ratio, "unexplored": unexplored,
            "warning": warning, "advice": advice}


def p_hacking_risk_signals(p_values: list, n_tests: int = 0, alpha: float = 0.05) -> dict:
    """p 值分布异常检测（纯统计信号，不做指控）。

    子信号与公式（p 为 p 值，m = max(n_tests, 有效 p 数)，α 为显著性水平，H₀ 下 p~U(0,1)）：
      ① caliper（刚过线堆积）：显著 p（p ≤ α）中落在 (0.9α, α] 的比例；
         H₀ 下期望 0.1。二项检验正态近似 z = (k − 0.1·n_sig)/√(0.09·n_sig)，
         flag 当 z ≥ 1.645 且 k ≥ 5。
      ② p-curve 形状：取 p ≤ α 的 k 个显著 p，令 u = p/α ∈ (0,1]，
         左偏 Stouffer z = Σ Φ⁻¹(u²)/√k（u² 越大表示 p 越靠近 α），
         右偏 Stouffer z = Σ Φ⁻¹(1 − u²)/√k；真效应下 p 曲线右偏（小 p 更多），
         左偏（p 挤在 α 附近）提示证据价值不足。flag 当左偏 z ≥ 1.645 且 k ≥ 10。
      ③ 多重比较：Bonferroni 显著 = #(p < α/m)，BH 显著 = Benjamini–Hochberg（排序后
         p_(i) ≤ α·i/m 的最大 i）；全零假设下期望存活数 ≈ α，未校正显著数期望 = m·α。
         flag 当 m ≥ 10、有未校正显著、Bonferroni 与 BH 均为 0、且未校正显著数 ≤ 2·m·α
         （显著数与偶然期望相当且经不起校正 → 证据脆弱）。
      ④ 样本量–效应量（winner's curse）：若条目为 {p, n, effect}，计算 Spearman ρ(n, |effect|)；
         小样本效应系统性更大 ⇒ ρ < 0。t = ρ·√((k−2)/(1−ρ²))，df = k−2，正态近似双侧 p。
         flag 当 ρ ≤ −0.3、k ≥ 8 且 p ≤ 0.05。

    参数:
      p_values: list[float] 或 list[{p, n, effect}]（无效/越界条目忽略）
      n_tests: 实际做过的检验总数（含未报告者）；0 表示等于 p 值个数
      alpha: 显著性水平，越界夹取到 (0,1)

    返回:
      ok: bool
      error: str（失败时）
      disclaimer: str，「统计信号不等于不当行为」免责声明（任何返回都含此键）
      n: int，有效 p 值个数
      alpha: float
      signals: list[dict]，每项 {name, observed, expected, flag, detail}
      risk_score: int，被触发的 signal 数
      risk_level: str，low（0）/ moderate（1）/ high（≥2）
      interpretation: str，一句话解释
    """
    if not isinstance(p_values, (list, tuple)) or not p_values:
        return {"ok": False, "error": "p_values 为空", "disclaimer": _DISCLAIMER}
    try:
        alpha = 0.05 if alpha is None else float(alpha)
    except (TypeError, ValueError):
        alpha = 0.05
    if not math.isfinite(alpha) or not 0.0 < alpha < 1.0:
        alpha = min(max(alpha if math.isfinite(alpha) else 0.05, 1e-6), 1.0 - 1e-6)
    ps: list[float] = []
    ns: list[float | None] = []
    effs: list[float | None] = []
    for item in p_values:
        if isinstance(item, dict):
            raw_p = item.get("p")
        else:
            raw_p = item
        try:
            p = float(raw_p)
        except (TypeError, ValueError):
            continue
        if not math.isfinite(p) or p < 0.0 or p > 1.0:
            continue
        ps.append(p)
        if isinstance(item, dict):
            vals = []
            for key in ("n", "effect"):
                v = item.get(key)
                try:
                    vals.append(float(v) if v is not None and math.isfinite(float(v)) else None)
                except (TypeError, ValueError):
                    vals.append(None)
            ns.append(vals[0])
            effs.append(vals[1])
        else:
            ns.append(None)
            effs.append(None)
    if not ps:
        return {"ok": False, "error": "无有效 p 值（须在 [0,1]）", "disclaimer": _DISCLAIMER}
    try:
        m = max(int(n_tests or 0), len(ps))
    except (TypeError, ValueError):
        m = len(ps)
    signals: list[dict] = []

    # ① caliper
    sig = [p for p in ps if p <= alpha]
    n_sig = len(sig)
    just = sum(1 for p in sig if p > 0.9 * alpha)
    above = sum(1 for p in ps if alpha < p <= 1.1 * alpha)
    cal_obs = round(just / n_sig, 4) if n_sig else 0.0
    z_cal = (just - 0.1 * n_sig) / math.sqrt(0.09 * n_sig) if n_sig else 0.0
    cal_flag = just >= 5 and z_cal >= 1.645
    signals.append({"name": "caliper_just_below_alpha", "observed": cal_obs, "expected": 0.1,
                    "flag": cal_flag,
                    "detail": {"n_just_below": just, "n_significant": n_sig,
                               "n_just_above": above, "binomial_z": round(z_cal, 3)}})

    # ② p-curve
    half = sum(1 for p in sig if p <= alpha / 2.0)
    half_ratio = round(half / n_sig, 4) if n_sig else None
    if n_sig >= 3:
        bins = [0] * 4
        for p in sig:
            bins[min(3, int(p / alpha * 4))] += 1
        zs_left, zs_right = [], []
        for p in sig:
            u = min(max(p / alpha, 1e-12), 1.0 - 1e-12)
            zs_left.append(_norm_ppf(u * u))
            zs_right.append(_norm_ppf(1.0 - u * u))
        left_z = sum(zs_left) / math.sqrt(n_sig)
        right_z = sum(zs_right) / math.sqrt(n_sig)
    else:
        bins, left_z, right_z = [], None, None
    pcurve_flag = left_z is not None and n_sig >= 10 and left_z >= 1.645
    signals.append({"name": "p_curve_left_skew", "observed": half_ratio, "expected": 0.5,
                    "flag": pcurve_flag,
                    "detail": {"bins_4": bins, "n_significant": n_sig,
                               "stouffer_left_skew_z": round(left_z, 3) if left_z is not None else None,
                               "stouffer_right_skew_z": round(right_z, 3) if right_z is not None else None}})

    # ③ 多重比较
    raw_sig = sum(1 for p in ps if p <= alpha)
    bonf_sig = sum(1 for p in ps if p < alpha / m)
    bh_sig = 0
    for rank, p in enumerate(sorted(ps), 1):
        if p <= alpha * rank / m:
            bh_sig = rank
    raw_expected = m * alpha
    mc_flag = (m >= 10 and raw_sig >= 1 and bonf_sig == 0 and bh_sig == 0 and raw_sig <= 2.0 * raw_expected)
    signals.append({"name": "multiple_comparison_fragile", "observed": bonf_sig, "expected": round(alpha, 4),
                    "flag": mc_flag,
                    "detail": {"n_tests": m, "raw_significant": raw_sig,
                               "raw_expected_under_null": round(raw_expected, 3),
                               "bonferroni_significant": bonf_sig, "bh_significant": bh_sig,
                               "bonferroni_threshold": round(alpha / m, 6)}})

    # ④ winner's curse
    pairs = [(n_, abs(e)) for n_, e in zip(ns, effs) if n_ is not None and e is not None and n_ > 0]
    k = len(pairs)
    if k >= 4:
        rho = _spearman([p[0] for p in pairs], [p[1] for p in pairs])
        if k <= 2 or abs(rho) >= 0.999999:
            wc_p = 1.0
        else:
            t_stat = rho * math.sqrt((k - 2) / (1.0 - rho * rho))
            wc_p = 2.0 * (1.0 - _norm_cdf(abs(t_stat)))
        wc_flag = rho <= -0.3 and k >= 8 and wc_p <= 0.05
        signals.append({"name": "winners_curse_small_n_large_effect",
                        "observed": round(rho, 4), "expected": 0.0, "flag": wc_flag,
                        "detail": {"k": k, "spearman_p": round(wc_p, 4)}})
    else:
        signals.append({"name": "winners_curse_small_n_large_effect", "observed": None, "expected": 0.0,
                        "flag": False, "detail": {"k": k, "reason": "需要 ≥4 个带 n 与 effect 的条目"}})

    n_flag = sum(1 for s in signals if s["flag"])
    level = "low" if n_flag == 0 else "moderate" if n_flag == 1 else "high"
    interp = {"low": "未检出明显 p 值分布异常信号",
              "moderate": f"检出 {n_flag} 项分布异常信号，建议核对分析计划与报告完整性",
              "high": f"检出 {n_flag} 项分布异常信号，建议做预注册偏差审计与多宇宙分析"}[level]
    if len(ps) < 10:
        interp += "（有效 p 值少于 10 个，检验力有限）"
    return {"ok": True, "n": len(ps), "alpha": alpha, "signals": signals,
            "risk_score": n_flag, "risk_level": level,
            "disclaimer": _DISCLAIMER, "interpretation": interp}


_ITEM_KEYWORDS = {
    "hypothesis": ("假设", "hypothes"),
    "primary_outcome": ("主结局", "主要结局", "primary", "outcome", "结局"),
    "analysis": ("分析", "analys", "模型", "model", "方法", "method", "检验"),
    "exclusions": ("排除", "剔除", "exclu"),
    "sample_size": ("样本", "sample", "受试者", "被试", "participants", "n="),
}


def _norm_text(s: Any) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", str(s or "").lower())).strip()


def prereg_deviation_audit(prereg: dict, reported: dict) -> dict:
    """预注册与报告的偏差审计（逐项比对，只标透明度，不判对错）。

    比对项与判据（文本均先归一化：小写、去标点、压空白；相似度 = difflib SequenceMatcher ratio）：
      - 假设增删：预注册假设在报告中无 ratio ≥ 0.8 的匹配 → removed（severity high）；
        报告新增且无匹配 → added（medium）；互为最佳匹配且 0.3 ≤ ratio < 0.8 → changed（medium）。
      - 主结局 / 分析方法 / 排除标准：一方缺失 → added/removed；两方均有且 ratio < 0.6 → changed
        （主结局 high、分析方法 medium、排除标准 high）。
      - N 偏差：|n_actual − n_planned| / n_planned > 0.10 → changed（medium）；> 0.30 → high。
      透明度：reported.notes（或 deviations / deviation_notes）中含该条目的关键词
        （见 _ITEM_KEYWORDS）即视为「已说明」；transparency_score = 100 × 已说明数 / 偏差总数（无偏差 = 100）。

    参数:
      prereg: {hypotheses:[...], primary_outcome, n_planned, analysis, exclusions}
      reported: 同结构 + n_actual + notes（可选）

    返回:
      ok: bool
      error: str（失败时）
      deviations: list[dict]，每项 {item, type: added|removed|changed, severity, detail, disclosed}
      n_deviations: int
      n_disclosed: int，notes 中已说明的偏差数
      transparency_score: float，0-100
      transparency_level: str，high（≥80）/ medium（≥50）/ low（<50）
      undisclosed: list[str]，未说明的偏差 item
      notes_found: bool，reported 中是否有 notes 文本
      verdict: str
    """
    if not isinstance(prereg, dict) or not isinstance(reported, dict):
        return {"ok": False, "error": "prereg 与 reported 须为 dict"}
    if not prereg and not reported:
        return {"ok": False, "error": "prereg 与 reported 不能都为空"}
    deviations: list[dict] = []

    pre_h = [_norm_text(h) for h in (prereg.get("hypotheses") or []) if str(h or "").strip()]
    rep_h = [_norm_text(h) for h in (reported.get("hypotheses") or []) if str(h or "").strip()]
    matched_rep: set[int] = set()
    for h in pre_h:
        best_j, best_r = -1, 0.0
        for j, rtxt in enumerate(rep_h):
            ratio = difflib.SequenceMatcher(None, h, rtxt).ratio()
            if ratio > best_r:
                best_j, best_r = j, ratio
        if best_r >= 0.8:
            matched_rep.add(best_j)
            continue
        mutual = best_j >= 0 and max(
            (difflib.SequenceMatcher(None, rep_h[best_j], p).ratio() for p in pre_h), default=0.0) == best_r
        if mutual and best_r >= 0.3:
            matched_rep.add(best_j)
            deviations.append({"item": f"hypothesis: {h[:60]}", "type": "changed", "severity": "medium",
                               "detail": {"similarity": round(best_r, 3), "prereg": h[:120],
                                          "reported": rep_h[best_j][:120]}})
        else:
            deviations.append({"item": f"hypothesis: {h[:60]}", "type": "removed", "severity": "high",
                               "detail": "预注册假设在报告中未出现"})
    for j, h in enumerate(rep_h):
        if j not in matched_rep:
            deviations.append({"item": f"hypothesis: {h[:60]}", "type": "added", "severity": "medium",
                               "detail": "报告新增假设（未预注册）"})

    def _text_changed(key: str, severity: str, label: str) -> None:
        a, b = _norm_text(prereg.get(key)), _norm_text(reported.get(key))
        if a and not b:
            deviations.append({"item": key, "type": "removed", "severity": severity,
                               "detail": f"预注册有{label}，报告缺失"})
        elif b and not a:
            deviations.append({"item": key, "type": "added", "severity": severity,
                               "detail": f"报告新增{label}（未预注册）"})
        elif a and b:
            ratio = difflib.SequenceMatcher(None, a, b).ratio()
            if ratio < 0.6:
                deviations.append({"item": key, "type": "changed", "severity": severity,
                                   "detail": {"similarity": round(ratio, 3),
                                              "prereg": str(prereg.get(key))[:120],
                                              "reported": str(reported.get(key))[:120]}})

    _text_changed("primary_outcome", "high", "主结局")
    _text_changed("analysis", "medium", "分析方法")
    _text_changed("exclusions", "high", "排除标准")

    try:
        n_planned = float(prereg.get("n_planned")) if prereg.get("n_planned") is not None else None
        n_actual = float(reported.get("n_actual")) if reported.get("n_actual") is not None else None
    except (TypeError, ValueError):
        n_planned = n_actual = None
    if n_planned and n_actual and n_planned > 0 and math.isfinite(n_planned) and math.isfinite(n_actual):
        rel = abs(n_actual - n_planned) / n_planned
        if rel > 0.10:
            deviations.append({"item": "sample_size", "type": "changed",
                               "severity": "high" if rel > 0.30 else "medium",
                               "detail": {"n_planned": n_planned, "n_actual": n_actual,
                                          "relative_deviation": round(rel, 4),
                                          "direction": "增加" if n_actual > n_planned else "减少"}})

    notes_raw = reported.get("notes") or reported.get("deviations") or reported.get("deviation_notes") or ""
    notes = _norm_text(notes_raw)
    disclosed = 0
    undisclosed: list[str] = []
    for d in deviations:
        base = d["item"].split(":")[0].split(" ")[0]
        kws = _ITEM_KEYWORDS.get(base, (base,))
        hit = bool(notes) and any(kw in notes for kw in kws)
        d["disclosed"] = hit
        if hit:
            disclosed += 1
        else:
            undisclosed.append(d["item"])

    n_dev = len(deviations)
    score = 100.0 if n_dev == 0 else round(100.0 * disclosed / n_dev, 1)
    level = "high" if score >= 80 else "medium" if score >= 50 else "low"
    if n_dev == 0:
        verdict = "报告与预注册一致，未检出偏差"
    elif disclosed:
        verdict = f"检出 {n_dev} 项偏差，其中 {disclosed} 项已在报告中说明"
    else:
        verdict = f"检出 {n_dev} 项偏差，均未在报告中说明（透明度不足）"
    return {"ok": True, "deviations": deviations, "n_deviations": n_dev,
            "n_disclosed": disclosed, "transparency_score": score,
            "transparency_level": level, "undisclosed": undisclosed,
            "notes_found": bool(notes), "verdict": verdict}


def multiverse_summary(specs: list) -> dict:
    """多宇宙结果汇总（Steegen et al. 2016 Multiverse Analysis）。

    判据：主分析 = specs 中第一个 primary=True 的条目，否则取第一条；
      显著 = p < 0.05，无 p 时看 CI（ci_low > 0 或 ci_high < 0）；
      sign_consistency = 与主分析估计值同号的宇宙数 / 总数；
      翻转宇宙 = 与主分析符号相反 且 显著；
      robustness：sign_consistency ≥ 0.95 且无翻转 → robust；≥ 0.8 且翻转 ≤ 1 → moderately_robust；
      否则 → fragile。分位数用 numpy 线性插值（np.percentile 默认）。

    参数:
      specs: list[{universe:str, estimate:float, ci_low, ci_high, p, primary?:bool}]

    返回:
      ok: bool
      error: str（失败时）
      n_universes: int
      estimate_stats: {min, max, median, q1, q3, iqr}
      n_significant: int
      significant_ratio: float
      sign_consistency: float
      primary_universe: str
      flipped: list[dict]，翻转结论的宇宙 [{universe, estimate, p}]
      robustness: str，robust / moderately_robust / fragile
      reasons: list[str]，判级依据
      note: str
    """
    if not isinstance(specs, (list, tuple)) or not specs:
        return {"ok": False, "error": "specs 为空"}

    def _opt_float(v: Any) -> float | None:
        if v is None:
            return None
        try:
            f = float(v)
        except (TypeError, ValueError):
            return None
        return f if math.isfinite(f) else None

    rows = []
    for i, s in enumerate(specs):
        if not isinstance(s, dict):
            continue
        est = _opt_float(s.get("estimate"))
        if est is None:
            continue
        rows.append({"universe": str(s.get("universe") or f"u{i}"), "estimate": est,
                     "ci_low": _opt_float(s.get("ci_low")), "ci_high": _opt_float(s.get("ci_high")),
                     "p": _opt_float(s.get("p")), "primary": bool(s.get("primary"))})
    if not rows:
        return {"ok": False, "error": "specs 中无有效 estimate"}
    primary = next((r_ for r_ in rows if r_["primary"]), rows[0])

    def _sgn(v: float) -> int:
        return 1 if v > 0 else -1 if v < 0 else 0

    def _sig(r_: dict) -> bool:
        if r_["p"] is not None and 0.0 <= r_["p"] <= 1.0:
            return r_["p"] < 0.05
        if r_["ci_low"] is not None and r_["ci_high"] is not None:
            return r_["ci_low"] > 0 or r_["ci_high"] < 0
        return False

    ests = [r_["estimate"] for r_ in rows]
    arr = np.array(ests, dtype=float)
    med = float(np.median(arr))
    q1, q3 = (float(v) for v in np.percentile(arr, [25, 75]))
    sig_rows = [r_ for r_ in rows if _sig(r_)]
    psign = _sgn(primary["estimate"])
    flipped = [r_ for r_ in sig_rows if psign != 0 and _sgn(r_["estimate"]) == -psign]
    same = sum(1 for e in ests if psign != 0 and _sgn(e) == psign)
    consistency = round(same / len(rows), 4)
    n_flip = len(flipped)
    if consistency >= 0.95 and n_flip == 0:
        robust, reasons = "robust", [f"符号一致比例 {consistency:.0%} ≥ 95%", "无显著翻转宇宙"]
    elif consistency >= 0.8 and n_flip <= 1:
        robust, reasons = "moderately_robust", [f"符号一致比例 {consistency:.0%} ≥ 80%", f"显著翻转宇宙 {n_flip} 个 ≤ 1"]
    else:
        robust, reasons = "fragile", [f"符号一致比例 {consistency:.0%}（<80% 或翻转 >1）", f"显著翻转宇宙 {n_flip} 个"]
    return {"ok": True, "n_universes": len(rows),
            "estimate_stats": {"min": round(float(arr.min()), 6), "max": round(float(arr.max()), 6),
                               "median": round(med, 6), "q1": round(q1, 6), "q3": round(q3, 6),
                               "iqr": round(q3 - q1, 6)},
            "n_significant": len(sig_rows),
            "significant_ratio": round(len(sig_rows) / len(rows), 4),
            "sign_consistency": consistency,
            "primary_universe": primary["universe"],
            "flipped": [{"universe": r_["universe"], "estimate": round(r_["estimate"], 6),
                         "p": r_["p"]} for r_ in flipped],
            "robustness": robust, "reasons": reasons,
            "note": "稳健性仅基于符号一致与显著翻转；估计值幅度差异见 estimate_stats"}


def effect_size_power_retro(effect: float, n: int, test: str = "two_sample",
                            alpha: float = 0.05, r: float = 0.5) -> dict:
    """事后功效与可信度审视（观测效应 → 功效 / MDE / 所需 N）。

    公式（δ 为标准化效应量，α 为显著性水平，c = t_{1−α/2, ν}）：
      非中心参数 λ 与自由度 ν：
        two_sample（n 为每组）：λ = δ·√(n/2)，ν = 2n − 2
        one_sample：λ = δ·√n，ν = n − 1
        paired（δ 以差值 SD 为单位）：λ = δ·√n，ν = n − 1
        correlated（δ 以单次测量 SD 为单位，相关系数 r）：λ = δ·√(n/(2(1−r)))，ν = n − 1
      事后功效 = P(|T'| > c)，T' ~ 非中心 t(ν, λ)，T' = (Z+λ)/√(V/ν)，Z~N(0,1)，V~χ²_ν，
        用 Gauss–Legendre 数值积分（见 _nc_t_power）。
      近似 p 值 = 2·(1 − F_t(λ; ν))（观测 t 统计量 = λ 时）。
      MDE（功效 0.8）= 使功效(δ) = 0.8 的 δ，对 δ 二分求解。
      所需 N（功效 0.8）= 使功效(N) ≥ 0.8 的最小 N（口径同 n），倍增定界后二分。
    警示：观测效应固定时，事后功效 ≥ 0.5 ⇔ p ≤ α——它与 p 值一一对应，不提供额外信息
      （Hoenig & Heisey 2001）；有用的是 MDE 与所需 N。

    参数:
      effect: 标准化效应量（Cohen's d / d_z）
      n: 样本量（two_sample 为每组；其余为对数/个数）
      test: two_sample | one_sample | correlated | paired
      alpha: 显著性水平，越界夹取到 (0,1)
      r: 仅 correlated 使用，两次测量的相关系数（默认 0.5，须在 (−1,1)）

    返回:
      ok: bool
      error: str（失败时）
      test, effect, n, alpha: 输入回显（effect 取绝对值）
      lambda_ncp: 非中心参数；df: 自由度
      post_hoc_power: 观测效应在样本量下的事后功效
      p_value_approx: 对应的近似双侧 p 值（展示一一对应）
      sensitivity: {half, three_quarter}，真实效应为观测值 50% / 75% 时的功效
      mde_80: 功效 0.8 的最小可检测效应（与 effect 同单位）
      n_required_80: 检出观测效应（功效 0.8）所需样本量（口径同 n）；n_total_required: two_sample 时为 2 倍
      n_ratio: n_required_80 / n
      warning: str，事后功效信息局限的警示
      interpretation: str
    """
    if isinstance(effect, bool):
        return {"ok": False, "error": "effect 须为数值"}
    try:
        effect_f = float(effect)
    except (TypeError, ValueError):
        return {"ok": False, "error": "effect 须为数值"}
    if not math.isfinite(effect_f):
        return {"ok": False, "error": "effect 须为有限数值"}
    if isinstance(n, bool):
        return {"ok": False, "error": "n 须为数值"}
    try:
        n_f = float(n)
    except (TypeError, ValueError):
        return {"ok": False, "error": "n 须为数值"}
    if not math.isfinite(n_f):
        return {"ok": False, "error": "n 须为有限数值"}
    test = str(test or "two_sample").strip().lower()
    if test not in _TEST_KINDS:
        return {"ok": False, "error": f"test 须为 {'/'.join(_TEST_KINDS)} 之一"}
    try:
        alpha_f = float(alpha)
    except (TypeError, ValueError):
        alpha_f = 0.05
    if not math.isfinite(alpha_f) or not 0.0 < alpha_f < 1.0:
        alpha_f = min(max(alpha_f if math.isfinite(alpha_f) else 0.05, 1e-6), 1.0 - 1e-6)
    try:
        r_f = float(r)
    except (TypeError, ValueError):
        r_f = 0.5
    if test == "correlated" and not -1.0 < r_f < 1.0:
        return {"ok": False, "error": "correlated 检验要求 r 在 (−1,1) 内"}
    n_int = int(math.floor(n_f))
    if n_int < 2:
        return {"ok": False, "error": "n 须 ≥ 2（two_sample 为每组 n）"}
    delta = abs(effect_f)

    def _ncp_df(d: float, nn: int) -> tuple[float, int]:
        if test == "two_sample":
            return d * math.sqrt(nn / 2.0), 2 * nn - 2
        if test == "correlated":
            return d * math.sqrt(nn / (2.0 * (1.0 - r_f))), nn - 1
        return d * math.sqrt(nn), nn - 1  # one_sample / paired

    def _power(d: float, nn: int) -> float:
        lam, df = _ncp_df(d, nn)
        return _nc_t_power(lam, df, alpha_f)

    lam, df = _ncp_df(delta, n_int)
    post_power = _nc_t_power(lam, df, alpha_f)
    p_approx = 1.0 if lam <= 0.0 else min(1.0, max(0.0, 2.0 * (1.0 - _t_cdf(lam, df))))

    # MDE：对 δ 二分
    target = 0.8
    lo, hi = 0.0, max(0.1, delta)
    while _power(hi, n_int) < target and hi < 1e3:
        hi *= 2.0
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        if _power(mid, n_int) < target:
            lo = mid
        else:
            hi = mid
        if hi - lo < 1e-7:
            break
    mde = 0.5 * (lo + hi)

    # 所需 N：倍增定界后二分
    n_req = None
    if delta > 0.0:
        nn = n_int
        while _power(delta, nn) < target and nn < 10_000_000:
            nn *= 2
        if nn < 10_000_000 or _power(delta, nn) >= target:
            lo_n, hi_n = max(2, nn // 2), nn
            while lo_n < hi_n:
                mid = (lo_n + hi_n) // 2
                if _power(delta, mid) >= target:
                    hi_n = mid
                else:
                    lo_n = mid + 1
            n_req = hi_n

    n_ratio = round(n_req / n_int, 3) if n_req else None
    sens = {"half": round(_power(0.5 * delta, n_int), 4) if delta > 0 else alpha_f,
            "three_quarter": round(_power(0.75 * delta, n_int), 4) if delta > 0 else alpha_f}
    warning = ("事后功效与 p 值一一对应：观测效应固定时功效 ≥ 0.5 ⇔ p ≤ α，它不提供 p 值之外的信息，"
               "不能用来解释「不显著是因为功效不足」。真正有用的是 MDE（本研究能检出的最小效应）"
               "与检出观测效应所需的 N。")
    if delta == 0.0:
        interp = "观测效应为 0，事后功效退化为 α；请改用 MDE 判断本设计的分辨能力。"
    elif n_req is None:
        interp = (f"观测效应 d={delta:.3f} 在 n={n_int} 下功效 {post_power:.0%}；"
                  f"MDE(0.8)={mde:.3f}；检出该效应所需 N 超过 10⁷。")
    else:
        interp = (f"观测效应 d={delta:.3f} 在 n={n_int} 下功效 {post_power:.0%}（事后量，不作推断）；"
                  f"MDE(0.8)={mde:.3f}，检出该效应需 n≈{n_req}（约 {n_ratio}×当前）。")
    out = {"ok": True, "test": test, "effect": delta, "n": n_int, "alpha": alpha_f,
           "lambda_ncp": round(lam, 6), "df": df,
           "post_hoc_power": round(post_power, 4),
           "p_value_approx": round(p_approx, 6),
           "sensitivity": sens,
           "mde_80": round(mde, 6), "n_required_80": n_req, "n_ratio": n_ratio,
           "warning": warning, "interpretation": interp}
    if test == "two_sample":
        out["n_total_required"] = None if n_req is None else 2 * n_req
    return out
