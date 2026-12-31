---
description: "SciForge 升级：git pull 源仓 + 重跑 install.py（幂等深合并，不覆盖用户配置；装完重启 OpenCode 生效）"
---
用户没有额外参数。请按以下步骤升级 SciForge 科研工作台（全部用 bash 语法，路径一律绝对）：

1. 读安装记录 `~/.sciforge-opencode/installed.json`，记下 `python`（venv 解释器绝对路径）和 `source`（源仓目录）两个字段。
   任一缺失 → 告诉用户「未找到安装记录，请先按仓库 opencode/INSTALL.md 完成安装」，结束。
2. 先做检查（把 `<python>` 换成第 1 步读到的路径）：
   `<python> ~/.sciforge-opencode/update.py --check`
   - 输出「已是最新」→ 告诉用户当前 commit，结束，不做任何安装。
   - 输出「有新版」→ 运行本命令即视为同意升级，直接进行第 3 步。
   - 输出「检查不可用」（无网络/git 失败/源仓目录缺失）→ 如实转述原因，建议稍后再试，结束。
3. 去掉 `--check` 再运行一次执行升级（同一 python 路径）：
   `<python> ~/.sciforge-opencode/update.py`
   等它跑完。内部会在源仓目录 `git pull --ff-only`，然后用同一个解释器重跑 `opencode/install.py`（幂等深合并，不覆盖用户已有配置）。
   - 若 `git pull` 因本地改动失败 → 告诉用户到 `source` 目录执行 `git status` 看看改了什么，处理后再试；不要替用户 `reset --hard`。
4. 把 update.py 的输出**原文转述**给用户（含新 commit 短 sha 与「落后 N 个提交」），然后告诉用户：
   **重启 OpenCode（或新开会话）后新工具生效**。
5. 铁律：只更新源仓与预配内容，不碰用户的 OpenCode 客户端本体、不建快捷方式、不启动任何安装器。
