# MCP 工具清单（199 个）

> 静态 `@mcp.tool()` 装饰器计数 199，运行时 `mcp.list_tools()` 计 199，两者一致。

| # | 工具 | 分组 | 说明 | 参数 |
| --- | --- | --- | --- | --- |
| 1 | `reproduce_paper` | 复现闭环 | 论文复现五步闭环：解析 PDF → 复现方案 → 生成代码 → 沙箱运行比对 → 产出交付物。 | pdf_path, framework |
| 2 | `reproduce_status` | 复现闭环 | 查询论文复现任务的异步状态与阶段进度。 | task_id |
| 3 | `write_section` | 论文写作 | 论文写作助力：按章节引导生成内容（摘要/问题/假设/符号/建模/求解/结果/参考文献/附录）。 | paper_id, section, prompt, format |
| 4 | `export_document` | 论文写作 | 论文写作助力：将已写 doc（markdown）导出为 LaTeX / PDF / docx。 | paper_id, target |
| 5 | `get_deliverables` | 其他 | 端到端交付：列出某任务（复现/写作）的交付物清单（图/数据/源码/报告）。 | task_id |
| 6 | `ideate_paper` | 研究线与选题 | 研究起点：由研究方向构思选题，产出研究缺口、候选假设、多视角评审与实验计划。 | topic, paper_id |
| 7 | `inject_results` | 研究线与选题 | 将复现任务的真实实验结果并入论文对应章节（实验数据→论文）。 | paper_id, task_id, section |
| 8 | `research_verdict` | 研究线与选题 | 结果分析自旋门：根据复现产物给出 PROCEED/REFINE/PIVOT 决策建议。 | task_id |
| 9 | `research_plan` | 研究线与选题 | 研究计划书：由选题展开成完整研究计划（RQ/假设/目标/贡献/方法/数据/ | topic, paper_id |
| 10 | `literature_review` | 研究线与选题 | 文献综述：基于免 key OpenAlex 检索生成综述框架（代表文献/主题聚类/ | topic, paper_id |
| 11 | `auto_title_abstract` | 论文写作 | 标题/摘要/关键词提炼：从已写正文自动生成投稿所需元数据。 | paper_id |
| 12 | `peer_review` | 评审与质量门 | 模拟同行评审：对已有论文生成结构化审稿意见（novelty/rigor/clarity/ | paper_id |
| 13 | `venue_suggest` | 其他 | 投稿建议：根据主题/关键词推荐目标期刊与会议（内置映射库 + 可选 LLM）。 | topic, paper_id |
| 14 | `paper_polish` | 论文写作 | 论文润色与检查：对已有正文做质量检查并产出建议。 | paper_id, mode |
| 15 | `compare_metrics` | 其他 | 对比表与显著性检验：汇总多个任务/基线的指标序列并做检验。 | paper_id, tasks, baseline, metric |
| 16 | `check_novelty` | 研究线与选题 | 创新性检查：从标题/摘要抽关键词检索相似工作，给出重叠与候选差异点。 | paper_id, max_papers |
| 17 | `package_submission` | 论文写作 | 投稿材料一键打包：把论文导出物与研究/复现产物打成 zip（含 cover letter）。 | paper_id, task_id |
| 18 | `citation_landscape` | 研究线与选题 | 引文邻域与热度分析：围绕 DOI 或主题分析热度/年度分布/高被引代表。 | paper_id, doi_or_topic |
| 19 | `project_memory` | 研究线与选题 | 项目进度记账：为论文/项目维护可回溯 timeline（备忘/里程碑/状态）。 | paper_id, action, note, milestone, status |
| 20 | `review_code` | 评审与质量门 | 复现代化码静态点评：对任务下的 .py 做风格/风险/可复现性检查。 | task_id |
| 21 | `science_list_dbs` | 科研数据连接器 | 列出当前可用的科学数据库（跨 7 大领域，共 46 个），可按领域筛选。 | domain |
| 22 | `science_search` | 科研数据连接器 | 在指定科学数据库中进行关键词检索。 | database, query, limit |
| 23 | `science_fetch` | 科研数据连接器 | 按记录 ID 从指定科学数据库获取单条完整记录。 | database, id, format |
| 24 | `science_cross_lookup` | 科研数据连接器 | 跨多个科学数据库联合查询同一关键词。 | query, databases, limit |
| 25 | `science_batch_search` | 科研数据连接器 | 批量跨库检索：在多个数据库上并行执行同一查询并汇总结果。 | query, databases, limit |
| 26 | `ref_to_bibtex` | 引用与文献 | 按 DOI 生成 BibTeX 条目。 | doi |
| 27 | `batch_ref_export` | 引用与文献 | 批量导出参考文献：解析文本中的 DOI/引用，转成 BibTeX 条目。 | text |
| 28 | `recommend_papers` | 研究线与选题 | 围绕研究主题推荐论文。 | topic, limit, sources |
| 29 | `run_panel` | 评审与质量门 | 多视角同行评审面板（7 席位：field_analyst/eic/methodology_R1/domain_R2/perspective_R3/devils_ | text, mode, journal, design, adjudications, author_response, gold_set, paper_id, layout |
| 30 | `validate_review_intake` | 评审与质量门 | 评审准入门：校验评审请求是否满足本地评审前置条件（fail-closed）。 | intake |
| 31 | `select_reporting_guidelines` | 引用与文献 | 按研究设计选择报告指南并做覆盖审计（非计分、带日期）。 | design, text, as_of |
| 32 | `validate_claims_evidence` | 评审与质量门 | claim/evidence 对齐矩阵：每条 claim 判定 ALIGNED / PARTIAL / UNSUPPORTED。 | claims, evidence |
| 33 | `review_panel_intake` | 评审与质量门 | 评审准入门（兼容旧名，等同 validate_review_intake）。 | intake |
| 34 | `select_guidelines` | 引用与文献 | 报告指南选择（兼容旧名，等同 select_reporting_guidelines）。 | design, text, as_of |
| 35 | `claims_evidence_matrix` | 评审与质量门 | claim/evidence 对齐矩阵（兼容旧名，等同 validate_claims_evidence）。 | claims, evidence |
| 36 | `verify` | 评审与质量门 | claim→source 核验：解析 doc.md 中 claims + 引文（含锚点），5 类锚点分类，输出 gate_refuse。 | text, sources |
| 37 | `gate_2_5` | 评审与质量门 | 完整性门 Stage 2.5：代码生成 → 执行之间的完整性门。 | context |
| 38 | `gate_4_5` | 评审与质量门 | 完整性门 Stage 4.5：结果 → 论文/交付之间的完整性门。 | context |
| 39 | `run_gates` | 评审与质量门 | 一次性跑两道完整性门（2.5 + 4.5）。 | context |
| 40 | `request_bypass` | 评审与质量门 | fail-closed bypass：无理由拒绝放行；有理由记录放行。 | gate, reason |
| 41 | `build_passport` | 评审与质量门 | Material Passport（per-run artifact）：含 experiment provenance + claim 审计。 | task_id, results, runs, claims, gate_results, hypothesis, negative_results, doc_text, as_of |
| 42 | `journal_fit` | 引用与文献 | journal-fit 评分：论文与目标期刊/会议的匹配度（领域/体裁/方法/结构/合规）。 | paper_text, venue |
| 43 | `list_disciplines` | 学科 registry | 列出当前注册的学科（自动发现，零注册即可发现）。 | domain |
| 44 | `get_discipline` | 学科 registry | 获取指定学科的完整配置（结构体裁/引用样式/报告标准/顶刊/单位公式）。 | name |
| 45 | `prisma_review` | 系统综述 | PRISMA 系统综述：7 阶段协议（规划→多库检索→筛选→全文评估→主题综合→引文核验→文档生成），带流程计数。 | topic, hits, databases, limit, include_keywords, exclude_keywords, paper_id, persist |
| 46 | `convert_citation` | 引用与文献 | 引用样式转换：解析 BibTeX 条目并渲染为指定样式。 | bibtex, style |
| 47 | `convert_citation_all` | 引用与文献 | 引用样式一键转换：BibTeX → 全部 6 种样式（APA/Chicago×2/MLA/IEEE/Vancouver）。 | bibtex |
| 48 | `revision_coach` | 论文写作 | 修订教练：评审意见 → 结构化路线图（comment→类型 CRITICAL/MAJOR/MINOR→位置→回应计划）。 | comments_text, paper_id |
| 49 | `rebuttal_audit` | 论文写作 | rebuttal 审计：逐条检查 rebuttal 是否回应了每条评审意见（fail-closed）。 | rebuttal_text, comments, paper_id |
| 50 | `detect_style` | 论文写作 | 机器文风检测：hedging 密度 + 模板化句式 + 空洞连接词 → 0-100 分 + 证据列表。 | text |
| 51 | `claim_strength` | 论文写作 | claim-strength ladder：检测表述强度（associated<predicts<causes）与无授权的强度上移。 | text |
| 52 | `calibrate_style` | 论文写作 | 风格校准：从已有正文学习作者声音画像（句长分布/用词偏好/结构习惯）。 | text |
| 53 | `score_style_text` | 论文写作 | 文风评分：新文本与作者画像的相似度（0-100，越高越接近作者声音）。 | text, profile |
| 54 | `verify_citation` | 评审与质量门 | 引用核验：核验单个 DOI 是否真实存在（Crossref）。离线可用、免 key。 | doi |
| 55 | `verify_claim` | 评审与质量门 | 主张核验：检索 OpenAlex 支持证据并判定 SUPPORTED/PARTIAL/UNSUPPORTED。离线可用、免 key。 | claim, topic, limit |
| 56 | `verify_reference_list` | 评审与质量门 | 批量引用核验：逐条核验参考文献 DOI。离线可用、免 key。 | refs |
| 57 | `paper_metadata` | 论文写作 | 论文元数据：经 Crossref 获取标题/作者/年份/期刊/摘要。离线可用、免 key。 | doi |
| 58 | `citation_graph` | 引用与文献 | 引用图谱：经 OpenAlex 获取被引数与参考文献。离线可用、免 key。 | doi, depth |
| 59 | `download_paper_pdf` | 引用与文献 | 论文 PDF 下载：经 OpenAlex OA 定位并下载开放获取 PDF。离线可用、免 key。 | doi, out_dir |
| 60 | `scout_topic` | 研究线与选题 | 主题侦察：多源聚合检索 + 去重 + 评分排序（被引/新近度/关键词）。离线可用、免 key。 | topic, limit |
| 61 | `scout_compare` | 研究线与选题 | 主题对比：多主题横向对比（按命中数降序）。离线可用、免 key。 | topics, limit |
| 62 | `rag_answer` | 研究线与选题 | 检索增强问答：检索相关文献并用本地模板合成答案（无 LLM）。离线可用、免 key。 | question, topic, limit |
| 63 | `rag_sources` | 研究线与选题 | RAG 来源：仅检索并排序相关来源（按被引降序）。离线可用、免 key。 | question, limit |
| 64 | `find_code_for_paper` | 研究线与选题 | 论文找代码：定位论文并检索关联代码/数据集（HuggingFace/Zenodo）。离线可用、免 key。 | title, limit |
| 65 | `link_papers_to_code` | 研究线与选题 | 主题找代码：主题论文批量关联代码/数据集。离线可用、免 key。 | topic, limit |
| 66 | `retraction_watch` | 监测与分流 | 撤稿/更正监测 + 信任评分：检测一组文献是否已被撤稿或更正，并给可解释信任分。 | paper_id, records, databases |
| 67 | `citation_context` | 监测与分流 | 引文上下文立场分类：判定每条引注是支持 / 对比 / 提及，附触发线索与置信度。 | sentences, paper_id |
| 68 | `evidence_alert` | 监测与分流 | 证据流监测：把已存检索式变成自更新告警，返回本次新增命中。 | paper_id, query, databases, limit, alert_id, enabled |
| 69 | `discovery_curve` | 监测与分流 | 迭代发现曲线 + 停止判据：逐轮检索，输出累计曲线与可辩护的饱和终止规则。 | paper_id, query, databases, max_rounds, min_new_per_round, limit |
| 70 | `credibility_score` | 监测与分流 | 引文可信度评分：载体质量 × 引用度 × 诚信记录 × 字段完备性，附可复算 breakdown。 | paper_id, records |
| 71 | `blinded_screening` | 评审与质量门 | 双盲独立筛选 + 冲突裁决：多筛选人 κ 一致性、冲突清单与第三方终裁。 | paper_id, records, reviewer_names, adjudications |
| 72 | `grounded_compose` | 证据权重与源约束 | 源约束写作：按大纲从来源生成草稿，并审计每句是否绑定来源 span（有违规则阻断）。 | paper_id, sources, outline, text |
| 73 | `screening_audit` | 评审与质量门 | 筛选决定审计日志：盲筛 κ + 冲突 + 终裁，导出可引用的 JSON/Markdown。 | paper_id, records, reviewer_names, adjudications, round_id |
| 74 | `evidence_grade` | 证据权重与源约束 | 证据权重层：RoB2/ROBINS-I 偏倚汇总 + GRADE 确定性分级（降级/升级因素可复算）。 | paper_id, outcomes, rob |
| 75 | `screening_triage` | 评审与质量门 | 主动学习式筛选分流：按启发式信息量排「先看谁」，并给饱和提示。 | paper_id, records, saturation_window |
| 76 | `read` | 通用能力 | 读文件或目录（OpenCode read 语义）。 | path, offset, limit |
| 77 | `write` | 通用能力 | 写文件到本地文件系统，已存在则覆盖（OpenCode write 语义）。 | path, content |
| 78 | `edit` | 通用能力 | 精确查找替换文件内容（OpenCode edit 语义）。 | path, old_string, new_string, replace_all |
| 79 | `shell` | 通用能力 | 执行 shell 命令（OpenCode shell 语义；需审批）。 | command, workdir, timeout_ms |
| 80 | `glob` | 通用能力 | 按 glob 模式匹配文件（OpenCode glob 语义；`**` 跨层级）。 | pattern, path, hidden, limit |
| 81 | `grep` | 通用能力 | 递归搜索文件内容，正则或字面量（OpenCode grep 语义）。 | pattern, path, include, literal, case_sensitive, context |
| 82 | `web_fetch` | 通用能力 | 抓取 http(s) URL，返回 Markdown/纯文本/HTML（OpenCode webfetch 语义）。 | url, timeout, format |
| 83 | `web_search` | 通用能力 | 通用网页搜索（OpenCode websearch 语义；DuckDuckGo 免 key 兜底）。 | query, limit |
| 84 | `skill_list` | 研究工作台 | 列出已安装 Skill（~/.sciforge-opencode/skills/；桌面 skill_install 安装）。 | - |
| 85 | `skill_read` | 研究工作台 | 读取已安装 Skill 的 SKILL.md 全文（含 frontmatter），供按需加载流程。 | name |
| 86 | `bibtex_import` | 研究工作台 | 解析 BibTeX 文本（Zotero/文献管理器导出的 .bib）→ 文献卡片列表。 | bibtex_text |
| 87 | `review_align` | 研究工作台 | 审稿意见与原文逐句对照：每条意见 → 最相关原句 + 行号 + 重合度。 | text, comments |
| 88 | `csl_json_import` | 研究工作台 | 导入 Zotero CSL JSON → 文献卡片（补齐 bibtex_import 的另一半格式）。 | csl_text |
| 89 | `archive_search` | 研究工作台 | 统一研究档案检索：跨会话、课题时间线、文献卡片、Skill 四类存储。 | query, sessions, projects, lit_cards, skills, limit |
| 90 | `project_report` | 研究工作台 | 课题 → 结题报告骨架（Markdown）：时间线汇总、工具使用、验证率、产出清单。 | project |
| 91 | `lit_merge` | 研究工作台 | 文献卡片去重合并：DOI 相同或标题归一化相同视为同条，字段取并集。 | cards |
| 92 | `research_pipeline` | 开题与排期 | 开题编排：topic + 本地语料 → 研究简报（代表文献/年份覆盖/缺口/建议工具链）。 | topic, corpus |
| 93 | `citation_extract` | 实验与数据 | 从论文文本的 References 段提取结构化引文（[n] 编号行）。 | text |
| 94 | `text_overlap` | 实验与数据 | 两段文本重合检测：3-gram Jaccard/Dice + 公共片段（自查重复率/审稿比对）。 | a, b |
| 95 | `gantt_plan` | 开题与排期 | 研究排期：任务/里程碑 → 甘特网格（周刻度，串行铺排）。 | tasks, start |
| 96 | `hypothesis_list` | 开题与排期 | 列出全部科研假设及其证据与状态。 | - |
| 97 | `hypothesis_update` | 开题与排期 | 登记/更新科研假设（status ∈ proposed/testing/supported/refuted，证据追加）。 | hid, statement, status, evidence |
| 98 | `data_profile` | 实验与数据 | CSV 数据体检：列类型/缺失率/数值摘要/恒定列警告。 | csv_text |
| 99 | `experiment_log` | 实验与数据 | 登记一次实验（参数/结果/指标 → JSONL 台账，可对比可导出）。 | name, params, result, metrics |
| 100 | `experiment_list` | 实验与数据 | 实验台账列表（可按实验名过滤，最近 50 条）。 | name |
| 101 | `df_to_latex` | 实验与数据 | CSV → LaTeX booktabs 表格（论文表格一键生成）。 | csv_text, caption, label |
| 102 | `email_draft` | 开题与排期 | 学术邮件草稿骨架：submission（投稿信）/ rebuttal（回复审稿）/ collaboration（合作邀约）。 | kind, title, venue, context, name |
| 103 | `abstract_check` | 开题与排期 | 摘要体检：字数/超长句/被动语态/贡献陈述缺失检查。 | abstract, word_limit |
| 104 | `deadline_add` | 开题与排期 | 登记投稿截止日（YYYY-MM-DD），返回含倒计时的完整清单。 | venue, deadline, note |
| 105 | `deadline_list` | 开题与排期 | 截稿日清单（按剩余天数排序，含 today）。 | - |
| 106 | `arxiv_search` | 真实接入 | arXiv 官方 API 检索（免费无 key；需真实网络）。 | query, limit |
| 107 | `zotero_local` | 真实接入 | 连接本机 Zotero 桌面客户端（localhost:23119）拉取最近文献条目。 | limit |
| 108 | `zotero_save` | 真实接入 | 把文献条目写回本机 Zotero 库（connector API；需 Zotero 桌面端启动）。 | items |
| 109 | `arxiv_download` | 真实接入 | 下载 arXiv PDF 到本地 papers 目录（路径可接 parse/reproduce 链路）。 | url_or_id, save_dir |
| 110 | `experiment_compare` | 真实接入 | 实验对比报告：台账各实验最近一次 metrics → Markdown 对比表。 | names |
| 111 | `arxiv_pipeline` | 真实接入 | 一键链：arXiv 检索 →（可选）下载第一篇 PDF → 结果可接 parse/引用提取。 | query, limit, download_top |
| 112 | `experiment_report` | 真实接入 | 实验报告：对比表 + 趋势数据（每次 run 的指标时间序列，供画曲线）。 | names |
| 113 | `zotero_status` | 真实接入 | 双向同步状态：比对工作台卡片与 Zotero 库（DOI/标题），标记已同步项。 | cards |
| 114 | `research_sprint` | 交付与冲刺 | 研究冲刺编排：pipeline 简报 + 排期骨架 + 行动清单，一次给出可执行开题包。 | topic, corpus, weeks |
| 115 | `report_export` | 交付与冲刺 | 把 Markdown 报告落盘为 .md / .html（html 带样式，双击即看）。 | markdown, filename, fmt |
| 116 | `md_to_latex` | 交付与冲刺 | Markdown 报告 → LaTeX 全文（article 骨架：节/列表/强调，UTF8 中文）。 | markdown, title |
| 117 | `perf_stats` | 交付与冲刺 | 工具调用性能档案（各工具次数/平均耗时/最大耗时/错误数；桌面端自动记录）。 | - |
| 118 | `papers_list` | 交付与冲刺 | 列出已下载的 arXiv PDF（~/.sciforge-opencode/papers/，供 parse/reproduce 选取）。 | - |
| 119 | `bm25_search` | 文献智能 | BM25 文献语义检索（词频饱和+长度归一，强于子串匹配）。 | query, documents, limit |
| 120 | `citation_network` | 文献智能 | 引用网络：卡片间共享作者/标题词重合 → 边；按连接度排核心文献。 | cards |
| 121 | `research_gaps` | 文献智能 | 多维度缺口分析：年份断层/关键词盲区/来源单一/综述缺失。 | topic, cards |
| 122 | `overlap_matrix` | 文献智能 | N 篇文本两两 3-gram 重合矩阵（≤12 篇），高重合对预警。 | texts |
| 123 | `t_test` | 统计分析 | Welch/配对 t 检验 + Cohen's d 效应量（实验台账外的快速显著性判断）。 | a, b, paired |
| 124 | `disambiguate_authors` | 统计分析 | 作者消歧：姓+名首字母归一分簇，配合论文与年份跨度。 | cards |
| 125 | `trend_analysis` | 统计分析 | 时序趋势：语料按年的高频词 + 新兴词（近两年首现）+ 衰退词（早期后消失）。 | cards, top_n |
| 126 | `review_draft` | 统计分析 | 综述自动初稿：词共现聚类分主题 → 各节代表文献 + 引用嵌入（人工改写基底）。 | topic, cards |
| 127 | `paper_pipeline` | 统计分析 | PDF 一键链：解析（标题/作者/分节）→ References 引文提取 → 结构化产出。 | pdf_path |
| 128 | `keyword_extract` | 写作质检 | TF-IDF 风格关键词抽取（单文档，报告/摘要用）。 | text, top_n |
| 129 | `readability` | 通用能力 | 可读性体检：句长分布/段落结构/长句比例/中英占比 + 改进建议。 | text |
| 130 | `citation_density` | 写作质检 | 逐段引用密度：找出无引用的长段落（审稿自查）。 | text |
| 131 | `corpus_stats` | 写作质检 | 文献库全景统计：年份分布 / venue Top / 作者 Top / 类型分布。 | cards |
| 132 | `pdf_sections` | 写作质检 | PDF → 分节全文（阅读模式数据源）：标题/作者/各节文本与词数。 | pdf_path |
| 133 | `sentence_diff` | 其他 | 两版本文本逐句对照：新增/删除/修改清单（改稿对照）。 | old, new |
| 134 | `venue_match` | 其他 | 论文 → 候选 venue 匹配评分（标题+摘要词与 venue 定位词重合）。 | title, abstract, venues |
| 135 | `terminology_check` | 其他 | 术语一致性：同一概念的多种写法检测（连字符/大小写/单复数变体）。 | text |
| 136 | `ref_format_check` | 其他 | 参考文献格式一致性：编号断档/缺年份/作者风格混杂。 | references_text |
| 137 | `outline_compare` | 其他 | 大纲 vs 实际文章比对：缺写章节/计划外章节/覆盖率。 | outline, text |
| 138 | `claims_extractor` | 审稿辅助 | 从文本抽取可检验论断清单（claim 句 + 类型 + 可检验性粗判）。 | text |
| 139 | `conflict_check` | 审稿辅助 | 利益冲突（COI）声明检查：声明存在性/资助说明/缺项。 | text |
| 140 | `author_profile` | 文献智能·深度 | 作者全景：指定作者的论文/年份跨度/合作者 Top/venue 分布。 | cards, author |
| 141 | `coauthor_graph` | 文献智能·深度 | 合作者网络：作者节点+合著边（权重=合著次数）。 | cards, top_n |
| 142 | `title_suggest` | 文献智能·深度 | 标题生成建议：关键词 + 学术标题模式模板（6 条）。 | keywords, task |
| 143 | `bibtex_validate` | 文献智能·深度 | BibTeX 校验：必填字段（按类型）/重复 key。 | bibtex_text |
| 144 | `doi_validate` | 文献智能·深度 | DOI 格式与前缀 checksum 校验（批量）。 | dois |
| 145 | `url_check` | 文献智能·深度 | 批量 URL 有效性检查（需真实网络）。 | urls, timeout |
| 146 | `word_freq_compare` | 文献智能·深度 | 两文本词汇分布差异：各自独有高频词。 | a, b, top_n |
| 147 | `paragraph_flow` | 文献智能·深度 | 段间衔接：衔接词密度 + 段落长度方差（结构流畅度）。 | text |
| 148 | `limit_check` | 文献智能·深度 | 期刊限制 vs 实际：摘要字数/图数/文献数核对。 | abstract_words, figures, references, limits |
| 149 | `author_contributions` | 文献智能·深度 | CRediT 作者贡献声明骨架（14 角色，人工确认）。 | authors, roles_hint |
| 150 | `data_statement` | 分析与质检·进阶 | 数据可用性声明骨架（公开/按需提供）。 | has_public, repo_url, contact |
| 151 | `code_availability` | 分析与质检·进阶 | 代码可用性声明骨架。 | has_code, repo_url |
| 152 | `rebuttal_tracker` | 分析与质检·进阶 | 审稿意见逐条跟踪骨架（R{n}-{m} 编号 + 状态 + markdown）。 | reviews |
| 153 | `figure_inventory` | 分析与质检·进阶 | 图表清单：正文 Figure/Table 提及位置核对。 | text |
| 154 | `acronym_check` | 分析与质检·进阶 | 缩写首次定义检查：未定义即用的缩写清单。 | text |
| 155 | `self_citation_rate` | 分析与质检·进阶 | 自引率（基于卡片 cited_authors 字段粗算）。 | cards, author |
| 156 | `paraphrase_check` | 分析与质检·进阶 | 同义改写检测：句对相似度（疑似改写区间判定）。 | sent_pairs |
| 157 | `structure_suggest` | 分析与质检·进阶 | 段落 PEEL 结构建议（Point/Evidence/Explanation/Link）。 | paragraph |
| 158 | `pdf_table_extract` | 分析与质检·进阶 | PDF 表格启发式提取（多列数字行块）。 | pdf_path |
| 159 | `venue_stats` | 分析与质检·进阶 | 单 venue 概览：发文量/主题词/作者。 | cards, venue |
| 160 | `topic_outline` | 分析与质检·进阶 | 主题 → 综述大纲骨架（基于语料聚类 + 通用结构）。 | topic, cards |
| 161 | `polish_suggest` | 分析与质检·进阶 | 改写建议清单：被动语态/超长句/模糊词。 | text |
| 162 | `paper_notes` | 阅读与跟踪 | 阅读笔记（按论文键存储）：list/add/del。 | action, paper, note |
| 163 | `todo_from_text` | 阅读与跟踪 | 从文本提取任务清单（TODO/待办/下一步/建议 行动项）。 | text |
| 164 | `gap_to_search` | 阅读与跟踪 | 缺口 → 检索查询生成（每缺口产 2 条检索式：英文+中文）。 | gaps |
| 165 | `deadlines_from_text` | 阅读与跟踪 | 从文本提取截稿日（YYYY-MM-DD + 上下文 venue 识别）。 | text |
| 166 | `experiment_matrix` | 阅读与跟踪 | 实验参数网格：base × grid 笛卡尔积 → 实验清单（≤200 组）。 | base, grid |
| 167 | `review_score_summary` | 阅读与跟踪 | 多审稿人评分汇总：各维度均值/区间/共识判定。 | scores |
| 168 | `claims_validate` | 审稿深检 | 论断 vs 证据文本比对（词覆盖 → verified/partial/unverified）。 | claims, evidence_text |
| 169 | `abstract_structure_check` | 审稿深检 | 摘要四段结构检查：背景/方法/结果/结论。 | abstract |
| 170 | `keyword_consistency` | 审稿深检 | 关键词全文一致性：频次/首现/缺席清单。 | text, keywords |
| 171 | `reference_recency` | 审稿深检 | 参考文献时效性：近 5 年占比/最旧/超龄计数。 | references_text, stale_years |
| 172 | `writing_progress` | 审稿深检 | 写作进度：各章节字数 vs 计划，未写章节清单。 | outline, text |
| 173 | `citation_balance` | 审稿深检 | 引用平衡：各段引用数分布（过密/无引段落统计）。 | text |
| 174 | `anova_oneway` | 统计方法 | 单因素方差分析：F 统计量、平方和、eta² 效应量。 | groups |
| 175 | `correlation_matrix` | 统计方法 | Pearson 相关矩阵：两两 r + 强弱/方向。 | variables |
| 176 | `effect_size_ci` | 统计方法 | Cohen's d 及置信区间（正态近似）。 | mean_diff, sd_pooled, n1, n2, conf |
| 177 | `sample_size_estimator` | 统计方法 | 两独立样本 t 检验样本量估算（每组）。 | effect_d, alpha, power |
| 178 | `multiple_comparison_correction` | 统计方法 | 多重比较校正：Bonferroni 或 Benjamini-Hochberg（FDR）。 | p_values, method |
| 179 | `power_analysis` | 统计方法 | 事后功效分析：给定效应量与样本量，检测出该效应的概率。 | effect_d, n1, n2, alpha |
| 180 | `chart_spec` | 图表与可视化 | 图表规格（Vega-Lite JSON）：数据 → 可渲染 spec。 | data, chart_type, title |
| 181 | `figure_caption_draft` | 图表与可视化 | 图注起草：图内容 + 发现 → 结构化图注 + 自查清单。 | figure_desc, finding, panel |
| 182 | `table_to_latex_booktabs` | 图表与可视化 | 行数据 → LaTeX booktabs 表格（列对齐自动猜测，支持表注）。 | rows, header, caption, label, note |
| 183 | `bibliometric_overview` | 文献计量 | 文献计量总览：年份分布、Lotka、Bradford、合作率。 | cards |
| 184 | `keyword_trends` | 文献计量 | 关键词逐年趋势：每年 Top 词、新兴词、衰退词。 | cards, top_n |
| 185 | `coauthor_metrics` | 文献计量 | 合作网络指标：密度、平均度、连通分量、桥接作者。 | cards |
| 186 | `thesis_defense_qa` | 科研人员工具 | 答辩预测问题：按主题/发现/弱点生成分类问题 + 应对要点。 | topic, findings, weakness |
| 187 | `research_journal_prompt` | 科研人员工具 | 研究日志提示：进展/卡点/想法/下一步 反思问题 + 模板。 | entries, period |
| 188 | `lab_meeting_agenda` | 科研人员工具 | 组会议程：条目按类型/优先级分配时间，问题优先。 | items, minutes |
| 189 | `factorial_design` | 实验设计 | 析因设计：因素×水平 → 运行清单（全因子/部分因子，含随机化顺序）。 | factors, randomize |
| 190 | `randomization_check` | 实验设计 | 随机化平衡检查：各组基线变量 SMD（标准化均数差）。 | assignment, baseline |
| 191 | `research_templates` | 研究工作台 | 列出内置科研模板（综述/实证/方法/复现/开题/预注册），含章节骨架与引导消息。 | - |
| 192 | `research_template` | 研究工作台 | 取单个科研模板的完整内容（章节骨架 + 引导消息）。 | id |
| 193 | `latex_outline` | 研究工作台 | 提取 LaTeX 源码的章节结构大纲（section/subsection/subsubsection，带行号）。 | tex |
| 194 | `bibtex_from_metadata` | 研究工作台 | 由文献元数据生成 BibTeX 条目（最小合法 @article/@misc，缺字段兜底）。 | title, doi, authors, year, venue |
| 195 | `review_prompt` | 研究工作台 | 生成「深度审稿」提示词：全文（>32k 截断）+ 本地双视角预分析，供 LLM 接续分析。 | text, claim_strength, detect_style |
| 196 | `session_search` | 研究工作台 | 跨会话搜索（桌面端本地会话库）：大小写不敏感匹配 user/assistant/tool 条目。 | query, limit |
| 197 | `lean_check` | 形式化验证 | Lean 4 形式化验证：对给出的 Lean 代码做真实编译校验，返回结构化诊断。 | code, timeout |
| 198 | `lean_scaffold` | 形式化验证 | 把定理的自然语言陈述转成 Lean 4 定理骨架（:= by sorry，供人工补证明）。 | statement, context |
| 199 | `lean_capable_disciplines` | 形式化验证 | 列出适用 Lean 4 形式化验证的学科（数学/计算机/逻辑/统计/运筹等）。 | - |
