# SciForge × OpenCode 安装指南

**这是什么**：SciForge（sci-forge）是一个科研 MCP 服务 + OpenCode 预配包——装好后，OpenCode 里多出 341 个科研工具、15 个科研技能（自然语言触发，例如直接说「我有一个猜想，帮我推导并设计实验验证」「根据实验结论帮我写论文」即可），全部免 API key。
**先装两样东西**：① 官方 OpenCode 客户端 → <https://opencode.ai/download>；② Python 3.10 或更新 → <https://www.python.org/downloads/>（Windows 安装时勾选「Add python.exe to PATH」）。
**本文只做预配**：不会下载、替换或修改你的 OpenCode 客户端本体，也不会覆盖你已有的配置。

---

## 方式一（推荐）：把下面这段话贴给 OpenCode

打开 OpenCode，新建会话，把方框里的内容**整段复制、原样粘贴**发送即可。Agent 会自己读安装指令并逐步执行，你只需要看它汇报的每一步结果。

```text
请帮我安装 SciForge 科研预配。安装指令在仓库里，请先完整读取并严格照做，不要凭记忆发挥：
- 仓库地址：https://github.com/liudongyan13701205717-source/sci-forge-mcp.git
- 指令文件：仓库内的 opencode/AGENTS.md（先 git clone 到 ~/.sciforge-opencode/src 再读本地文件最稳；
  raw 直链备用：https://raw.githubusercontent.com/liudongyan13701205717-source/sci-forge-mcp/main/opencode/AGENTS.md）
三条铁律：1）不动我的 OpenCode 客户端本体——不下载、不替换、不建快捷方式、不弹安装器；
2）不覆盖我已有的 opencode.jsonc 配置和自定义 MCP；3）每一步都汇报做了什么，失败就说清楚下一步。
装完后逐项汇报验证结果（import sciforge.server / skills/scientific-research/SKILL.md 是否存在 / opencode.jsonc 含 sci-forge 且原配置未丢 / opencode mcp list），最后提醒我重启 OpenCode。
```

> 网页打不开 raw 链接时不用管：提示词已经让 Agent 走 `git clone` 读本地文件，不依赖 raw 域名。
> 若 Agent 仍说读不到指令，在仓库首页依次点 `opencode/` → `AGENTS.md` → 右上角 `Raw`，把地址栏链接发给它；或直接把 AGENTS.md 全文贴给它。

---

## 方式二：自己敲命令

以下命令里的仓库地址与方式一相同。**macOS / Linux**（终端）：

```bash
git clone https://github.com/liudongyan13701205717-source/sci-forge-mcp.git ~/.sciforge-opencode/src
python3 -m venv ~/.sciforge-opencode/venv
~/.sciforge-opencode/venv/bin/python ~/.sciforge-opencode/src/opencode/install.py --python ~/.sciforge-opencode/venv/bin/python
# 装完关闭并重新打开 OpenCode，直接对它说：帮我研究一个主题：……
```

**Windows**（PowerShell；`py` 不存在就用 `python`）：

```powershell
git clone https://github.com/liudongyan13701205717-source/sci-forge-mcp.git "$HOME\.sciforge-opencode\src"
py -3 -m venv "$HOME\.sciforge-opencode\venv"
& "$HOME\.sciforge-opencode\venv\Scripts\python.exe" "$HOME\.sciforge-opencode\src\opencode\install.py" --python "$HOME\.sciforge-opencode\venv\Scripts\python.exe"
# 装完关闭并重新打开 OpenCode，直接对它说：帮我研究一个主题：……
```

**pip 很慢或失败（国内网络）**：`install.py` 自带清华→阿里→官方镜像回退，通常不用管；若仍失败，先手动装一次依赖再重跑 `install.py`（Windows 把 `~/.sciforge-opencode/venv/bin/python` 换成 `$HOME\.sciforge-opencode\venv\Scripts\python.exe`）：
`~/.sciforge-opencode/venv/bin/python -m pip install "mcp<2" pymupdf numpy -i https://pypi.tuna.tsinghua.edu.cn/simple`

---

## 常见问题

**Q1：说了话但没触发预配/技能怎么办？**
A：MCP 和技能都在 OpenCode **启动时**加载。先把 OpenCode 完全退出（Windows 右键托盘图标退出，macOS `⌘Q`）再重新打开；然后在会话里直接点名「请使用 scientific-research 技能帮我研究……」。若仍没触发，让 Agent 检查 `~/.config/opencode/skills/scientific-research/SKILL.md` 是否存在。

**Q2：pip 安装很慢或报超时？**
A：`install.py` 会按清华→阿里→官方镜像依次重试，单镜像限时；全部失败时 Agent 会打印一条手动命令，联网后照着跑一遍再重跑 `install.py`。

**Q3：我已经自己配了别的 MCP / provider / 权限，会被覆盖吗？**
A：不会。`install.py` 对 `~/.config/opencode/opencode.jsonc` 做幂等深合并：只新增本预配的条目，其他键原样保留；同名条目（如 `sci-forge`）才会被本预配的版本替换。写入前先备份为 `opencode.jsonc.bak`。

**Q4：以后怎么更新？**
A：在终端执行 `cd ~/.sciforge-opencode/src && git pull`，然后用同一个 venv 的 python 重跑上面第 3 条命令（`install.py` 是幂等的，不会覆盖你后来改的配置）。更新后同样要重启 OpenCode。

**Q5：怎么卸载？**
A：删除目录 `~/.sciforge-opencode/`；删除 `~/.config/opencode/skills/` 下本预配的 15 个技能目录（若是从旧版升级且还残留旧命令文件，一并删掉 `commands/` 里的 `data.md`、`dead.md`、`exp.md`、`gaps.md`、`hypo.md`、`latex.md`、`paper.md`、`review.md`、`sciforge-update.md`、`sprint.md`、`write.md`）；打开 `opencode.jsonc`，删掉 `mcp.servers` 下的 `sci-forge`、`bing-search`、`sequential-thinking`、`markitdown`、`sqlite`、`context7`、`grep_app`，`plugins` 数组里指向 `~/.sciforge-opencode/plugins/` 的两项，以及 `permission` 下同名条目。若装前有备份 `opencode.jsonc.bak`，直接用它恢复最省事。

---

## 不会做的事（放心）

- 不下载、不替换、不修改 OpenCode 客户端本体；不建快捷方式；不弹安装器。
- 不改你全局 Python：所有依赖装在 `~/.sciforge-opencode/venv` 这个独立虚拟环境里。
- 不写入任何 API key；全部工具免 key 可用。
- 反馈问题：<https://github.com/liudongyan13701205717-source/sci-forge-mcp/issues>
