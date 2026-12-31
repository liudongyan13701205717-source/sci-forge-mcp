# AGENTS.md — sci-forge 预配指引（Agent 自装路径）

> 本文件面向在 OpenCode 内运行的 AI agent。用户已自行安装官方 OpenCode 客户端，并粘贴了一段预配提示词；
> 你（agent）的任务是按本文逐步完成 **sci-forge 科研 MCP 的预配**。所有重活由仓库内的 `opencode/install.py` 完成。

## 0. 铁律（任何情况下不得违反）

1. **只预配内容，不碰客户端**：绝不下载、替换、修复用户的 OpenCode 客户端；绝不创建快捷方式；绝不启动任何安装器。
   若确认用户本机未安装 OpenCode，**立即停止**，告知用户到 https://opencode.ai/download 自行安装后再来。
2. **绝不覆盖用户已有配置**：`~/.config/opencode/opencode.jsonc` 只能由 `install.py` 做幂等深合并（先备份 `.bak`），
   agent 不得手工编辑该文件。
3. **每步如实汇报**：每个检查、每个安装步骤、每项验证都要报告结果（通过/失败及关键输出）。
4. **失败不吞错**：任何一步失败，原文转述错误，并按第 5 节给出明确的下一步；不得假装成功、不得跳过。
5. **不重复造轮子**：第 3 节列出的所有动作均由 `install.py` 完成，agent 不得手工重复执行其中任何一项。

## 1. 预检查（最多 4 项，逐项报告）

1. **Python ≥ 3.10**
   ```bash
   python --version        # 若提示找不到命令，改试：py -3 --version
   ```
   低于 3.10 或两个命令都找不到 → 停止，告知用户先安装 Python 3.10+（https://www.python.org/downloads/）。
   下文 `<py>` 指此处版本 ≥ 3.10 的那个解释器命令。
2. **OpenCode CLI 可用**
   ```bash
   opencode --version
   # Windows 桌面版通常不在 PATH，改试桌面版自带的 CLI（bash 写法；PowerShell 用 %LOCALAPPDATA%\Programs\...）：
   "$LOCALAPPDATA/Programs/ai.opencode.desktop/opencode-cli.exe" --version
   ```
   两者都失败 → 视为「无 CLI」，**不停止、继续后续步骤**（install.py 直接写配置文件，不依赖 CLI）。
   但仍须提醒用户：若本机确实未安装 OpenCode，请先到 https://opencode.ai/download 安装。
   后文凡写 `opencode <子命令>`，均指此处验证可用的那个可执行文件。
3. **获取源码**：**用提示词里给的仓库地址；没给则用下面的默认地址**，不要凭记忆硬编码。
   - 默认仓库：`https://github.com/liudongyan13701205717-source/sci-forge-mcp`
   - 默认克隆目标：`~/.sciforge-opencode/src`；目录已存在则进入后执行 `git pull --ff-only`
   ```bash
   git clone https://github.com/liudongyan13701205717-source/sci-forge-mcp.git ~/.sciforge-opencode/src
   ```
   - 本机无 git 或克隆失败 → 下载 zip 兜底并解压到同一目录：
     `https://github.com/liudongyan13701205717-source/sci-forge-mcp/archive/refs/heads/main.zip`
4. **不预检网络**：不要提前测网络连通性，失败时按第 5 节处理。

## 2. 目录约定

| 用途 | 路径 |
|---|---|
| 源码 | `~/.sciforge-opencode/src` |
| 虚拟环境 | `~/.sciforge-opencode/venv`（`<bin>` = Windows 为 `Scripts`，其他系统为 `bin`） |
| 插件 | `~/.sciforge-opencode/plugins/`（以绝对路径写入 `plugins` 数组） |
| bing-rss-search MCP | `~/.sciforge-opencode/mcp/` |
| 安装记录 | `~/.sciforge-opencode/installed.json` |
| OpenCode 配置 | `~/.config/opencode/opencode.jsonc`（技能 → `skills/`，自然语言触发） |

下文 `<venv py>` 指 `~/.sciforge-opencode/venv/<bin>/python`，**一律使用绝对路径**。

## 3. 安装步骤（agent 只做这两步，其余全部交给 install.py）

```bash
# 1) 建虚拟环境（<py> = 第 1 节预检查中可用的解释器：python 或 py -3）
<py> -m venv ~/.sciforge-opencode/venv

# 2) 用该 venv 的 python 运行安装器，--python 传同一个 venv python 的绝对路径
<venv py> ~/.sciforge-opencode/src/opencode/install.py --python <venv py>
```
venv 已存在不要删除重建，直接执行第 2 步（install.py 幂等）。
install.py 任一步打印失败都要原文转述给用户，不得只报「安装完成」。

`install.py` 会**全部自动完成**以下事项（agent 不得手工重复）：
1. pip 安装依赖，镜像依次兜底：清华 → 阿里 → 官方，固定 `mcp<2`。
2. 以可编辑模式（`pip install -e`）安装 sci-forge 核心。
3. 深合并写入 `~/.config/opencode/opencode.jsonc`（写入前先备份为 `.bak`）。
4. 复制 15 个技能（自然语言触发）到 `~/.config/opencode/skills/`（并自动清理旧版预装配的 11 个同名斜杠命令文件，不动用户自建文件）。
5. 复制 2 个插件到 `~/.sciforge-opencode/plugins/`，并在 `plugins` 数组中以绝对路径引用。
6. 复制 bing-rss-search MCP 到 `~/.sciforge-opencode/mcp/`。
7. 写入 `~/.sciforge-opencode/installed.json`。
8. 自检 `import sciforge.server`。

## 4. 验证清单（逐项执行，逐项报告通过/失败）

1. 核心 MCP 可导入（退出码 0 为通过）
   ```bash
   <venv py> -c "import sciforge.server"
   ```
2. 技能文件存在：`~/.config/opencode/skills/scientific-research/SKILL.md`
3. 配置正确且用户原有键完好：`~/.config/opencode/opencode.jsonc` 中包含 `"sci-forge"`；
   与 install.py **合并前**写入的 `opencode.jsonc.bak` 对比，确认用户原有的键值全部仍在。
   若 `.bak` 不存在说明此前没有配置文件，跳过比对。
4. CLI 可识别 MCP（仅当 `opencode` CLI 可达且存在该子命令时执行；否则按第 5 节改读文件）
   ```bash
   opencode mcp list        # 期望列表中出现 sci-forge
   ```

## 5. 失败处理表（症状 → 动作）

| 症状 | 动作 |
|---|---|
| pip 在所有镜像均失败 | 告知用户联网后手动执行下面命令，再重跑 `install.py`：`<venv py> -m pip install "mcp<2" pymupdf numpy` |
| `opencode.jsonc` 解析失败 | `install.py` 已备份 `.bak`；如实告知用户，两份文件都保留，**不要删除任何一份** |
| `git clone` 失败 | 改用第 1 节第 3 项的 zip 兜底 URL，解压到同一目录 |
| OpenCode 过旧 / `opencode mcp list` 不存在 / CLI 不在 PATH | **不算失败**：跳过该项，改用下方命令直接读 `opencode.jsonc` 确认 `mcp.servers` 含 `sci-forge`；提醒重启 OpenCode |
| `import sciforge.server` 失败 | 展示 stderr 末尾，手动执行 `<venv py> -m pip install -e ~/.sciforge-opencode/src` 后重试验证 |

直接读配置确认 MCP 已登记（退出码 0 = 含 `sci-forge`）：
```bash
<venv py> -c "import json,sys;d=json.load(open(sys.argv[1],encoding='utf-8'));sys.exit('sci-forge' not in d.get('mcp',{}).get('servers',{}))" ~/.config/opencode/opencode.jsonc
```
若文件含 `//` 注释导致 json 解析失败，改为在文件中文本搜索 `"sci-forge"`。

## 6. 成功后的收尾

全部验证通过后，告诉用户：
1. **重启 OpenCode**（MCP 与插件在启动时加载，不重启不生效）。
2. 重启后直接对 OpenCode 说：「帮我研究一个问题：……」（或「我有一个猜想：……，帮我推导并设计实验验证」），自然语言会自动触发科研工作台。
3. 以后升级：在 `~/.sciforge-opencode/src` 执行 `git pull --ff-only`，再用同一个 venv python 重跑
   `install.py --python <venv py>`（幂等深合并，不覆盖已有配置）。
