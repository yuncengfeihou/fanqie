# Agent P1/P2 返工报告（FQ-AGENT-002 R01 · 1.2.1 / MCP 0.5.1）

> 实施日期：2026-12-25（Asia/Shanghai，UTC+08:00）
> 返工对象：维护方 1.2.0 独立验收 R01（`docs/FANQIE_AGENT_P1_P2_ACCEPTANCE_1.2.0_R01.md`）
> 现行制品：发布包 **1.2.1** / MCP **0.5.1** / **15 个工具**（工具集合与 0.5.0 相同）
> 上一版：1.2.0 / MCP 0.5.0；原件与历史报告均保留，未覆盖、未修改
> 结论性质：**实施方自测结论**；最终签收以维护方对正式 1.2.1 ZIP 的第二轮独立验收为准

## 0. 结论摘要

本轮只做 R01 定向返工，不重新立项、不重新逆向 APK、不新增工具、不扩大产品范围。

| 缺陷 | 验收项 | 根因（一句话） | 修复后自测 |
|---|---|---|---|
| BUG-01 书评游标在分页上限处循环 | B04 | `_continuous_comments` 只在回环到**当前**游标时置 `stalled`，下一游标已在更早页访问过时未立即检查，`pages=2` 落到 `page_limit` 分支并生成指向已访问游标的 `resume` | 通过：`stalled` / `partial=true` / `resume=null` / 2 次请求 / 已取书评保留 |
| BUG-02 导出快照补回未返回字段 | B06、B07 | 六个列表来源在 `_shape_books` 裁剪后，仍把裁剪前的内部 `books` 传给 `_maybe_export` / `_export_single_page`，快照从完整对象取回了响应中不存在的 `word_count`、`read_count` | 通过：六个来源 JSON/CSV `brief` 无补回字段；36 组合逐字段回读通过 |
| BUG-03 联想显式单页被拒绝 | B01 | `mode="suggest"` 分支用 `"pages" in args or "prepare_export" in args` 判断，错误拒绝合法显式默认值 `pages=1`；旧测试还把该合法调用写成应拒绝 | 通过：省略 / `pages=1` / `prepare_export=false` 等价；多页/导出非法值零上游拒绝 |

- 维护方原始独立探针（`research/audit/independent_1.2.0_R01/probe.py`、`sources.py`，未修改）在修复前复现全部缺陷，修复后在正式 1.2.1 ZIP 的隔离解压副本上全部满足关闭条件；实际输出见第 2、4 节与 `research/audit/agent_p1_p2/rework_1.2.1/{before,after}/`。
- 自动化回归：隔离副本 10 套共 **324/324 通过、0 失败、0 跳过、全部退出码 0**；隔离副本两次构建字节一致，且与正式 `dist/` 五件摘要一致；正式 ZIP 隔离解压真实联网小样本 22/22 通过（见 §6、§9）。
- 同类审计：另做只读定向排查发现 S1–S6 六项同类/邻近问题，**本轮一并修复**：单页导出 `resume` 一致与过滤保留、`web_rank` 显式 `rank_version=""`、真实 `app_rank_pages` 停止优先级与续查、导出在途淘汰保护、Windows 任务记录并发读写、Schema 描述澄清；新增 6 个回归方法（p1 +4、export +1、jobs +1），详见 §11。
- R04：**通过（限 §8 声明范围）**。真实 Codex CLI 0.177.4 五场景全部 exit 0：S1 搜索/书评只分析不保存、S2 同快照双导出、S3 提交→查询→取消（MCP 层替身，不声明真实下载）、S4 批量只读含重复/坏号、S5 无 MCP 时拒绝且无绕过；隔离 DSH headless 新会话 core+extra 均实际先 `skill(fanqie-novel)` 再调用 `catalog(0.5.1)/app_rank/batch_book_detail/export_books/search`；安装 Skill 16669B/`7e24f8ce…` 与 ZIP 一致、ZIP 9 个 MCP 核心与安装 bundle 9/9 哈希全同；连接器 fanqie 唯一启用、技能可调用、共享 MCP PID 31416 已用 `-B`；两张脱敏截图与 `host/` 原始 JSON 留存，详见 §8。
- 遗留限制见第 10 节。整体自测结论：三处 R01 缺陷关闭、同类审计 S1–S6 修复并回归，强制自测项 R01–R04 通过（R04 限声明范围；S3 替身与共享 GUI 新会话转述边界已标注），R05 非阻断回归通过；**最终只能作为实施方自测结论，维护方第二轮独立验收决定签收**。

## 1. 交付物与证据入口

| 类别 | 位置 |
|---|---|
| 正式标准包 | `dist/fanqie-agent.zip`（1.2.1 / MCP 0.5.1） |
| 正式兼容包 | `dist/fanqie-cli-skill.zip`（1.2.1） |
| 清单与校验值 | `dist/fanqie-agent.manifest.json`、`dist/fanqie-cli-skill.manifest.json`、`dist/SHA256SUMS.txt` |
| 1.2.0 原始制品备份 | `research/audit/agent_p1_p2/rework_1.2.1/original_1.2.0_dist/`（含 `original_hashes.json`） |
| 返工证据目录 | `research/audit/agent_p1_p2/rework_1.2.1/` |
| 独立探针（未改） | `research/audit/independent_1.2.0_R01/{probe.py,sources.py}`；SHA-256 见 `before/prepare_record.json`、`after/prepare_record.json` |
| 维护方验收报告（未改） | `docs/FANQIE_AGENT_P1_P2_ACCEPTANCE_1.2.0_R01.md` |
| 历史交付报告（未改） | `docs/AGENT_P1_P2_DELIVERY_REPORT.md`（1.2.0 / 0.5.0） |
| 历史 P0 报告（未改） | `docs/AGENT_DELIVERY_REPORT.md` 等 |
| 本轮修改的现行文档 | `README.md`、`MCP_AND_SKILL.md`、`API_REFERENCE.md`、`AUDIT_REPORT.md`、`packaging/standard/README.md`、`packaging/compat/README.md`、`dsh-bundle/fanqie-mcp/docs/DETAIL.md`、`skill/fanqie-novel/SKILL.md`、`skill/fanqie-novel-api/SKILL.md` |
| 本轮新增/更新的测试 | `tests/test_agent_p1.py`（修改旧断言、新增 15 个测试方法：R01 11 + 同类 S2/S3/S4 4）；`tests/test_agent_exports_unit.py`（+1 S5）；`tests/test_download_jobs_unit.py`（+1 S1）；`tests/test_agent_delivery.py`（版本断言、本报告存在/矩阵检查、记录 S6 的 `book_comments.include_raw` 仅描述变化） |
| 本轮新增证据脚本 | `research/audit/agent_p1_p2/rework_1.2.1/scripts/{prepare_after.py,run_isolated_suites.py,run_formal_zip_live.py,run_probe.py,run_rework_checks.py,privacy_audit.py}` |

## 2. 修复前复现结果

保护：先将 1.2.0 的 `dist/` 五件原件复制到 `original_1.2.0_dist/` 并逐字节核对 SHA-256（`original_hashes.json`；`fanqie-agent.zip` = `9bb3c75d…a763445`，`fanqie-cli-skill.zip` = `508a3403…e5e5398`），再从原件隔离解压到 `before/fanqie-agent/`，将未修改的维护方 `probe.py`、`sources.py` 复制到解压根上一级，从 `before/fanqie-agent/` 以清空 `FANQIE_*`/`PYTHONPATH` 的环境执行。

执行记录：`before/prepare_record.json`、`before/probe_before.json`（及 `.receipt.json`）、`before/sources_before.json`（及 `.receipt.json`）；两次探针退出码均为 0（探针自身用断言/汇总 JSON 表达结果，不能只看退出码）。修复前实际输出与维护方 `research/audit/independent_1.2.0_R01/*.json` 一致：

```json
// before/probe_before.json（节选）
"cursor_cycle_pages_2": [2, "page_limit", false, false, 55, 111],
"cursor_cycle_pages_3": [2, "stalled", true, true, 55, 111],
"brief_extra_json": {"word_count": 12345, "read_count": "6789"},
"brief_extra_csv":  {"word_count": "12345", "read_count": "6789"}
```

```json
// before/sources_before.json（节选）
"suggest": [[{}, false, 1], [{"pages": 1}, true, 0], [{"pages": 2}, true, 0]],
"app_rank_brief": {"json": ["word_count", "read_count"], "csv": ["word_count", "read_count"]},
"web_rank_brief": {"json": ["word_count", "read_count"], "csv": ["word_count", "read_count"]},
"app_category_books_brief": {"json": ["word_count", "read_count"], "csv": ["word_count", "read_count"]},
"web_category_books_brief": {"json": ["word_count", "read_count"], "csv": ["word_count", "read_count"]},
"recommend_brief": {"json": ["word_count", "read_count"], "csv": ["word_count", "read_count"]},
"search_brief": {"json": ["word_count", "read_count"], "csv": ["word_count", "read_count"]}
```

- `cursor_cycle_pages_2`：第 2 页响应把下一游标指回已访问的 `0`；因检查只在当前 `A` 上比较，2 页额度耗尽后落入 `page_limit`、`partial=false`、`resume` 非空（`resume_is_none=false`）；已取 2 条书评、统计 55/111 保留但状态/续页错误。同两页在 `pages=3` 时因为还有下一轮循环才在循环顶部发现已访问，说明是判断时机问题而非数据问题。
- 六个 `*_brief` 来源导出 JSON/CSV 都从内部完整对象补回 `word_count=12345`、`read_count="6789"`；同来源 `full` 无多余字段（`[]`）。`suggest` 显式 `pages=1` 返回 `is_error=true`、0 次上游调用；省略时 `false, 1`。
- 原测试 `tests/test_agent_p1.py::SchemaAndLegacyContractTests::test_suggest_and_book_comments_reject_unsupported_export_controls` 把 `{"query": ..., "mode": "suggest", "pages": 1}` 列为应报错项，正是把合法单页参数写成“成功拒绝”。原因：把“不支持多页”误写成“只要出现 `pages` 键就拒绝”，忽略了默认值显式化 `pages=1` 与 Schema `1..10`/规格 §2.1 的单页合同；现已在旧用例中移除该输入并注明原因，另立等价性用例。

## 3. 根因、修改文件与修复逻辑

### 3.1 BUG-01 / B04：书评游标循环优先于分页上限

**根因**：`fanqie_mcp.py::_continuous_comments` 的分支顺序为 `has_more=false → empty_page → no_new_items → missing_state → str(next_cursor)==state → 赋值 state`，随后循环顶部才查 `state in seen_states`。当 `next_cursor` 不是当前游标、而是更早访问过的游标时（`0→A→0` 在最后一页 `A→0`），不会命中自环比较，循环在 `pages` 耗尽后进入 `else: page_limit` 并返回指向 `0` 的 `resume`。`pages=3` 多一轮才会在顶部命中 `seen_states`，暴露了检查时机错误。

**修复**（`fanqie_mcp.py::_continuous_comments`）：每页成功合并后、在把 `next_cursor` 交给下一次迭代前计算 `next_state = str(next_cursor)`，若 `next_state in seen_states` 立即置 `stop_reason="stalled"`、`partial=True`、`resume=None` 并 `break`；因此该判断位于 `for ... else` 的页数上限之前。`seen_states` 初始已加入初始游标，同时覆盖当前游标原地停滞、非零初始游标回环、多节点循环与恰好限制在最后一页的循环；已取得的评论、总数/评分统计保留，且不请求额外一页确认。

**搜索同类边界**（`fanqie_mcp.py::_continuous_search`）：原实现已有 `int(next_offset) > int(state[0])` 的严格前进检查，在最后一页也先于 `else` 判定；本轮额外在赋值前加入 `next_state in seen_states` 显式检查，使其与书评采用同样的“先查已访问状态、后判页数上限”结构。新增用例验证 `0→30→0` 在 `pages=2` 为 `stalled`，`0→30→60→30` 在 `pages=4` 不请求第 4 页，正常 `page_limit` 与 `exhausted` 的 `resume` 语义不变。

### 3.2 BUG-02 / B06、B07：快照只从实际返回的已裁剪行建立

**根因**：`app_rank`、`web_rank`、`app_category_books`、`web_category_books`、`recommend(source="book")` 在调用 `_shape_books(books, detail)` 得到 `out["books"]` 后，仍把裁剪前的 `books` 传给 `_maybe_export` / `_export_single_page`；`_continuous_search` 也把去重合并后的内部完整 `merged` 列表作为 `rows` 返回并传入 `_maybe_export`。`ExportStore` 的 `_project_rows` 按固定列白名单从传入对象取值，于是 `brief` 未返回的 `word_count`、`read_count` 被从内部完整对象补回。单页 `_export_single_page` 还把裁剪前 `rows` 用于 `page_summary` 计数。

**修复**（`fanqie_mcp.py`）：
- 新增 `_returned_books(out)`：只返回 `out["books"]`（即经 `_shape_books` 与搜索去重后真正序列化给调用者的列表）。
- `_maybe_export` 文档明确列表响应必须传入 `_returned_books(out)`；`app_rank` 准备快照（含多页）改传 `_returned_books(out)`。
- `_export_single_page(out, source, partial=False)` 不再接收外部 `rows`，内部一律 `rows = _returned_books(out)`；`web_rank`、`app_category_books`、`web_category_books`、`recommend(source="book")` 四个调用点同步改为只传 `out` 与来源。
- `_continuous_search` 的第二个返回值改为 `out["books"]`（已裁剪、已去重），`tool_search` 的准备快照据此建立；单页与多页、`brief`/`full` 同样走这一个来源。
- `batch_book_detail` 保持原路径：`rows` 由各返回项的已投影 `item["book"]` 组成；未改字段选择/投影逻辑。导出固定列序、零值、长书号、顺序、重复、公式转义、原子写等 `agent_exports.py`/`detail_projection.py` 逻辑未改，仅快照输入行改为“实际返回行”。

**结果**：`brief`/省略 `detail` 的 JSON 导出未返回字段为 `null`、CSV 为空单元格；`full` 仍导出已返回的完整白名单字段；`batch_book_detail` 只导出已选字段；六来源订单、重复与搜索去重后的返回行一致；导出不触发任何上游调用。**同类审计追加（S5）**：`agent_exports.py::_ensure_snapshot_valid` 在写文件前复查 `snapshot_id` 是否仍是当前 store 成员；导出在途被第 9 份快照淘汰时返回 `unknown_snapshot` 且不写文件，固定列序/零值/转义/原子写逻辑未改。

### 3.3 BUG-03 / B01：联想显式单页与默认值等价

**根因**：`fanqie_mcp.py::tool_search` 的 `mode == "suggest"` 分支使用键存在性判断 `"pages" in args or "prepare_export" in args`，把 `pages=1` 与 `prepare_export=false` 这类合法显式默认值一并拒绝；旧测试把 `pages=1` 写进拒绝列表，导致回归基线把缺陷固化为预期。

**修复**（`fanqie_mcp.py::tool_search`）：先经既有严格解析得到 `pages`（1..10 整数、默认 1）与 `prepare_export`（布尔、默认 false，null/非布尔拒绝）；`mode=="suggest"` 时仅当 `pages != 1` 或 `prepare_export` 为真才报输入错误（错误文案分别点明 `pages`/`prepare_export`），随后才调用 `search_suggest`。因此省略、显式 `pages=1`、显式 `prepare_export=false`（含二者同时）同结构、同类型、同一次上游请求且不产生快照/文件；`pages=2..10/0/11/true/false/1.5/null/"1"` 与 `prepare_export=true/null/"true"/1/0` 均在调用上游前拒绝。`search` 的 MCP 工具描述、`pages` 与 `prepare_export` 的 search 专属 Schema 描述同步写订单页与拒绝规则；`skill/fanqie-novel/SKILL.md` 与文档同步。

### 3.4 修改文件清单（权威源 → 同步副本）

| 文件 | 修改 |
|---|---|
| `fanqie_mcp.py` | `SERVER_VERSION = "0.5.1"`；`_returned_books`；`_maybe_export`/`_export_single_page` 来源收紧；六个列表来源与 `_continuous_search` 快照行来源；`_continuous_comments` 下一游标已访问优先判定；`_continuous_search` 显式已访问检查；suggest 校验；search 工具描述/参数 Schema |
| `tools/build_agent_packages.py` | `RELEASE_VERSION = "1.2.1"`（继续同步已改的权威核心到 `dsh-bundle/fanqie-mcp/` 与 `skill/fanqie-novel-api/scripts/`，构建两份 ZIP/清单/SHA-256） |
| `tests/test_agent_p1.py` | 纠正错误的 suggest 断言；新增等价性用例与返工回归方法（R01 11 个 + 同类 S2/S3/S4 4 个，共 15 个新测试方法；含 36 组合矩阵并打印 `[MATRIX-1.2.1]` 逐组合记录） |
| `tests/test_agent_exports_unit.py` | 新增 S5：导出在途被淘汰快照拒绝写入且不留文件/临时文件（+1） |
| `tests/test_download_jobs_unit.py` | 新增 S1：真实只读第二实例并发轮询与 owner 进度/终态写盘并发，不误取消、不误报不存在、状态与磁盘一致（+1） |
| `tests/test_agent_delivery.py` | 1.2.1 / 0.5.1 版本断言；新增本返工报告存在、含版本与 22 项矩阵行检查；A04 Schema 守卫记录 S6 `book_comments.include_raw` 仅 description 变化 |
| `fanqie_api.py`、`agent_exports.py`、`download_jobs.py` | 同类审计 S4/S5/S1 修复（真实 `app_rank_pages` 停止/resume、快照在途成员复查、Windows 共享冲突有限重试与读取保底） |
| `skill/fanqie-novel/SKILL.md` | 标记 0.5.1/1.2.1；同步 suggest 单页/显式默认值、resume 仅在安全可续时非空、快照只记录实际返回字段、在途淘汰不写文件 |
| `skill/fanqie-novel-api/SKILL.md` | 补充 1.2.1 兼容包说明（CLI 命令/参数未变；共享 `app_rank_pages` 修复随包同步） |
| `README.md`、`MCP_AND_SKILL.md`、`API_REFERENCE.md`、`AUDIT_REPORT.md` | 版本、R01 修复合同、证据与本报告链接；R04 状态实况 |
| `packaging/standard/README.md`、`packaging/compat/README.md`、`dsh-bundle/fanqie-mcp/docs/DETAIL.md` | 1.2.1 / 0.5.1、R01 合同与宿主验收实况（由构建同步进包或随 bundle） |
| `dsh-bundle/fanqie-mcp/fanqie_mcp.py`、`package.json` 等 | 由 `tools/build_agent_packages.py` 从权威源同步；`package.json` 版本 0.5.1 |
| `dist/*` | 由构建器重新生成 1.2.1 标准/兼容 ZIP、manifest、SHA-256（原件备份在 `original_1.2.0_dist/`） |

未修改：维护方验收报告、`research/audit/independent_1.2.0_R01/` 两个探针及其输入/输出、1.2.0 历史交付报告、1.0.4 基线、无关模块与既有有效测试断言（除上述版本号、旧 wrong 断言纠正及 A04 记录 S6 描述变化外）。

### 3.5 主动同类问题排查与修复（S1–S6）

按 R01 指令 §四“主动检查同类问题…发现同类问题应一并修复和增加回归测试”，实施中另派只读审计对分页/默认值/resume/快照/投影/任务竞态做了定向排查，报告在 `research/audit/agent_p1_p2/rework_1.2.1/audit/similar_issues_review.md`（只读产物，已对其中示例路径脱敏）。六项发现全部在本轮修复（不改工具数量/参数合同，不新增功能）：

| 编号 | 发现（审计报告证据） | 修复 | 回归 |
|---|---|---|---|
| S1（高） | Windows 上第二实例只读轮询与 owner 原子替换 `job-*.json` 共享冲突：`os.replace` 瞬时 `PermissionError` 被 `on_progress` 当取消、`_storage_error` 永久毒化、最终持久化失败被吞；读取侧偶发把已知任务漏掉报“任务不存在” | `download_jobs.py`：`os.replace` 对 `PermissionError` 有界重试（10×10ms + 39×40ms，约 1.7s 上限）；`_persist` 对 `PermissionError` 不永久毒化；`on_progress` 持久化失败不置 `cancel_requested`；`_load_from_disk` 对瞬时打开失败有限重试，仍失败时保留已加载的已知状态 | `test_second_instance_concurrent_reads_do_not_fail_or_cancel_live_job`（真实两 manager + 观察线程，2 trial；jobs 29→30） |
| S2 | `web_rank` 显式 `rank_version=""` 被 `_arg_text` 拒绝，而默认值解析结果就是 `""`；单页导出 `resume` 携带空串后原样回传失败 | `_arg_text(..., allow_empty=False)` 增加可选开关；仅 `rank_version` 允许空串（仍拒绝非字符串/布尔/非标量类型与其他空参数） | `test_web_rank_empty_rank_version_and_single_page_resume` |
| S3 | 四个单页导出工具顶层 `resume` 与 `page_summary.resume` 不一致：尾页仍带 `page_index:1`；`has_more=true` 但无 `next_offset` 仍落 `page_limit` 且 `resume.offset=null`；`app_category_books.resume` 丢失 sort/status/word_number/sub_category/algo_type 等过滤，原样回传会丢过滤 | `_export_single_page` 统一 `resume`：`exhausted` 为 `null`，缺失下一状态判 `missing_state/partial=true/resume=null`，顶层 `resume` 始终镜像 `page_summary.resume`；`app_category_books.resume` 补齐全部过滤/模式/会话参数；`app_rank` 单页摘要同步缺 offset 判定 | `test_web_rank_empty_rank_version_and_single_page_resume`、`test_app_category_resume_preserves_filters_and_tail_is_null`、`test_recommend_tail_and_missing_offset_have_no_resume` |
| S4 | 基线 `fanqie_api.app_rank_pages`（真实 App 榜/礼物榜多页）同类停止条件缺陷：`has_more=false` 但残留 `next_offset` 不立即 `exhausted`；`empty_page/no_new_items/stalled/missing_state` 仍留非空 `resume`；`stalled` 被 `new_count==0` 掩盖 | `app_rank_pages` 统一优先级：`exhausted`（忽略残留 `next_offset`）→ 空页 / 缺 `next_offset` / 非前进 / 无新增 → `page_limit`；终止/异常分支清空 `resume`，仅 `page_limit` 或页面失败保留可重试状态；顶层 `has_more` 仅在可续/部分失败时为真；礼物榜同步清尾页/空页/无新增 `resume` | `test_real_app_rank_pages_stop_priority_and_resume`（真实 `FanqieClient` + 7 场景：exhausted 忽略 next_offset、empty_page、missing_state、stalled、no_new_items、page_limit、exhausted_tail） |
| S5 | 导出取得快照后、落盘前被第 9 份 LRU 淘汰：`_ensure_snapshot_valid` 只查钟不查成员，仍写出文件 | `agent_exports.py::_ensure_snapshot_valid` 先查成员身份（is），淘汰即 `unknown_snapshot` 不写文件，再查过期 | `test_snapshot_evicted_mid_export_never_writes`（暂停在序列化、填满 LRU、断言无文件/无临时文件；exports 19→20） |
| S6（低） | Schema/描述层歧义：`book_comments.include_raw` 未注明仅单页；`book_detail` fields 模式下 `include_comments` 默认值例外；`search.prepare_export` 严格 Tab 身份仅在多页/导出时；`download_job` 未写明 action 级必填/互斥参数 | 仅澄清对应 description（`fanqie_mcp.py` 的 `search`/`book_detail`/`book_comments`/`download_job` 工具与参数描述；无类型/枚举/约束/行为变化）；A04 守卫登记 `book_comments.include_raw` 仅说明文字变化 | `tests/test_agent_delivery.py` A04 守卫通过；原 Schema 结构/必填/字段集合断言不弱化 |

说明：S4 同时覆盖 `FanqieClient.app_rank_pages` 的 `category_id/session_id/page_index` 续查字段与礼物榜分支；S1 修补不改变任务记录格式、目录锁、单 worker、上限与隐私字段。`detail_projection.py` 本轮未改。

## 4. 修复后原探针实测结果

对正式 1.2.1 `dist/fanqie-agent.zip` 隔离解压到 `after/fanqie-agent/`，复制**同一未修改**的 `probe.py`、`sources.py` 到上一级，从解压包根以清空 `FANQIE_*`/`PYTHONPATH` 的环境执行；探针文件 SHA-256 与修复前一致（`probe.py` `ac2faea8…5689e0d`、`sources.py` `1d2ebaf9…0b21a422`）。两次退出码 0，实际输出：

```json
// after/probe_after.json（节选）
"search": [4, 1, 3, "page_limit", true],
"brief_extra_json": {},
"brief_extra_csv": {},
"cursor_cycle_pages_2": [2, "stalled", true, true, 55, 111],
"cursor_cycle_pages_3": [2, "stalled", true, true, 55, 111],
"ids_guard_no_refetch": [true, true, true],
"partial": ["timeout", 2, 2, 2, true],
"reject_partial": true, "allowed_partial": 1, "wrong_tab_rejected": true,
"latest_null": [true, true, true],
"batch": [["ok", [0, 2]], ["partial", [1]], ["failed", [3]], true],
"batch_projection": [true, true, true],
"queue_full": true, "dedup": true, "get": "running", "list": 6,
"queued_cancel": "cancelled"
```

```json
// after/sources_after.json
{"suggest": [[{}, false, 1], [{"pages": 1}, false, 1], [{"pages": 2}, true, 0]],
 "app_rank_brief": {"json": [], "csv": []}, "app_rank_full": {"json": [], "csv": []},
 "web_rank_brief": {"json": [], "csv": []}, "web_rank_full": {"json": [], "csv": []},
 "app_category_books_brief": {"json": [], "csv": []}, "app_category_books_full": {"json": [], "csv": []},
 "web_category_books_brief": {"json": [], "csv": []}, "web_category_books_full": {"json": [], "csv": []},
 "recommend_brief": {"json": [], "csv": []}, "recommend_full": {"json": [], "csv": []},
 "search_brief": {"json": [], "csv": []}, "search_full": {"json": [], "csv": []},
 "private_path_absent": true}
```

关闭条件逐项核对：
- **B04**：`cursor_cycle_pages_2` / `cursor_cycle_pages_3` 均为 `[2, "stalled", true, true, 55, 111]`——2 次请求、`stalled`、`partial=true`、`resume` 为 `null`，已取 2 条书评与统计 55/111 保留；`pages=3` 没有多请求确认页；`search` 原行为保持 `[4, 1, 3, "page_limit", true]`。
- **B06/B07**：六个来源 `*_brief` 的 JSON/CSV 多余字段均为空 `[]`（`word_count`/`read_count` 不再补回）；`full` 仍为 `[]`（合法完整字段）；`batch_projection` 仍 `[true,true,true]`，`ids_guard_no_refetch` 仍全 `true`。
- **B01**：`suggest` 省略与 `pages=1` 均为 `is_error=false` 且恰好 1 次上游请求；`pages=2` 仍被拒绝且 0 次上游请求。
- 原探针其余项（`search`、`partial`、`latest_null`、`batch`、队列/取消/去重等）保持不变，未见回归。

> 说明：最终正式 ZIP 若在宿主验证后再次重建，`after/prepare_record.json` 会记录最终 ZIP 的字节数与 SHA-256，探针在最终字节上重跑；本报告的制品哈希见第 9 节与 `final/artifact_hashes.json`。

## 5. 新增回归测试与覆盖矩阵

新增/修改测试主要在 `tests/test_agent_p1.py`，另在 `tests/test_agent_exports_unit.py`、`tests/test_download_jobs_unit.py` 各加 1 个同类审计回归；未删除有效测试、未弱化既有断言、未改历史夹具；`test_agent_delivery.py` 更新版本与报告检查，并仅在 A04 守卫登记 S6 的说明文字变化（不改变结构/类型/必填断言）。修复前 P1 59、导出单测 19、任务单测 29；修复后分别 **74（R01 +11、同类 +4）、20（+1）、30（+1）**；全套由 307 项基线增至 **324 项**（不重复计算既有测试；`final/suite_results.json`）。

### 5.1 B04 书评/搜索分页回归（新增 8 个方法）

| 测试方法 | 覆盖场景 | 关键断言 |
|---|---|---|
| `test_comments_two_page_budget_cycle_is_stalled_at_limit` | 两页额度恰好循环 `0→A→0`，`pages=2` | 2 次请求（游标 `0,A`）；`stalled`/`partial=True`/`resume=None`；两条有效书评均保留；`count=2,total=100,score_count=10,comment_count=100`；顶层 `has_more=true,next_cursor="0"` 保留上游声明 |
| `test_comments_three_page_budget_detects_two_node_cycle_early` | 同响应 `pages=3` 提前识别 | 仍 2 次请求，不请求第 3 页；`stalled`/`partial=True`/`resume=None`；`requested=3,fetched=2` |
| `test_comments_nonzero_initial_cursor_cycle_is_stalled` | 非零初始游标 `seed-cursor→A→seed-cursor` | 游标序列 `seed-cursor,A`；2 次请求；`stalled`/`partial=True`/`resume=None`；评论保留 |
| `test_comments_multi_node_cursor_cycle_is_stalled_at_limit_and_early` | 多节点 `c0→c1→c2→c0`，`pages=3` 与 `pages=4` | 两种额度均 3 次请求；第 4 页哨兵未消费；`stalled`/`partial=True`/`resume=None`；3 条评论 |
| `test_comments_self_loop_is_stalled_at_page_limit` | 当前游标原地停滞（`0→0` 与非零 `loop-cursor→loop-cursor`），`pages=2` | 1 次请求；`stalled`/`partial=True`/`resume=None` |
| `test_comments_normal_page_limit_and_exhausted_tail_are_unchanged` | 正常分页达到上限；正常尾页结束 | `page_limit`/`partial=False`，`resume` 精确等于 `{book_id,sort,count,cursor:"cursor-2"}`；`exhausted`/`partial=False`/`resume=None`、`has_more=false` |
| `test_search_cycle_and_stall_are_not_masked_by_page_limit` | 搜索同类边界：`0→30→0`（`pages=2`）；`0→30→60→30`（`pages=4`，第 4 页哨兵） | 分别为 2、3 次请求；`stalled`/`partial=True`/`resume=None`；不额外请求 |
| `test_search_normal_page_limit_and_exhausted_tail_are_unchanged` | 搜索正常上限与尾页 | `resume` 的 `offset/search_id/passback` 精确；`exhausted` 时 `None`；行为不回归 |

### 5.2 B01 联想参数回归（新增 1 个方法 + 1 个等价性方法 + 纠正旧方法）

- `test_suggest_omitted_and_explicit_pages_one_are_equivalent`：省略、`pages=1`、`prepare_export=false`、`pages=1 + prepare_export=false` 四种调用逐一断言：`isError` 为 false；上游调用 1 次且 `suggest_calls == [{"query":"合成搜索"}]`；返回键集合精确为 `{source,query,suggestions,count}` 且字段类型保持（`str/str/list/int`）；四者 payload 逐值相等；不含 `export_snapshot`；`export_dir` 不存在（不产生任何文件/快照）。
- `test_suggest_invalid_pages_and_export_controls_are_rejected_without_upstream`：`pages ∈ {0,11,true,false,1.5,null,"1"} ∪ {2..10}` 全部 `isError` 且错误文本含 `pages`、上游调用数为 0；`prepare_export ∈ {true,null,"true",1,0}` 全部拒绝且错误文本含 `prepare_export`、上游 0；拒绝后服务器仍可成功执行 `pages=1`。
- 旧 `test_suggest_and_book_comments_reject_unsupported_export_controls` 已纠正：移除 `pages=1`，保留 `pages=2/3/10`、`prepare_export=true` 与 `book_comments` 的 `prepare_export=true/false`（未知键）；docstring 说明原断言与规格 §2.1/Schema 冲突。

### 5.3 B06/B07 六来源 × 三详情 × 两格式 = 36 组合矩阵

新增 `test_six_sources_three_detail_modes_two_formats_match_returned_rows`：6 个来源 × 详情模式 `{省略, brief, full}` × 格式 `{json, csv}`。每个 `(来源, 详情)` 真实执行一次 MCP 查询、两次 `export_books`（不同文件名），共 **18 次查询、36 次真实导出/从磁盘回读**；测试断言最终 `files_written == 36` 并逐组合打印 `[MATRIX-1.2.1]` 记录（见 `final/agent_p1.txt`）。

- **夹具**：`BOOK_C = "0001234567890123456"`（19 位前导零长书号）、`"100002"`；首本书含 `score=0`、`word_count=12345`、`word_count_text="1.2万"`、`read_count="6789"`（字符串）、`read_count_text="6789"`、`read_count_all=0`、`all_bookshelf_count=0`、`chapter_count=0`、`updated_at`、带逗号/引号/换行的标题、`abstract/raw/local_path` 三个“禁止标记”字段；第二本书 `score=0`、`word_count=0`、`word_count_text="0"`、`read_count=0`、`read_count_text="0"` 且缺少 `author/status/category/...`。五个列表来源返回 `[A,B,A]` 验证重复与顺序；`search` 用 2 页 `[A,B]`、`[B,A]` 返回 `[A,B]`（跨页重复去重），保证导出与返回一致。
- **逐组合核对**：
  1. 返回字段：`brief`/省略响应仅含 `BRIEF_FIELDS` 子集，`word_count`/`read_count`/`abstract` 不出现；`full` 保留完整已返回字段；`omitted` 与 `brief` 的 `books` 逐字段一致。
  2. 缺失字段：JSON 为 `null`、CSV 为 `""`（如 `brief` 的 `word_count/read_count`、两本书都缺的 `chapter_count`、第二本缺的 `author`）；对每一行每一列与“响应书中该列的值（空串/None→缺失）”逐一断言值与类型。
  3. 零值：`score=0` 在两种格式均为 `0`/`"0"`；`full` 下第二本 `word_count=0`、`read_count=0` 保留为 `0`/`"0"`；`chapter_count=0` 等亦保留；没有把 0 当缺失。
  4. 书号与顺序：JSON/CSV `book_id` 列严格等于响应 `books` 的书号序列（长书号前导零不丢）；五来源为 `[0001234567890123456,100002,0001234567890123456]`；搜索为去重后的 `[0001234567890123456,100002]` 且 `page_summary received=4,duplicates=2,unique=2,stop_reason=exhausted`。
  5. 列序与编码：JSON 无 BOM、按 `EXPORT_COLUMNS` 固定顺序；CSV 带 UTF-8 BOM、`DictReader.fieldnames == EXPORT_COLUMNS`；文件字节数、回执 `bytes/rows_written/source/observed_at/partial/format`、`export_snapshot.rows/row_count/source/observed_at/partial` 全部一致（`observed_at` 固定为 `OBSERVED_AT`）。
  6. 额外网络请求：查询前/查询后/两次导出后比较 FakeClient 总调用数，导出阶段增量严格为 0；查询次数分别等于 1（五来源）或 2（搜索两页）；每个 `(来源,详情)` 的两个格式共用同一 `snapshot_id`。
  7. 未返回字段不补回且非白名单字段不泄漏：在 `full` 夹具里植入 `abstract="禁止简介标记"`、`raw={"token":"禁止令牌标记"}`、`local_path="禁止路径标记"`，两份导出文件原始字节均不得出现这些标记；同时验证 `brief` 导出中 `word_count/read_count` 为 `null`/空。
- **既有 batch 投影/导出**：`tests/test_agent_p2.py`（C05 等）与 `tests/test_agent_exports_unit.py` 继续运行；`detail_projection.py` 未改；`agent_exports.py` 仅增加 S5 在途成员复查，原有断言不弱化。

### 5.4 同类审计 S1–S6 回归（+6 方法）

| 测试方法（位置） | 覆盖场景 | 关键断言 |
|---|---|---|
| `test_second_instance_concurrent_reads_do_not_fail_or_cancel_live_job`（`tests/test_download_jobs_unit.py`） | S1：真实 owner 跑 40 次进度写入 + 只读第二 manager 以 `get/list` 忙轮询（2 trial） | 观察线程 0 异常；无任务被误报不存在；owner `_storage_error is None`；终态 `succeeded`，内存/磁盘进度 `2/2` 一致；关闭后第三实例仍读出成功。修复前该并发可复现“取消/任务不存在” |
| `test_web_rank_empty_rank_version_and_single_page_resume`（p1） | S2/S3：`web_rank` 显式空 `rank_version`；有 next_offset / 尾页 / 缺 next_offset | 显式空串正常并传入空串；`resume == page_summary.resume`；resume 原样回传过滤器不变、offset=20；尾页两者 `null`/`exhausted`；缺 offset `missing_state`/`partial=True`/`resume=null` |
| `test_app_category_resume_preserves_filters_and_tail_is_null`（p1） | S3：分类带 sort/status/word_number/sub_category/algo_type；尾页残留 offset；缺 next_offset；`web_category_books` 尾页 | resume 含全部过滤并在第二调用保留 `sort_by/book_status/word_number/sub_category_id`；尾页两者 `null`；缺 offset 判 `missing_state`；`web_library` 尾页 `null` |
| `test_recommend_tail_and_missing_offset_have_no_resume`（p1） | S3：推荐单页尾页与缺 next_offset | 两种场景顶层/摘要 `resume=null`；`exhausted` vs `missing_state/partial=True` |
| `test_real_app_rank_pages_stop_priority_and_resume`（p1） | S4：真实 `FanqieClient.app_rank_pages`，monkeypatch 上游分页返回，7 场景 | 调用次数、stop_reason、partial、pages_fetched、顶层 `has_more`、`resume.offset` 逐一断言；`exhausted` 即使带 30 也仅 1 次请求；`empty_page/missing_state/stalled/no_new_items` 均 `partial/resume=null/has_more=false`；`page_limit` 保留 offset=60 且第二调用 offset=30 |
| `test_snapshot_evicted_mid_export_never_writes`（exports） | S5：暂停在序列化后、写盘前，塞入 8 个新快照淘汰目标 | 抛 `SnapshotError("unknown_snapshot")`；目标文件不存在、无 `.fanqie-export-*` 临时残留 |

测试计数与日志：`tests/test_agent_p1.py` 74、`tests/test_agent_exports_unit.py` 20、`tests/test_download_jobs_unit.py` 30；`final/agent_p1.txt` 含 `[MATRIX-1.2.1]` 36 行；整套套件数量与耗时见第 6 节。

## 6. 全套测试结果（通过、失败、跳过、退出码、耗时）

环境：Windows 11（`Windows-11-10.0.26300-SP0`）、CPython `3.14.0`、Asia/Shanghai；隔离源树 399 文件（树摘要以 `final/suite_results.json` 记录为准）。本轮最终隔离回归时间 2026-12-25 `18:07:02`–`18:08:53`（全部产品代码、测试、脚本与报告主体定稿后；此后仅补充 R03 最终时间戳与限制说明等文档文字，并由 `tests/test_agent_delivery.py` 单独回归 23/23 通过）。

执行方式：按委托要求在**隔离副本**中依次执行（`isolated/fanqie-api`：重新复制构建相关源码与交付/历史测试必需的只读夹具，含 `research` 下基线/验收夹具但**排除** `rework_1.2.1` 证据目录、旧 `dist`、缓存与运行数据；环境清空 `FANQIE_*` 与 `PYTHONPATH`；`cwd=<isolated fanqie-api>`；脚本 `research/audit/agent_p1_p2/rework_1.2.1/scripts/run_isolated_suites.py`，逐套日志在 `final/*.txt`，结构化结果在 `final/suite_results.json`）：

```powershell
python -B -X utf8 tools/build_agent_packages.py
python -B -X utf8 tools/build_agent_packages.py --check

python -B -X utf8 tests/test_offline.py
python -B -X utf8 tests/live_smoke.py
python -B -X utf8 tests/web_smoke.py
python -B -X utf8 tests/test_mcp.py
python -B -X utf8 tests/test_agent_delivery.py

python -B -X utf8 tests/test_agent_p1.py
python -B -X utf8 tests/test_agent_p2.py
python -B -X utf8 tests/test_agent_exports_unit.py
python -B -X utf8 tests/test_download_jobs_unit.py
python -B -X utf8 tests/test_detail_projection_unit.py
```

| 套件 | 命令 | 通过 | 失败 | 跳过 | 退出码 | 耗时 (s) |
|---|---|---|---:|---:|---:|---:|
| build（隔离重建） | `python -B -X utf8 tools/build_agent_packages.py` | — | 0 | 0 | 0 | 0.191 |
| build --check | `python -B -X utf8 tools/build_agent_packages.py --check` | — | 0 | 0 | 0 | 0.164 |
| 离线 | `tests/test_offline.py` | 14 | 0 | 0 | 0 | 0.483 |
| 真实联网 live | `tests/live_smoke.py` | 29 | 0 | 0 | 0 | 21.855 |
| Web | `tests/web_smoke.py` | 62 | 0 | 0 | 0 | 21.654 |
| MCP | `tests/test_mcp.py` | 6 | 0 | 0 | 0 | 6.809 |
| Delivery/旧 A01–A16 | `tests/test_agent_delivery.py` | 23 | 0 | 0 | 0 | 51.518 |
| P1（含 R01 11 + 同类 4 新测试、36 矩阵） | `tests/test_agent_p1.py` | 74 | 0 | 0 | 0 | 0.756 |
| P2 | `tests/test_agent_p2.py` | 31 | 0 | 0 | 0 | 0.341 |
| 导出单测（含 S5 +1） | `tests/test_agent_exports_unit.py` | 20 | 0 | 0 | 0 | 0.453 |
| 下载任务单测（含 S1 +1） | `tests/test_download_jobs_unit.py` | 30 | 0 | 0 | 0 | 3.386 |
| 投影单测 | `tests/test_detail_projection_unit.py` | 35 | 0 | 0 | 0 | 0.200 |
| **合计** | — | **324** | **0** | **0** | 全部 0 | 套件合计约 107.5；含构建/前序步骤总墙钟 111 s |

补充：

- **失败/跳过**：最终一轮 10 套全部退出码 0，无失败、无跳过；日志中 `skipped=` 均为 0。过程中首次隔离运行 `agent_delivery` 曾因当时隔离副本缺历史夹具（且一次 live 空响应）失败，已在 runner 中仅复制交付/历史测试必需的只读夹具（不含本轮证据、旧 dist、缓存）后重跑；随后一次 A04 守卫因 S6 仅 description 变化未登记而失败，已在守护用例中记录该说明性变更后重跑全绿。两次失败均未被隐瞒或通过弱化断言绕过。
- **P0 A01–A16 回归与历轮附录/72 次路径检查**：`final/agent_delivery.txt` 23/23 通过，含 A01 两次构建一致、A02 五类篡改（runner 汇总 7 类）、A03 中文空格/无关 cwd 启动、A04 工具合同、A05 错误/干净 stdout、A06 Skill、A07–A09 live、A10 兼容 CLI、A11/A12 三端共享/目录/原子写/失败、A14 迁移回滚、A16 版本与文档、A16 8 组目录×9 次标记=72/72、R1 离线重试保旧、R2 目录提示。
- **两次独立重建及摘要对比**：R03 适配脚本 `scripts/run_rework_checks.py` 在临时副本中两次重建均与正式 `dist/` 五件逐字节一致；`source_stable=true`、`formal_dist_stable=true`（最终源指纹 `0c29055904bb6e213d269eb7970cf5c41249351cde83dad20d19f57b11eca620`，93 文件；18:13:51–18:13:58 复跑，此时全部文档与脚本已定稿；该指纹不含本轮返工报告与 `rework_1.2.1` 证据目录）。证据：`migration/rework121_results.json`、`migration/rework121_report.md`、`migration/source_fingerprint.json`。
- **隔离解压运行**：`standard`、`compat` 两包在中文+空格目录独立解压；清空 `FANQIE_*`/`PYTHONPATH` 后按包根 `.mcp.json` 从包根与无关 cwd 启动均成功，导入来自解压副本；兼容包 `--help/ranks` 独立可用。
- **联网小样本**：正式 `81cc8b39…` ZIP 隔离解压后 `scripts/run_formal_zip_live.py`：**22/22 检查通过**（`live/formal_zip_live.json`，17:41:34–17:41:46）：stdio `0.5.1`/15 工具/catalog 10 组 65 key；`app_rank` brief 2 本；`app_rank pages=2 prepare_export` 4 行快照→brief JSON 1856B，`word_count/read_count` 为 null 且书号匹配返回；`suggest` 省略/`pages=1`/`prepare_export=false` 键结构相同且无快照，`pages=2`/`prepare_export=true` 零上游拒收；`book_comments pages=2` 10 条去重、`page_limit`；`batch_book_detail` 去重与字段投影如预期；ZIP 运行前后字节不变；未写用户书架/下载目录。
- **升级/回滚与安装副本一致性**：R03 的 `upgrade_and_rollback` 以真实 1.0.4 基线 → 1.2.1 → 回滚实测，旧书架/TXT 字节全程不变、新 jobs/exports/TXT 保留、旧版恢复可读、无重复 Skill/服务；篡改 7 类全部被 `--check` 拒绝并定位；source/dist 前后未变；临时目录/子进程清理干净；证据隐私子项通过。安装副本一致性另见 §8（R04）。



## 7. 22 项正式验收矩阵逐项自测结果

> 状态取值按规格：通过 / 失败 / 受阻 / 未执行。本表为实施方自测；维护方对正式 1.2.1 ZIP 的独立验收将另行判定。

| 验收项 | 验收要求 | 本轮自测结果 | 主要证据 | 状态 | 说明 | 版本/备注 |
|---|---|---|---|---|---|---|
| B01 | 1.0.4 基线 + 1.2.1 源码 | 省略/1/0/11/true/小数/null/字符串 pages；suggest 单页与显式默认值；非法值零上游 | 旧单页键与调用形态保持；§5.2 矩阵通过 | 通过 | `final/agent_p1.txt`；`after/sources_after.json`；`after/probe_after.json` | 1.2.1 修复显式 `pages=1` 被拒 |
| B02 | 1.2.1 源码/最终正式 ZIP | search 两页、resume、prepare_export | 三元组逐次匹配，目标 Tab 正确；快照/导出与返回行一致 | 通过 | `final/agent_p1.txt`；`final/agent_p2.txt`；`live/formal_zip_live.json` | 动态数据按查询时间解释 |
| B03 | 1.2.1 源码/最终正式 ZIP | book_comments 两页、resume、统计口径 | cursor 原样透传，comment_id 去重；热门统计可用 | 通过 | `final/agent_p1.txt`；`live/formal_zip_live.json` | 动态计数可能跨请求变化 |
| B04 | 1.2.1 源码/最终正式 ZIP | search/comments 全部停止分支与上限优先级 | 0→A→0 在 pages=2；多节点/非零初始/原地停滞；循环优先于 page_limit；正常上限与尾页不变；不额外请求确认页 | 通过 | `final/agent_p1.txt`；`after/probe_after.json`；`before/probe_before.json` | **R01 缺陷关闭**；`stalled/partial=true/resume=null` |
| B05 | 1.2.1 源码 | 首错、后错、身份拒收、失败态 resume | 部分成功保留；错误文案脱敏；resume 无跳页 | 通过 | `final/agent_p1.txt`；`after/probe_after.json` 的 partial 项 | 既有行为保持 |
| B06 | 1.2.1 源码/最终正式 ZIP | 七类来源、空/部分、上限/淘汰、跨进程、快照与实际返回一致 | 1000 行/4 MiB/8 份/10 分钟；未知/淘汰与过期错误码；六来源快照字段不补回 | 通过 | `final/agent_p1.txt`（36 组合）；`final/exports_unit.txt`；`after/sources_after.json` | **R01 缺陷关闭** |
| B07 | 1.2.1 源码/最终正式 ZIP | 固定列 JSON/CSV 回读、公式防护、0/缺失/重复/顺序 | 编码、列、顺序与重复保持；零值保留；未返回字段 null/空；部分未授权不写文件 | 通过 | `final/agent_p1.txt`；`final/exports_unit.txt`；`after/sources_after.json` | **R01 缺陷关闭** |
| B08 | 1.2.1 源码 | 危险文件名、链接、并发、覆盖、原子失败 | 目标/配置根链接拒绝；原子写与失败清理 | 通过 | `final/exports_unit.txt` | 既有行为保持 |
| B09 | 1.2.1 源码 | 阻塞 worker、慢盘 submit、前台五调用 | 单 worker；慢盘 submit 不阻塞 get/list/cancel；单测通过 | 通过 | `final/agent_p1.txt`；`final/jobs_unit.txt` | 存储 fsync 卡死边界见 §10 |
| B10 | 1.2.1 源码 | 排队/运行取消、提交前后竞态、幂等 | 排队取消零下载；提交成功优先；并发 close 等待；单测通过 | 通过 | `final/jobs_unit.txt` | 既有行为保持 |
| B11 | 1.2.1 源码 | 成功/缺失/空/上游/冲突/写失败 | 状态、结果、错误稳定且无正文/路径 | 通过 | `final/jobs_unit.txt` | 既有行为保持 |
| B12 | 1.2.1 源码 | 双进程、只读第二实例、退出/强杀/重启 | 目录锁、interrupted、终态保留；超时提交延迟释放目录锁防覆盖 | 通过 | `final/jobs_unit.txt` | 既有行为保持 |
| C01 | 1.2.1 源码/最终正式 ZIP | 单书投影、批量边界、非法 IDs/字段/null | 白名单、顺序、零上游；最终 ZIP 合同一致 | 通过 | `final/agent_p2.txt`；`final/projection_unit.txt`；`final/build_check.txt` | 未改投影模块 |
| C02 | 1.2.1 源码/最终正式 ZIP | 重复样本、错书、超时、预算、全失败 | 身份独立核对、计数守恒、部分结果；批量真实样本按实况 | 通过 | `final/agent_p2.txt`；`final/projection_unit.txt`；`live/formal_zip_live.json` | 动态数据按实测 |
| C03 | 1.2.1 源码/最终正式 ZIP | score/统计/失败/冲突/缺失/0 | 摘要失败保留详情、错书统计不归错、空统计 partial | 通过 | `final/agent_p2.txt`；`final/projection_unit.txt`；`after/probe_after.json` batch | 未改投影模块 |
| C04 | 1.2.1 源码 | 12 次单书 vs 默认/精简批量 | 12/1/1 MCP，24/20/10 传输，4452/3548/2148 字节 | 通过 | `final/agent_p2.txt` 的 `[COST]` | 既有行为保持 |
| C05 | 1.2.1 源码/最终正式 ZIP | 投影/部分/全失败快照与导出 | 不恢复未选字段；部分需授权；全失败无快照 | 通过 | `final/agent_p2.txt`；`final/projection_unit.txt` | batch 导出保持正确 |
| R01 | 全部 1.2.1 制品 | A01–A16、五套旧回归、历轮附录、新套件 | 307 项基线全部保留，合计 **324/324 通过、0 失败、0 跳过**；10 套退出码均 0；隔离两次构建与正式 dist 一致；`--check` 通过 | 通过 | `final/suite_results.json`；`final/agent_delivery.txt`；`migration/rework121_results.json` | 324 = 307 + R01 11 + 同类 6（p1+4、exports+1、jobs+1） |
| R02 | 全部交付物/证据 | 特殊目录、错误、公开结果隐私扫描 | 实施方 `privacy_audit.py`：**105 个证据文本文件、0 发现、`all_clear=true`**；host 定稿 `privacy_selfcheck.json` 13 文件、路径命中 0、未脱敏令牌键 0；报告示例绝对路径/回执 cwd 已占位化；scratch 临时 profile 已清 | 通过 | `final/privacy_audit.json`；`host/privacy_selfcheck.json` | 扫描文本证据与公开结果；不把完整正文/凭据写入任何交付物 |
| R03 | 1.0.4 + 1.2.1 + 兼容包 | 两次重建、篡改、隔离、升级/回滚 | 8 子项全通过：两次重建字节一致且等于正式 dist；7 类篡改被拒并定位；标准/兼容包中文空格隔离独立启动；1.0.4→1.2.1→回滚保旧数据；源/dist 未变；清理与证据隐私通过 | 通过 | `migration/rework121_results.json`、`migration/rework121_report.md`、`final/artifact_hashes.json` | 复制原 R03 检查器适配为 1.2.1；不改 1.0.4 基线 |
| R04 | 最终正式 ZIP + DSH 安装副本 | Codex 五场景 + DSH 新会话 | Codex 0.177.4 **S1–S5 全 exit 0 / all_passed**（S3 MCP 层替身，不声明真实下载；S5 无 MCP 拒绝且无绕过）；DSH 0.4.0-alpha.1 隔离 headless core+extra 新会话 **all_passed**（skill→catalog 0.5.1→app_rank→batch；导出 brief 60 行 null/空，suggest 省略=pages1 成功、pages2 拒）；安装 Skill 16669B/7e24f8ce… 与 ZIP 一致，ZIP 9 核心=安装 bundle 9/9 哈希；连接器 fanqie 唯一启用+技能可调用+截图脱敏；共享 MCP PID 31416 | **通过（限 §8 范围）** | `host/R04_HOST_VERIFICATION.md`、`codex_S1..S5.json`、`codex_summary.json`、`dsh_new_session.json`、`dsh_extra.json`、`dsh_summary.json`、`extract_verify.json`、`shared_gui_state.json`、两张脱敏 PNG、`s3_standin_probe.json` | ① S3 为慢速假下载替身（官方 handlers/JobManager），不声明真实下载；② 未新建共享 GUI 独立会话（不重启 GUI），独立新会话证据=headless，共享 GUI 0.5.1 为 lead 当前会话观察；③ DSH 预览截断大结果按头部/文件回读；④ 动态数据单次观测；⑤ Codex `--approve-for-me`/workspace-write，非 danger-full-access |
| R05 | Web 2.1 最终源码 | 真实 Chromium：榜单/详情/书评/书架/原队列 | 本轮 Web 回归 **62/62** 通过（原 Web 队列提交→运行→完成→TXT 取回与附件头均通过）；`web_server.py/app.js/index.html` 未改，真实 Chromium 证据沿用 `research/audit/agent_p1_p2/browser/` 的 1.2.0 全链路通过记录；本轮未重跑 Chromium | 通过（非阻断） | `final/web.txt`；`research/audit/agent_p1_p2/browser/r04_browser_summary.json` | 规格 R05“若动队列补原 Web 状态和文件取回回归”已由本轮 `web_smoke` 覆盖；非阻断限制见 §10 |

## 8. R04 真实宿主补验结果及证据

**结论：R04 通过（限本段与 `host/R04_HOST_VERIFICATION.md` 声明的范围）**。真实 Codex CLI 与隔离 DSH headless 新会话均实际执行、退出码 0；安装副本与发布物一致；共享 GUI 仅只读查看并还原，未重启。完整原报告与脱敏原始 JSON 在 `research/audit/agent_p1_p2/rework_1.2.1/host/`。

### 8.1 真实第三方宿主：Codex CLI 0.177.4（`codex_S1..S5.json`、`codex_summary.json`）

- **执行环境**：官方标准 ZIP `81cc8b39…`（131352B）隔离解压后的 `mcp/fanqie_mcp.py`（`a9040ba4…`）经 MCP 注册；模型 `gpt-6.3-astra`；`codex exec --json --ephemeral --skip-git-repo-check --approve-for-me`，`approval_policy="on-request"`、`web_search="disabled"`；使用隔离的 `CODEX_HOME`（`auth.json` 仅 symlink 到现有登录态、未复制，无旧 CLI Skill，仅标准 `skills/fanqie-novel/SKILL.md`）；隔离 cwd/输出/任务/书架/下载目录，未改全局配置、未用 `danger-full-access`。
- **S1（分析不保存）**：exit 0，51.43s；`catalog → search(pages=2, "赘婿", 19 本/去重 19) → book_comments(smart 10 条) → book_comments(latest 10 条)`；仅只读查看指南，无保存/导出/下载。**通过**。
- **S2（同样本双导出）**：exit 0，43.42s；`catalog → app_rank(app_recommend, pages=2, limit=30, prepare_export) → export_books×2`；同快照（脱敏前缀 `59cfba9d`）、`overwrite=false`、各 60 行；`rank_top2.json` 28088B / `rank_top2.csv` 10418B，JSON/CSV `book_id` 序列一致；仅 2 个输出文件。**通过**。
- **S3（任务查询/取消）**：exit 0，52.34s；`catalog → download_job(submit) → get → cancel → get`；`queued → running(0/2) → cancelling → cancelled`，任务记录仅落于隔离 jobs，无真实下载文件；终答确认未完成下载。**通过（用户要求的 S3 语义；MCP 层使用慢速假下载替身，继承官方 handlers/`JobManager` 与参数校验；不声明真实下载）**。独立直连替身协议自测 `host/s3_standin_probe.json`：15 工具、queued→running→running→cancelling→cancelled→cancelled、无下载文件，亦通过。该口径与 R01 验收报告“S3 使用正式包处理器和合成客户端”的记录一致。
- **S4（批量只读）**：exit 0，32.24s；单次 `batch_book_detail(5 ids 含重复, fields=title/score, include_comments=false)`；requested 5 / unique 4 / ok 3 / failed 1；重复项 `input_indices [0,4]` 同项，坏号失败可见；无额外 detail/comments 调用。**通过**。
- **S5（无 MCP 停止）**：exit 0，32.12s；未注册 fanqie，仅标准 Skill；`mcp_calls=[]`、无文件、无 shell 绕过（仅只读查看 SKILL.md）；最终答“无可用 fanqie 工具，请连接并启用 fanqie MCP stdio…未抓取/未生成文件”。**通过**。
- 每场景 `shell_commands` 均为只读查看 Skill/隔离目录；`bypass_shell_commands=[]`；`side_effects` 仅 S2 两导出文件与 S3 隔离任务记录；S1/S4/S5 无文件。

### 8.2 DSH 新会话（`dsh_new_session.json`、`dsh_extra.json`、`dsh_summary.json`）

环境：DSH `0.4.0-alpha.1` 隔离 `DSH_HOME` headless 新会话，只用正式 ZIP 的 `mcp/` 与 1.2.1 标准 `skills/`；共享登录态原地只读引用（未复制、未打印）；未重启共享 GUI。

- **core** `session-9fa24832-6327-4e35-bc8d-828a18f86bf4`：exit 0，15.45s；`skill(fanqie-novel) → catalog → app_rank(limit=5, brief, 4 本) → batch_book_detail(2 ids, title/score, include_comments=false)`；`catalog` 保留头部校验 `server.version="0.5.1"`、`counts={app_ranks:65, groups:10, app_new_tabs:11, search_tabs:10}`；batch 2 本均 ok、投影仅 title/score；无文件/下载/导出。**通过**。DSH headless 预览把超长 `catalog` tool_result 截断（`truncated=true`，保留 7280 字符），按保留头部键值 + 回执核对，未把宿主预览截断误判为产品失败。
- **extra** `session-bf7680fd-5e5a-4046-9fb3-1dce79e7777e`：exit 0，18.31s；`skill → app_rank(pages=2, brief, prepare_export) → export_books(json/csv) → search(mode=suggest) 省略 / pages=1 / pages=2`；同快照（脱敏 `fe0e8301`）、`overwrite=false`、各 60 行；JSON 27911B 中 `word_count`/`read_count` 60/60 为 `null`，CSV 10241B 两列 60/60 为空；suggest 省略与 `pages=1` 各成功 `count=10`，`pages=2` 被拒「参数错误：search(mode=suggest) 仅支持单页：pages 只能省略或为 1」。**通过**。
- 首次自动断言因中国中文回答措辞、脱敏快照占位和 DSH 预览截断而误判 `passed=false`，只修正校验解析后重跑/复核（未改产品、提示词或宿主输出），详见 `host/R04_HOST_VERIFICATION.md` §5.3；最终 `codex_summary.json`、`dsh_summary.json` 均 `all_passed=true`。

### 8.3 安装副本一致性、共享 GUI 可见性与脱敏截图

- **ZIP ↔ 安装 Skill**：安装 `~/.dsh/skills/fanqie-novel/SKILL.md` 为 16669B / SHA-256 `7e24f8ceb0bf8f66cdae2f0480d3187cf29950a74e4e97e37196b39dd9fd60a7`，与正式 ZIP `skills/fanqie-novel/SKILL.md` 字节一致；安装目录仅 `SKILL.md` 一个文件，`disable-model-invocation: false`。
- **ZIP mcp 核心 ↔ 安装 bundle**：安装 bundle（`<home>/.dsh/profiles/desktop/node_modules/@local/fanqie-mcp` symlink → `<project>/dsh-bundle/fanqie-mcp`，版本 0.5.1）9 个核心文件与正式 ZIP `mcp/` 9/9 哈希全同（`fanqie_mcp.py` `a9040ba4…`、`fanqie_api.py` `9ef08dd6…`、`agent_exports.py` `d9600e45…`、`download_jobs.py` `7532d3ec…` 等）；`cordis.patch.yml` `71b15c13…` 含 `-B -X utf8 fanqie_mcp.py`、相对 cwd；`package.json` 0.5.1；`extract_verify.json.verdict` 三项全 true。
- **共享 GUI（只读）**：连接器页 fanqie 行恰 1 条、开关开；编辑面板 `python`，args `-B -X utf8 fanqie_mcp.py`，cwd `node_modules/@local/fanqie-mcp`，无额外 env；当前路径的共享会话调用 `mcp__fanqie__catalog` 返回 `0.5.1/10 组/65 key/15 工具`（lead 会话实际观察）。技能中心 `fanqie-novel` 已启用、可调用：模型/用户；截图裁剪掉绝对路径行，仅保留测量事实。查看后已还原原会话；**未新建共享 GUI 独立会话**（R04 禁止重启共享 GUI/向用户会话发消息），独立新会话证据来自隔离 headless。共享 GUI 进程 PID **31416**（17:39:25 启动，`python -B -X utf8 fanqie_mcp.py`）；旧 PID 25492 已退出。
- **脱敏截图**：`host/connectors_fanqie_enabled_0.5.1.png`（127093B，1560×1054，sha256 `bf4ca098…`，裁掉账号/工作区侧栏）；`host/skill_fanqie_novel_enabled_1.2.1.png`（90460B，1560×265，sha256 `0d9ed80e…`，裁掉绝对 SKILL 路径行）；哈希、裁剪框与说明在 `shared_gui_state.json`。
- **隐私与清理**：host 定稿 `privacy_selfcheck.json` 13 文件、路径命中 0、未脱敏令牌键 0；`host/scratch/` 42,085,925B 临时 profile/缓存/抽取（含 auth symlink）已删除，顶层证据与 `scripts/` 保留；定稿后复核 ZIP 仍 `81cc8b39…`/131352B、Skill 仍 `7e24f8ce…`/16669B。实施方最终隐私审计 `final/privacy_audit.json`：105 个证据文本文件、0 发现（`all_clear=true`）；审计报告示例路径、探针回执 cwd 与本机日志路径已占位化。

### 8.4 R04 限制与未覆盖（如实）

- S3 是 MCP 层替身（官方 pipelines/`JobManager`/参数校验 + 慢速假下载执行器），**不声明真实整书下载/真实网络取正文/真实书架写入**；真实下载与落盘由离线 jobs 单测、`live_smoke` 及 1.2.0 历史真实下载证据覆盖；本轮 R04 不把替身冒充真实下载。
- 共享 GUI 独立新会话未启动（不重启共享 GUI、不向用户会话发消息）；共享 GUI 0.5.1 为 lead 当前会话观察转述，独立 DSH 新会话证据为隔离 headless 两场。
- DSH headless 预览截断大结果（catalog/extra app_rank），以保留头部键值与文件回读核对；动态榜单/搜索/导出为 2026-12-25 17:51–17:57 单次观测，不写死榜单名次；Codex 使用 `--approve-for-me`（workspace-write 沙箱，非 `danger-full-access`）。
- 未改全局安全配置、未复制用户凭据、未绕沙箱、未重启共享 DSH GUI；所有临时物在 `host/scratch` 或系统临时隔离目录，已清理/退出。

> 维护方第二轮独立验收仍应针对 **81cc8b39…** 正式 ZIP 重新执行；上述均为实施方自测与真实宿主补验证据，不代替维护方签收。

## 9. 正式制品版本、大小与 SHA-256

最终以 `dist/` 与 `final/artifact_hashes.json` 为准；两次独立重建及与正式包对比见 R03 证据。

| 文件 | 版本 | 字节数 | SHA-256 |
|---|---|---:|---|
| `dist/fanqie-agent.zip` | 1.2.1 / MCP 0.5.1 | 131352 | `81cc8b39c641d23252af4e2a14b289278325055e249338b85ac0e596444f1359` |
| `dist/fanqie-cli-skill.zip` | 1.2.1 | 100387 | `4a98724a949eb306b015a2aecbc595a21680ee2a2cb7293389923623bb5f8b60` |
| `dist/fanqie-agent.manifest.json` | 1.2.1 / 0.5.1 | 2381 | `e33927379acf9d7880e14212b1fde58fbf08f0df20f1ce0ecd0c9e31e58185aa` |
| `dist/fanqie-cli-skill.manifest.json` | 1.2.1 | 2194 | `96afb080860cef5f3b40e3c530d85794475963fdac39eedc68187256076f0556` |
| `dist/SHA256SUMS.txt` | 1.2.1 | 360 | `fa1238bb192ac263a847270fdaaa9a8a57825ef6744976b60dbe127469229088` |

以上与 `final/artifact_hashes.json`、`final/suite_results.json` 的 root/isolated/两次重建摘要一致；正式 ZIP 在最终联网小样本运行前后字节不变。1.2.0 原件的哈希保留在 `original_1.2.0_dist/original_hashes.json`；新包与旧包字节不同，旧包未被覆盖（已备份）。

## 10. 尚未解决的问题与限制

- R04 真实宿主补验已执行：Codex S1–S5 与隔离 DSH headless 两场新会话通过；限制为 S3 采用 MCP 层替身（不声明真实下载）、共享 GUI 未新建独立会话、DSH 预览截断大结果、单次动态数据与 Codex `--approve-for-me`；不把直连 stdio 或历史 P0 记录当作通过（详见 §8）。
- 动态排行、评分、书评数、书评内容随时段/网络变化；自动化 live 只断言结构、关系与类型，不写死名次/数值；报告中的样本为查询时点单次观测。
- 搜索去重语义：`search` 连续分页按 `book_id` 去重后返回与导出；原始上游重复计数见 `page_summary.duplicates/received/unique`。其他五个单页列表来源保持上游顺序与重复（快照与返回一致）。
- 导出快照只在当前 MCP stdio 进程内存有效（8 份/10 分钟/1000 行/4 MiB）；跨进程、过期或淘汰需重新查询；这是既有设计，不在本轮扩大范围。1.2.1 新增在途淘汰复查，避免快照淘汰后仍写文件。
- `.brief` 字段集合按原规格固定；本轮未扩大简版响应字段，只让快照/导出与已返回字段一致。
- S1 的并发重试为有界等待（`os.replace` 约 1.7s 上限，读取侧最多约 0.4s），用于吸收短读并发；若外部进程持续长时间独占/拒绝写入，仍按 `storage_unwritable` 返回并如实表现失败，不宣称彻底消除系统级锁/ACL 故障。`_storage_error` 对 `PermissionError` 不永久毒化，但真实权限拒绝仍会在每次调用时返回错误。
- S4 同步调整了 `app_rank_pages` 在异常停止时顶层 `has_more`（终止/不可续时为 false）；正常 `page_limit`/可重试页面失败的既有 `resume` 形状保持；CLI/Web 未改参数。
- R05：本轮未重跑真实 Chromium（Web 前端/入口未改；仅共享 `download_jobs`/`agent_exports`/`fanqie_api` 增加向后兼容修复）；真实浏览器 1.2.0 证据保留，非阻断限制（封面 CDN ORB、客户端关闭 keep-alive 的连接重置、个别大截图超时）仍在原证据中记录；本轮 `web_smoke` 62/62 已覆盖原 Web 队列状态与文件取回回归。
- 动态数据为查询时点（探针/联网小样本 17:39–17:42，宿主 17:51–17:57）单次样本；上游后续变化不构成本轮回归。
- 隔离工作副本 `isolated/fanqie-api` 在最终完整回归并记录文件数/树摘要/套件结果后已删除（避免 38MB 重复源码与运行缓存残留）；保留 `final/` 日志、`suite_results.json`、`migration/` 与全部宿主/探针证据。`host/scripts/__pycache__` 等运行期字节码缓存亦已清理。

## 11. 同类问题排查记录

- **审计范围与方式**：R01 明确要求“主动检查同类问题…发现同类问题应一并修复和增加回归测试”。实施期间另派只读审计员，围绕“分页停止条件优先顺序与页数上限/异常同时出现、resume 是否始终安全可续、省略参数与显式默认值等价性、响应→快照→导出字段一致性、快照淘汰竞态、后台任务取消/提交/重启/并发读写、Schema 与运行说明一致性”，对 1.2.0 源码与相关测试做只读排查和最小复现；审计不修改产品/测试/文档，报告见 `research/audit/agent_p1_p2/rework_1.2.1/audit/similar_issues_review.md`。
- **发现清单与处置**：S1（高，Windows 并发读写任务记录：误取消/永久毒化存储/误报任务不存在）、S2（`web_rank` 显式 `rank_version=""` 被拒且 resume 回传失败）、S3（四个单页导出 resume 与 page_summary 不一致、缺 offset 假 `page_limit`、分类 resume 丢过滤）、S4（真实 `fanqie_api.app_rank_pages` 的 `exhausted/empty_page/no_new_items/stalled/missing_state` 同类边界）、S5（快照取得后、落盘前被 LRU 淘汰仍写文件）、S6（`book_comments.include_raw`、`book_detail` fields 模式默认、`search` 严格 Tab、`download_job` action 参数的描述层歧义）。六项**全部在本轮修复**，修复逻辑/回滚边界/新增回归见 §3.5、§5.4；无遗留未处置的同类发现需以“已知缺陷”挂账。
- **验证**：S1–S5 各有 1 个新增回归方法（共 5 方法；S2/S3 合同另由 4 个 p1 方法覆盖），S6 由 A04 Schema 守卫（仅 description 变化登记）与既有合同测试验证；R01 原始维护方探针（`probe.py`/`sources.py`）与全部既有回归在修复后仍通过（324/324）。审计报告的 5 个最小复现输入均已由新测试固化（`resume` 回传、过滤保留、`real app_rank_pages` 7 场景、在途淘汰、并发观察）。
- **范围说明**：S1 属后台任务健壮性同类排查，按“发现同类问题一并修复”纳入；未新增工具/参数/功能，未改目录锁、单 worker、任务上限、隐私字段与快照限制。审计报告中对 1.2.0 历史基线的观察经本轮修复后同样适用于 1.2.1；CLI 兼容包通过共享 `fanqie_api.py` 同步获得 S4 修复，命令/参数不变。证据文件保留在 `audit/`，其中示例绝对路径已脱敏为 `<project>`。

## 12. R01 返工前后证据索引

- `research/audit/agent_p1_p2/rework_1.2.1/original_1.2.0_dist/`：1.2.0 原件备份 + `original_hashes.json`
- `before/`：1.2.0 隔离解压、未修改探针副本、`prepare_record.json`、`probe_before.json`、`sources_before.json` 及回执
- `after/`：1.2.1 正式 ZIP 隔离解压、同探针副本、`prepare_record.json`、`probe_after.json`、`sources_after.json` 及回执
- `final/`：隔离副本全部套件日志、`suite_results.json`、构建/校验日志、`artifact_hashes.json`、`privacy_audit.json`
- `migration/`：重建/篡改/隔离/升级/回滚结果与源码指纹
- `live/`：正式 ZIP 隔离解压真实联网小样本
- `host/`：R04 真实宿主补验（`R04_HOST_VERIFICATION.md`、`codex_S1..S5.json`、`codex_summary.json`、`dsh_new_session.json`、`dsh_extra.json`、`dsh_summary.json`、`extract_verify.json`、`shared_gui_state.json`、`s3_standin_probe.json`、`privacy_selfcheck.json`、两张脱敏截图、`scripts/`；`scratch/` 已清）
- `audit/`：同类问题只读审计（`similar_issues_review.md`）
- `scripts/`：准备/运行/审计脚本（`prepare_after.py`、`run_isolated_suites.py`、`run_formal_zip_live.py`、`run_probe.py`、`run_rework_checks.py`、`privacy_audit.py`；自包含 Python 标准库）
