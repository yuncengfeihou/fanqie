# 番茄小说（com.dragon.read）接口工具

本轮深度逆向目标 APK（原位保留）：`novelapp_43536163a_v1327_74932_74932_8f2b_1797335994.apk`（SHA-256 `9d201cb3315a529069b9b04572567bc9467b3789b7587c1c4458e6b6e6db57a5`，154,062,607 字节）。

已从 `AndroidManifest.xml` 确认：包名 **`com.dragon.read`**，`versionName=7.4.9.32`，`versionCode=74932`（历史版本 7.4.7.32/74732 的榜单/分类/搜索/推荐/下载证据仍保留；本轮新增书评、点评人数、评论条数和作品时间字段，详见 [docs/APK_74932_REVERSE_AUDIT.md](docs/APK_74932_REVERSE_AUDIT.md)）。

本目录把逆向得到的榜单、分类、推荐、**匿名书评/点评统计**、创建/更新时间接口和已验证的正文下载链接成了纯 Python（仅标准库）命令行工具、本地 Web 界面、MCP 与 Skill。**2026-12-24 已对 7.4.9.32 新 APK 与匿名接口逐项联网实测。**

> 完整清单、枚举、分页机制、已接入/未接入边界见 [AUDIT_REPORT.md](AUDIT_REPORT.md)；新 APK 的字段/接口增补见 [docs/APK_74932_REVERSE_AUDIT.md](docs/APK_74932_REVERSE_AUDIT.md)。
>
> **2026-12-24 续作（书架 / 性能 / UI，“小黑屋”审计；历史 12 工具阶段，已由 FQ-AGENT-002 取代）**：见 [docs/SHELF_AND_PERFORMANCE_AUDIT.md](docs/SHELF_AND_PERFORMANCE_AUDIT.md)。Web 全面重做为深色 Obsidian 工作室界面；新增本地持久化书架（`bookshelf/` 元数据快照 + `downloads/` 离线 TXT）与“我的书架”页面/弹窗操作条；阅读 API 改用新 APK 主机 `api5-normal-sinfonlinea.fqnovel.com`，增加短 TTL 缓存（命中为毫秒级，冷请求仍取决于上游）；MCP 新增 `local_bookshelf` 工具（共 **12** 个），CLI 新增 `shelf` 子命令。**“小黑屋”/下架书籍：匿名接口无法获取；App 存在登录态个人书架、下架状态与已下载记录展示，但本轮未验证登录态动态行为，也未使用任何绕过登录/审核的手段。**
>
> **2026-12-24 第二轮优化（打开作品闪烁修复 / 聚合接口 / single-flight / gzip+ETag）**：新增 `GET /api/book/overview`，一次请求返回详情 + 首屏书评 + 本地书架状态（服务端并行）；`Discovery.cached` 增加同 key 并发 single-flight；版本化静态资源支持 ETag/304/gzip 与一年 `immutable` 缓存，JSON 响应按 `Accept-Encoding` gzip；Web 弹窗改为**一次挂载、只增量更新变化区域**，不再在执行异步回调时重建 `.modal-card`（修复打开作品时 `modal-in` 动画重复播放造成的闪烁）。复现与数据见 [docs/SHELF_AND_PERFORMANCE_AUDIT.md](docs/SHELF_AND_PERFORMANCE_AUDIT.md) 第 7 节与 `research/bench_web_cache.py`。
>
> **2026-12-24 P0 Agent 交付改造（FQ-AGENT-001 v1.0 基座；独立验收 R1/R2 与第二至四轮 A12/A16 已返工，现行 1.2.1 / MCP 0.5.1；P1/P2 已实施并经 R01 返工）**：按 [docs/FANQIE_AGENT_DELIVERY_SPEC.md](docs/FANQIE_AGENT_DELIVERY_SPEC.md) 完成 A01–A16。新增可复现构建与只读校验 `tools/build_agent_packages.py`，发布 **标准版 `dist/fanqie-agent.zip`**（仅 `fanqie` MCP 服务 + 纯说明 Skill `skills/fanqie-novel/SKILL.md`；MCP **0.5.1**）和 **兼容版 `dist/fanqie-cli-skill.zip`**（自包含 `fanqie-novel-api` CLI Skill，无 MCP 依赖），附清单/校验值并同步 `dsh-bundle/fanqie-mcp/`（含 `licenses/GPL-3.0.txt`）。新增共享目录配置：`FANQIE_BOOKSHELF_DIR`（书架）与 `FANQIE_DOWNLOAD_DIR`（TXT），优先级 **显式参数 > 环境变量 > 各入口原默认**；环境相对值按进程 cwd 解析。MCP 的 `download_book` 默认 `overwrite=false`、`local_bookshelf save_offline` 协议默认 `overwrite=true` 均保持不变，标准 Skill 要求两者都显式传 `overwrite:false`。**离线保存状态分开记录**：`status`/`attempt` 是本次尝试，`last_success` 保存上次已验证 TXT 的元数据（私有绝对路径仍只在本地索引）；同名冲突、上游异常等重试失败后 `status=failed` 不冒充成功，上次成功 TXT 仍由 Web 书架显示并提供下载，只有显式 `overwrite=true` 且成功时才替换。TXT 写入改为目标同目录唯一临时文件，完成写入/刷新/关闭后才原子提交；写入中断、磁盘不足或提交失败会清理临时文件并完整保留旧 TXT。仅公开书架的错误、异常与历史诊断字段（含嵌套 `attempt` 与历史记录）处理本地路径：新系统异常按类型/错误码转译为安全原因与重试提示，历史诊断无法可靠判断边界时整条降级为安全提示，不再逐个补标点正则；书名、分类、简介、标签等业务数据保持原文，显式下载成功结果仍按原合同返回路径。`local_bookshelf.list`/Web 书架提示按实际配置计算 `storage`/`store` 并附逻辑 `storage_id`，自定义目录不再误报默认路径；`remove` 只清索引与快照，只说原 TXT 仍保留在原位置。完整 A01–A16 与 R1/R2 证据、版本与限制见 [docs/AGENT_DELIVERY_REPORT.md](docs/AGENT_DELIVERY_REPORT.md)。P0 当时签收为 **1.0.4 / MCP 0.3.4 / 12 个工具**，P1/P2 不在该版本范围内；该历史状态已由 FQ-AGENT-002 取代，现行 15 工具合同见下段。
>
> **2026-12-25 P1/P2 扩展（FQ-AGENT-002；当前 1.2.1 / MCP 0.5.1，共 15 个工具）**：在保留原 12 个工具的基础上新增 `export_books`、`download_job`、`batch_book_detail`，并扩展 `search`、`book_comments`、`book_detail` 及可快照查询。`search`/`book_comments` 多页保留顶层 `books`/`comments`，停止原因在 `page_summary.stop_reason`；查询用 `prepare_export=true` 生成同进程快照，再由 `export_books(snapshot_id, format, filename, overwrite=false, allow_partial=false)` 导出。快照上限为 **1000 行 / 4 MiB / 最多 8 份 / 10 分钟**，正常空结果也可导出；部分结果须显式 `allow_partial=true`。后台任务与导出目录分别由 `FANQIE_JOB_DIR`、`FANQIE_EXPORT_DIR` 配置。完整合同见 [MCP_AND_SKILL.md](MCP_AND_SKILL.md) 与 [P1/P2 规格](docs/FANQIE_AGENT_P1_P2_SPEC.md)。
>
> **2026-12-25 R01 返工（1.2.1 / MCP 0.5.1，15 个工具不变）**：针对维护方 1.2.0 独立验收 R01 的三处失败做定向修复。**B04**：`book_comments` 每次收到下一页游标后立即检查是否已访问（含当前游标、非零初始游标与多节点循环），循环判定优先于分页上限；两页额度恰好形成 0→A→0 时返回 `stop_reason="stalled"`、`partial=true`、`resume=null`，保留已取书评且不再多请求一页确认；搜索采用同样先判异常再判上限的顺序并保留严格 offset 前进检查。**B06/B07**：六个列表来源（`app_rank`、`web_rank`、`app_category_books`、`web_category_books`、`recommend(source="book")`、`search(mode="books")`）的导出快照改由本次实际返回、已裁剪的 `books` 建立；省略/`brief` 未返回字段在 JSON 中为 `null`、CSV 中为空单元格，合法零值、书号顺序与重复关系保持，导出不联网、不补详情，固定列序不变。**B01**：`search(mode="suggest")` 接受省略 `pages`、显式 `pages=1` 及显式 `prepare_export=false`（三者等价且各一次上游请求），拒绝 `pages=2..10`、`0/11`、布尔/小数/null/字符串与 `prepare_export=true` 且零上游请求。**同类问题一并修复**：单页导出的 `resume` 与 `page_summary.resume` 一致（尾页/缺下一状态为 `null`）、`web_rank` 接受显式 `rank_version=""`、`app_category_books` 的 `resume` 保留全部过滤；真实 `fanqie_api.app_rank_pages` 循环/空页/缺状态/无新增/尾页不再给出无效 `resume`；导出在途被淘汰的快照拒绝写入；后台任务记录读写对 Windows 共享冲突有限重试，不误报取消或任务不存在。详见 [1.2.1 返工报告](docs/AGENT_P1_P2_REWORK_1.2.1.md) 与 `research/audit/agent_p1_p2/rework_1.2.1/`。1.2.0 的原始 ZIP、历史交付报告与独立验收探针均保留未改。

## 能做什么

| 能力 | 数据来源 | 入口 |
|---|---|---|
| App 榜单 | 男频 11、女频 11、出版物 9、礼物 4、听书 10、知识 9、经典 7、特色 1、分类子榜 3，共 **65** 项；支持主分类过滤与部分榜单翻页 | `rank --source app ...` |
| Web 榜单 | 男/女频 × 阅读榜/新书榜 × 全部分类 | `rank --source web ...` |
| 分类树 | Web 男频 155、女频 182 个分类/标签；App 7.1.5+ 新分类页 8 个 Tab、每 Tab 9 个筛选维度 | `categories ...` |
| 分类书目 | App 旧版/7.1.5+ 新版分类落地页（分页、筛选），或 Web 书库 | `category-books ...` |
| App 分类新版 | `category_new_page_715=1`，按分类/过滤 token（状态、字数、上架时间、口碑等）取书 | `categories --source app --app-mode new` |
| 书籍详情 | `/reading/bookapi/detail/v1/`，匿名返回 217+ 个字段；归一化创建时间 `created_at`、最近更新 `updated_at`（`last_publish_time`→回退`last_chapter_update_time`）、末章更新、最早上线、完结时间、累计阅读/书架/听书等；`include_comments` 可附带点评人数与书评条数 | `info BOOK_ID [--no-comments]`、MCP `book_detail`、`/api/book` |
| 书评 / 点评统计 | **新 APK 匿名可用**：`POST /novel/commentapi/comment/list/<book_id>/v1/`；`score_count` 点评人数（如 81,063 / “8.1万人点评”）、`comment_count` 书评条数（`total`，非去重人数）、具体书评（正文/评分/作者/时间/点赞/回复/阅读时长）；支持 `smart` 热评、`latest` 最新、游标翻页 | CLI `comments BOOK_ID`、MCP `book_comments`、`/api/book/comments`、Web 详情弹窗 |
| 搜索 | App 搜索联想与书籍搜索（`tab_type=3`） | `search 关键词 [--suggest]` |
| 推荐流 | App 书城首页、底部 tab、新书首秀（plan/v1）、按书推荐（reader/recommend/book） | `recommend ...` |
| 整本下载 | 匿名设备注册 + 目录 + registerkey + batch_full 解密 | `download ...`、`--download DIR` 或 Web 下载任务 |
| 本地 Web 界面 | 榜单/分类/推荐浏览、扩展榜、分页加载、主分类过滤、**深色工作室主题（2026-12-24 重做）**、**本地书架**（加入/移出、元数据快照、后台离线保存整本 TXT、本地详情/更新快照/搜索）、**详情弹窗异步加载时间/点评人数/书评条数/书评列表与排序翻页**、后台下载队列 | `python web_server.py` |
| MCP 服务 | **15 个 `mcp__fanqie__*` 工具**：榜单、分类、搜索、详情、书评、本地书架、推荐、TXT 下载，以及快照导出 `export_books`、后台任务 `download_job`、批量详情 `batch_book_detail`（stdio，仅标准库，v0.5.1）；相对路径、可移植 | `fanqie_mcp.py`、`.mcp.json`、`dsh-bundle/fanqie-mcp/` |
| Agent 标准版 | `fanqie-agent.zip`：MCP 0.5.1 + 唯一纯指南 Skill `fanqie-novel`；无 CLI/Web/源码仓库；可解压到中文+空格路径独立运行 | `dist/fanqie-agent.zip`、`skill/fanqie-novel/` |
| Agent 兼容版 | `fanqie-cli-skill.zip`：自包含 CLI Skill `fanqie-novel-api`（无 MCP、JSON/CSV、`--input-json`、书架/TXT）；仅在无 MCP 或用户明确选择 CLI 时用 | `dist/fanqie-cli-skill.zip`、`skill/fanqie-novel-api/` |
| 发布构建 | 可复现 ZIP（固定时间戳/排序/权限）、内嵌+独立清单、SHA-256、只读 `--check`（白名单/内容/源一致性/禁止缓存） | `python -X utf8 tools/build_agent_packages.py [--check]` |

## 环境

- Python 3.10+（本机 3.14 实测），只用标准库。
- 能访问 `api5-normal-sinfonlinea.fqnovel.com`（阅读/榜单/详情/搜索/书评；见 `fanqie_api.APP_HOST`）、`api5-normal-sinfonlinec.fqnovel.com`（下载链/设备注册；见 `official_api.HOST`）、`log.snssdk.com`、`fanqienovel.com`。
- 无需账号、Cookie、抓包工具。首次运行会在 `.cache/device.json` 保存一个匿名 IID（安装标识），以后复用。

> 仅用于个人学习、研究与备份。正文版权归作者和平台，请不要转载、商用或批量分发。

## MCP 与 Skill（新）

本项目已同时打包成两种 agent 用法，详见 [MCP_AND_SKILL.md](MCP_AND_SKILL.md)：

- **MCP（stdio）**：`fanqie_mcp.py` 只用标准库，不占端口；**v0.5.1**（R01 返工）在原有 12 个工具基础上新增 `export_books`、`download_job` 与 `batch_book_detail`，共 15 个工具；旧工具参数与返回字段保持兼容；1.2.1 修复书评游标循环、快照字段来源与联想显式单页，详见 [返工报告](docs/AGENT_P1_P2_REWORK_1.2.1.md)。源配置包在 `dsh-bundle/fanqie-mcp/`，已装入当前 desktop profile（`serverName=fanqie`，工具名 `mcp__fanqie__*`；连接器若被关闭，在 插件→连接器→自定义 MCP 服务器 打开 `fanqie` 开关即可）。新会话先调 `mcp__fanqie__catalog` 看 65 个榜单 key、书评与本地书架提示。其他 MCP 客户端可直接用项目根的 `.mcp.json`（相对命令/参数 `python -X utf8 fanqie_mcp.py`，需要在项目根目录启动）。
- **P1 扩展**：`search`/`book_comments` 支持 `pages=1..10` 连续分页与 `resume` 续查；多页结果保留顶层 `books`/`comments`，停止原因在 `page_summary.stop_reason`。`prepare_export=true` 支持 `app_rank`、`web_rank`、`app_category_books`、`web_category_books`、`search(mode="books")`、`recommend(source="book")` 与 `batch_book_detail`，不支持 `book_comments`。`export_books(snapshot_id, format, filename, overwrite=false, allow_partial=false)` 把已授权查询快照导出 JSON/CSV；快照限 **1000 行 / 4 MiB / 8 份 / 10 分钟**，正常空结果可导出，部分结果须显式允许。`download_job` 提供非阻塞后台单书下载与持久化任务状态。
- **P2 扩展**：`book_detail(fields=...)` 按白名单投影；`batch_book_detail` 接受 1–20 个字符串书号，去重并保留原输入索引，按需请求书评统计，返回逐项状态与批量计数。详见 [P1/P2 交付报告](docs/AGENT_P1_P2_DELIVERY_REPORT.md)（1.2.0 历史）与 [1.2.1 返工报告](docs/AGENT_P1_P2_REWORK_1.2.1.md)。
- **标准 Skill（Agent 标准版，唯一安装）**：`skill/fanqie-novel/SKILL.md` 是**纯 MCP 指南**（目录中只有这一个文件，无 scripts/CLI/代码）。已连接 fanqie MCP 时按它操作；未连接时它只提示配置 `.mcp.json`，不运行任何 CLI/网页抓取。打包时复制 `skills/fanqie-novel/` 到宿主 Skill 根即可；当前 DSH 宿主状态见交付报告。
- **兼容 Skill（CLI，按需）**：`skill/fanqie-novel-api/` 自带 `SKILL.md`、相对路径入口 `scripts/fanqie.py` 和全部核心依赖（含 `fanqie_cli.py`、`bookshelf_store.py`、`fanqie_paths.py`）。已在 frontmatter/正文限定为**无 MCP 或用户明确选择 CLI/批处理**时使用；有 fanqie MCP 时不要运行它或做 CLI 自检。它保存在仓库与 `dist/fanqie-cli-skill.zip`，**不应与标准 Skill 同时安装/启用**。

```powershell
# MCP 协议自检（标准库 JSON-RPC，覆盖初始化/tools/list、联网调用）
python -X utf8 tests\test_mcp.py

# 兼容 Skill 包装器示例（无 MCP/明确 CLI 场景；从 skill 根用相对路径）
python -X utf8 skill\fanqie-novel-api\scripts\fanqie.py ranks

# P0 发布：可复现构建 + 只读校验 + 新交付测试
python -X utf8 tools\build_agent_packages.py
python -X utf8 tools\build_agent_packages.py --check
python -X utf8 tests\test_agent_delivery.py
```

> 所有形态使用同一套匿名后端能力与指标口径（项目根 Python 模块/数据是唯一权威源）。`tools/build_agent_packages.py` 会把核心同步到兼容 Skill 的 `scripts/` 与 DSH bundle，再组装两个 ZIP、清单与 `SHA256SUMS.txt`；**不要单独修补生成副本**。脚本、配置、发布文档都使用相对路径。`local_bookshelf` 的 `list/get` 不写入；`add` 写索引与元数据快照，`remove` 删除索引/元数据快照（**不删除**已下载 TXT），`save_offline` 写 TXT 并更新索引，`download_book` 也写 TXT（其余只读工具不写文件）。DSH bundle 仍通过 profile 的 `node_modules/@local/fanqie-mcp` 链接安装，详见 [MCP_AND_SKILL.md](MCP_AND_SKILL.md) 与 [docs/AGENT_DELIVERY_REPORT.md](docs/AGENT_DELIVERY_REPORT.md)。

## Web 界面（推荐先试）

```powershell
# 本工作区固定用 8766（8765 留给红果漫剧服务）；程序历史默认值仍为 8765
python web_server.py --port 8766

# 或者启动后让默认浏览器自动打开
python web_server.py --port 8766 --open
```

然后打开：**http://127.0.0.1:8766/**（本工作区示例端口显式传 8766；其他环境若未传 `--port`，`web_server.py` 的历史默认值仍为 8765，注意避开已在使用的服务）。

![Web 界面预览](docs/web-ui.png)

界面是单页应用，不需要安装 Node 依赖，也不需要构建：

- **App 榜单**：男频、女频、出版物、礼物、听书（男/女）、知识、经典、特色、分类子榜共 65 项，按 10 组展示；支持主分类下拉过滤，推荐榜/完本榜等可“加载更多（继续翻页）”；**App 榜续页需传上一页的 `pagination.next_offset` 与 `pagination.session_id`（或 MCP `pages` 自动接续，推荐/完本等才有多页）**，部分榜只有首屏；分类子榜默认按穿越(37) 过滤；卡片显示封面、评分、字数、在读。
- **搜索与书评的接续方式**：搜索续页必须携带上一页 `search_id` + `passback` + `offset` 三者（只传 offset 会回到第一页），MCP `search` 的 `pages` 可自动接续；书评热评/最新使用各自响应返回的 `next_cursor` 传回 `cursor`（MCP `book_comments` 的 `pages`），不能套用榜单或搜索的分页参数。搜索与书评均可从首屏/结果页打开书籍详情并下载。
- **Web 榜单**：男频/女频、阅读榜/新书榜、主分类切换；支持“加载更多”翻页。
- **分类书库**：左侧是完整分类树（主分类/主题/角色/情节，可搜索）；右侧用 App 分类落地页取书，支持排序、状态、字数筛选，也可切换成 Web 书库。
- **App 新分类**：独立视图展示 App 7.1.5+ 的 8 个频道 Tab、每 Tab 9 个筛选维度与筛选原子，点选原子即可按新版落地页取书并加载更多。
- **推荐流**：书城首页模块（排行榜/高分佳作/猜你喜欢）、底部 Tab、新书首秀与按书推荐（输入基准书号，支持加载更多）。
- **下载任务**：点击任意书籍卡片弹出详情，弹窗异步加载作品时间、点评人数、书评条数和读者书评（支持智能热门/最新书评切换及加载更多），填写章节范围（留空即整本）后加入后台下载队列；页面显示进度、失败原因，完成后可点“保存 TXT”。

默认只监听 `127.0.0.1`；下载文件默认在脚本旁 `downloads/`（未设置环境变量时）。优先级：`--downloads DIR` > `FANQIE_DOWNLOAD_DIR`（相对值按进程 cwd） > 默认；书架同理用 `--bookshelf DIR` > `FANQIE_BOOKSHELF_DIR` > 脚本旁 `bookshelf/`。`--host 0.0.0.0` 会把界面暴露到局域网，默认不要这样用。

MCP 另有四个本地目录：书架 `FANQIE_BOOKSHELF_DIR`、TXT `FANQIE_DOWNLOAD_DIR`、查询快照导出 `FANQIE_EXPORT_DIR`、后台任务状态 `FANQIE_JOB_DIR`。未设置时分别默认服务入口旁的 `bookshelf/`、`downloads/`、`exports/`、`jobs/`；相对环境值按 MCP 进程 cwd 解析。`export_books` 没有目录参数，`download_job.output_dir` 只决定 TXT 输出，不改变任务状态目录。

> **缓存/速度口径**：缓存只存在于当前 Web 服务进程的内存里（`web_server.Discovery`，TTL 30–600 秒，`refresh=1` 绕过），不跨进程、不落盘；CLI/MCP 不共享它。冷请求仍要走上游（本机复测 0.2–2.5 秒），缓存命中是毫秒级（keep-alive 回环复测约 0.5–1.5 毫秒；每次新建 TCP 连接会多出几毫秒到十几毫秒的连接开销）。复核命令：`python -X utf8 research/bench_web_cache.py`；完整口径见 [docs/SHELF_AND_PERFORMANCE_AUDIT.md](docs/SHELF_AND_PERFORMANCE_AUDIT.md) 第 3、7 节。

Web 服务内部接口（都是本机 JSON API）：

```
GET  /api/meta                             榜单/tab/排序选项
GET  /api/categories                       分类树；source=app&mode=new&tab=0 取新版 App 分类配置
GET  /api/ranks/app                         App 榜单书目（rank/group/offset/limit/pageIndex/categoryId/sessionId/clientReqType）
GET  /api/ranks/web                         Web 榜单书目
GET  /api/category/books                    分类落地页/Web 书库书目；categoryNewPage=1 等参数走 App 7.1.5+ 新版
GET  /api/book?book_id=...                  App 书籍完整详情（含 created_at/updated_at 等时间字段）
GET  /api/book?bookId=...&includeComments=1 详情并附带点评人数/书评条数（多一次匿名书评请求）
GET  /api/book/comments?bookId=...&sort=smart&count=10&cursor=0  书评列表、点评人数、书评条数、翻页游标（sort=latest 不返回统计）
GET  /api/book/overview?bookId=...&sort=smart&count=10&cursor=0  弹窗聚合：详情 + 首屏书评 + 本地书架状态（服务端并行；refresh=1 同时绕过两者缓存）
GET  /api/search?q=...&tabType=3            App 搜索（suggest=1 返回联想）
GET  /api/recommend                        推荐流（source=home/tab/plan/book；book 需 bookId）
GET  /api/downloads                         下载任务列表
GET  /api/downloads/<id>                    单个下载任务
GET  /api/downloads/<id>/file/<index>       取回下载好的 TXT
POST /api/downloads                         创建下载任务（JSON: bookIds/start/end/overwrite/indent）
GET  /api/health                            服务健康检查
```

## 快速开始

以下命令都在本目录运行。

### 1. 查看榜单目录

```powershell
python fanqie_cli.py ranks
```

`ranks` 会列出全部 **65** 项。常用 `key`：

- 男频：`app_recommend` 推荐榜、`app_completed` 完本榜、`app_chasing` 追更榜、`app_darkhorse` 黑马榜、`app_peak` 巅峰榜、`app_reading` 阅读榜、`app_reputation` 口碑榜、`app_highscore` 高分榜、`app_popular` 人气榜、`app_comments` 热评榜、`app_hotsearch` 热搜榜
- 女频：`female_recommend` … `female_hotsearch`（同男频 11 榜，前缀 `female_`）
- 出版物：`pub_recommend`、`pub_reading`、`pub_classics`、`pub_favorite`、`pub_new`、`pub_collection`、`pub_film`、`pub_highscore`、`pub_rising`
- 礼物榜：`gift_male`、`gift_female`、`gift_male_book`、`gift_female_book`
- 听书（男/女）：`audio_male_recommend`、`audio_male_popular`、`audio_male_highscore`、`audio_male_completed`、`audio_male_hot`；女频把 `male` 换成 `female`
- 知识：`knowledge_recommend`、`knowledge_highscore`、`knowledge_reading`、`knowledge_rising`、`knowledge_favorite`、`knowledge_hotsearch`、`knowledge2_recommend`、`knowledge2_reading`、`knowledge2_new`
- 经典：`classic_recommend`、`classic_reading`、`classic_classics`、`classic_film`、`classic_highscore`、`classic_new`、`classic2_recommend`
- 特色：`special_douyin`（抖音榜）
- 分类子榜：`category_new_108`（新书榜）、`category_completed_116`（完本榜）、`category_recommend_135`（推荐榜）；未指定主分类时默认 `category_id=37`（穿越），可加 `--category-id` 切换；`108` 在 0 时为空

男频/女频共用同一个 `cell_id`，靠 `gender_list_type` 区分（男频 `2`，女频 `0`）；出版物使用另一个 `cell_id` 和 `genre_type=160`。听书组使用 `genre_type=1`。这些扩展榜均来自 `BookAlbumAlgoType` 枚举并在同一 `cell/change` 接口实测通过；各榜的 `cell_name` 校验见 [AUDIT_REPORT.md](AUDIT_REPORT.md)。

### App 榜单分页与主分类过滤

- **可翻页**：推荐榜、完本榜、出版物推荐榜等 `has_more=true` 的榜，翻页时带上一页的 `session_id` 和 `client_req_type=2`（代码已自动处理），可抓到数百至上千本；`--pages N` 连续抓 N 页，`--pages 0` 一直翻到无新书/无更多（最多 100 页保护）。
- **仅首屏**：追更榜、巅峰榜等首屏 `has_more=false` 且 `next_offset=0`，不会强行翻页。
- **后页重复**：人气榜、部分分类子榜会出现部分重复；客户端按 `book_id` 去重，连续两页无新书才停止。
- **主分类过滤**：`--category-id 37` 等参数按 `cell_url` 中的主分类列表过滤（0=全部）。实测推荐/完本/阅读/口碑/高分/黑马/人气/热评等支持，追更/巅峰等会忽略该参数；部分榜可能返回空。分类表在输出/JSON 的 `categories` 字段中。

```powershell
# 男频推荐榜连续 3 页（每页 30 本，去重）
python fanqie_cli.py rank --source app --rank app_recommend --pages 3 --limit 30

# 阅读榜按“穿越”(category_id=37) 过滤
python fanqie_cli.py rank --source app --rank app_reading --category-id 37 --limit 10
```

### 2. 按榜单抓书

```powershell
# App 男频阅读榜，前 10 本
python fanqie_cli.py rank --source app --rank app_reading --limit 10

# App 女频阅读榜
python fanqie_cli.py rank --source app --rank female_reading --limit 10

# 出版物名著榜
python fanqie_cli.py rank --source app --rank pub_classics --limit 10

# 男频礼物榜（带 gift_value、原榜 rank；--page-index 为 0 起的页号）
python fanqie_cli.py rank --source app --rank gift_male --limit 10 --page-index 0

# Web 女频·阅读榜·古风世情
python fanqie_cli.py rank --source web --gender female --type reading --category 古风世情

# Web 男频·新书榜·分类 ID=1141（西方奇幻），导出 JSON
python fanqie_cli.py rank --source web --gender male --type new --category 1141 `
    --limit 20 --out male_new_1141.json

# 扩展榜：经典·名著榜、知识·推荐榜、听书·推荐榜
python fanqie_cli.py rank --source app --rank classic_classics --limit 10
python fanqie_cli.py rank --source app --rank knowledge_recommend --limit 10
python fanqie_cli.py rank --source app --rank audio_male_recommend --limit 10
```

Web 榜单翻页时把上一页输出的 `rank_version` 传回去：

```powershell
python fanqie_cli.py rank --source web --gender female --type reading --category 古风世情 `
    --offset 20 --limit 20 --rank-version 1797346200 --out page2.json
```

`--limit` 对 Web 榜单范围是 1–100。榜单结果会包含 `total`、`rank_version`、`next_offset`。

### 3. 按分类抓书

```powershell
# 查看女频主分类（默认只显示“主分类”；--label 主题/角色/情节 可看其他维度的标签）
python fanqie_cli.py categories --gender female

# 查看某分类的书籍，第一页 20 本
python fanqie_cli.py category-books --category 豪门总裁 --gender female --limit 20

# 第二页：把 --offset 设成上一页返回的 next_offset（即 20）
python fanqie_cli.py category-books --category 豪门总裁 --gender female --offset 20 --limit 20

# 排序与筛选（App 分类落地页）
python fanqie_cli.py category-books --category 玄幻 --gender male `
    --sort score --status completed --word-number 2 --limit 20

# 出版读物分类（genre_type=160），例如用 App 分类页里的分类卡 ID
python fanqie_cli.py category-books --category 7 --gender neutral --genre-type 160 --limit 20

# Web 书库列表（男频东方仙侠，0 起页码，PUA 文本已自动还原）
python fanqie_cli.py category-books --source web --category 1140 --gender male `
    --page-index 0 --page-size 18
```

App 分类落地页可选参数：

| 参数 | 取值 |
|---|---|
| `--sort` | `0`/综合/default、`24`/热门/hot、`76`/最新/new、`12`/评分/score |
| `--status` | `2`/全部、`0`/完结/completed、`1`/连载中/ongoing、`3`/今日更新 |
| `--word-number` | `0`/全部、`1`/100 万字以下、`2`/100 万–300 万、`3`/300 万以上 |
| `--sub-category` | 接口 `rule.sub_category` 里的数字 ID |
| `--genre-type` | `0`/小说、`1`/听书、`160`/出版 |
| `--gender` | `male`/`female`/`neutral`（对应 `query_gender=1/0/2`） |

Web 分类树同时支持男/女频全部标签：

```powershell
python fanqie_cli.py categories --gender female --label 主题
python fanqie_cli.py categories --gender male --all
python fanqie_cli.py categories --source app --dim 情节
```

`categories --source app`（legacy 模式）展示的是 App 分类页旧视图下发的 194 张标签卡。做分类书目查询时，直接用 Web 分类树的 ID 或中文名即可，旧版 App 分类落地页两者都能识别。

#### App 7.1.5+ 新分类页（第 3 个已复现的分类机制）

`category_new_page_715=1` 会切换到新版分类页：8 个 Tab（男生/女生/经典/知识/有声/短剧/漫剧/漫画），每个 Tab 返回 9 个筛选维度（热门/主题/情节/角色/口碑/口味/状态/篇幅/时间），每个维度下是新的数字 `category_id` 或过滤 token。

```powershell
# 列出女生 Tab 的维度与筛选原子（JSON 里含每个原子的 category_id、selected_items、category_type）
python fanqie_cli.py categories --source app --app-mode new --tab 女生 --format json --out new_cats.json

# 只看“口碑”维度
python fanqie_cli.py categories --source app --app-mode new --tab 女生 --dim 口碑

# 用新分类 ID 取书（category_type=8 表示女生 Tab；7=男生；2=经典；3=知识；4=有声；5=短剧；6=漫画；9=漫剧）
python fanqie_cli.py category-books --category 326956014 --app-new-page `
    --category-type 8 --selected-items 326956014 --gender neutral --limit 20

# 过滤 token 也可以和分类 ID 拼接（例如“完结”）
python fanqie_cli.py category-books --category 326956014 --app-new-page `
    --category-type 8 --selected-items "326956014,creation_status_end" `
    --selected-item-from-front-page "326956014,creation_status_end" --limit 20
```

`categories --source app --app-mode new` 返回的每个原子已经解析了 `category_type`、`selected_items`、`source` 等参数，可直接用于新版落地页；`--app-new-page` 必须搭配数字 `category_id`。新版落地页的 `selector`/`order` 字段会随结果一起返回，用于后续筛选/分页。

### 4. 推荐流

```powershell
# App 书城首页：排行榜 / 高分佳作 / 猜你喜欢
python fanqie_cli.py recommend --source home --out home.json

# 底部 tab 的“小说”推荐流；不传 --tab-type 时默认“推荐”
python fanqie_cli.py recommend --source tab --tab-type 小说 --out tab_novel.json

# 支持：推荐(2)、小说(25)、经典(11)、知识(12)、听书(5)、看剧(8)、视频(16)、
#       短篇(103)、漫画(9)、新书(31)、商城(15)

# 新书首秀（/reading/bookapi/plan/v1/，实测返回 30 本）
python fanqie_cli.py recommend --source plan --out newbook_plan.json

# 按书推荐（/reading/reader/recommend/book/；支持 offset 翻页）
python fanqie_cli.py recommend --source book --book-id 7297316760233970688 --limit 10
python fanqie_cli.py recommend --source book --book-id 7297316760233970688 --offset 10 --limit 10
```

`recommend --source home|tab|plan|book` 均支持 `--download` 顺手下载与 JSON/CSV 输出；Web 推荐流页面有对应四个来源，其中“按书推荐”可以输入任意基准书号。

### 5. 书籍详情与搜索（App）

```powershell
# 单本完整详情：默认表格摘要，--format json 会包含 raw（本次实测 217 个字段）
python fanqie_cli.py info 7297316760233970688

# 搜索联想（不需要登录）
python fanqie_cli.py search 斗破 --suggest

# 搜索书籍（总榜 tab_type=3；每页约 10 本）
python fanqie_cli.py search 斗破 --limit 10

# 自动连续翻 2 页：工具内部自动携带 search_id/passback（否则服务端会忽略 offset 重复第一页）
python fanqie_cli.py search 斗破 --pages 2 --limit 20

# 也可以用 --offset + 上一页 JSON 里的 --search-id/--passback 手动翻页
python fanqie_cli.py search 斗破 --offset 10 --search-id "..." --passback "10" --limit 10

# 搜索结果直接下载前 3 本
python fanqie_cli.py search 斗破 --download downloads --max-download 3
```

`info` 的 JSON 返回 `normalize_book` 字段 + `chapter_count`、`first_chapter_title`、`last_chapter_title`、`related_bookids`、`rank_list_award_array`、`raw`（完整原始详情）。`search` 返回 `books`、`tabs`、`selectors`、`search_id`、`passback`、`has_more`、`next_offset`；搜索结果是搜索 cover cells，工具会自动从 `book_data` 列表中提取书目。**搜索翻页必须携带上一页的 `search_id` 与 `passback`**，否则服务端会重复第一页；`--pages N` 已自动处理，Web 搜索页的“加载更多”也会自动带上。

Web 服务也提供等价接口：`GET /api/book?book_id=...`、`GET /api/search?q=...&tabType=3`（`suggest=1` 为联想）。

### 5.1 书评、点评人数与作品时间（2026-12-24 新 APK 接入）

```powershell
# 详情 + 时间字段 + 点评人数/书评条数（默认会多请求一次匿名书评统计）
python fanqie_cli.py info 7143038691944959011
# 只要详情原始字段、不请求书评统计
python fanqie_cli.py info 7143038691944959011 --no-comments

# 智能热门书评（默认，含统计）；--limit 是每页条数（1..50）
python fanqie_cli.py comments 7143038691944959011 --limit 10 --format json --out reviews.json

# 最新书评（上游不返回统计，total/score_count 置 null；可游标翻页）
python fanqie_cli.py comments 7143038691944959011 --sort latest --limit 10

# 从上次 next_cursor 续页，或连续翻 2 页去重合并（--pages 0 翻到无更多，最多 100 页）
python fanqie_cli.py comments 7143038691944959011 --cursor '{"session_id":"...","offset":10}'
python fanqie_cli.py comments 7143038691944959011 --pages 2 --limit 20 --format json

# CSV：每行一条书评（comment_id/user_name/score/created_at/digg_count/reply_count/text 等）
python fanqie_cli.py comments 7143038691944959011 --limit 50 --format csv --out reviews.csv
```

- **三个数字不是同一个指标**：`score` 是详情评分（10 分制，如 9.9）；`score_count` 是 `extra.score_cnt` 的真实**点评人数**（例如 1,919,8xx 人，对应 `score_text` “192万人点评”）；`comment_count`（别名 `total`）是 `common_list_info.total` 的**书评条数**（例如 445,4xx 条）。`comment_count` 是接口总数，未做用户去重，不能宣传成“独立评论人数”。`score_text` 只是上游缩写文案，精确值以 `score_count` 为准。
- **作品时间**：`created_at` 来自 `raw.create_time`（如 `2022-09-14T09:18:16+08:00`）；`updated_at` 对应 App 详情“最近更新”，取 `raw.last_publish_time`，缺失/为 0 时回退 `raw.last_chapter_update_time` 并以 `updated_at_source` 明示来源；另给 `last_chapter_update_at`（末章更新时间）、`first_online_at`（`first_online_time` 是渠道→时间戳映射，取各渠道最早值）、`finished_at`（`creation_latest_finish_time`，完结时间）。字段均为东八区 ISO 8601，另附 `*_ts` Unix 秒。
- **书评字段**：`comment_id`、`text`、`score`/`score_value`、`score_suffix_text`（如“阅读80小时后点评”）、`created_at`/`created_ts`、`user_id`/`user_name`/`user_avatar`/`user_description`、`digg_count`、`reply_count`、`reply_show_count`、`read_duration_ms`（`stat.read_duration`）、`read_book_count`、`show_pv`、`forwarded_count`、`is_author_stick`、`user_digg`、`user_disagree`。缺失字段为 `null`/空串，不补造。
- **排序/统计差异**：`sort=smart`（`SmartHot=1`）返回统计；`sort=latest`（`TimeDesc=3`）只取最新书评，上游对 `total/score_cnt` 返回 0 且不带 `score_text`，客户端将统计置 `null` 并标记 `stats_available=false`，**绝不把 0 当真实值**。`TimeAsc=2` 服务端返回 `103001`，未接入。
- **换书/翻页**：`cursor` 原样回传 `next_cursor`（smart 是含 session_id/offset 的 JSON 字符串，latest 是偏移数字字符串）；不熟悉时优先用 `--pages` 自动处理。

### 5.2 本地书架与离线保存（2026-12-24 新增）

```powershell
# CLI：加入书架（保存元数据快照）、列出、查看本地详情、移出
python fanqie_cli.py shelf add 7350599113370520638
python fanqie_cli.py shelf list
python fanqie_cli.py shelf get 7350599113370520638
python fanqie_cli.py shelf remove 7350599113370520638
# CLI 默认 cwd/bookshelf/；优先级 --shelf-dir（显式） > FANQIE_BOOKSHELF_DIR > 默认
# Web 对应 --bookshelf > FANQIE_BOOKSHELF_DIR > 脚本旁 bookshelf/；MCP 无显式书架参数，用环境变量 > 脚本旁 bookshelf/
# 要跨入口/跨 cwd 共享同一份数据：由宿主注入同一个绝对路径环境变量（相对环境变量值按进程 cwd 解析）
```

- **共享目录（P0）**：TXT 同理由 `download --out` / 列表 `--download`（显式） > `FANQIE_DOWNLOAD_DIR` > 默认决定；MCP `output_dir` 显式相对值仍相对服务器目录（`mcp/`），环境相对值按进程 cwd。未设置环境变量时各入口保留原默认，**不承诺自动共享**；同一目录只保证顺序写入可互读，不是并发写保证。CLI/MCP/Web 的 add/get/list/remove 共用同一 `shelf.json` + `snapshots/` 格式。目录提示是**逻辑标识 + 按实际配置计算的显示名**：`local_bookshelf.list`/Web `/api/bookshelf` 返回 `storage`/`store`（仅为相对 cwd 的显示或目录末级名，不回显用户绝对路径）与 `storage_id=local_bookshelf.index`，`add` 对应 `storage_id=local_bookshelf.snapshot`；自定义目录时不再报默认 `bookshelf/shelf.json`。`remove` 只清索引/元数据快照并说明“已下载 TXT 仍保留在原位置”，不声称它们位于 `downloads/`。MCP/Web 写入位置以环境变量/启动参数为准，Web 人读提示不写死目录。
- **Web**：任意书卡右上角书签或详情弹窗“加入书架”即在实际配置的本地书架保存一份 `snapshots/<book_id>.json`（完整归一化详情 + raw 原文）；侧栏“我的书架”可搜索、查看本地详情、更新快照、移出；“离线保存全文”由后台按实际下载目录保存整本 TXT（`--downloads` > `FANQIE_DOWNLOAD_DIR` > 默认），书架显示进度/章数/大小并可下载 TXT。移出书架只清理索引与元数据快照，**已下载 TXT 保留在原位置，不删除**。
- **离线重试状态（R1 修复）**：`offline.status` 与 `offline.attempt` 记录本次尝试（`queued`/`saving`/`failed`/`stale`/`ready`），`offline.last_success`（及兼容的顶层 `file`/`bytes`/`chapters`/`saved_at` 字段）单独保存上次已验证成功 TXT 的元数据；真实绝对路径 `_path` 只在私有 `shelf.json` 的 `last_success` 中，`get_entry`/MCP/Web 的任何公开结果都不含 `_path`。首次失败无 `last_success`；已成功保存后因同名冲突或上游异常而 `overwrite=false` 重试失败时 `status=failed`、`attempt.status=failed`，**不冒充成功**，但原 TXT 关联保留，旧文件字节不变且仍可由界面/MCP/Web 取回。只有显式 `overwrite=true` 且成功写入才更新 `last_success` 并回到 `ready`；`download_book overwrite=false`、`save_offline overwrite=true` 的协议默认不变。
- **上游下架/失效时**：本地详情直接读快照；`更新快照` 若上游报错会保留已有快照并提示 `refresh_error`；不会凭空获取从未保存过的下架书籍。
- **MCP**：`local_bookshelf`：`action=list|add|get|remove|save_offline`（`book_id`，`query`，`output_dir`，`overwrite`）。`list/get` 只读；`add` 写索引与元数据快照；`remove` 删除索引与元数据快照但不删已下载 TXT；`save_offline` 写 TXT（成功或显式允许覆盖时替换及更新关联）并更新书架状态。`save_offline` 同步下载整本，长书可能耗时较久；Web 后台队列更适合长书。协议默认 `save_offline overwrite=true`、`download_book overwrite=false`（P0 保留）；执行时请显式选择。重试失败后 `status=failed` 且保留 `last_success`，不是 `ready`；不可把失败提示为成功。
- **“小黑屋”/下架机制结论**：匿名接口无下架书库；新 APK 的“小黑屋”字符串是任务惩罚文案，书籍侧叫“已下架/BookStatus.OFFLINE”；个人书架相关接口为登录态，离线下载条目仅显示“已下架 · 已下载 N 章”，不能当作可绕过下架的全文接口。详见 [docs/SHELF_AND_PERFORMANCE_AUDIT.md](docs/SHELF_AND_PERFORMANCE_AUDIT.md)。

### 6. 整本下载

```powershell
# 下载一本整书（输出：书名__book_id.txt，UTF-8、无 BOM）
python fanqie_cli.py download 7297316760233970688 --out downloads

# 只取前 2 章；--start/--end 是 1 起的章节序号（含两端）
python fanqie_cli.py download 7297316760233970688 --out downloads --start 1 --end 2

# 支持书页 URL / reader URL / 纯书号，可一次传多本
python fanqie_cli.py download "https://fanqienovel.com/page/7297316760233970688" --out downloads

# 先导出榜单，再按导出 JSON 批量下载前 5 本
python fanqie_cli.py rank --source app --rank pub_classics --limit 30 --out pub.json
python fanqie_cli.py download --input-json pub.json --out downloads --limit 5

# 榜单/分类/推荐抓取时顺手下载前 N 本
python fanqie_cli.py rank --source app --rank app_peak --limit 10 `
    --download downloads --max-download 3
```

下载说明：

- 默认覆盖范围为整本；`--start/--end` 可按章节区间裁剪。
- 文件名规则 `<书名>__<book_id>.txt`，避免同名冲突；默认不覆盖已有文件，用 `--overwrite` 才替换；`download --out` 未传时使用 `FANQIE_DOWNLOAD_DIR`（相对 cwd）或 cwd 下 `downloads/`。
- 正文为分段纯文本，段落默认前缀两个全角空格；`--no-indent` 关闭。
- 每批（15 章）之间默认间隔 `--delay 0.4` 秒；失败或缺失章节会在结尾报告。
- 匿名下载刚启动时需先注册设备；若网络偶发 TLS EOF，工具会重试。

## 输出格式

所有列表命令支持：

```powershell
# 屏幕表格（默认）
python fanqie_cli.py rank --source app --rank app_peak --limit 5

# JSON
python fanqie_cli.py rank --source app --rank app_peak --limit 5 --format json

# CSV
python fanqie_cli.py rank --source app --rank app_peak --limit 5 --out rank.csv

# 不指定 --format 时，--out 的 .json/.csv 扩展名会自动决定格式
python fanqie_cli.py category-books --category 玄幻 --gender male --limit 20 --out xuanhuan.json
```

JSON 统一把书整理成这些字段：

`book_id`、`title`、`author`、`category`、`abstract`、`status`、`creation_status`、`word_count`、`word_count_text`、`score`、`read_count`、`read_count_text`、`tags`、`cover`；榜单结果另带 `rank`。

## 文件

- `fanqie_cli.py`：命令行入口
- `web_server.py`：本地 Web 服务与下载任务队列
- `web/index.html`、`web/style.css`、`web/app.js`、`web/favicon.svg`：单页前端
- `fanqie_api.py`：接口客户端（榜单、分类、推荐、详情、搜索、下载封装）
- `fanqie_paths.py`：MCP/CLI/Web 共用的书架/TXT 目录解析（显式 > 环境 > 默认）
- `bookshelf_store.py`：本地书架存储（`shelf.json` + `snapshots/`）
- `fanqie_mcp.py`：纯标准库 MCP stdio 服务（**15 个工具 / v0.5.1**，供 DSH/其他 MCP 客户端）
- `skill/fanqie-novel/`：**标准版唯一 Skill 源**（只有 `SKILL.md`，纯 MCP 指南，无脚本）
- `skill/fanqie-novel-api/`：**兼容版 CLI Skill 源**（`SKILL.md` + `scripts/fanqie.py` 包装；生成副本由构建同步）
- `dsh-bundle/fanqie-mcp/`：DSH 配置型 MCP bundle（`cordis.patch.yml`、locale、docs、icon、许可；v0.5.1）
- `packaging/standard/`、`packaging/compat/`：两个发布包的 README 与通用 `.mcp.json` 源
- `tools/build_agent_packages.py`：P0 可复现构建器 + 只读校验器（`--check`）
- `dist/`：最终 `fanqie-agent.zip`、`fanqie-cli-skill.zip`、独立清单、`SHA256SUMS.txt`
- `docs/AGENT_DELIVERY_REPORT.md`：P0 改造报告与 A01–A16 逐项证据；`docs/FANQIE_AGENT_DELIVERY_SPEC.md` 为规格
- `tests/test_agent_delivery.py`：P0 交付测试（A01–A16 自动化部分；真实宿主/浏览器证据见报告）
- `tests/fixtures/mcp_baseline_0.2.0.json`：改造前 0.2.0 的 12 工具契约基线
- `MCP_AND_SKILL.md`：MCP/Skill 的安装、工具/命令速查、实测与更新方法
- `official_api.py`：已验证的官方正文链 + X-Argus/X-Ladon 签名实现（原样复用）
- `pua_tables.json`：Web 榜单/书库的 PUA 字符映射表（来自公开参考项目 fanqie.koplugin，GPLv3）
- `API_REFERENCE.md`：接口路径、参数、响应结构、字段与限制的完整说明
- `AUDIT_REPORT.md`：本轮源码全面审计报告（路由盘点、算法枚举、扩展榜、分页/分类机制、接入边界）
- `research/`：APK 静态扫描脚本（`axml.py`、`dex_inspect.py`）与审计证据（分析用，运行工具不需要）
- `THIRD_PARTY_NOTICES.md` / `licenses/GPL-3.0.txt`：第三方参考与 GPLv3 许可
- `tests/test_offline.py`：离线单元测试
- `tests/live_smoke.py`：真实接口冒烟测试（可选 `FANQIE_LIVE_DOWNLOAD=1` 测一章下载）
- `tests/web_smoke.py`：自动启临时 Web 服务，测试全部 Web API 与下载后取回 TXT
- `tests/test_mcp.py`：MCP stdio 协议自检（初始化、tools/list、错误路径、联网榜单/搜索翻页）
- `research/probe_mcp_tools.py`：历史探测脚本（写于 11 工具时期；当前为 15 个工具，以 `tests/test_mcp.py` 与交付报告为准）

## 自检

```powershell
python -X utf8 tests\test_offline.py
python -X utf8 tests\live_smoke.py
python -X utf8 tests\web_smoke.py
python -X utf8 tests\test_mcp.py
python -X utf8 tests\test_agent_delivery.py      # P0 交付专用（含联网 A07–A10）

# 发布前强制门禁：两份 ZIP/清单/校验值/同步副本与源文件一致，且无缓存或伪造文件
python -X utf8 tools\build_agent_packages.py --check
```

本轮 P0 **A01–A16 全部自测通过**（自动化日志、真实 DSH/第三方宿主调用、浏览器截图与已知边界索引见 [docs/AGENT_DELIVERY_REPORT.md](docs/AGENT_DELIVERY_REPORT.md)；这些 P0/1.0.4 记录保留为历史，已由 FQ-AGENT-002 取代）。P1/P2 已实施：标准版现在提供连续分页、查询快照 JSON/CSV 导出、后台单书任务、批量详情与字段投影。现行 **1.2.1 / MCP 0.5.1** 的 324 项隔离回归、原探针、两次重建、联网小样本与真实宿主补验见 [1.2.1 返工报告](docs/AGENT_P1_P2_REWORK_1.2.1.md)（1.2.0 历史交付报告保留但已被取代）。1.2.0 曾因隔离环境未登录导致真实第三方 Codex CLI 自然语言验收受阻；1.2.1 在默认 `CODEX_HOME` 可用登录态下重测（不复制凭据、不改全局配置），五场景与 DSH 新会话/连接器、安装副本的实况及任何受阻项均以返工报告 §8 为准，不把 P0 历史轨迹当作 1.2.1 证据。

## 已知限制

1. **App 榜单分页因榜而异**：推荐榜/完本榜/出版物推荐榜等可翻数百至上千本；追更/巅峰等只有首屏；人气榜/分类子榜后页可能部分重复。`has_more` 在第二页后会变成 false 但仍有更多可翻，因此工具按 `next_offset`+去重判断，不做“全榜都能无限翻”的承诺；极端边界以实测为准。
2. **主分类过滤并非所有榜都生效**：阅读/推荐/完本/口碑/高分/黑马/人气/热评等实测生效，追更/巅峰等可能忽略；分类子榜可能只有 30–100 本。主分类 ID 与名称来自 `cell_url` 的 `category_ids/category_names`。
3. **未知 `algo_type` 不报错而静默回退到其他榜**：`app_rank_books` 会比对响应 `cell_view.cell_name` 与期望榜名（扩展榜用 `expected_cell_name`），不一致直接报错，避免拿错数据。
4. **扩展榜、书籍详情、搜索只在 App 匿名接口实测**：`/reading/bookapi/detail/v1/` 返回 217+ 字段；搜索一次约 10 本，tab 过滤逻辑与 App 页面一致，但登录态搜索/推荐未覆盖。
5. **新分类页（715）的 `query_gender` 语义**：新分类页主要由 `category_type` 决定内容（男生=7、女生=8 等）；`query_gender` 在部分分类上对结果影响很小，工具按链接参数照传，未声称其可代替 `category_type`。
6. **推荐流是匿名/动态推荐**：首页和 tab 的书籍会随设备 IID、时间、活动变化，不宜当作固定全集。
7. **Web 接口的 PUA 混淆**：书库/榜单的标题、作者、简介会带私用区字符，已用两套独立映射表还原；未来站点换字体时映射需要重建。
8. **签名常量/服务端风控可能变化**：`official_api.py` 的签名常量与设备注册字段随 App 版本可能更新；若某天所有请求返回空响应或校验失败，需要重新核对签名与版本常量。
9. **匿名书评已接入，但登录态/互动写入未接入**：本轮已匿名读取书评列表、点评人数、书评条数（`book_comments`/`comments`/Web），因此不再把“评论/书评”整体列为未接入；仍**未接入**的是需要登录态的发表/点赞/回复书评、段评、书架增删、阅读进度、个人推荐、礼物赠送、作者后台等。`comment_count`/`total` 是书评条数、未按用户去重；`score_count` 才是点评人数。`latest` 排序不返回统计；`TimeAsc` 服务端拒绝；具体书评只取匿名公开内容，不抓取或分发小说正文。
10. **Web 界面与字段边界**：书籍详情弹窗现已异步展示创建/最近更新时间、点评人数、书评条数与书评列表（可切换排序/加载更多）；`raw`（217+ 字段原文）与 `multi-detail` 仍未全部图形化。累计阅读/书架收藏/听书人数等扩展字段来自 `read_count_all/all_bookshelf_count/listen_count`，仅按原始字段名映射展示，未逐项与 App UI 文案对照；`first_online_time` 原始值是渠道映射，界面只显示其最早值。书评 `score` 原样保留（样本多为 10），不代表 10 分制评分分布。
11. **查询快照不是持久化清单**：仅当前 stdio 进程有效，10 分钟过期，最多 8 份，每份最多 1000 行且紧凑 UTF-8 JSON 不超过 4 MiB；超限不截断、不写文件。正常空结果可导出空数组或仅表头；部分结果默认拒绝导出，须显式 `allow_partial=true`。
12. **后台任务不跨进程继续执行**：每个任务目录只允许一个活跃调度者，1 个运行中、最多 5 个等待；宿主关闭后未结束任务可能记为 `interrupted`，不会自动续跑。任务状态目录由 `FANQIE_JOB_DIR` 决定，TXT 目录仍由 `output_dir`/`FANQIE_DOWNLOAD_DIR` 决定。
13. **宿主验收边界**：1.2.1 正式包可直连 stdio 并列出 15 个工具；真实 Codex CLI 与 DSH 新会话/连接器/安装副本的补验结果见 [1.2.1 返工报告](docs/AGENT_P1_P2_REWORK_1.2.1.md) §8（受阻项如实记录、不记通过）。1.2.0 历史“隔离环境未登录受阻”保留为历史；不要把 P0 阶段任何历史记录当作 1.2.1 最终验收。
