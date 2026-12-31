---
name: sciforge-upkeep
description: 当用户说「升级 sci-forge」「更新 sci-forge」「重装预配」「修复 sci-forge 安装」，或问 sci-forge 是否有新版本、想重新安装预配时使用。纯自然语言触发，不需要斜杠命令。
---

# SciForge Upkeep — 升级 / 重装 / 修复预配

用户在对话里用自然语言提出升级、更新、重装预配或修复 sci-forge 安装时，按以下步骤执行
（bash 语法，路径一律用绝对路径；全程不让用户手工敲命令）。

## 铁律（不得违反）

1. **不动 OpenCode 客户端本体**：不下载、不替换、不修复用户的 OpenCode 客户端，不建快捷方式，不启动任何客户端安装器。
2. **不覆盖用户配置**：`opencode.jsonc` 只由 `install.py` 幂等深合并（自动备份 `.bak`），不要手工改写用户配置。
3. **如实汇报**：把 `update.py` 的关键输出原文转述给用户；失败就说清原因与下一步，不假装成功。

## 升级流程

1. **读安装记录** `~/.sciforge-opencode/installed.json`，取出 `source`（源仓目录）与 `python`（装预配用的 venv 解释器绝对路径）。
   - 若文件不存在或缺 `source` / `python`：告诉用户未找到安装记录，请按仓库 `opencode/INSTALL.md` 先完成安装，然后结束。
2. **先检查更新**（把 `<python>` 换成上一步读到的 `python`）：
   ```bash
   <python> ~/.sciforge-opencode/update.py --check
   ```
   看退出码与输出：
   - **退出码 0**：已是最新 → 把当前版本/commit 告诉用户；若用户明确要「重装/修复预配」，直接进第 3 步并加 `--force`；否则结束，不做安装。
   - **退出码 10**：有新版 → 用户说「升级/更新 sci-forge」即视为同意升级，直接进第 3 步（不带 `--force`）。
   - **退出码 2**：检查失败（无网络 / git fetch 失败 / 源仓目录缺失等）→ 如实转述原因，建议稍后联网再试，结束（不要强行 `git reset --hard`）。
3. **执行升级或重装**（去掉 `--check`；若是第 2 步 0 状态下的重装/修复请求，加 `--force`）：
   ```bash
   <python> ~/.sciforge-opencode/update.py
   # 或强制重装/修复： <python> ~/.sciforge-opencode/update.py --force
   ```
   - `update.py` 内部在有新版时在 `source` 源仓执行 `git pull --ff-only`（`--force` 且已最新时不拉取），再用同一个 `python` 重跑源仓的 `opencode/install.py`（幂等深合并，不覆盖用户配置，并会自动清理旧版遗留的 11 个同名命令文件）。
   - 若 `git pull --ff-only` 因本地改动失败：如实告诉用户到 `source` 目录看 `git status`，由用户决定如何处理本地改动，**绝不替用户跑 `git reset --hard` 或 `git checkout --`**。
4. **收尾汇报**：转述 `update.py` 结果（新 commit 短 sha / 已是最新 / 重装完成），并提醒用户**完全重启 OpenCode** 后新工具、新技能才会生效。
