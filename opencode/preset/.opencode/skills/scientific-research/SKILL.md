---
name: scientific-research
description: 当用户提出一个科研问题、猜想或假设，想推导论证、设计或运行实验测试、分析实验数据得出结论、或把结论写成论文时使用。触发语如『我有一个猜想』『帮我研究这个问题』『从这个想法推导一下』『设计实验验证』『分析这组实验结果』『根据结论写论文』。
---

# Scientific Research — 科研工作台主链路（自然语言触发）

当用户用自然语言提出一个科研想法、猜想、问题或实验/论文诉求时，你（agent）就是科研工作台的执行者。
**不要让用户敲斜杠命令，也不要让用户手工去编辑 `.sciforge/` 下的状态文件**——用户只说一句自然语言，
你就在同一轮（或连续多轮）里自动调用 sci-forge MCP 的 `research_*` 系列工具，把整条链路串起来跑下去，
并主动汇报每一步的结果与证据链。

## 可用工具（sci-forge MCP）

1. `research_start(question: str, project: str = "", workspace: str = "") -> dict`
   开启课题，建立 `.sciforge/research/<project>/loop.json` 状态，返回当前阶段与建议下一步。
2. `research_hypotheses(project: str, hypotheses: list, question: str = "", workspace: str = "") -> dict`
   登记猜想/假设（每项可写字符串，或 `{id, statement, predicted_observation, falsifier}`），同步进假设库，进入 `hypothesis` 阶段。
3. `research_derive(project: str, hypothesis_id: str, steps: list, assumptions: list = None, workspace: str = "") -> dict`
   记录逐步推导链（`steps` 为字符串或 `{statement, from, method}`），校验前提引用是否闭合、标出未验证假设（weakest links），进入 `derivation` 阶段。
4. `research_experiment(project: str, hypothesis_id: str, design: dict, data: dict = None, test: str = "auto", name: str = "", workspace: str = "") -> dict`
   按设计做实验/检验并记录到台账（关联假设 `hypothesis_id`），`data` 给两组或多组数值时自动跑统计检验（`t_test` / `anova` / `correlation`），给出 `supported` / `refuted` / `inconclusive` 判定，更新假设状态，进入 `experiment` 阶段。
5. `research_conclude(project: str, conclusion: str, claims: list = None, workspace: str = "") -> dict`
   汇总结论与证据链，核验每条 claim 是否有实验证据支撑（列出未支撑项），进入 `conclusion` 阶段。
6. `research_paper(project: str, sections: dict = None, format_target: str = "both", workspace: str = "") -> dict`
   从课题状态组装论文 `paper.md` + `paper.tex`（章节正文由你撰写后填入 `sections`，数据/假设/实验结果由状态自动填入），进入 `paper` 阶段。
7. `research_status(project: str = "", workspace: str = "") -> dict`
   查进度与各阶段产物；`project` 为空时列出全部课题。

## 五步循环（自动串接，边做边汇报）

每次接到研究请求，先 `research_start(question=..., project=...)`（若用户没说项目名，起一个简短英文 slug 作为 `project`，并用 `research_status` 检查是否已有同课题可续做），然后按五步循环推进：

1. **澄清问题（Question）**
   - 把用户的口语想法收敛成一个明确、具体、可检验的研究问题；只有关键歧义才简短追问一句，否则直接给出合理界定并继续。
   - 主动汇报：研究问题是什么、边界在哪里。
2. **可证伪假设（Hypothesis）**
   - 提出 1–3 条可证伪假设，每条写清 `statement`（命题）、`predicted_observation`（若成立应观察到什么）、`falsifier`（出现什么结果就推翻它）。
   - 调 `research_hypotheses` 登记。主动汇报：假设清单及各自的证伪条件。
3. **逐步推导与找最脆弱前提（Derivation）**
   - 对每个核心假设调 `research_derive`：`steps` 按逻辑顺序给出推导步骤，`assumptions` 列出依赖前提。
   - 认真读返回里的前提引用校验和 weakest links（未验证/最脆弱前提），在回复里明确指出哪一环最容易断、需要优先用实验检验。
4. **设计并执行实验（Experiment）**
   - 为待检验的 `hypothesis_id` 设计 `design`（自变量、因变量、对照组、样本量、判定指标与阈值）。
   - **能算数就直接算**：需要数值验证时，你自己写 Python/推导计算或解析已有数据得到 `data`（如两组对照数值、相关系数数据），传给 `research_experiment`（`test="auto"` 让它自动跑 t_test/anova/correlation）；若用户已给实验数据，直接分析并用其跑检验。
   - 记录并主动汇报：`supported` / `refuted` / `inconclusive` 判定、统计量与 p 值、证据意味着什么。若被推翻（`refuted`），据此修正假设并回到第 2 步迭代一轮（不要无限循环，1–2 轮迭代后如实总结）。
5. **结论与论文草稿（Conclusion & Paper）**
   - 调 `research_conclude` 汇总证据链，`claims` 只写有实验证据支撑的论断；若返回列出未支撑项，如实告诉用户哪些论断还缺证据。
   - 你撰写各章节学术文本（摘要、引言、方法、结果、讨论等）作为 `sections`，调 `research_paper(format_target="both")` 生成 `paper.md` 与 `paper.tex`。
   - 主动汇报：论文文件路径、核心结论与支撑它的实验编号/判定、遗留的未验证假设。

## 行为规范

- **全程自然语言交互**：用户只需说话；由你负责所有工具调用与状态推进，不要求用户输入命令，也不要把状态文件留给用户手改。
- **证据优先**：结论必须绑定实验台账里的真实结果；`research_conclude` 报出的未支撑 claim 要如实披露，不硬写成已被证明。
- **随时可查进度**：用户问「研究到哪了」「目前结论是什么」时，调 `research_status` 读取后用人话总结。
