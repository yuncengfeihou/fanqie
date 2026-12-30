# Agent P1/P2 扩展交付报告（FQ-AGENT-002 · 1.2.0）

> 实施日期：2026-12-25（Asia/Shanghai，UTC+08:00）  
> 实施方自测结论：**待补验**。最终源码顺序回归 **307/307** 通过，R03 迁移/回滚通过，正式 ZIP 匿名联网补充审计 15/15 通过，R05 真实 Chromium 与 R04 DSH 新会话均通过。唯一受阻项为 R04 第三方 Codex 宿主：SPEC 6.3 五个自然语言场景均在模型轮次前因 `Not logged in` 退出，不能记通过。维护方独立验收尚未发生。

## 1. 基线、版本与范围

- 签收基线：1.0.4 / MCP 0.3.4，归档在 `research/audit/agent_p1_p2/baseline_1.0.4/`，未修改。
- P1 中间态：1.1.0 / MCP 0.4.0，14 工具，归档在 `research/audit/agent_p1_p2/p1/`；包内旧导出说明的已知失效见 `p1/P1_ARCHIVE_NOTICE.md`。
- 当前实现：1.2.0 / MCP 0.5.0，15 工具；P1 与 P2 均保留。
- P1：搜索/书评连续分页、查询快照与 JSON/CSV 导出、后台单书下载任务。
- P2：`book_detail(fields=...)` 字段投影与 `batch_book_detail`。
- 兼容边界：原 12 个工具、CLI、Web、匿名设备与官方阅读链保留；未引入登录态、付费墙绕过或正文批量传播。

## 2. 合同差异与兼容性

- 原 `book_detail` 不传 `fields` 时保持旧参数、旧返回与旧请求次数；`include_comments` 的旧 schema 默认值 `true` 与说明逐字保留。传 `fields` 时仅允许 `book_id/fields/include_comments`，schema 与运行时均拒绝旧选项混用；唯一新增的顶层 schema 约束是 `book_detail.oneOf`。
- `book_detail(fields)` 白名单为默认 8 字段加规模 7 字段、时间 6 字段；`book_id` 始终保留，输出沿调用方选择顺序。
- 批量返回固定为 `source/observed_at/requested_count/unique_count/ok_count/partial_count/failed_count/partial/items`；`input_indices` 保留重复输入归属。
- `search(pages>1)` 顶层为 `books`，`book_comments(pages>1)` 顶层为 `comments`；停止原因在 `page_summary.stop_reason`。`pages=1` 且未启用其它新选项时保持旧单页结构。
- 新参数按 schema 严格校验；显式 `null`、布尔充整数、小数、越界和互斥组合均在上游调用前拒绝。
- 游标、`search_id`、`passback`、`session_id` 作为不透明字符串原样透传，不去空白、不做数字转换。
- 快照合同：查询时 `prepare_export=true`，导出时 `export_books(snapshot_id, format, filename, overwrite=false, allow_partial=false)`；不是旧报告的 `query_snapshot/mode/filename_stem` 设计。
- 快照限制：最多 1000 行、4 MiB、8 份、10 分钟；正常空结果允许导出。未知/被淘汰快照为 `unknown_snapshot`，过期快照为 `snapshot_expired`；两者均不写文件、不重查。
- 连续分页设 540 秒总预算，并在剩余预算不足以覆盖一次最坏客户端请求时不发起下一页；返回部分成功与失败页 resume。
- 分页错误只返回固定安全文案，不拼接上游异常、令牌、设备标识或私人路径。

## 3. 队列方案取舍与关闭语义

| 方案 | 结论 | 原因 |
|---|---|---|
| 复用 Web 下载队列 | 不采用 | stdio MCP 会耦合 Web 进程生命周期与回调模型，且无法保证跨进程持久任务语义。 |
| 抽 Web/MCP 公共下载模块 | 暂不采用 | 会改动已签收 Web 主链路，回归与回滚风险高于本期收益；保留为后续重构选项。 |
| 独立持久调度器 | 采用 | 标准库实现、单 worker、目录锁、原子记录、重启恢复；不改变 Web 与 CLI 的既有下载行为。 |

后台任务在宿主关闭会话时停止；未结束任务在下次启动同一 `FANQIE_JOB_DIR` 时标记 `interrupted`，不自动续跑。取消是合作式，已提交成功以真实终态为准。

关闭与提交通过独立 admission 锁线性化：close 先标记 `_closing` 拒绝新提交，再等待已获准提交完成持久化；并发 close 等待首个关闭调用返回。客户端在 per-job `commit_lock` 内完成最终取消检查与原子提交，取消/关闭只更新合作式标志，保证“取消先于最终检查则不提交，最终检查先于取消则提交成功优先”。close 的 `closing_timeout` 只约束 worker join；若超时后提交锁仍被占用，任务记录标记 `interrupted`，但目录锁由后台收尾线程保留到旧 worker 退出后才释放，第二实例在此期间只能只读并在提交时得到 `directory_busy`，避免旧提交覆盖新实例文件。

## 4. 目录、构建与安装

- TXT：显式 `output_dir` > `FANQIE_DOWNLOAD_DIR` > MCP 包旁 `downloads/`。
- 书架：`FANQIE_BOOKSHELF_DIR` > MCP 包旁 `bookshelf/`。
- 导出：`FANQIE_EXPORT_DIR` > MCP 包旁 `exports/`。
- 任务：`FANQIE_JOB_DIR` > MCP 包旁 `jobs/`。
- 环境相对值按进程 cwd；MCP 显式相对 `output_dir` 仍相对服务器目录。
- `tools/build_agent_packages.py` 同步权威源、DSH bundle 与发布包；安装副本和标准 Skill 另行复制并核验，不宣称由构建脚本自动同步。
- 构建只读检查同时拒绝发布成员和 DSH bundle 实际目录中的 `.cache`、`__pycache__`、`device.json`、书架、下载、任务、导出等运行数据。
- 最终安装核验：DSH bundle 17 个静态文件与安装副本逐项一致，标准 Skill 源副本一致；证据为 `final/installed_copy_verification_1.2.0.json`。

## 5. 定向与最终回归实况

| 套件 | 结果 | 证据 |
|---|---|---|
| `tests/test_offline.py` | 14/14 | `final/offline.txt` |
| `tests/live_smoke.py` | 29/29 | `final/live.txt` |
| `tests/web_smoke.py` | 62/62 | `final/web.txt` |
| `tests/test_mcp.py` | 6/6 | `final/mcp.txt` |
| `tests/test_agent_delivery.py` | 23/23 | `final/agent_delivery.txt` |
| `tests/test_agent_p1.py` | 59/59 | `final/agent_p1.txt` |
| `tests/test_agent_p2.py` | 31/31 | `final/agent_p2.txt` |
| `tests/test_agent_exports_unit.py` | 19/19 | `final/exports_unit.txt` |
| `tests/test_download_jobs_unit.py` | 29/29 | `final/jobs_unit.txt` |
| `tests/test_detail_projection_unit.py` | 35/35 | `final/projection_unit.txt` |

最终顺序回归：**强制套件 224 项 + 单元套件 83 项 = 307/307 通过**；全部退出码为 0，私人路径扫描全部通过。汇总见 `final/suite_results.json`。

C04 固定夹具原始输出（真实 `FanqieClient` + 合成传输层，0 重试/0 错误）：

```json
{"common_fields_equal":true,"compact_batch":{"errors":0,"logical_detail":10,"logical_summary":0,"mcp_calls":1,"retries":0,"transport_attempts":10,"utf8_bytes":2148},"default_batch":{"errors":0,"logical_detail":10,"logical_summary":10,"mcp_calls":1,"retries":0,"transport_attempts":20,"utf8_bytes":3548},"individual":{"errors":0,"logical_detail":12,"logical_summary":12,"mcp_calls":12,"retries":0,"transport_attempts":24,"utf8_bytes":4452}}
```

## 6. P0 A01–A16 对照索引

| ID | 当前证据与状态 |
|---|---|
| A01 | 构建可复现与运行数据门禁：`final/agent_delivery.txt`、`migration/r03_report.md`；通过。 |
| A02 | 篡改拒绝：`final/agent_delivery.txt`、`migration/r03_results.json`；通过。 |
| A03 | 中文带空格目录隔离解压：`final/agent_delivery.txt`、R03；通过。 |
| A04 | 15 工具合同：`final/agent_delivery.txt`、`final/agent_p1.txt`、`final/agent_p2.txt`；通过。 |
| A05 | 非法参数与连接存活：`final/agent_delivery.txt`；通过。 |
| A06 | 标准 Skill 无 CLI/备用路径：`final/agent_delivery.txt`；通过。 |
| A07 | 榜单分页：`final/agent_delivery.txt`；通过。 |
| A08 | 搜索分页：`final/agent_delivery.txt`、`live_p1_p2/live_p1_p2_report.md`；通过。 |
| A09 | 详情/书评：`final/agent_delivery.txt`、`live_p1_p2/live_p1_p2_report.md`；通过。 |
| A10 | 兼容 CLI Skill：`final/agent_delivery.txt`；通过。 |
| A11 | 共享目录与覆盖边界：`final/agent_delivery.txt`；通过。 |
| A12 | 原子写与失败清理：`final/agent_delivery.txt`、导出/任务单测；通过。 |
| A13 | DSH 安装/重载/真实调用：`final/installed_copy_verification_1.2.0.json`、`dsh_fresh_session/final/dsh_fresh_session_summary.json`；通过。 |
| A14 | 升级/回滚：`final/agent_delivery.txt`、`migration/r03_report.md`；通过。 |
| A15 | 真实浏览器：`browser/r04_browser_summary.json`、`browser/r05_web_queue_probe.json`；通过。 |
| A16 | 文档/版本/隐私：`final/agent_delivery.txt`、`final/privacy_audit.json`；通过。 |

## 7. 22 项验收矩阵

状态只使用 SPEC 允许的“通过/失败/受阻/未执行”。C01/C02/C04/C05 的离线夹具由最终源码套件覆盖，并由最终正式 ZIP 的 `--check` 与 A04 合同一致性建立传递链；B02/B03/C03 另有最终 ZIP 真实联网样本。

| ID | 制品及版本 | 命令或操作 | 预期与实际 | 状态 | 证据相对路径 | 遗留与复测 |
|---|---|---|---|---|---|---|
| B01 | 1.0.4 基线 + 1.2.0 源码 | 省略/1/0/11/true/小数 pages；suggest/raw 单页 | 旧单页键与调用形保持；非法值零上游；最终套件通过 | 通过 | `baseline/contract_1.0.4.json`；`final/agent_p1.txt` | 无。 |
| B02 | 1.2.0 源码/最终正式 ZIP | search 两页、resume、prepare_export | 三元组逐次匹配，目标 Tab 正确；最终 ZIP 20 唯一、0 重复、快照 20 行 | 通过 | `final/agent_p1.txt`；`live_p1_p2/live_p1_p2_report.md` | 动态数据需按查询时间解释。 |
| B03 | 1.2.0 源码/最终正式 ZIP | book_comments 两页、resume、统计口径 | cursor 原样透传，comment_id 去重；最终 ZIP 20 唯一、热门统计可用 | 通过 | `final/agent_p1.txt`；`live_p1_p2/live_p1_p2_report.md` | 动态计数可能跨请求变化。 |
| B04 | 1.2.0 源码 | search/comments pages=10 及其它停止分支 | 10 页上限、page_limit、计数/resume 精确匹配 | 通过 | `final/agent_p1.txt` | 无。 |
| B05 | 1.2.0 源码 | 首错、后错、身份拒收、失败态 resume | 部分成功保留；错误文案脱敏；resume 无跳页 | 通过 | `final/agent_p1.txt` | 无。 |
| B06 | 1.2.0 源码 | 七类来源、空/部分、上限/淘汰、跨进程 | 1000 行/4 MiB/8 份/10 分钟；未知/淘汰与过期错误码正确 | 通过 | `final/agent_p1.txt`；`final/exports_unit.txt` | 无。 |
| B07 | 1.2.0 源码 | 固定列 JSON/CSV 回读、公式防护、0/缺失 | 编码、列、顺序与重复保持；部分未授权不写文件 | 通过 | `final/exports_unit.txt` | 无。 |
| B08 | 1.2.0 源码 | 危险文件名、链接、并发、覆盖、原子失败 | 目标/配置根链接拒绝；原子写与失败清理 | 通过 | `final/exports_unit.txt` | 无。 |
| B09 | 1.2.0 源码 | 阻塞 worker、慢盘 submit、前台五调用 | 单 worker；慢盘 submit 不阻塞 get/list/cancel；最终 29 项通过 | 通过 | `final/agent_p1.txt`；`final/jobs_unit.txt` | 存储 fsync 卡死的边界见第 12 节。 |
| B10 | 1.2.0 源码 | 排队/运行取消、提交前后竞态、幂等 | 排队取消零下载；提交成功优先；并发 close 等待；最终通过 | 通过 | `final/jobs_unit.txt` | 无。 |
| B11 | 1.2.0 源码 | 成功/缺失/空/上游/冲突/写失败 | 状态、结果、错误稳定且无正文/路径 | 通过 | `final/jobs_unit.txt` | 无。 |
| B12 | 1.2.0 源码 | 双进程、只读第二实例、退出/强杀/重启 | 目录锁、interrupted、终态保留；超时提交延迟释放目录锁防覆盖 | 通过 | `final/jobs_unit.txt` | 存储 fsync 卡死的边界见第 12 节。 |
| C01 | 1.2.0 源码/最终正式 ZIP | 单书投影、批量边界、非法 IDs/字段/null | 白名单、顺序、零上游；最终 ZIP --check/A04 合同一致 | 通过 | `final/agent_p2.txt`；`final/projection_unit.txt`；`final/build_check.txt` | 无。 |
| C02 | 1.2.0 源码/最终正式 ZIP | 重复样本、错书、超时、预算、全失败 | 身份独立核对、计数守恒、部分结果；最终 ZIP batch 2/2 ok | 通过 | `final/agent_p2.txt`；`final/projection_unit.txt`；`live_p1_p2/live_p1_p2_report.md` | 无。 |
| C03 | 1.2.0 源码/最终正式 ZIP | score/统计/失败/冲突/缺失/0 | 摘要失败保留详情、错书统计不归错、空统计 partial；最终 ZIP 真实单书对照通过 | 通过 | `final/agent_p2.txt`；`final/projection_unit.txt`；`live_p1_p2/live_p1_p2_report.md` | 动态 comment_count 差值如实记录。 |
| C04 | 1.2.0 源码 | 12 次单书 vs 默认/精简批量 | 12/1/1 MCP，24/20/10 传输，4452/3548/2148 字节 | 通过 | `final/agent_p2.txt` 的 `[COST]` | 无。 |
| C05 | 1.2.0 源码/最终正式 ZIP | 投影/部分/全失败快照与导出 | 不恢复未选字段；部分需授权；全失败无快照 | 通过 | `final/agent_p2.txt`；`final/projection_unit.txt` | 无。 |
| R01 | 全部 1.2.0 制品 | A01–A16、五套旧回归、历轮附录、新套件 | 307/307 通过；旧 72 次路径检查与历轮附录保留 | 通过 | `final/suite_results.json`；`final/agent_delivery.txt` | 无。 |
| R02 | 全部交付物/证据 | 特殊目录、错误、公开结果隐私扫描 | 最终证据私有路径/凭据/正文扫描通过 | 通过 | `final/privacy_audit.json` | 无。 |
| R03 | 1.0.4 + 1.2.0 + 兼容包 | 两次重建、篡改、隔离、升级/回滚 | 全部子项通过；源码前后聚合哈希一致；旧数据无损 | 通过 | `migration/r03_report.md`；`migration/r03_results.json`；`migration/source_fingerprint.json` | 无。 |
| R04 | 最终正式 ZIP + DSH 安装副本 | Codex 五场景 + DSH 新会话 | DSH 半边通过；Codex 五场景均在模型轮次前因未登录受阻 | 受阻 | `host/codex_r03_summary.md`；`host/codex_r03_host.json`；`dsh_fresh_session/final/dsh_fresh_session_summary.json` | 用户明确授权并提供安全登录态后复测 Codex 半边。 |
| R05 | Web 2.1 最终源码 | 真实 Chromium：榜单/详情/书评/书架/原队列 | 主路径、动画一次/节点保持、队列与 TXT 取回通过 | 通过 | `browser/r04_browser_summary.json`；`browser/r05_web_queue_probe.json`；`browser/r05_source_identity.json` | 非阻断限制见第 11 节。 |

## 8. 最终顺序回归

执行命令：

```powershell
python -X utf8 research/audit/agent_p1_p2/final/run_final_suites.py
```

runner 顺序运行离线、live、Web、MCP、Agent 交付、P1、P2、导出、任务、投影套件，清理 `FANQIE_*`/`PYTHONPATH`，对日志做本地路径与昵称脱敏，并生成 `final/suite_results.json`。最终状态：**通过**，2026-12-25 13:21–13:23 +08:00，强制套件 224 项、单元套件 83 项，合计 **307/307**；全部退出码为 0，私人路径扫描全部通过。

## 9. 构建、制品与校验

当前 `dist/`（2026-12-25 13:21 +08:00 冻结重建）：

| 文件 | 字节 | SHA-256 |
|---|---:|---|
| `fanqie-agent.zip` | 128137 | `9bb3c75df80b902ea164ea9e26d9ef235bf52189b95b87b5ba168f674a763445` |
| `fanqie-cli-skill.zip` | 100006 | `508a3403d049e1fb00631ccf22300c6d856bd0c930842dd1df544d9ebe5e5398` |
| `fanqie-agent.manifest.json` | 2380 | `0f7d08f74d073d106e559b83ec126c46b191f04866b9827eea38e91e407fab3f` |
| `fanqie-cli-skill.manifest.json` | 2194 | `ae1e91623401d65195a144b0c62e70c587ccc82828ded692814331accc3e3565` |
| `SHA256SUMS.txt` | 360 | `2f2a3766925657f61a6845139d0b644da7aec2143d6ca60d78876c1a92fe9006` |

只读检查在最终回归与 DSH 验收后均通过；证据为 `final/build.txt`、`final/build_check.txt`、`final/artifact_hashes.json`，完整索引见 `final/EVIDENCE_INDEX.md`。R03 两次临时重建与正式 dist 字节/SHA 完全一致，源码聚合前后均为 `4843718a9f2522847c05a7e10c608c328fd0f8cddee6a5f27abcbced27cb960f`。

## 10. 升级与回滚

1. 记录当前 `dist/`、bundle、安装 Skill 与用户书架/TXT/导出/任务目录哈希；不复制凭据或运行数据。
2. 在隔离目录解压 1.2.0 标准包，按包根 `.mcp.json` 的相对命令/参数启动；先 `initialize`、`tools/list`，再 `catalog`。
3. 升级时保留旧 `bookshelf/`、`downloads/`；新 `exports/`、`jobs/` 使用独立目录，不覆盖旧文件。
4. 回滚时恢复 1.0.4 包与当时 Skill，保留 1.2.0 新增的 jobs/exports 目录供审计，不让旧程序解释新任务记录。
5. R03 最终实测通过：旧书架 2 个文件与旧 TXT 1 个文件全程字节不变，新 jobs/exports/TXT 在回滚后保留且可读，Skill 与 MCP 服务恢复唯一。证据为 `migration/r03_report.md`、`migration/r03_results.json`。

## 11. 宿主、浏览器与正式 ZIP 证据

- 第三方宿主：Codex CLI 0.177.4，隔离 `HOME/USERPROFILE/CODEX_HOME/XDG_CONFIG_HOME/APPDATA/LOCALAPPDATA`，`--sandbox read-only --ask-for-approval never`。无/有 MCP 注册均核验；SPEC 6.3 的 S1–S5 五个自然语言场景全部在模型轮次前因 `Not logged in` 退出 1，`fanqie_tool_calls=[]`。最终正式包直连 stdio 15 工具/catalog 通过，但不能替代宿主验收。
- DSH：全新子会话 `session-8aff8166-c6e4-4039-a515-219a7d5f2133` 实测 `skill(fanqie-novel) → catalog → app_rank → batch_book_detail`；模型可见 15 工具，连接器仅一条 fanqie 且启用，Skill 显示模型可调用。安装副本 17 个静态文件与源 bundle 一致。证据为 `dsh_fresh_session/final/dsh_fresh_session_summary.json`。
- 浏览器：Web 2.1，内置 Chromium 159.0.0.0；榜单、详情、智能/最新书评、加载更多、隔离书架、本地快照弹窗通过。两次打开分别 `modal-in=1`，节点 identity 保持；原 Web 队列 `running/0% → done/100%`，2 章/0 缺失，浏览器下载与 HTTP 取回均为 16868 字节且 SHA-256 一致。非阻断限制：封面 CDN ORB 拦截 11 次、客户端关闭 keep-alive 时连接重置 2 次、部分大图 CDP 截图超时；核心 API 0 失败、控制台 0 条。
- 正式 ZIP 匿名联网补充审计：`live_p1_p2/`，标签 `supplement_formal_zip_live`，最终 ZIP 哈希 `9bb3c75d…`，15/15 通过。search/comments 两页、投影、batch 去重、JSON/CSV 覆盖保护、download_job 1–2 章、隐私与清理均通过；动态 comment_count 的跨请求差值如实记录，不作硬相等断言。

## 12. 隐私、限制与独立验收

- 证据不得包含 Cookie、凭据、device.json、设备标识、未脱敏分页 token、私人绝对路径、书评/小说正文或无关桌面内容。最终扫描范围与结果见 `final/privacy_audit.json`。
- 项目根、兼容 Skill 与用户书架中的运行数据不属于发布包；未擅删用户真实书架。DSH 验收后曾停用 bundle 并清理其可再生成 `.cache/device.json` 与 `__pycache__`；最终重新启用 bundle，并清除启用时生成的 7 个字节码缓存，保持服务可用且 `--check` 通过。
- 120 秒批量预算与 540 秒分页预算均为合作式；已进入的单个请求仍受客户端 timeout/retries 约束。
- `closing_timeout` 只约束 worker join，不约束同步记录 fsync、清理或已获准 submit 的持久化等待；worker 在 running/progress/finish 持久化时持记录锁。因此“存储 fsync 本身卡死”不属于严格 wall-clock 有界关闭/2 秒前台响应保证。关闭超时后若提交锁仍占用，目录锁会保留到旧 worker 退出，以文件安全优先，第二实例明确得到 `directory_busy`。
- 动态接口可能再次出现空响应或限流；一次失败不永久判定能力不存在，成功样本也不保证永久可用。
- 当前整体结论为**待补验**。唯一矩阵受阻项是 R04 第三方 Codex 宿主半边，需要用户明确授权并提供安全登录态后补测；DSH 半边已完成。维护方核对正式制品并独立复测全部通过后，方可签收。
