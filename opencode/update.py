# -*- coding: utf-8 -*-
"""SciForge 更新器：git pull 源仓 + 重跑 install.py（幂等深合并，不覆盖用户配置）。

方案 B（Agent 自装）下没有 Release zip 资产——科研核心以可编辑方式从源仓装、预配直接从仓库取，
所以「更新」= 把源仓拉到最新 + 用同一个解释器重跑 install.py。

用法：
    python update.py --check              # 只检查不安装（退出码 0=最新 10=有新版 2=检查失败）
    python update.py                      # 检查 + 有新版则拉取并重装
    python update.py --force              # 版本相同也重装（修复安装）
    python update.py --home <dir>         # 覆盖 home（默认 ~/.）

流程：读 ~/.sciforge-opencode/installed.json（当前 commit + python 路径 + 源仓路径）
  → 在源仓目录 git fetch 比对远端 main 与本地 HEAD
  → 有新提交：git pull --ff-only → 调源仓 opencode/install.py --python <记录的 python>
  → 完成后重启 OpenCode 生效。
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

DEFAULT_BRANCH = "main"


def read_installed(home: Path) -> dict:
    """读安装记录；缺失/损坏返回空 dict（视为未知版本）。"""
    try:
        return json.loads((home / ".sciforge-opencode" / "installed.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def _git(args: list[str], cwd: Path, timeout: int = 60) -> str | None:
    """跑 git 命令，返回 stdout（strip）；失败返回 None。"""
    try:
        r = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout)
    except Exception:  # noqa: BLE001 — git 不存在/超时
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def check(home: Path) -> dict:
    """检查更新。返回 {status, current, latest, behind, reason}。
    status: up-to-date | available | unknown（无安装记录/无 git/网络失败）"""
    inst = read_installed(home)
    src = inst.get("source")
    if not src or not Path(src).is_dir():
        return {"status": "unknown", "current": "", "latest": "", "behind": 0,
                "reason": "未找到安装记录或源仓目录（~/.sciforge-opencode/installed.json 的 source 字段）"}
    srcp = Path(src)
    cur = _git(["rev-parse", "--short", "HEAD"], srcp)
    if not cur:
        return {"status": "unknown", "current": "", "latest": "", "behind": 0,
                "reason": f"{srcp} 不是 git 仓库"}
    if _git(["fetch", "origin", DEFAULT_BRANCH], srcp, timeout=120) is None:
        return {"status": "unknown", "current": cur, "latest": "", "behind": 0,
                "reason": "git fetch 失败（无网络或无权限），不影响使用"}
    latest = _git(["rev-parse", "--short", f"origin/{DEFAULT_BRANCH}"], srcp)
    if not latest:
        return {"status": "unknown", "current": cur, "latest": "", "behind": 0,
                "reason": f"远端没有 {DEFAULT_BRANCH} 分支"}
    counts = _git(["rev-list", "--left-right", "--count", f"HEAD...origin/{DEFAULT_BRANCH}"], srcp)
    try:
        behind = int(counts.split()[1]) if counts else 0
    except (ValueError, IndexError):
        behind = 0
    if behind == 0:
        return {"status": "up-to-date", "current": cur, "latest": latest, "behind": 0}
    return {"status": "available", "current": cur, "latest": latest, "behind": behind}


def apply_update(home: Path, force: bool = False) -> int:
    """git pull + 重跑 install.py；返回进程退出码。"""
    r = check(home)
    if r["status"] == "unknown":
        print(f"✗ 无法检查更新：{r.get('reason', '')}")
        return 2
    if r["status"] == "up-to-date" and not force:
        print(f"✓ 已是最新（{r['latest']}），无需更新")
        return 0
    inst = read_installed(home)
    srcp = Path(inst.get("source", ""))
    py = inst.get("python") if inst.get("python") and Path(str(inst.get("python"))).is_file() else sys.executable

    if r["status"] == "available":
        print(f"↓ 拉取源仓更新（本地 {r['current']} → 远端 {r['latest']}，落后 {r['behind']} 个提交）…")
        out = _git(["pull", "--ff-only", "origin", DEFAULT_BRANCH], srcp, timeout=180)
        if out is None:
            print("✗ git pull 失败（可能有本地改动）：到源仓目录执行 git status 查看后重试")
            return 1
    else:
        print(f"（--force：{r['current']} 相同版本重装）")

    installer = srcp / "opencode" / "install.py"
    if not installer.is_file():
        print(f"✗ 源仓缺 opencode/install.py：{installer}")
        return 1
    print("幂等重装（深合并，不覆盖你已有的配置）…")
    rc = subprocess.run([str(py), str(installer), "--python", str(py), "--home", str(home)]).returncode
    if rc == 0:
        print(f"\n✓ 已更新到 {r['latest']}")
        print("  重启 OpenCode（或重新打开会话）后新工具生效。")
    else:
        print(f"✗ install.py 退出码 {rc}——预配未变，可重试或报告 issue")
    return rc


def main() -> int:
    ap = argparse.ArgumentParser(description="SciForge 更新器（git pull 源仓 + 重跑 install.py）")
    ap.add_argument("--check", action="store_true", help="只检查不安装（退出码 0=最新 10=有新版 2=失败）")
    ap.add_argument("--force", action="store_true", help="版本相同也重装（修复安装）")
    ap.add_argument("--home", default=str(Path.home()))
    a = ap.parse_args()
    home = Path(a.home).expanduser()

    if a.check:
        r = check(home)
        if r["status"] == "up-to-date":
            print(f"✓ 已是最新（{r['latest']}）")
            return 0
        if r["status"] == "available":
            print(f"🆕 有新版（本地 {r['current']} → 远端 {r['latest']}，落后 {r['behind']} 个提交）。"
                  "运行不带 --check 的 update.py 升级。")
            return 10
        print(f"· 更新检查不可用：{r.get('reason', '')}")
        return 2
    return apply_update(home, force=a.force)


if __name__ == "__main__":
    raise SystemExit(main())
