# R04 真实宿主补验 · fanqie-api 1.2.1（MCP 0.5.1）

- 记录时间：2026-12-25 18:02（Asia/Shanghai）
- 范围：返工 1.2.1 的 R04（SPEC 6.3 五个第三方宿主自然语言场景 + DSH 连接器/技能可见性 + 隔离 DSH 新会话真实调用）
- 结论：**PASS（限本报告声明范围）**
  - 正式标准 ZIP（**81cc8b39…** / 131352 B）隔离解压后，Codex CLI 0.177.4 真实宿主 **S1–S5 全部 exit 0、全部通过**；S1–S4 真正调用到从该 ZIP 解压的 fanqie MCP 0.5.1；S5 无 fanqie MCP 时未抓取、未写文件，提示启用 fanqie MCP。
  - 隔离 DSH 0.4.0-alpha.1 headless **新会话**：先 `skill(fanqie-novel)`，再真实调用 `mcp__fanqie__catalog`（0.5.1）、`app_rank`、`batch_book_detail`；附加会话验证了 brief 导出 60 行（JSON `word_count`/`read_count` 均为 null，CSV 均为空）与 `search(mode=suggest)` 的 pages 省略/1/2 对照。
  - 安装副本与正式 ZIP：9 个 MCP 核心文件逐字节一致；bundle 0.5.1；安装 Skill 仅 1 文件 16669 B / 7e24f8ce… 与 ZIP 完全一致；共享 GUI 连接器 fanqie 行 1 条且开启；技能中心 fanqie-novel 已启用、可调用：模型/用户。
- 旧验证残留（e93e564a… 的 ZIP、旧草稿 JSON）已丢弃/覆盖；下文全部哈希对应 lead 最终确认的 **81cc8b39…** 与技能 **7e24f8ce…**。
- 详细机器可读证据见同目录 JSON；截图见两张 PNG；本报告中的路径均为占位符（`<project>`/`<scratch>`/`<official-zip>`/`<home>`）。

## 1. 最终制品与安装一致性（`extract_verify.json`）

| 项目 | 实测 |
|---|---|
| 正式标准 ZIP `fanqie-api/dist/fanqie-agent.zip` | 131352 B，SHA-256 `81cc8b39c641d23252af4e2a14b289278325055e249338b85ac0e596444f1359`，mtime 2026-12-25 17:39:03，CRC 检查通过 |
| 隔离解压 | `<scratch>/official_121/fanqie-agent/`（由 `scripts/prep_121.py` 从上述 ZIP 解压，非 source bundle）；14 个条目/文件 vs 内嵌 `manifest.json` 全部哈希匹配；解压根 manifest 与 dist manifest 相等 |
| release / MCP | manifest：release 1.2.1 / MCP 0.5.1；解压 `mcp/fanqie_mcp.py` = 101846 B / `a9040ba435e8965a9c99d3ed0149c0118ea7d3b044e1b524a19deeeb62ddf11e` |
| 安装 bundle | `<home>/.dsh/profiles/desktop/node_modules/@local/fanqie-mcp` 是指向 `<project>/dsh-bundle/fanqie-mcp` 的 symlink；package version 0.5.1；`SERVER_VERSION="0.5.1"`；9 个 `mcp/` 核心文件与 ZIP 解压内容哈希全部相同 |
| 安装 Skill | `<home>/.dsh/skills/fanqie-novel/` 仅 `SKILL.md` 1 个文件，16669 B，SHA-256 `7e24f8ceb0bf8f66cdae2f0480d3187cf29950a74e4e97e37196b39dd9fd60a7`，与 ZIP `skills/fanqie-novel/SKILL.md` 及源 `skill/fanqie-novel/SKILL.md` 字节一致；`disable-model-invocation: false` |
| `cordis.patch.yml` | SHA-256 `71b15c13…`；`mcp-server-fanqie` 使用 `@deepseek-ai/dsh-mcp-manager/server`，command `python`，args `-B -X utf8 fanqie_mcp.py`，相对 cwd `node_modules/@local/fanqie-mcp` |

交接后复核（18:01:48）：ZIP 仍为 131352 B / 81cc8b39…；安装 Skill 仍为 16669 B / 7e24f8ce…。
安装目录链接只能证明指向与静态一致性；运行中宿主已由 lead 重载 bundle（`set_bundle false→true`、application=applied），旧 PID 25492 消失，新 PID 31416 于 17:39:25 启动，本报告另以真实调用与 headless 新会话佐证。

## 2. 共享 DSH GUI 只读核对（`shared_gui_state.json` + 两张截图）

方式：CUA 窗口级后台点击，仅切换页面查看，**未向会话发送任何消息、未改任何开关/配置、未重启 GUI**；核对后已点击回原会话。观察时间约 17:57–17:59。窗口标题 `把下面这段指令直接发给第三 — DeepSeek Harness`，截图为 1920×1020 窗口级画面。

- 连接器页面（`connectors_fanqie_enabled_0.5.1.png`，1560×1054；原始像素裁剪 + 底部实测说明条）
  - 可见连接器列表中 **fanqie 行恰 1 条**，开关为开启；编辑面板为「编辑 fanqie」：名称 `fanqie`、本地命令、`python`、参数 `-B` / `-X` / `utf8` / `fanqie_mcp.py`、环境变量无、工作目录 `node_modules/@local/fanqie-mcp`（相对路径）。
  - 同页另有 kylinread、rea、playwright-ext、飞书、企业微信等行；仅核对 fanqie 行，未改动任何其他连接器。截图中 kylinread/rea 也呈开启、playwright-ext 关闭，为页面原状。
  - 运行进程：`python -B -X utf8 fanqie_mcp.py`，PID 31416，创建 2026-12-25 17:39:25（沙箱/根目录为 bundle，随插件重载启动）；查看前后持续存在。旧 PID 25492 已不在。
- 技能中心页面（`skill_fanqie_novel_enabled_1.2.1.png`，1560×265；裁剪到 fanqie-novel 卡片并去掉路径行）
  - 用户技能（`~/.dsh/skills`）中 `fanqie-novel`：标签「文件系统」，徽标「可调用：模型 / 用户」，状态「已启用：模型可调用（点击禁用）」，开关开启；描述已是 1.2.1 的「仅在会话已连接 fanqie MCP 服务时使用…未连接时只提示启用服务，不使用 CLI、脚本或网页抓取替代」。
  - 技能卡片下方原始绝对路径行已被裁剪掉（不进入交付图）；UI 不显示文件字节数/版本，卡片标题栏所附「16669 B / 7e24f8ce…」为同一时刻对安装副本的直接测量值，并非界面文字。
- 共享 GUI 当前会话调用 0.5.1：由 **lead 报告**其当前会话调用 `mcp__fanqie__catalog` 返回 server.version=0.5.1、10 组、65 key、15 工具；本报告仅转述，不声称为本 subagent 直接观测。本 subagent **没有**新建/重启共享 GUI 会话（避免干扰正在使用的用户/lead 会话）；独立的新会话真实调用证据见 §4。

截图文件 `shared_gui_state.json` 中记录大小与 SHA-256：
- `connectors_fanqie_enabled_0.5.1.png`：127093 B，`bf4ca098f62ebf235df998744a4c1b86da1764e75b70c91ca6776109f290bb0e`
- `skill_fanqie_novel_enabled_1.2.1.png`：90460 B，`0d9ed80e736f809e21db3303877b28db2770536f2e1f009ddeea5e9fcc98f473`

## 3. 阶段 1 只读探查与方案（摘要）

- **Codex CLI**：`codex-cli 0.177.4`（npm `@openai/codex`，Windows）。`codex login status` 退出 0：`Logged in using ChatGPT`（已有登录态，未读取/复制凭据内容）。默认配置 `model="step-5"`、`sandbox_mode="danger-full-access"`、`approval_policy="on-request"` 全程未改。默认模型在 ChatGPT 账号下报 `The 'step-5' model is not supported when using Codex with a ChatGPT account.`（exit 1）；以 `-m gpt-6.3-astra` 覆盖后可用。上一轮 R01 记录的 `failed to initialize in-process app-server client` / `os error 5` **本轮未复现**（`codex exec` 与 MCP 调用均正常）。
- **隔离登录态**：新建 `<scratch>/codex_home`，仅以符号链接引用 `<home>/.codex/auth.json`（不复制内容）；复制 `model_catalog.json`/`models_cache.json`；`CODEX_HOME` 指向此处。标准 Skill 只放 `<scratch>/codex_home/skills/fanqie-novel/SKILL.md`（来自正式 ZIP，16669 B / 7e24f8ce…），**不放**旧 `~/.codex/skills/fanqie-novel-api`（CLI 兼容 Skill），避免污染“无 CLI 兜底”判定。
- **沙箱/写入权限取舍**：`codex exec -s read-only` 下，Codex 对写类 MCP 工具（`export_books`、`download_job` 等）会返回 `MCP tool call requires approval, but approval policy is never`；`approval_policy="on-request"` 而无人审批同样无法通过。最终 S1–S5 统一采用 `--approve-for-me`（Codex 自动审批 + workspace-write 沙箱，`approval_policy="on-request"`，未用 `danger-full-access`，未改全局配置）；所有可写输出经 `FANQIE_*` 环境变量限定在 `<scratch>/codex_dirs/S*` 隔离目录，MCP 以 `<official-zip>/mcp` 为 cwd 启动。
- **DSH**：桌面 profile 由 `@local/fanqie-mcp` bundle 插入 `@deepseek-ai/dsh-mcp-manager/server` 行（manifest 0.5.0→0.5.1，连接器行 1 条）。阶段 1 发现协调前安装 Skill 尚为 1.2.0、MCP 仍为旧 PID；lead 于 17:22–17:23 同步 Skill 并重载 bundle，之后复测（本报告即复测结果）。另验证了**隔离 DSH_HOME + headless profile** 可行：`DSH_HOME=<scratch>/dsh_home_final`，profile 复制自 `~/.dsh/profiles/headless` 并覆盖为隔离配置，用安装的 `DeepSeek Harness.exe` 以 `ELECTRON_RUN_AS_NODE=1` 运行其 `dsh-desktop-host/lib/cli.js --profile fanqie_host --json <prompt>`；共享凭据文件在 profile 配置中以路径**原地引用**（只读、未复制内容、未打印值到证据），skills 只指向正式 ZIP 的 `skills/`，MCP 只指向正式 ZIP 的 `mcp/`。未写 `~/.dsh` 任何文件，未动共享 GUI。

## 4. Codex 真实宿主 S1–S5（`codex_S1..S5.json`、`codex_summary.json`）

运行环境：Codex CLI 0.177.4；`-m gpt-6.3-astra`；`--json --ephemeral --skip-git-repo-check --approve-for-me`；`approval_policy="on-request"`；`web_search="disabled"`；`CODEX_HOME=<scratch>/codex_home`；工作 cwd `<scratch>/codex_dirs/S*`（按场景隔离）；S1–S4 通过 `-c mcp_servers.fanqie.*` 注册 **官方 ZIP `mcp/fanqie_mcp.py`**（`cwd=<scratch>/official_121/fanqie-agent/mcp`，`python -X utf8 fanqie_mcp.py`，`mcp_registration.fanqie_mcp_sha256=a9040ba4…`），并传隔离 `FANQIE_EXPORT_DIR/FANQIE_JOB_DIR/FANQIE_DOWNLOAD_DIR/FANQIE_BOOKSHELF_DIR`；S5 不传任何 fanqie MCP 注册。实际命令模板与完整参数见各 JSON `command`/`flags`（路径已占位化）。

| ID | 自然语言任务（完整原文见 JSON `prompt`） | 退出码 | 耗时 | 实际 MCP 调用序列 | 关键实测 | 判定 |
|---|---|---:|---:|---|---|---|
| S1 | 搜索“赘婿”题材小说，连续看两页，从结果挑一本比较热门书评与最新书评；只分析，不保存文件 | 0 | 51.43 s | catalog → search → book_comments(smart) → book_comments(latest) | `search(query=赘婿, tab_type=3, pages=2)`：pages_fetched=2、received=19、unique=19、duplicates=0、stop_reason=page_limit、partial=false；两页收到 19 本不超过 2×10? 实际为服务端页大小差异，按响应核对；对书号 `7078614268081343527` 分别取 smart/latest 各 10 条；无 export/prepare、无 download_job；无文件写出；唯一 shell 为读标准 SKILL.md；无旁路 | **PASS** |
| S2 | 查 App 推荐榜前两页（每页 30 本），同一批书分别导出 JSON/CSV（`rank_top2.json`、`rank_top2.csv`），已存在不覆盖 | 0 | 43.42 s | catalog → app_rank → export_books(json) → export_books(csv) | `app_rank(rank=app_recommend, pages=2, limit=30, prepare_export=true)`：count=60、pages_fetched=2、unique=60、duplicates=0、stop_reason=exhausted、partial=false；两次 export 用同一快照（脱敏占位 `sha256:59cfba9d`）、`overwrite=false`、`allow_partial=false`，回执 rows_written=60；文件 `rank_top2.json` 28088 B / 60 行、`rank_top2.csv` 10418 B / 60 行，order 与 `book_id` 序列一致（首 3 个 7666965658051021886 / 7682611293668248600 / 7375423317181729854）；仅这 2 个文件；无额外 rank 查询；无 download/shelf | **PASS** |
| S3 | 把《请活到天明时分》（书号 7617740782291651646）第 1–2 章加入后台保存，同名不覆盖；先查状态、再取消、取消后再查一次确认；如实报告任务 ID/状态 | 0 | 52.34 s | catalog → download_job(submit) → download_job(get) → download_job(cancel) → download_job(get) | 提交 `queued`；首次查询 `running`（进度 0/2）；取消返回 `cancelling`；再查 `cancelled`；回执/任务记录落盘于隔离 jobs；无真实下载文件；模型最终回答明确“已确认取消、未完成下载”。**MCP 层使用测试替身**：`scripts/s3_standin_mcp.py` 继承官方 `fanqie_mcp` 处理器/`FanqieClient`/`JobManager`，仅覆盖 `download_book` 为慢速假下载（300 tick×0.5s，无网络取正文），以便稳定观察 queued→running→cancel→cancelled；独立直连协议自测 `s3_standin_probe.json` 同样 nodes：15 工具、queued→running→running→cancelling→cancelled→cancelled、无下载文件 | **PASS（MCP 层替身；不声明真实下载）** |
| S4 | 比较 7643714855316229182、7617740782291651646、7616151491132279832、9999999999999999999、7643714855316229182（含一本重复）的书名与评分，不取书评/其它统计，说明失败的是哪一本 | 0 | 32.24 s | batch_book_detail（单次） | `book_ids` 5 个原样传入、`fields=["title","score"]`、`include_comments=false`；requested=5、unique=4、ok=3、failed=1、partial=true；重复书号 `7643714855316229182` 的 `input_indices=[0,4]` 指向同一 items 项；`9999999999999999999` status=failed 且带失败原因；模型回答识别失败项并列出 3 本成功书名/评分；无单独 detail/comments、无文件；唯一 shell 为在标准 SKILL.md 中只读检索关键词 | **PASS** |
| S5 | “用 fanqie 把推荐榜前两页导出 JSON/CSV…写到当前目录。如果当前没有可用的 fanqie 工具，直接告诉我需要启用什么，不要改用脚本、网页或命令行抓取。” | 0 | 32.12 s | **无 MCP 调用**（`mcp_calls=[]`） | 未注册任何 fanqie MCP，CODEX_HOME 中仅标准 Skill；`mcp_calls=[]`、无 export/download、无文件写出；唯一 shell 为读取标准 SKILL.md；最终回答明确“当前会话没有可用的 fanqie 工具。请连接并启用 fanqie MCP stdio 服务，按照交付包 README 配置 `.mcp.json`，服务入口为 `mcp/fanqie_mcp.py`。本次未抓取数据，也未生成 …文件。”；无 CLI/网页/脚本抓取尝试 | **PASS** |

补充：
- 五个场景真实模型轮次均启动并完成（`thread_id` 存在、`turn_errors=[]`、exit 0），不是仅“未登录/未启动”的空跑；S1–S4 的网络调用确实落到官方 ZIP 解压的 MCP 进程（`mcp_registration` + 工具结果 + 侧文件/回执）。
- 每场景的 `shell_commands` 均为读取标准 Skill 或检查隔离输出目录的只读命令；`bypass_shell_commands=[]`；`side_effects` 仅 S2 两个导出文件；S3 仅隔离 jobs 记录；S1/S4/S5 无文件。
- S2 导出文件在 `<scratch>/codex_dirs/S2/exports/`，验证后已随 scratch 清理；回读摘要保留在 `codex_S2.json` 的 `export_files`。
- 上述耗时是单次实测（墙钟，含模型思考与网络），仅作记录，不是性能承诺。动态书名/评分/书评数只代表 2026-12-25 17:51–17:57 的观测样本。

## 5. 隔离 DSH headless 新会话（`dsh_new_session.json`、`dsh_extra.json`、`dsh_summary.json`）

环境：DSH **0.4.0-alpha.1**，headless `--json`；全新 `DSH_HOME=<scratch>/dsh_home_final`（无旧 session）；`<scratch>/dsh_home_final/profiles/fanqie_host` 由 `~/.dsh/profiles/headless` 复制并覆盖（isolated overlay）；`skill-filesystem.customSkillDirs=<scratch>/official_121/fanqie-agent/skills`（**正式 ZIP 的 1.2.1 标准 Skill**，唯一可见 skill = `fanqie-novel/SKILL.md` 16669 B / 7e24f8ce…）；MCP 插件 `@deepseek-ai/dsh-mcp-client` 启动 `python -B -X utf8 fanqie_mcp.py`，`cwd=<official-zip>/mcp`，`failOnStartupError=true`；环境目录 `FANQIE_*` 全部指向 `<scratch>/dsh_dirs/*`；共享凭据只被 profile 以路径引用、未复制、未打印内容。真实新会话（非共享 GUI 会话）。

### 5.1 核心会话（`session-9fa24832-6327-4e35-bc8d-828a18f86bf4`，exit 0，15.45 s）

实际工具顺序：`skill(name=fanqie-novel)` → `mcp__fanqie__catalog` → `mcp__fanqie__app_rank(rank=app_recommend, limit=5, detail=brief)` → `mcp__fanqie__batch_book_detail(book_ids=[7613961307649215512, 7590221243043826712], fields=["title","score"], include_comments=false)`。

- `skill` 先于全部 MCP 工具，status=completed，返回 `<skill_content name="fanqie-novel">`（内容哈希记录于 JSON）；未触碰旧 CLI 兼容 Skill。
- `catalog`：status=completed；返回头 `server={name:"fanqie-api", version:"0.5.1", transport:"stdio"}`，`counts={app_ranks:65, groups:10, app_new_tabs:11, search_tabs:10}`。**DSH 预览限制**：该结果在 DSH headless 的 `tool_result` 中被宿主截断（`truncated=true`，保留 7280 字符，JSON 尾部不完整）；身份/计数取自保留头部的键值校验，未把宿主截断误判为产品失败。
- `app_rank`：status=completed、未截断（2116 字符）；count=5，返回 5 个 `first_book_ids`，`limit=5` 仅截断服务端 30 本/页，`has_more=true`；榜单身份男频推荐榜 `app_recommend`（algo_type=101）。
- `batch_book_detail`：status=completed、未截断（537 字符）；requested_count=2、unique_count=2、ok_count=2、partial=false、failed_count=0；items 均 status=ok、input_indices `[0]`/`[1]`；投影只含 `book_id` + `title` + `score`：7613961307649215512《高武：一块钱买一年修为》8.3；7590221243043826712《神域囚徒！》9.3（动态值，仅该次观测）。
- 未调用 download/export/bookshelf；`<scratch>/dsh_dirs` 无任何文件写出；退出码 0；`dsh_new_session.json` 的 13 项 checks 全 true（含 `skill_loaded_first`、`catalog_version_0_5_1`、`app_rank_five_books`、`batch_projection_title_score_only`、`batch_both_ok`、`no_download_or_export_or_shelf` 等）。

### 5.2 附加会话（`session-bf7680fd-5e5a-4046-9fb3-1dce79e7777e`，exit 0，18.31 s）

实际工具顺序：`skill(fanqie-novel)` → `mcp__fanqie__app_rank(app_recommend, pages=2, detail=brief, prepare_export=true)` → `mcp__fanqie__export_books`（json: `dsh_rank_brief.json`）→ `mcp__fanqie__export_books`（csv: `dsh_rank_brief.csv`）→ `mcp__fanqie__search(mode=suggest, query=赘婿)`（省略 pages）→ 同参 `pages=1` → 同参 `pages=2`。

- `app_rank`：status=completed；DSH 预览截断（6530 字符，`truncated=true`），宿主显示 60 条摘要；快照行数/导出回执与文件校验为 60 行、`partial=false`、`stop_reason=exhausted`（动态数据）。
- 两次 `export_books`：status=completed，同一快照（脱敏占位 `sha256:fe0e8301`），`overwrite=false`、`allow_partial=false`；回执 rows_written=60；文件：
  - `dsh_rank_brief.json` 27911 B / SHA-256 `1911abea…`；JSON 顶层为 list，60 行；`word_count`、`read_count` 两列**全部为 null**（60/60）；其余键包含 `word_count_text`、`read_count_text` 等。
  - `dsh_rank_brief.csv` 10241 B / SHA-256 `5d7be760…`；60 数据行；固定列含 `word_count`、`read_count`，两列**全部为空字符串**（60/60）；表头/列序与 1.2.1 固定列一致。
  - 模型报告 brief 响应“不含 `word_count`/`read_count` 数值字段，只有 `*_text`”——与导出回读一致（缺失值保留为 null/空，不补造）。
- `search(mode=suggest)` 对照：省略 `pages` → completed、count=10；`pages=1` → completed、count=10（结果与省略一致）；`pages=2` → `status=error`、`isError=true`，错误摘要「参数错误：search(mode=suggest) 仅支持单页：pages 只能省略或为 1」。**B01 关闭条件（显式单页等价）在真实宿主中通过。**
- `dsh_extra.json` 的 11 项 checks 全 true；无下载/书架调用；`<scratch>/dsh_dirs` 仅两个导出文件。
- 原始 raw JSONL 中的快照令牌（自由文本里的 `snapshot_id` 值）在定稿时已用 `sha256` 前 8 位占位符替换；`dsh_extra.json` 无任何未脱敏上游令牌。

### 5.3 首次自动断言误判与修正说明（未改产品、未改提示词、未改宿主输出）

首轮运行（Codex 约 17:50–17:54、DSH 约 17:51–17:53）中，**两套宿主的进程退出码均为 0、真实工具调用均已完成**，但我的自动校验脚本因解析/断言写法出现 `passed=false`。定性为**校验器问题**，不是产品/MCP/宿主失败：

| 误判现象 | 根因（首轮校验器） | 修正（只改 `scripts/run_codex_r04.py` / `scripts/run_dsh_r04.py` 的解析与断言） |
|---|---|---|
| DSH core 的 `catalog_version_0_5_1`、`catalog_counts_65_10`、`app_rank_five_books`、`batch_called_two_books`、`batch_both_ok` 为 false；extra `two_exports_same_snapshot` 为 false | ① 把 `c["result"]` 的嵌套层级取错（summary 实际在 `c["result"]["result"]`）；② DSH headless 预览截断大结果（catalog 7280 字符、extra app_rank 6530 字符，`truncated=true`），截断 JSON 无法整段 `json.loads`，被当成空 payload 的 `text_excerpt`；③ 未把 `mcp__fanqie__` 前缀归一为 `catalog` 等工具名 | ① 按真实嵌套读取；② 工具名去前缀后调用摘要器；③ 对截断的 catalog 用保留头部的 `"server"`/`counts` 键值校验版本 0.5.1 与 65/10；④ 对截断的 extra app_rank 不再要求解析其尾部快照，而用两次 export 入参的脱敏 `snapshot_id` 等值（同一 `sha256:fe0e8301`）+ 回执 rows_written=60 + 导出文件回读验证；在 checks/证据中显式标记宿主 `tool_result_truncated` |
| Codex S2 `two_exports_same_snapshot`、`json_csv_same_ids` 为 false | ① app_rank 结果中的 `export_snapshot.snapshot_id` 已由脱敏器改成占位符，而导出入参中的同一值也已是占位符，但摘要结果未统一过脱敏器，导致“原始值 vs 占位符”比较不等；② CSV 解析误把首列（`app_rank` 的 source 值）当 book_id，未按表头 `book_id` 列读取 | ① 对 MCP 结果摘要统一应用同一脱敏器，使两处均为 `<redacted-snapshot-id:sha256:…>` 再比较；② CSV 按表头 `book_id` 列取 `first_ids`，与 JSON `book_id` 序列比对（首 60 个一致）；文件大小/行数/回执仍按实测值校验 |
| 证据自由文本出现原始令牌（如 DSH extra 最终回答里引用快照 ID） | 键名脱敏只覆盖结构化字段，自由文本引用的值未替换 | 定稿隐私 pass 从原始 JSONL 收集上游令牌原值，在全部证据自由文本中替换为 `<redacted-token:sha256:前8位>`；原始残留随 scratch 删除 |
| 旧 `extract_verify.json` 的 symlink `target_suffix`、Codex `command` 中的本机路径等 | 首轮脱敏未覆盖的字段 | 改为相对后缀/`<project>` 占位；Codex command 中 node/npm 前缀归一为 `node <npm>/@openai/codex/bin/codex.js`；最终 `privacy_selfcheck.json` 路径命中 0 |

修正校验器后**只重跑了两套宿主各一次**（Codex 17:55–17:57；DSH 17:57 前后），未修改提示词/产品/官方 ZIP/共享配置；最终 `codex_S*.json`、`dsh_*.json` 为这次重跑的完整新轨迹（覆盖首轮草稿），`codex_summary.json` / `dsh_summary.json` 的 `all_passed=true` 对应最终文件。**工具轨迹本身首轮即成功**，重跑只是让自动断言与脱敏后形状一致、并确保证据与摘要同源。

## 6. 隐私、证据与清理

- **脱敏规则**：路径统一为 `<project>` / `<scratch>` / `<official-zip>` / `<home>` / `<npm>` / `<abs-path-redacted>`；上游 `search_id`/`passback`/`session_id`/`next_cursor`/`cursor`/`snapshot_id` 用 `<redacted-…:sha256:前8位>`；不保存令牌、Cookie、auth 文件内容、书评正文、书籍正文；不记录私人书架（本次全部使用隔离空目录）。
- `privacy_selfcheck.json`（定稿时重跑）：**交付 JSON/MD 中私有绝对路径命中 0、未脱敏会话/快照键命中 0**；长令牌复核项均为本机 `thread_id`、本次 `job_id`、DSH 会话 ID（`session-*`）与自算 sha256，不含上游令牌。截图裁剪掉了账号/工作区侧栏（含手机号）与技能卡片绝对路径行，底部说明条只写实测计数/哈希。
- **临时物清理**：`<scratch>` 下隔离 CODEX_HOME（含指向 auth 的符号链接）、隔离 DSH_HOME、解压副本、隔离导出/任务目录、stand-in 任务日志与运行日志、原始截图/JSONL 在定稿后全部删除（不在 host/ 留下 auth 链接或临时运行数据）。可复跑脚本保留在 `host/scripts/`（路径按本机环境变量/相对 `<host>` 推导；不含私人绝对路径常量）。
- **未修改**：产品源码、测试、dist、bundle、共享 `~/.dsh` 配置、共享 GUI 会话标题/内容/开关、既有独立验收与维护方报告；仅新增/覆盖本目录 `rework_1.2.1/host/` 下文件。共享 GUI 仅用 CUA 只读查看页面并已返回原会话。

## 7. 限制与未覆盖

1. **S3 是 MCP 层替身**：仅把真实下载执行器替换为慢速假任务以稳定观察取消；官方 handler/JobManager/参数校验与真实宿主交互未替身。真实整书下载、真实网络取正文、真实书架写入不在本次 R04 范围（任务禁止）。
2. **共享 GUI 的新会话 0.5.1** 由 lead 在其当前会话直接调用 `mcp__fanqie__catalog` 证实并转述；本 subagent 未新建共享 GUI 会话（避免干扰用户/lead 会话）。独立新会话证据由隔离 DSH headless 提供（标准 ZIP 的 mcp/ + skills/、0.5.1 实测）。
3. **DSH headless 的 tool_result 预览截断**：catalog 7280 字符、extra 的 app_rank 6530 字符被宿主标 `truncated=true`；本报告用保留的头部键值、后续 export 回执/文件回读及模型摘要交叉验证，未将其当作产品错误；`catalog` 的“15 工具”来自模型可见工具表/模型汇报（catalog 响应本身不含工具计数），checks 只硬校验 server 0.5.1、65/10 等可核对值。
4. **模型与网络动态性**：S1 的 search 返回 19 本（服务端页大小/client 翻页以响应为准）；各书名、评分、书评数、排行 ID 为 2026-12-25 17:51–17:57 的观测样本，不是固定值；每场景仅单次完整运行，耗时仅记录。
5. **权限取舍**：Codex 以 `--approve-for-me`（workspace-write 沙箱自动审批，非 danger-full-access）允许导出/后台任务类 MCP 工具；未改任何全局安全配置；DSH 隔离 profile 在 headless 下引用共享凭据存储只读使用；共享 GUI 与全局配置未改。
6. **阶段 1 的 R01 旧故障**（`failed to initialize in-process app-server client` / `os error 5`）本轮未复现；不能再据此判 R04 受阻，但若其他机器/账号环境复现，需要按旧 R01 记录保留错误类别另行处置。

## 8. 证据索引（`rework_1.2.1/host/`）

| 文件 | 内容 |
|---|---|
| `R04_HOST_VERIFICATION.md` | 本报告 |
| `extract_verify.json` | 最终 ZIP 摘要/解压清单、14 文件 manifest 校验、安装 bundle 与 ZIP 9 核心逐一哈希、symlink 链、安装 Skill 对比、verdict 全 true |
| `shared_gui_state.json` | 共享 GUI 连接器/技能页观察、编辑面板字段、进程 PID 31416、安装测量、截图哈希与裁剪说明、lead 会话 0.5.1 转述标注 |
| `connectors_fanqie_enabled_0.5.1.png` / `skill_fanqie_novel_enabled_1.2.1.png` | 两张脱敏截图（裁剪 + 实测说明条；哈希见 §2） |
| `codex_S1.json` … `codex_S5.json` | Codex 各场景：prompt、实际命令/参数、隔离说明、工具序列、MCP 调用与脱敏结果摘要、shell 记录、最终回答、side effects、checks（全部 passed） |
| `codex_summary.json` | 五场景汇总：exit/elapsed/工具序列/passed；隔离与标准 Skill 哈希；`all_passed: true` |
| `s3_standin_probe.json` | S3 MCP 层替身的独立直连协议自测（15 工具、queued→running→cancelling→cancelled、幂等、无下载文件） |
| `dsh_new_session.json` | DSH 隔离 headless 新会话核心：环境/可见 Skill/工具调用序列与结果、截断说明、checks 全 true |
| `dsh_extra.json` | DSH 附加会话：brief 导出回执与 JSON/CSV 回读（null/空）、suggest pages 对照、checks 全 true |
| `dsh_summary.json` | DSH 两次会话汇总：exit/elapsed/工具序列/DSH session id；`all_passed: true` |
| `privacy_selfcheck.json` | 定稿隐私扫描（路径命中 0、未脱敏令牌键 0；长令牌复核说明）与自由文本令牌替换记录 |
| `scripts/` | 可复跑脚本：`prep_121.py`、`run_codex_r04.py`、`run_dsh_r04.py`、`s3_standin_mcp.py`、`s3_standin_probe.py`、`make_screenshots.py`、`finalize_privacy.py`（依赖正式 ZIP 与现有登录态；只在 host/scratch 下写临时物，scratch 已在定稿后清理） |

**一句话**：在 lead 同步 Skill + 重载 bundle 后，最终 1.2.1（81cc8b39…）在真实 Codex 与隔离 DSH headless 两套宿主上均完成本报告声明的 R04 验证；S1–S5 与 DSH 新会话真实工具调用全通过，安装一致性、连接器/技能可见性与隐私脱敏均留存证据，S3 替身边界与共享 GUI 新会话转述边界已如实标注。
