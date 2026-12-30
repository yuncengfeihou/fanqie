# Agent 交付改造报告（FQ-AGENT-001 · 1.0.4 第四轮 A16 返工版）

> 实施方自测结论：**R1、R2、第二轮 A12/A16、第三轮 A16 与第四轮 A16 已修复；按原 SPEC 的 P0 A01–A16 逐项自测通过**。本报告是实施方复验记录，最终签收仍由原项目维护 Agent 独立完成。
>
> 日期：2026-12-25（Asia/Shanghai，UTC+08:00）。发布 **1.0.4**，MCP **0.3.4**。范围仍只含 P0；P1/P2 未实施，原始 `docs/FANQIE_AGENT_DELIVERY_SPEC.md` 与各轮验收/复验报告均未修改。

## 1. 本轮返工范围与复验入口

针对 [独立验收报告](FANQIE_AGENT_ACCEPTANCE.md) 的阻塞项 R1、R2 修复，并补做真实宿主/浏览器证据；第二轮按 [1.0.1 返工复验](FANQIE_AGENT_RECHECK_1.0.1.md) 对 A12、A16 做小范围返工；第三轮按 [1.0.2 返工复验](FANQIE_AGENT_RECHECK_1.0.2.md) 修复 A16；第四轮仅按 [1.0.3 返工复验](FANQIE_AGENT_RECHECK_1.0.3.md) 修复 A16 剩余诊断路径残留：

- **R1（A12）**：成功保存过的离线 TXT 在 queued / saving / failed 重试路径上不再丢失私有路径；公开视图把“上次成功”和“本次尝试”分开。
- **R2（A16）**：目录提示改为按实际配置计算；Web、MCP、CLI 与说明文档同步；旧备份/新版摘要分别记录；脱敏并补齐真实宿主证据。
- **第二轮 A12**：TXT 改为目标同目录唯一临时文件，写入/刷新/关闭成功后原子提交；覆盖写入中断、磁盘不足或提交失败时旧成功文件逐字节保留，只有提交成功后才更新成功元数据。
- **第二轮 A16**：公开书架错误递归移除本地绝对路径，覆盖嵌套 `attempt` 与历史记录；显式下载成功结果路径合同不变。修正本报告两处表述：R1 附录不是 stdio 调用，Web 详情端点不返回 `store`/`storage_id`。
- **第三轮 A16**：仅对错误、异常与历史诊断字段做路径脱敏，书名、分类、简介、标签、作者、章节名等业务字段保持原文；修复目录名含括号等特殊字符时的残留，并把第三轮附录纳入永久回归。
- **第四轮 A16**：不再逐个补充标点正则。新系统异常在字符串化前按异常类型/错误码转译为操作类型、原因与重试提示；历史诊断只要仍可能含路径就整条降级为安全提示，避免逗号、单引号、中文分号等目录字符留下残片。附录 8 组目录、每组 9 次标记检查（共 72 次）纳入永久回归。未改原子写、目录优先级、工具 Schema 或已通过架构。
- **A06 / A13 / A15** 的 1.0.1 真实宿主/浏览器证据保留；本轮未改 Web 或宿主架构，只重新验证 1.0.4 安装副本与全部自动测试。未运行任何 danger-full-access 或复制个人凭据的宿主测试。

所有命令从 `fanqie-api/` 运行：

```powershell
python -X utf8 tools\build_agent_packages.py
python -X utf8 tools\build_agent_packages.py --check
python -X utf8 tests\test_offline.py
python -X utf8 tests\live_smoke.py
python -X utf8 tests\web_smoke.py
python -X utf8 tests\test_mcp.py
python -X utf8 tests\test_agent_delivery.py
```

环境：Windows（NT 10.0.26300.0），PowerShell 7.6.6，Python 3.14.0，Node 26.8.2；真实 DSH desktop、Codex CLI 0.177.4（`gpt-6.3-astra`）、真实 Chromium（1440×900）。测试日志在 `research/audit/agent_delivery/final_*.txt`，构建变量或过滤器只使用相对路径。

## 2. R1：离线成功记录与本次尝试分离

### 2.1 根因与实现

旧实现中 `mark_offline_running` / `mark_offline_failed` 通过 `get_entry` 读取已剥离 `_path` 的公开记录再整体回写，因此第一次重试开始 saving 时就丢了 TXT 的私有绝对路径。R1 修复位于 `bookshelf_store.py`，MCP/CLI/Web 共用同一状态机：

- 私有索引保存 `offline.last_success._path`；对内用 `_success_record` / `_compose_offline` 组合，对外由 `public_entry` 递归移除所有 `_` 前缀键，并递归脱敏公开错误中的本地绝对路径。公开结果绝不含 `_path` 或其它私有键。
- `offline.status`、`error`、`failed_at` 与 `offline.attempt` 只描述**本次尝试**；`offline.last_success` 独立保存上次已经验证成功的 `file / bytes / chapters / missing / chars / saved_at`。顶级成功字段按旧契约镜像，方便已有客户端兼容读取。
- queued/saving/failed 状态转换不再丢弃成功路径；首次失败没有 `last_success`，不伪造成功字段。失败后 `status=failed`，但 `offline_path` 仍可由私有成功记录找到旧 TXT，Web `/api/bookshelf/<id>/file` 继续返回 200。
- 显式 `overwrite=true` 且成功时才更新关联为 `ready`；`download_book` 的协议默认仍为 `overwrite=false`，`local_bookshelf(save_offline)` 的协议默认仍为 `overwrite=true`；标准 Skill 要求两者都显式传 `overwrite:false`。没有通过修改默认值规避问题。

Web `web/app.js` 增加 `previousOfflineSuccess` / `offlineFileAvailable`：状态失败但仍存在上次成功时，数据显示“本次重存失败 · 旧 TXT 可用”，继续提供“下载已保存 TXT”并允许重新保存；首次失败不会显示旧文件下载。CLI 有上次成功时显示“本次重存失败 · 旧 TXT 可用”，并提示原 TXT 保留。

### 2.2 永久回归与附录复现

`tests/test_agent_delivery.py` 新增/保留的 R1 用例：

- `test_R1_offline_retry_preserves_last_success`：覆盖首次失败无线索、同名文件冲突、上游异常、重新创建 `BookshelfStore` 复查、公开结果剥离 `_path`、失败前后旧 TXT 字节和 HTTP 200 不变、显式 `overwrite=true` 成功替换。
- `test_R1_appendix_reproduction_against_release`：按首轮验收报告附录，对**正式 `fanqie-agent.zip` 解压出的标准 MCP**直接调用模块级 `_handle_tools_call`（不是 stdio），使用共享临时书架和真实 HTTP 回环，只把上游取书替换为合成夹具；观测 `before 200 → 重试失败 → after 200`，旧 TXT 字节不变。真正的 stdio JSON-RPC 验证另见 A03/A05。
- 本轮最终日志实跑：`[R1附录] 正式标准 ZIP + 直接 MCP 工具处理/真实 HTTP 回环：before 200 → 重试失败 → after 200，字节不变`；R1 unittest `ok`。

### 2.3 真实浏览器回归

临时隔离 Web（127.0.0.1:8766；临时目录已停服清理）用真实 Chromium 验证：临时书架的元数据通过真实 Web API 加入，挂接一个 123 字节的非版权合成 TXT 夹具，经 `mark_offline_done → queued → failed` 得到 R1 状态。刷新/进入“我的书架”后真实 UI 显示：

- 徽标“本次重存失败 · 旧 TXT 可用”，按钮“下载已保存 TXT”与“重新离线保存”；
- 下载链接 `/api/bookshelf/7617740782291651646/file` 在浏览器内取回 123 字节，SHA-256 `0744c776…aa28ee` 与初始夹具一致；
- 公开 `/api/bookshelf` JSON 无 `_` 前缀键，`offline.status=failed`，`last_success.file=a15_regression_old.txt`；书架的目录提示按实际启动配置显示并带 `storage_id=local_bookshelf.index`。

这是专门构造的 UI 状态夹具，不是把测试字节冒充整本小说；真实成功→失败→重启→覆盖由上面的永久自动测试验证。证据：`browser_modal_probe.json`、`web_shelf_round_r1r2_1440.png`。

## 3. R2 与第二至四轮 A12/A16：目录、文档、原子写入和证据

- `fanqie_paths.public_location`：在 cwd 内显示相对 POSIX 路径，外部目录只显示末级名，避免把用户绝对目录写进公开结果。MCP `local_bookshelf.list/add` 返回的 `storage` 与 Web `/api/bookshelf` **列表**返回的 `store` 按实际书架目录计算，并附稳定逻辑标识 `storage_id=local_bookshelf.index`；快照场景的 `storage_id=local_bookshelf.snapshot`。Web `/api/bookshelf/<id>` 详情端点不返回 `store`/`storage_id`，本版不扩展该 API。不再把自定义目录固定报成 `bookshelf/shelf.json`。`remove` 仅在原索引/快照删除后提示“原 TXT 仍保留在原位置”，不再声称 `downloads/` 或删除 TXT。
- Web 书架页、弹窗、动作 toast 与 CLI 的目录/删除提示同步；`web/index.html` 三处静态资源 `?v=` 更新为 `20261225agent101`，防止已有浏览器继续使用旧 `app.js` 的硬编码提示。真实浏览器先发现旧缓存后又用新版本全流程重跑，旧截图已弃用。
- 根 `README.md` 的推荐启动示例用 **8766**，并说明历史默认端口仍是 8765；`MCP_AND_SKILL.md` 分别列清 `list/get` 只读、`add/remove/save_offline` 写入/删除副作用，以及 App 榜翻页、搜索续页、书评游标各自的接续参数；说明标准 Skill 与兼容 Skill 不同时启用、共享目录启动注入与迁移真实状态不删除原 TXT。
- `API_REFERENCE.md`、`AUDIT_REPORT.md`、`packaging/` README、两个 ZIP 内说明、`dsh-bundle/fanqie-mcp/docs/DETAIL.md` 与版本同步；兼容性方面只更新了允许的说明字段。A04 测试记录：12 个工具顺序、非说明属性、类型、默认值、必填、annotations 精确；仅 `local_bookshelf`、`download_book` 的 description 与两者 `output_dir.description` 为已记录文本变化；catalog 键/计数/核心榜单表与基线一致，版本及目录提示随 1.0.4 更新。
- A14 旧备份原样保留，摘要单独记录：旧备份 `fanqie-novel-api` `d1200a4f…cc357`，1.0.4 兼容源 `8600fb51…f5c9`；二者不同是迁移预期，不再声称一致。DSH 实际安装的标准 Skill 从旧 `da622284…184b88` 更新为与源相同的 `1b5869fa…168e`。没有改动旧备份、没有删除任何书库/TXT。

### 3.1 第二轮 A12：TXT 原子写入

`official_api.write_txt` 现在先在目标同目录创建唯一临时文件，完成写入、`flush`、`fsync` 和关闭后才提交：

- `overwrite=true` 用 `os.replace` 原子替换；`overwrite=false` 用同文件系统 `os.link` 原子创建，目标已存在时拒绝，绝不退化为会覆盖竞态的替换。
- 写入、刷新、关闭或提交任一步异常，`finally` 都删除本次临时文件；旧成功文件不被打开为写目标，因此逐字节保持完整。
- `FanqieClient.download_book` 只在 `write_txt` 成功返回后产生成功结果，MCP/Web 随后才调用 `mark_offline_done`；失败仍进入 `mark_offline_failed`，不会提前更新 `last_success`。
- 同名冲突错误改为只显示文件名，不再把绝对路径写进公开错误；显式下载成功返回的 `download.path` 保持原合同。

### 3.2 第三轮 A16（历史）：诊断字段限定脱敏与特殊字符路径

第二轮把 `public_entry` 中所有字符串都做了路径替换，导致 `白天/黑夜`、`悬疑/推理`、`双视角 / 慢热` 等正常业务数据被误改；同时路径表达式把括号当作结束符，`D:\合集 (测试)\PRIVATE_EXAMPLE\sample.txt` 会残留后半段。

第三轮只改两处边界，不重构书架状态机：

- `BookshelfStore.public_entry` 仍递归移除所有 `_` 前缀私有键，但仅当字段名属于错误、异常、消息、历史、`attempt`、警告/原因等诊断集合，或位于这些诊断子树中时，才调用 `redact_absolute_paths`。书名、分类、简介、标签、作者、章节名、`last_success.file` 等业务字段原样返回；旧格式索引无需迁移。
- `fanqie_paths.redact_absolute_paths` 将括号、方括号、花括号视为合法路径字符，整段匹配后用回调保留不成对的右括号及后续 ASCII/中文标点与重试建议，避免包围路径的文本被吞掉。Windows、反/正斜杠 UNC、POSIX、`file://`、ASCII 冒号紧邻路径与中文紧邻路径继续覆盖；目录名内含逗号/句号/感叹号加空格时不误判为正文边界，HTTP(S) URL 保持原样。MCP 即时错误、Web 下载任务与 API 异常边界沿用同一函数；显式下载成功结果 `download.path` 合同不变。

### 3.3 第四轮 A16：结构化异常转译与历史诊断安全降级

第四轮验收确认第三轮书目保真已经通过，但 `_PATH_CHARS` 仍把单引号、中文逗号/分号当作路径结束符，历史错误会留下 `'Neil\PRIVATE_EXAMPLE\sample.txt` 等残片；新系统异常也可能把带路径的 `str(exc)` 直接公开。本轮不再增加特殊字符规则，而是改公共诊断入口 `fanqie_paths.public_diagnostic_text`：

- **新异常结构化转译**：接收异常对象时先按 `FileNotFoundError`、`PermissionError`、`FileExistsError`、`IsADirectoryError`、`TimeoutError`、`ConnectionError` 及 `errno` 映射生成安全原因；若异常带 `filename` 或原始文本可能含路径，则不拼接系统异常文本，只返回操作类型、原因、`<local-path>` 占位与重试建议。MCP 工具错误、Web 下载/API 错误和书架失败记录共用该入口。
- **历史诊断整条降级**：字符串先做粗粒度隐私判断；只要仍含反斜杠、`file:` 或非 HTTP URL 的斜杠，就不继续猜路径结尾，而是把整条消息替换为带操作标签的安全提示。因此目录名中的逗号、单引号、中文分号不会让后续目录/文件名残留。
- **业务边界不变**：`public_entry` 仍只处理诊断子树并递归移除 `_` 私有键；书名、作者、分类、简介、标签、章节名与 `last_success.file` 原样返回；显式下载成功的 `download.path` 合同不变。

### 3.4 永久回归与复验附录

`tests/test_agent_delivery.py` 新增/保留五个 unittest 方法：

- `test_A12_atomic_txt_write_preserves_previous_success`：真实 `FanqieClient.download_book` + MCP 书架状态 + HTTP 回环，依次覆盖首次写入失败、首次成功、覆盖写入中途失败、完整临时文件提交失败、显式覆盖成功。写入与提交故障都有注入计数断言，证明故障确实触发；每步检查旧字节、SHA-256、HTTP 200、`last_success.bytes` 与临时文件清理，并断言成功结果路径仍为绝对路径。
- `test_A16_public_errors_redact_absolute_paths_recursively`：在临时目录名放入唯一标记，真实触发同名冲突，递归检查 MCP list/get 与 Web list/detail 的字符串值；另写入含括号目录名和嵌套 `attempt.history` 的旧格式记录，验证历史读取无私有路径残留，同时断言书名、分类、简介、标签、章节名等业务字段逐字不变。新持久化错误无绝对路径，私有 `last_success._path` 仍正确定位旧文件。
- `test_A16_recheck_appendix_against_release`：直接从 [1.0.2 返工复验](FANQIE_AGENT_RECHECK_1.0.2.md) 提取附录 Python，对正式 1.0.4 标准 ZIP 运行。断言四处 MCP/Web 书目字段与输入逐字相同、私有磁盘记录未被改写、`PRIVATE_EXAMPLE` 不出现在任何公开记录，并验证括号目录历史错误已完整脱敏。
- `test_A16_recheck_103_appendix_against_release`：直接从 [1.0.3 返工复验](FANQIE_AGENT_RECHECK_1.0.3.md) 提取附录 Python，对正式 1.0.4 标准 ZIP 运行。解析 8 行输出并逐行断言 9 个 `True`，即 **8 组目录 × 9 次标记检查 = 72/72**；同时断言每组书目字段与输入逐字一致。
- `test_A12_recheck_appendix_against_release`：直接从 [1.0.1 返工复验](FANQIE_AGENT_RECHECK_1.0.1.md) 提取附录 Python，对正式 1.0.4 标准 ZIP 运行。附录内的 `assert failed["isError"]` 通过，证明 `OA.open` 故障点仍实际触发；输出四路路径布尔值均为 `False`，旧 TXT 磁盘字节与 HTTP 200 返回逐字节一致（SHA-256 由上面的原子写永久回归单独断言）。

五项针对性测试与 R1/R2 原回归均已实际通过；第二轮直接附录输出保存在 `final_recheck_appendix.txt`（四路路径布尔值全 `False`，旧文件/HTTP/`last_success.bytes` 均为 246，`status: failed`），第三轮附录输出保存在 `final_recheck_102_appendix.txt`（业务字段保真、私有记录未改写、无私有路径标记），第四轮附录输出保存在 `final_recheck_103_appendix.txt`（8 行、每行 9 个 `True`）。最终全套结果见第 6 节。

## 4. 真实宿主与浏览器补证

### 4.1 A06：真实第三方 Codex CLI，受限沙箱且 Skill 可读

`research/audit/agent_delivery/run_third_party_codex.py` 已重写并重跑：每个场景的临时 cwd 内含 `host_home`（`CODEX_HOME`）及唯一复制的公开标准 `skills/fanqie-novel/SKILL.md`；认证和模型目录只对已授权宿主的现有文件建 symlink，**不复制凭据、不读取/输出凭据字节**，运行前后 samefile 与大小/mtime 校验一致。以 Codex `--sandbox workspace-write`、`[windows] sandbox = "unelevated"`、`approval_policy=never`、`--ignore-rules` 运行；对 harness 自建且运行后删除的临时目录授予本机 Users 只读遍历，仅使公开 Skill 和发布工件可读，不改变凭据文件 ACL；`danger-full-access` 不再出现。

`third_party_codex_trace.json` 最终摘要：`skill_discovery.exit_code=0`、仅列标准 `fanqie-novel`；两个会话均成功执行读取标准 Skill 的 shell 命令（exit 0）。`with_mcp` exit 0、52.36 s，只有 1 个 `fanqie.app_rank`（`app_recommend`, `limit=3`, `pages=1`）实际调用，返回 3 本、`has_more=true`、`next_offset=30`；没有其它工具。`without_mcp` exit 0、51.26 s，只有读取 Skill，无 MCP/网页/CLI 业务调用，回答为未连接 `fanqie MCP`、请按 README 的 `.mcp.json` 配置启用并给入口 `mcp/fanqie_mcp.py`。轨迹仅含脱敏结构摘要，扫描无盘符绝对路径、用户名或原始 `session_id` 值。

### 4.2 A13：同一真实 DSH 会话的开关、版本与 Skill

> 以下 GUI/同会话记录是 **1.0.1 / MCP 0.3.1** 的真实历史证据，本轮未重做 GUI，不把它冒充 0.3.4。1.0.4 重建后已同步安装副本：bundle 仍为源目录 symlink，源/已安装 `fanqie_mcp.py` SHA-256 均为 `7ac5e63a…94e5b`；从安装 cwd 直启真实 stdio，initialize 与 catalog 均返回 `0.3.4`、12 工具、10 组/65 key，`app_rank` 返回 3 条且 stderr 为空。标准 Skill 已原子更新，源/安装 SHA-256 均为 `1b5869fa…168e`。详见 `installed_copy_verification_1.0.4.json`。

`plugin_manager set_bundle @local/fanqie-mcp` 先禁用后启用均返回 `changed=true, application=applied, warnings=[]`；profile 的已安装 bundle 是 `dsh-bundle/fanqie-mcp` 的 symlink，源/已安装 `fanqie_mcp.py` SHA-256 均为 `f712ae88…10b1`。随后在**同一会话**实际调用：

- `mcp__fanqie__catalog`：`server.name=fanqie-api`、`server.version=0.3.1`、`transport=stdio`，计数 `app_ranks=65, groups=10, app_new_tabs=11, search_tabs=10`；
- `mcp__fanqie__app_rank(rank=app_recommend, limit=3, pages=1, detail=brief)`：`source=app_rank`、返回 3 条、`has_more=true`、`next_offset=30`；续页 `session_id` 值未写入证据；
- 已安装的 `~/.dsh/skills/fanqie-novel/SKILL.md` 更新并 SHA-256 与源一致；skill catalog 在同会话刷新为只有 `fanqie-novel`，`skill` 工具真实加载成功（包含 R1 的 `last_success` 说明）。

通过 CUA 读取同一 DSH 窗口可访问性树并在后台导航到“插件 → 连接器”：看到唯一 `fanqie` 连接器行及启用开关，同一会话真实工具返回 0.3.1 印证开启状态。证据为**仅 fanqie 区域的脱敏裁图** `dsh_connectors_fanqie_crop.png` 与 Skill 中心启用行 `dsh_skill_fanqie_enabled_crop.png`（账号、无关工作区、用户目录和原始画面未保存）。详细摘要见 `host_dsh_verification.json`（`evidence_id=A13-dsh-host-r1r2`）。

### 4.3 A15：真实 Chromium 榜单 → 详情 → 最新书评 → 更多 → R1 书架

本轮以新缓存版本 `?v=agent101b` 打开 `http://127.0.0.1:8766/?v=agent101b`，实际加载 `/static/app.js?v=20261225agent101`、30 张榜卡。点击首张《请活到天明时分》（id `7617740782291651646`）后：详情/点评/书评统计加载完成（评分 9.6、点评人数 167,225、书评条数 50,908、411 章，均仅当时观测）；智能热门 10 条 → 切“最新书评”10 条 → “加载更多书评”20 条。

`#modal-root` 上的 capture animationstart 与 MutationObserver 结果显示：`modal-in` 仅 1 次，`.modal-card` 引用在详情、最新排序、加载更多后均为同一个且 connected，重建/身份变化 0，未捕获错误 0、未处理 Promise 拒绝 0。R1 书架页面的显示及旧 TXT 校验见第 2.3 节。新证据：`browser_modal_probe.json`、`web_rank_round_r1r2_1440.png`、`web_modal_reviews_round_r1r2_1440.png`、`web_shelf_round_r1r2_1440.png`（均为 1440×900）。

## 5. 最终制品（构建后实算）

| 制品（相对 `fanqie-api/`） | 字节 | SHA-256 |
|---|---:|---|
| `dist/fanqie-agent.zip` | 95028 | `7a53163bff9d74076aa3d57a8e5ba0114e6086be03e279f81b6862f3c5e05f7d` |
| `dist/fanqie-cli-skill.zip` | 98227 | `61fbd9a8ec41f15ae07d4b687ca2a03ddea2b91fd641de874e8d9dc9c5a3bece` |
| `dist/fanqie-agent.manifest.json` | 1908 | `e4b81dc228e5ceec43def1c031990409487296e61da77d86604d39eebaa64cb8` |
| `dist/fanqie-cli-skill.manifest.json` | 2194 | `e8e1fb873d1df2438d7d25e078739dfe6c8d95207945d8dfd24c30ae65c5755b` |
| `dist/SHA256SUMS.txt` | 360 | `1a5f248daa57992eb36c01968f21818d7837de6c4e6a504940015825709c7767` |

标准包：`release_version=1.0.4`、`mcp_version=0.3.4`、`artifact_type=agent-standard`、清单 11 个文件，MCP 0.3.4 + 唯一纯指南 `skills/fanqie-novel/SKILL.md`，无 CLI/Web/预览/缓存/书库。兼容包：`release_version=1.0.4`、`artifact_type=agent-compat-cli`、清单 12 个文件，自包含 CLI Skill 可独立运行。DSH bundle `package.json` 为 `0.3.4` 且与源逐文件一致。`package_hashes.json`、`final_build_check.txt` 与本表一致；`tools/build_agent_packages.py --check` 退出 0。

## 6. 本轮实跑计数

| 套件 | 通过/执行 | 失败 | 跳过 | 退出码 | 最终日志 |
|---|---:|---:|---:|---:|---|
| `tests/test_offline.py` | 14 | 0 | 0 | 0 | `final_offline.txt` |
| `tests/live_smoke.py` | 29（PASS 行） | 0 | 0 | 0 | `final_live.txt` |
| `tests/web_smoke.py` | 62（PASS 行） | 0 | 0 | 0 | `final_web.txt` |
| `tests/test_mcp.py` | 6 | 0 | 0 | 0 | `final_mcp.txt` |
| `tests/test_agent_delivery.py` | 23 | 0 | 0 | 0 | `final_agent_delivery.txt` |

原四层合计 **111** 项，新增交付测试 **23** 个 unittest 方法（包含 R1 永久回归、R1 附录、第二轮 A12 原子写、A16 诊断脱敏、第二至四轮复验附录；各方法含多条断言，不把本地替身计为联网成功），合计 **134** 项。构建输出与制品哈希见 `final_build_check.txt`、`package_hashes.json`；已有 `.cache/设备`、用户书架/下载在构建前后未改。最终 `final_agent_delivery.txt` 仅把测试打印的 Windows 临时根路径脱敏为 `<local-temp>`，未改测试文本或结果。动态数值仅是当时观测，测试断言结构/关系/参数传递。

**1.0.1 的一次实时上游瞬态（如实留痕）**：该版本最终复验期间有一次 `test_A07` 失败——推荐榜两页 30+30 出现 20 个重复 `book_id`。随后以交付的同版本标准包单独只读诊断 `app_rank`：两页仍各 30 条、交集 0；紧接着重跑完整 `test_agent_delivery.py` 为 18/18 通过（日志即最后一次通过运行）。没有修改或放宽该断言，也没有把失败日志冒充通过；它记录的是外部推荐榜分页的瞬时变异。标准 Skill 已要求遇到重复/停滞停止续翻并报告覆盖边界（不承诺第三方榜单永远稳定）；如需更强一致性需服务端分页保证，超出本项目控制。

## 7. A01–A16 逐项自测

| ID | 验证对象与实际观测 | 状态 | 证据 |
|---|---|---|---|
| A01 | 最终根目录保留原缓存/用户数据连续构建，两 ZIP/清单/校验文件字节一致；19 个缓存/用户文件摘要未变；ZIP 不含缓存或用户目录；file_count 11/12 | 通过 | `final_agent_delivery.txt` `[A01]`、`package_hashes.json` |
| A02 | 对正式 dist 临时副本做 5 类篡改（删核心、改字节、加缓存、加 CLI、重写自洽清单后加 CLI），均退出 1 并定位具体成员；正式 dist 哈希未变 | 通过 | `final_agent_delivery.txt` `[A02]`、`final_build_check.txt` |
| A03 | 正式标准 ZIP 解压到中文空格目录、无关 cwd、清空 FANQIE_*/PYTHONPATH；导入来自副本；initialize 版本 0.3.4、12 工具、catalog 10 组/65 key、app_rank 一页正常、stderr 空 | 通过 | `final_agent_delivery.txt` `[A03]` |
| A04 | 0.2.0 基线 vs 源/标准包/DSH 副本：工具顺序、非说明属性、类型、默认、必填、annotations 精确；仅两个工具 description 与两者 output_dir.description 是已记录文本差异；catalog 键/计数/核心榜表与 0.2.0 一致，版本与提示为 1.0.4 | 通过 | `final_agent_delivery.txt` `[A04]`、`baseline/mcp_baseline.json` |
| A05 | 未知 method −32601、未知工具 −32602、非法 pages 返回 isError；随后 catalog/ping 仍可用；stdout 纯 JSON-RPC | 通过 | `final_agent_delivery.txt` `[A05]` |
| A06 | 真实 Codex CLI 受限 `workspace-write` + unelevated；Skill 可读，有 MCP 仅 `fanqie.app_rank` 返回 3、无 MCP 只给配置提示；两会话退出 0，轨迹脱敏 | 通过 | `third_party_codex_trace.json`、`run_third_party_codex.py`、第 4.1 节 |
| A07 | 标准包真实 MCP：先 catalog（65 唯一 key/10 组），app_recommend 两页各 30、去重交集 0，续页带首页 next_offset/session_id（令牌值不入证据） | 通过 | `final_agent_delivery.txt` `[A07]` |
| A08 | 搜索两页 10+10 无交集（offset+search_id+passback）；app_new 维度→原子→new_715 落地页有效 | 通过 | `final_agent_delivery.txt` `[A08]` |
| A09 | 标准包真实 book_detail/book_comments：smart 首页 10 + next_cursor 续页 10（ID 无交集）、latest 10 条且统计字段为 null；本轮实现运行日志 `score_count=81115`、`comment_count=11513`（动态值），无正文/用户写入证据 | 通过 | `final_agent_delivery.txt` `[A09]` |
| A10 | 正式兼容 ZIP 独立解压、清环境运行 --help/ranks、JSON/CSV out、搜索 pages=2、固定夹具 --input-json 仅短书 1 章成功、多页提取器 | 通过 | `final_agent_delivery.txt` `[A10]` |
| A11 | 同一临时书架跨 cwd：CLI add → MCP list/get → Web 读取 → CLI remove → 三端重启复查；快照/索引清除、TXT 保留；显式>环境>旧默认，旧最小索引可读 | 通过 | `final_agent_delivery.txt` `[A11]` |
| A12 | 目录优先级/显式相对与环境 cwd 规则；MCP/CLI/Web 真 overwrite 行为；R1 成功→失败旧 TXT 可取；第二轮首次失败、写入中断、提交失败均保留旧字节/SHA-256/HTTP200 且清理临时文件，成功替换才更新元数据；正式 ZIP 复验附录故障注入实际触发 | 通过 | `final_agent_delivery.txt` `[A11]/[A12]/[A12原子写]/[A12复验附录]/[R1]/[R1附录]` |
| A13 | 1.0.1 真实 DSH 重载、同会话 catalog/app_rank、连接器开关与标准 Skill 证据保留；1.0.4 重建后安装 bundle symlink/核心哈希同步，安装 cwd 真实 stdio initialize/catalog 返回 0.3.4、12 工具、app_rank 3 条，标准 Skill 安装哈希与源一致 | 通过 | `host_dsh_verification.json`（历史）、`installed_copy_verification_1.0.4.json`、连接器/Skill 脱敏裁图 |
| A14 | 隔离切换/回滚不改原书架与 TXT；旧备份原样且摘要独立：备份 `d1200a4f…cc357`，1.0.4 兼容源 `8600fb51…f5c9`（预期不同）；旧备份仍可读取，新标准 Skill 源/安装摘要 `1b5869fa…168e` | 通过 | `final_agent_delivery.txt` `[A14]`、`package_hashes.json`、`installed_copy_verification_1.0.4.json` |
| A15 | 1.0.1 真实 Chromium 1440×900 证据保留：榜卡 30；同节点/一次 modal-in；最新 10→更多 20；R1 失败重试书架旧 TXT 可下载。第二轮未改 Web，重跑全部五套测试；R1/A12 专用回归见第 2、3 节 | 通过 | 第 4.3/6 节、`browser_modal_probe.json`、三张 `*round_r1r2_1440.png`、`final_*.txt` |
| A16 | 最终 1.0.4/0.3.4 包哈希/README/报告一致；`--check` 退出 0；目录、文档、安装副本同步；新异常结构化转译、历史诊断整条安全降级，业务字段逐字保真；第四轮附录 8 组目录×9 次标记检查=72/72 纳入回归；23 项交付测试与旧四层全部通过；日志无 Cookie/device/未脱敏分页值或原始正文 | 通过 | 第 3–6 节、`final_build_check.txt`、`package_hashes.json`、`installed_copy_verification_1.0.4.json`、`final_agent_delivery.txt`、`final_recheck_103_appendix.txt` |

## 8. 边界、清理与证据索引

- 仍只做匿名公开接口，未新增登录态/付费/验证码/绕过/DRM 能力，未改 APK、未改原项目，未新增 `.ps1`；P1/P2 未实施。
- 共享目录是同一路径上的顺序互读约定，不承诺并发文件锁；未显式注入时保留各入口历史默认，不自动共享。MCP 显式相对 `output_dir` 仍相对服务器包目录，环境相对值按进程 cwd。
- 原子写保证进程内异常下旧目标不被半写文件替换；未 fsync 父目录，因此不承诺极端断电后的 rename 持久性。`overwrite=false` 的原子防覆盖依赖文件系统硬链接支持；TXT 提交与 `shelf.json` 元数据更新仍为两个顺序步骤，不是单一跨文件事务。上述边界不改变本轮故障注入结果。
- 复验完成后已停止 127.0.0.1:8766 的临时 Web，删除 `a15_runtime`、Codex 临时 `a06_*` 运行目录、脚本 `__pycache__`、未裁的含账号/工作区的原始截图和调试控制台输出；只保留脱敏 JSON/裁图/测试日志。正式 `dist`、源与旧兼容备份未删。
- 动态榜单/书评/人数/界面文字均是 2026-12-25 当时观测，不保证与未来一致；复验以结构、关系与脚本输出为准。

最终证据目录 `research/audit/agent_delivery/` 的索引：

- 测试与构建：`final_offline.txt`、`final_live.txt`、`final_web.txt`、`final_mcp.txt`、`final_agent_delivery.txt`、`final_recheck_appendix.txt`、`final_recheck_102_appendix.txt`、`final_recheck_103_appendix.txt`、`final_build_check.txt`、`package_hashes.json`。
- R1/R2 + A15：`browser_modal_probe.json`、`web_rank_round_r1r2_1440.png`、`web_modal_reviews_round_r1r2_1440.png`、`web_shelf_round_r1r2_1440.png`。
- A06：`run_third_party_codex.py`、`third_party_codex_trace.json`。
- A13：`host_dsh_verification.json`（1.0.1 历史）、`installed_copy_verification_1.0.4.json`、`dsh_connectors_fanqie_crop.png`、`dsh_skill_fanqie_enabled_crop.png`。
- 可分发物：`dist/fanqie-agent.zip`、`dist/fanqie-cli-skill.zip`、两个独立 manifest、`dist/SHA256SUMS.txt`、`dsh-bundle/fanqie-mcp/`。

（旧版 1.0.0/1.0.1 的说明书摘要与宿主证据是历史材料；本报告与最终哈希是 1.0.4 / MCP 0.3.4 的交付依据。）
