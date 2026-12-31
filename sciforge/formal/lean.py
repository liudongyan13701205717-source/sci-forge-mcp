"""Lean 4 形式化验证：定位 lean 可执行文件、真实校验、定理骨架、学科适用名单。

设计文档：docs/superpowers/specs/2026-12-13-lean4-formal-verification-design.md
约束：stdlib only；Lean 未安装时走结构化降级，不抛异常。
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

__all__ = [
    "find_lean",
    "lean_check",
    "lean_prove",
    "lean_scaffold",
    "parse_diagnostics",
    "is_lean_capable",
    "LEAN_CAPABLE_DISCIPLINES",
]

_THEOREM_NAMES = ("theorem", "lemma", "example", "def")
_DIAG_RE = re.compile(
    r"^(?:.*\.lean):(\d+):(\d+):\s+(error|warning|information):\s?(.*)$",
    re.MULTILINE,
)


def _has_sorry(code: str) -> bool:
    """证明体是否含 sorry/admit（未完成证明占位）。"""
    body = re.sub(r"--[^\n]*", "", code)
    return bool(re.search(r"\b(sorry|admit)\b", body))


_CORE_NOTATION = {
    "ℕ": "Nat", "ℝ": "Real", "ℚ": "Rat", "ℤ": "Int", "𝔹": "Bool", "∅": "∅",
}


def _normalize_core_notation(code: str) -> str:
    """把 Mathlib 风格的 Unicode 记号替换为 Lean core 等价写法（本工具链无 Mathlib 时 ℕ/ℝ 等未定义）。"""
    out = code
    for k, v in _CORE_NOTATION.items():
        if k == v:
            continue
        out = re.sub(rf"(?<![A-Za-z0-9_]){re.escape(k)}(?![A-Za-z0-9_])", v, out)
    return out


def _needs_mathlib_hint(code: str) -> str:
    """检测依赖 Mathlib 的常见写法，返回提示文本（空串=无需提示）。"""
    hits = []
    if re.search(r"\b(sq_nonneg|nlinarith|linarith|ring|norm_num|positivity|polyrith|field_simp|tauto|aesop|mathlib)\b", code):
        hits.append("Mathlib 战术/引理（nlinarith/linarith/ring/norm_num/sq_nonneg 等）")
    if re.search(r"(?<![A-Za-z_])≥|≤", code):
        hits.append("Unicode 不等号 ≥ ≤（core 里可用 >= <= 或 `Ge`/`Le`）")
    return ("；依赖 " + "、".join(hits)) if hits else ""


def lean_prove(name: str, proposition: str, proof: str = "", timeout: int = 90) -> dict:
    """编译并验证一条 Lean 4 命题/证明：命题类型 + 证明体 → 真 Lean 编译器检查。

    自动把 Mathlib 风格记号（ℕ/ℝ/ℤ/ℚ）替换为 Lean core 等价（Nat/Real/Int/Rat）；
    检测到 Mathlib 专属战术/引理时在 message 里给出提示（本工具链无 Mathlib）。
    返回键：ok（编译通过）/ verified（ok 且诊断无 error）/ proof_complete（verified 且无 sorry/admit）
    / degraded / timed_out / diagnostics / lean_version / code / message。
    """
    nm = re.sub(r"[^A-Za-z0-9_]", "_", str(name or "claim")).strip("_") or "claim"
    if not re.match(r"[A-Za-z_]", nm):
        nm = "p_" + nm
    prop = str(proposition or "").strip()
    if not prop:
        return {"ok": False, "verified": False, "proof_complete": False, "degraded": False,
                "timed_out": False, "diagnostics": [], "lean_version": None, "code": "",
                "message": "proposition（Lean 命题类型）不能为空，例如 `∀ n : Nat, n + 0 = n`"}
    prf = str(proof or "").strip()
    body = prf if prf else "sorry"
    # 证明体若以 `:=` 开头则视为完整声明体
    if prf.startswith(":="):
        code = f"theorem {nm} : {prop} {prf}\n"
    elif prf and re.match(r"^(by|fun|match|let|have|intro|rfl)\b", prf):
        code = f"theorem {nm} : {prop} := {prf}\n"
    else:
        code = f"theorem {nm} : {prop} := by\n  {body}\n" if prf else f"theorem {nm} : {prop} := by sorry\n"
    code = _normalize_core_notation(code)
    res = lean_check(code, timeout=timeout)
    has_sorry = _has_sorry(code)
    hint = _needs_mathlib_hint(code) if not res.get("ok") else ""
    out = {"ok": bool(res.get("ok")), "verified": bool(res.get("ok")),
           "proof_complete": bool(res.get("ok")) and not has_sorry and bool(prf),
           "degraded": bool(res.get("degraded")), "timed_out": bool(res.get("timed_out")),
           "diagnostics": res.get("diagnostics", []), "lean_version": res.get("lean_version"),
           "code": code, "message": res.get("message", "")}
    if hint:
        out["message"] = (out["message"] + hint + "；本工具链为 Lean core（无 Mathlib），"
                          "请改用 core 引理/战术（如 omega、Nat.add_comm、le_refl）或安装 Mathlib")
        out["needs_mathlib"] = True
    elif out["ok"] and has_sorry:
        out["message"] = "命题类型合法、编译通过，但证明仍含 sorry（未完成）"
    elif out["ok"]:
        out["message"] = "证明完整通过 Lean 编译器校验"
    return out


def parse_diagnostics(text: str) -> list[dict]:
    """解析 Lean 4 编译输出为结构化诊断列表。

    识别 ``file.lean:line:col: severity: message``（error/warning/information）。
    """
    out: list[dict] = []
    for m in _DIAG_RE.finditer(text or ""):
        out.append({
            "severity": m.group(3),
            "line": int(m.group(1)),
            "col": int(m.group(2)),
            "message": m.group(4).strip(),
        })
    return out


def _marker_path() -> Path:
    """共享工具链标记文件（monkeypatch 目标；桌面安装器与 MCP 共用）。"""
    return Path.home() / ".sciforge-desktop" / "toolchains" / "installed.json"


def find_lean() -> str | None:
    """定位 lean：① 标记文件点名的共享工具链 ② PATH ③ elan 默认位置。未找到返回 None。"""
    try:
        marker = _marker_path()
        if marker.is_file():
            import json
            data = json.loads(marker.read_text(encoding="utf-8"))
            lean = data.get("lean", "")
            if lean and Path(lean).is_file():
                return lean
    except (OSError, ValueError):
        pass
    exe = shutil.which("lean")
    if exe:
        return exe
    home = Path.home() / ".elan" / "bin"
    for name in ("lean.exe", "lean"):
        p = home / name
        if p.is_file():
            return str(p)
    return None


def _lean_version(lean: str) -> str | None:
    try:
        r = subprocess.run([lean, "--version"], capture_output=True, text=True, timeout=30)
        line = (r.stdout or "").strip().splitlines()
        return line[0] if line else None
    except Exception:
        return None


def lean_check(code: str, timeout: int = 60) -> dict:
    """把 Lean 4 代码写入临时文件并调用 lean CLI 校验。

    返回结构化结果，键固定为：
    ok / degraded / timed_out / diagnostics / elapsed_ms / lean_version / message。
    纯 Lean 4 core 环境（无 mathlib）。
    """
    result: dict = {
        "ok": False,
        "degraded": False,
        "timed_out": False,
        "diagnostics": [],
        "elapsed_ms": 0,
        "lean_version": None,
        "message": "",
    }
    lean = find_lean()
    if not lean:
        result["degraded"] = True
        result["message"] = "未检测到 Lean 4 工具链（lean 不在 PATH，也未安装于 ~/.elan/bin）。" \
                            "安装方式：winget install Lean.Elan 后运行 elan toolchain install stable。"
        return result
    result["lean_version"] = _lean_version(lean)
    path = ""
    start = time.monotonic()
    try:
        with tempfile.NamedTemporaryFile(
            "w", suffix=".lean", delete=False, encoding="utf-8"
        ) as f:
            f.write(code)
            path = f.name
        try:
            r = subprocess.run(
                [lean, path], capture_output=True, text=True,
                timeout=timeout, encoding="utf-8", errors="replace",
            )
        except subprocess.TimeoutExpired:
            result["timed_out"] = True
            result["message"] = f"Lean 校验超时（>{timeout}s）"
            return result
        text = (r.stderr or "") + "\n" + (r.stdout or "")
        result["diagnostics"] = parse_diagnostics(text)
        has_error = any(d["severity"] == "error" for d in result["diagnostics"])
        result["ok"] = r.returncode == 0 and not has_error
        if result["ok"]:
            result["message"] = "校验通过"
        else:
            first = result["diagnostics"][0] if result["diagnostics"] else None
            result["message"] = (
                f"第 {first['line']} 行：{first['message']}" if first
                else f"lean 退出码 {r.returncode}"
            )
        return result
    except Exception as e:  # noqa: BLE001 —— 结构化降级，绝不外抛
        result["degraded"] = True
        result["message"] = f"lean 调用失败：{e}"
        return result
    finally:
        if path:
            try:
                os.unlink(path)
            except OSError:
                pass
        result["elapsed_ms"] = int((time.monotonic() - start) * 1000)


# 适用 Lean 4 形式化验证的学科（以 get_discipline 的 name 键为准，当次清单核对于 2026-12-13）。
# 判据：学科核心产出包含可形式化的定义/定理/证明/算法/模型推理。
LEAN_CAPABLE_DISCIPLINES = frozenset({
    # 数学
    "mathematics",
    "pure_mathematics",
    "applied_mathematics",
    "mathematical_sciences",
    "other_mathematical_sciences",
    "algebra",
    "analysis",
    "combinatorics",
    "geometry",
    "graph_theory",
    "number_theory",
    "numerical_analysis",
    "numerical_and_computational_mathematics",
    # 计算机科学与逻辑
    "computer_science",
    "theoretical_computer_science",
    "theory_of_computation",
    "logic",
    "cryptography",
    "quantum_computing",
    "other_information_and_computing_sciences",
    # 统计与运筹
    "statistics",
    "mathematical_statistics",
    "optimization",
    "operational_research",
    "actuarial_science",
    # 物理部分（理论方向）
    "physics",
})


def is_lean_capable(name: str) -> bool:
    """学科 name 是否适用 Lean 4 形式化验证。"""
    return name in LEAN_CAPABLE_DISCIPLINES


def lean_scaffold(statement: str, context: str = "", proposition: str = "", name: str = "") -> str:
    """把定理陈述转成 Lean 4 定理骨架（:= by sorry，供人工/Agent 补证明）。

    纯文本转换，不联网、不调 LLM。statement 为空时抛 ValueError。
    - proposition 给出 Lean 命题类型（如 `∀ n : Nat, n + 0 = n`）→ 生成该命题的骨架（真骨架）；
    - 否则把 statement 里可识别的 `theorem/lemma` 行原样采用（如传入的是 Lean 代码或含命题）；
    - 都识别不到时仍输出 `theorem scaffold_theorem : True := by sorry`，并在注释说明需补写命题。
    """
    text = (statement or "").strip()
    if not text:
        raise ValueError("statement 不能为空")
    nm = re.sub(r"[^A-Za-z0-9_]", "_", str(name or "scaffold_theorem")).strip("_") or "scaffold_theorem"
    if not re.match(r"[A-Za-z_]", nm):
        nm = "p_" + nm
    prop = str(proposition or "").strip()
    embedded = re.search(r"^\s*(?:theorem|lemma|example)\s+(\w+)?\s*(.*?)\s*:=\s*by\s+sorry\s*$",
                         text, re.M | re.S)
    lines = [
        "-- Lean 4 定理骨架（由 sciforge lean_scaffold 生成）",
        "-- 陈述：" + text.replace("\n", " "),
    ]
    if context.strip():
        lines.append("-- 背景：" + context.strip().replace("\n", " "))
    lines += [
        "-- 注意：`sorry` 是占位符，补完证明后 Lean 仍会提示 axiom 依赖，",
        "--       可用 `#print axioms <名>` 检查是否真正证明；也可用 lean_prove 直接编译校验。",
    ]
    if embedded and (embedded.group(2) or "").strip():
        head = (embedded.group(1) or nm)
        lines.append(f"theorem {head} {embedded.group(2).strip()} := by sorry")
    elif prop:
        lines.append(f"theorem {nm} : {prop} := by sorry")
    else:
        lines.append(f"theorem {nm} : True := by sorry")
    return "\n".join(lines) + "\n"
