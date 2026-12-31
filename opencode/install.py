# -*- coding: utf-8 -*-
"""SciForge 精简安装器（方案 B：用户自装 OpenCode，本脚本只预配内容）。

用法：
    python install.py --python <python.exe> [--home ~] [--skip-core] [--skip-deps]

<python.exe> 是用来跑 MCP server 的解释器（3.10+；建议独立 venv）。

做的事（每步打印 [n/5]）：
  1. 预配文件 → ~/.sciforge-opencode/（plugins/ 与 mcp/bing-rss-search/）
  2. pip 依赖 → 该解释器：mcp<2 pymupdf numpy（清华→阿里→官方镜像回退）
  3. 科研核心 → 该解释器：pip install -e <源仓根>（本文件的上级目录）
  4. OpenCode 配置 → ~/.config/opencode/：opencode.jsonc 深合并（保留用户已有键）+ skills/（并清理旧版斜杠命令）
  5. 安装记录 ~/.sciforge-opencode/installed.json（含 source / python，供 update.py 用）+ update.py

不做：不下载/检测 OpenCode 客户端、不建快捷方式、不弹安装器。
设计原则：
  - 幂等：重复执行不重复添加、不覆盖用户已有 MCP / permission / provider 等配置
  - pip 锁 mcp<2（mcp 2.x 改了 FastMCP API）；任何一步失败都打印手动命令，不静默吞错
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent  # <源仓根>/opencode/
SRC_ROOT = HERE.parent  # 源仓根：pyproject.toml 所在，pip install -e 的目标，也是 installed.json 的 source
PRESET = HERE / "preset"
IGNORE = shutil.ignore_patterns("__pycache__", ".git", "node_modules")
DEPS = ["mcp<2", "pymupdf", "numpy"]
# 旧版预配曾安装到 ~/.config/opencode/commands/ 的 11 个斜杠命令；现改为纯自然语言技能，升级时只清理这些同名文件。
LEGACY_COMMANDS = (
    "data.md", "dead.md", "exp.md", "gaps.md", "hypo.md", "latex.md",
    "paper.md", "review.md", "sciforge-update.md", "sprint.md", "write.md",
)

PIP_MIRRORS = [
    "https://pypi.tuna.tsinghua.edu.cn/simple",
    "https://mirrors.aliyun.com/pypi/simple/",
    "https://pypi.org/simple",
]


def _has_pip(py: Path) -> bool:
    try:
        r = subprocess.run([str(py), "-c", "import pip"], capture_output=True, timeout=60, check=False)
        return r.returncode == 0
    except Exception:  # noqa: BLE001
        return False


def _ensure_pip(py: Path) -> bool:
    """解释器没装 pip（uv 建的 venv 常见）→ 用标准库 ensurepip 引导一次；仍没有则返回 False。"""
    if _has_pip(py):
        return True
    print("      解释器缺 pip，尝试 ensurepip 引导 …", flush=True)
    try:
        subprocess.run([str(py), "-m", "ensurepip", "--upgrade"], capture_output=True, timeout=180, check=False)
    except Exception:  # noqa: BLE001
        pass
    if _has_pip(py):
        print("      pip 已就绪", flush=True)
        return True
    print("      ✗ 该解释器没有 pip 且 ensurepip 失败。手动执行其一：", flush=True)
    print(f'        "{py}" -m ensurepip --upgrade    或    uv pip install --python "{py}" <包名>', flush=True)
    return False


def pip_install(py: Path, pkgs: list[str], timeout: int = 300) -> bool:
    """装依赖：国内镜像优先（清华→阿里→官方），单镜像限时防卡死（安装"卡住"的主因）。"""
    if not _ensure_pip(py):
        print(f"        {manual_pip(py, pkgs)}", flush=True)
        return False
    print(f"      pip 安装 {' '.join(pkgs)}（镜像自动回退）…", flush=True)
    for url in PIP_MIRRORS:
        host = url.split("/")[2]
        try:
            r = subprocess.run([str(py), "-m", "pip", "install", "-q", "--timeout", "15",
                                "-i", url, *pkgs], check=False, timeout=timeout, capture_output=True)
        except subprocess.TimeoutExpired:
            print(f"      ⚠ 镜像 {host} 超时（{timeout}s），换下一个", flush=True)
            continue
        if r.returncode == 0:
            print(f"      依赖就绪（{host}）", flush=True)
            return True
        tail = (r.stderr or r.stdout or b"").decode(errors="replace")[-200:].strip()
        print(f"      ⚠ 镜像 {host} 失败（rc={r.returncode}）：{tail}", flush=True)
    print("      ✗ 所有镜像均失败。预配仍会写入；联网后手动执行：", flush=True)
    print(f"        {manual_pip(py, pkgs)}", flush=True)
    return False


def manual_pip(py: Path, pkgs: list[str]) -> str:
    """给用户复制用的手动 pip 命令：含 <>|& 或空格的参数加引号（cmd 下 `mcp<2` 的 < 是重定向符）。"""
    def q(s: str) -> str:
        return f'"{s}"' if re.search(r'[<>|&\s]', s) else s
    return f'"{py}" -m pip install {" ".join(q(p) for p in pkgs)}'


def render(text: str, ctx: dict[str, str]) -> str:
    for k, v in ctx.items():
        text = text.replace("{{" + k + "}}", v)
    return text


def jsonc_loads(s: str) -> dict:
    """容忍 // 与 /* */ 注释、尾逗号的 JSON 解析（字符串内的 // 与 {file:...} 不受影响）。"""
    out, i, n = [], 0, len(s)
    while i < n:
        c = s[i]
        if c == '"':  # 整段复制字符串字面量（跳过转义引号）
            j = i + 1
            while j < n and s[j] != '"':
                j += 2 if s[j] == "\\" else 1
            out.append(s[i:j + 1])
            i = j + 1
        elif c == "/" and s[i + 1:i + 2] == "/":
            i = s.find("\n", i)
            i = n if i < 0 else i
        elif c == "/" and s[i + 1:i + 2] == "*":
            j = s.find("*/", i + 2)
            i = n if j < 0 else j + 2
        else:
            out.append(c)
            i += 1
    s = re.sub(r",\s*([}\]])", r"\1", "".join(out))  # 尾逗号
    return json.loads(s)


def jsonc_load(path: Path) -> dict:
    return jsonc_loads(path.read_text(encoding="utf-8-sig"))


def _deep_merge(dst: dict, src: dict) -> dict:
    """深合并（不改入参）：dict 逐 key 递归；list 追加去重（保序）；其余 src 覆盖同名 dst。"""
    res = dict(dst)
    for k, v in src.items():
        old = res.get(k)
        if isinstance(old, dict) and isinstance(v, dict):
            res[k] = _deep_merge(old, v)
        elif isinstance(old, list) and isinstance(v, list):
            res[k] = old + [x for x in v if x not in old]
        else:
            res[k] = v
    return res


# mcp.servers.<name> 下这些键的 list 语义是「整体替换」：用户已有 command 时若走追加，
# 会把我们的解释器路径拼到用户命令后面（如 [py, "-m", "sciforge.server", py]），命令坏掉。
_REPLACE_LIST_KEYS = ("command", "args")


def _merge_plugins(cur: list, ours: list) -> list:
    """plugins 数组按路径尾段去重：用户可能已用别的方式装了同名插件（如 npm node_modules/superpowers）。"""
    res = list(cur or [])
    tails = {re.split(r"[\\/]", str(p).rstrip("/\\"))[-1] for p in res}
    for p in ours:
        tail = re.split(r"[\\/]", p.rstrip("/\\"))[-1]
        if tail not in tails:
            tails.add(tail)
            res.append(p)
    return res


def merge_config(existing: dict, ours: dict) -> dict:
    """我们的预配合并进用户配置：mcp.servers / permission 等逐 key 合并（同名以我们为准），
    其余字段（provider / shell / agents …）原样保留用户。

    mcp.servers.<name> 的 command/args 走整体替换（见 _REPLACE_LIST_KEYS）。"""
    res = _deep_merge(existing or {}, {k: v for k, v in ours.items() if k != "plugins"})
    # mcp.servers.*.command 等：整体替换，不追加
    ex_servers = (existing or {}).get("mcp", {}).get("servers", {})
    our_servers = ours.get("mcp", {}).get("servers", {})
    for name, cfg in our_servers.items():
        if not isinstance(cfg, dict):
            continue
        for key in _REPLACE_LIST_KEYS:
            if isinstance(cfg.get(key), list) and isinstance(ex_servers.get(name, {}).get(key), list):
                res["mcp"]["servers"][name][key] = list(cfg[key])
    if isinstance(ours.get("plugins"), list):
        res["plugins"] = _merge_plugins(res.get("plugins") or [], ours["plugins"])
    return res


def _dump(obj: dict) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2) + "\n"


def write_config(cfg_path: Path, ours: dict) -> None:
    """把预配写进 opencode.jsonc：不存在→直接写；存在→解析→深合并→有变化才写回（写回前备份 .bak 保留用户原文）；
    解析失败→备份 .bak 后写新文件。"""
    if not cfg_path.is_file():
        cfg_path.parent.mkdir(parents=True, exist_ok=True)
        cfg_path.write_text(_dump(ours), encoding="utf-8")
        print("      opencode.jsonc: 新建", flush=True)
        return
    bak = cfg_path.with_suffix(".jsonc.bak")
    try:
        existing = jsonc_load(cfg_path)
    except Exception as e:  # noqa: BLE001
        shutil.copy2(cfg_path, bak)
        cfg_path.write_text(_dump(ours), encoding="utf-8")
        print(f"      ⚠ 现有 opencode.jsonc 解析失败（{e}），原文已备份为 {bak.name}，已写入新配置", flush=True)
        return
    merged = merge_config(existing, ours)
    if merged == existing:
        print("      opencode.jsonc: 已包含全部预配，未改动", flush=True)
        return
    shutil.copy2(cfg_path, bak)
    cfg_path.write_text(_dump(merged), encoding="utf-8")
    print(f"      opencode.jsonc: 已深合并（用户已有键全部保留，原文备份为 {bak.name}）", flush=True)


def install_files(sf_home: Path) -> list[str]:
    """预配文件 → ~/.sciforge-opencode/：plugins/（sciforge-panel、superpowers）与 mcp/bing-rss-search/。"""
    done = []
    for sub in ("plugins", "mcp"):
        src, dst = PRESET / sub, sf_home / sub
        dst.mkdir(parents=True, exist_ok=True)
        names = []
        for item in sorted(src.iterdir()) if src.is_dir() else []:
            if item.is_dir():
                shutil.copytree(item, dst / item.name, dirs_exist_ok=True, ignore=IGNORE)
                names.append(item.name)
        if not names:
            print(f"      ⚠ 预配缺 {sub}/，跳过", flush=True)
        done.append(str(dst))
        print(f"      {sub}: {len(names)} 个（{', '.join(names)}）", flush=True)
    return done


def cleanup_legacy_commands(oc_cfg: Path) -> int:
    """删除旧版预装配的 11 个斜杠命令文件（仅同名文件），返回清理数量；用户自建命令不动。"""
    cmd_dir = oc_cfg / "commands"
    n_cleaned = 0
    for name in LEGACY_COMMANDS:
        f = cmd_dir / name
        if f.is_file():
            f.unlink()
            n_cleaned += 1
    return n_cleaned


def install_skills(oc_cfg: Path) -> int:
    """preset/.opencode/skills/* → ~/.config/opencode/skills/（纯自然语言触发）。只覆盖同名项，用户其他技能不动。"""
    src = PRESET / ".opencode" / "skills"
    skill_dst = oc_cfg / "skills"
    skill_dst.mkdir(parents=True, exist_ok=True)
    n_skill = 0
    for d in sorted(p for p in src.iterdir() if p.is_dir()):
        shutil.copytree(d, skill_dst / d.name, dirs_exist_ok=True, ignore=IGNORE)
        n_skill += 1
    return n_skill


def _git_head(root: Path) -> str:
    """源仓当前 commit 短 sha（面板据此比对远端判断有无更新）；无 git/非仓库返回空串。"""
    try:
        r = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=str(root),
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15)
        return r.stdout.strip() if r.returncode == 0 else ""
    except Exception:  # noqa: BLE001
        return ""


def version() -> str:
    """版本：读源仓 pyproject.toml 的 version；缺失按 dev。"""
    try:
        m = re.search(r'^version\s*=\s*"([^"]+)"', (SRC_ROOT / "pyproject.toml").read_text(encoding="utf-8"), re.M)
        return m.group(1) if m else "dev"
    except OSError:
        return "dev"


def verify(py: Path) -> tuple[bool, str]:
    """只验证科研核心可导入（其余 MCP 由 OpenCode 拉起，不影响安装完成）。"""
    try:
        r = subprocess.run([str(py), "-c", "import sciforge.server"], capture_output=True,
                           timeout=90, cwd=str(SRC_ROOT), check=False)
    except Exception as e:  # noqa: BLE001
        return False, str(e)
    if r.returncode == 0:
        return True, ""
    return False, (r.stderr or r.stdout or b"").decode(errors="replace")[-200:].strip()


def main(argv: list[str] | None = None) -> int:
    for s in (sys.stdout, sys.stderr):  # Windows 管道/GBK 控制台下也能打印中文与符号
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass
    ap = argparse.ArgumentParser(description="SciForge 精简安装器：装科研核心 + 预配（不碰 OpenCode 客户端本体）")
    ap.add_argument("--python", required=True, help="跑 MCP server 的解释器（python.exe 路径，3.10+）")
    ap.add_argument("--home", default=str(Path.home()), help="home 目录（默认 ~）")
    ap.add_argument("--skip-core", action="store_true", help="不装科研核心（只装预配）")
    ap.add_argument("--skip-deps", action="store_true", help=f"不 pip 安装依赖（{' '.join(DEPS)}）")
    a = ap.parse_args(argv)

    py = Path(a.python).expanduser()
    if not py.is_file():
        found = shutil.which(a.python)
        if not found:
            print(f"✗ 找不到解释器：{a.python}（请给 python.exe 的完整路径）", flush=True)
            return 2
        py = Path(found)
    py = Path(os.path.abspath(py))
    home = Path(os.path.abspath(Path(a.home).expanduser()))
    if not (PRESET / "opencode.jsonc").is_file():
        print(f"✗ 找不到预配目录 {PRESET}（install.py 需与 preset/ 同级）", flush=True)
        return 2

    sf_home = home / ".sciforge-opencode"
    oc_cfg = home / ".config" / "opencode"
    installed: list[str] = []
    print(f"解释器：{py}\n源仓：  {SRC_ROOT}\nhome：  {home}", flush=True)

    # ── 1. 预配文件 ──
    print(f"[1/5] 安装预配文件 → {sf_home} …", flush=True)
    installed += install_files(sf_home)

    # ── 2. 依赖 ──
    if a.skip_deps:
        print("[2/5] 跳过依赖安装（--skip-deps）", flush=True)
    else:
        print("[2/5] pip 安装依赖 …", flush=True)
        pip_install(py, DEPS)

    # ── 3. 科研核心（可编辑安装，源仓即代码）──
    if a.skip_core:
        print("[3/5] 跳过科研核心（--skip-core）", flush=True)
    else:
        print(f"[3/5] 安装科研核心（pip install -e {SRC_ROOT}）…", flush=True)
        if not pip_install(py, ["-e", str(SRC_ROOT)]):
            print("      （核心未装上，预配仍会写入；装好后重启 OpenCode 即可）", flush=True)

    # ── 4. OpenCode 配置：opencode.jsonc 深合并 + 技能（清理旧斜杠命令）──
    print(f"[4/5] 写 OpenCode 配置 → {oc_cfg} …", flush=True)
    ctx = {
        "PYTHON": py.as_posix(),
        "SCIFORGE_PYTHON": py.as_posix(),
        "SCIFORGE_CORE": SRC_ROOT.as_posix(),
        "PRESET": sf_home.as_posix(),
        "USER_HOME": home.as_posix(),
        "OC_HOME": (sf_home / "plugins").as_posix(),
    }
    ours = jsonc_loads(render((PRESET / "opencode.jsonc").read_text(encoding="utf-8"), ctx))
    write_config(oc_cfg / "opencode.jsonc", ours)
    installed.append(str(oc_cfg / "opencode.jsonc"))
    n_cleaned = cleanup_legacy_commands(oc_cfg)
    print(f"      旧斜杠命令清理：移除 {n_cleaned} 个旧命令文件（仅旧版 11 个同名文件）", flush=True)
    n_skill = install_skills(oc_cfg)
    installed.append(str(oc_cfg / "skills"))
    print(f"      skills: {n_skill} 个（自然语言触发）→ skills/", flush=True)

    # ── 5. 安装记录 + 更新器 ──
    print("[5/5] 写安装记录与更新器 …", flush=True)
    sf_home.mkdir(parents=True, exist_ok=True)
    rec = sf_home / "installed.json"
    rec.write_text(json.dumps({"version": version(), "python": str(py), "source": str(SRC_ROOT),
                               "commit": _git_head(SRC_ROOT), "installed": installed},
                              ensure_ascii=False, indent=1), encoding="utf-8")
    upd_src = HERE / "update.py"
    if upd_src.is_file():
        shutil.copy2(upd_src, sf_home / "update.py")
        print(f"      update.py → {sf_home / 'update.py'}", flush=True)
    print(f"      installed.json → {rec}", flush=True)

    # ── 验证 ──
    print("\n验证：", flush=True)
    ok, tail = verify(py)
    print(f"  sci-forge 核心        {'OK' if ok else 'FAIL ' + tail}", flush=True)
    if not ok and not a.skip_core:
        print(f"  手动安装核心后重试：{manual_pip(py, ['-e', str(SRC_ROOT)])}", flush=True)
    print("\n完成。下一步：重启 OpenCode，直接对它说：『我有一个想法：……，帮我推导并设计实验验证』",
          flush=True)
    return 0 if (ok or a.skip_core) else 1


if __name__ == "__main__":
    sys.exit(main())
