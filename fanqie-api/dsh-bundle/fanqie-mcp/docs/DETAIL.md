# 番茄小说 MCP（fanqie-api 0.6.0 / 交付包 1.3.0）

本地标准输入输出（stdio）MCP 连接，入口为项目中的 `fanqie_mcp.py`，不占用 HTTP 端口。0.6.0 新增 `complete_rank`、`author_works`、`book_topics`（共 18 个工具），并把 App 7.4.9.32 完整榜单、搜索筛选/分类书单、作者作品、书荒话题接入产品；旧 65 榜/15 工具契约保留兼容。0.5.2（R02 修复）在原有 12 个工具基础上新增 `export_books`、`download_job` 与 `batch_book_detail`（P1/P2 共 15 个），旧工具参数与返回字段保持兼容；修复 `book_comments` 游标循环边界（循环优先于分页上限，`stalled/partial/resume=null` 且不额外请求确认页）、六个列表来源快照只取实际返回的已裁剪字段（brief 不补回 `word_count/read_count`）、`search(mode="suggest")` 省略/显式 `pages=1` 等价且拒绝多页/导出；并同步同类审计修复：`web_rank` 接受显式 `rank_version=""`、单页导出 `resume` 与 `page_summary.resume` 一致且缺下一状态判 `missing_state`、`app_category_books` 的 `resume` 携带完整过滤参数、`app_rank_pages` 循环/空页/缺状态/无新增/尾页不留无效 `resume`、导出在途被淘汰的快照拒绝写入、任务记录读写遇到 Windows 共享冲突时有限重试且不误报取消/不永久毒化存储；含独立验收 R1/R2 与第二至四轮 A12/A16 返工：离线重试失败保留上次成功 TXT 关联、TXT 同目录临时文件原子提交、仅错误/异常/历史诊断字段处理本地路径（新异常按类型/错误码转译，历史诊断无法可靠判断边界时整条安全降级，业务字段保持原文）、公开结果剥离私有 `_path`、目录提示按实际配置并区分逻辑 `storage_id`。统一的本地目录解析（`FANQIE_BOOKSHELF_DIR`、`FANQIE_DOWNLOAD_DIR`、`FANQIE_EXPORT_DIR`、`FANQIE_JOB_DIR`，显式参数优先）说明见项目 README 与 MCP 文档。

- **1.3.0**　App 7.4.9.32「完整榜单」对齐层：`complete_rank`（小说 11 + 出版 7，新 cell `7098235271900037133`；作者榜返回 `authors`、书荒榜返回 `topics`；巅峰榜支持 `sub_cell=月榜|男生榜|女生榜`，三子榜均有书；服务端一次只填被选子榜，未选子榜 `sub_cells[].count=null` 不是 0 本，男生/女生子榜按单页处理）；旧 65 榜仍在 `app_rank`，两层不混。`search` 增加 `selected_items`（逗号分隔 selector ID）与分类书单 `search_source_id`+`clicked_content=auto`。`author_works` 使用 `author_id=AuthorId 或 2_AuthorId`。`book_topics` 提供书荒榜 14 话题、话题详情 + 10 本热读榜、帖子分页。Web/CLI 同步接入；非小说媒体不进入主产品。
- **1.2.2**　礼物榜按 `page_index` 翻页。单页正常取到书目且还有后页时，`prepare_export=true` 返回可直接导出的快照，`page_summary.resume` 指向下一页。普通榜仍按 `offset` 翻页。可选参数缺失时省略该键，续查时不要传入 `null`。

在 DSH 中查看位置：**插件 → 连接器 → 自定义 MCP 服务器**，应有一行 `fanqie`（由 `@deepseek-ai/dsh-mcp-manager/server` 行 `mcp-server-fanqie` 提供，命令为 `python`，使用相对 `cwd`）。MCP 工具不会出现在“技能”目录中。

## 工具

连接成功后在 DSH 中显示为 `mcp__fanqie__<name>`：

| 工具 | 作用 |
|---|---|
| `catalog` | 先看这里：65 个 App 榜单 key/分组、Tab 映射与翻页提示 |
| `app_rank` | App 榜单（含听书/知识/经典/特色/分类子榜），支持页数、主分类过滤、会话翻页 |
| `web_rank` | Web 男/女频阅读榜/新书榜（按分类） |
| `categories` | Web 分类树、旧 App 标签卡、App 7.1.5+ 新分类页维度与原子 |
| `app_category_books` | App 分类落地页（旧/Web ID 或新分类页 + 过滤 token） |
| `web_category_books` | Web 分类书库 |
| `recommend` | 书城首页、底部 Tab、新书首秀、按书推荐 |
| `search` | 搜索联想 / 书籍搜索；`pages=1..10` 连续分页，多页顶层为 `books`，停止原因在 `page_summary.stop_reason`；`prepare_export=true` 可生成已授权快照（仅 `mode="books"`） |
| `book_detail` | 单书完整归一化详情（含创建/最近更新/末章更新/最早上线/完结时间、累计阅读等）；默认附带点评人数/书评条数（`include_comments=false` 可关闭），支持 P2 字段投影，可与按书推荐组合 |
| `batch_book_detail` | 1–20 个字符串书号批量详情，按首次出现顺序去重，返回逐项 `input_indices`、`ok/partial/failed` 与批量计数；支持字段投影、按需统计和已选字段快照 |
| `book_comments` | **0.2.0 新增**：匿名书评列表（正文/评分/作者/时间/点赞/回复/阅读时长）、点评人数 `score_count`、书评条数 `comment_count`；`sort=smart` 含统计、`latest` 只取最新且统计为 null；支持 `cursor` 与 `pages=1..10`，多页顶层为 `comments`，停止原因在 `page_summary.stop_reason`；不支持 `prepare_export` |
| `local_bookshelf` | 本地持久化书架，`action=list/add/get/remove/save_offline`；`list/get` 只读，`add` 保存完整匿名详情快照（默认 `bookshelf/`），`remove` 删除索引/快照但不删已下载 TXT（提示原位置保留）；`save_offline` 下载整本 TXT 到 `output_dir`/`FANQIE_DOWNLOAD_DIR`/`downloads/` 并关联（协议默认 `overwrite=true`，调用时按用户意图显式传值）。`status`/`attempt` 为本次尝试，`last_success` 独立记录上次已验证 TXT；重试失败不冒充成功、不丢旧文件关联，显式覆盖成功才替换；公开结果不含 `_path`，`storage`/`store` 提示随实际配置并附 `storage_id`；仅本机个人书架，不访问登录态/他人/“小黑屋”下架内容 |
| `download_book` | 通过已验证的官方匿名阅读链保存整本/部分 TXT 到 `output_dir`/`FANQIE_DOWNLOAD_DIR`/`downloads/`（默认 `overwrite=false`） |
| `export_books` | 将 `export_snapshot.snapshot_id` 导出为 JSON/CSV；参数仅 `snapshot_id/format/filename/overwrite/allow_partial`，不联网、不补详情、不去重 |
| `download_job` | 后台单书 TXT 任务：`action=submit/get/list/cancel`，持久化状态、单工作线程、同书同参数去重、重启遗留任务不自动续跑 |
| `complete_rank` | **0.6.0 新增**：App 7.4.9.32 完整榜单新 cell；`mode=catalog` 列出 18 个 key；`mode=rank` 取书籍/作者/话题；旧 65 榜请继续用 `app_rank` |
| `author_works` | **0.6.0 新增**：作者全部作品；`author_id` 接受数字 AuthorId 或 `2_<AuthorId>`；`offset/limit` 分页 |
| `book_topics` | **0.6.0 新增**：书荒 `action=rank`（14 话题）/ `detail`（话题 + 10 本热读榜）/ `posts`（帖子分页，游标 `next_offset+session_id`）；不含用户资料 |

## P1/P2 限制与字段

- `prepare_export=true` 支持 `app_rank`、`web_rank`、`app_category_books`、`web_category_books`、`search(mode="books")`、`recommend(source="book")` 与 `batch_book_detail`，不支持 `book_comments`。
- 快照只在当前 stdio 实例内有效：每份最多 1000 行、紧凑 UTF-8 JSON 最多 4 MiB，最多 8 份、10 分钟过期。正常空结果可导出；部分结果默认拒绝，须显式 `allow_partial=true`；超限不截断、不写文件。
- P2 白名单：默认组 `book_id,title,author,category,status,score,score_count,comment_count`；规模组 `word_count,word_count_text,read_count,read_count_text,read_count_all,all_bookshelf_count,chapter_count`；时间组 `created_at,updated_at,updated_at_source,last_chapter_update_at,first_online_at,finished_at`。
- 默认目录分别为服务入口旁 `bookshelf/`、`downloads/`、`exports/`、`jobs/`；相对环境值按 MCP 进程 cwd 解析。`export_books` 无目录参数，`download_job.output_dir` 只决定 TXT 输出，不改变任务状态目录。
- 验证状态：1.3.0 为开发候选（18 工具；候选记录见 `docs/FANQIE_AGENT_1.3.0_R04_CANDIDATE.md`），正式签收前仍需独立复验。正式包直连 stdio 已验证 0.5.1、15 工具与 `catalog`；1.2.0 曾因隔离环境未登录导致真实第三方 Codex CLI 自然语言场景受阻（历史）。1.2.1 的 Codex 五场景、DSH 新会话/连接器、安装副本实况及任何受阻项以项目 [1.2.1 返工报告](../../../docs/AGENT_P1_P2_REWORK_1.2.1.md) §8 为准；P0 历史记录已由 FQ-AGENT-002 取代。

> 数据口径：`score_count` 是点评人数（如“192万人点评”），`comment_count/total` 是书评条数（未去重用户数），二者不可混用；`latest` 的统计为 `null` 不是 0。书评数据动态变化，报告时注明查询时间与书号。

## 权限与数据

- **读写边界**：`catalog`、榜单/分类/推荐/搜索/详情/书评等网络工具不写入本地业务文件（仅运行期匿名设备缓存）；`download_book` 按 `output_dir` 创建目录并写 TXT，整本下载可能耗时数分钟（`toolCallTimeoutMs` 设为 600000），默认 `overwrite=false`。`local_bookshelf` 的 `list/get` 只读；`add` 写本地书架索引与快照；`remove` 删除索引与快照但**不删除已下载 TXT**（只说原位置保留）；`save_offline` 下载 TXT 到 `output_dir`/`FANQIE_DOWNLOAD_DIR`/`downloads/` 并更新索引（协议默认 `overwrite=true`，按用户意图显式选值）。`export_books` 写 `FANQIE_EXPORT_DIR`/`exports/` 下的单个 JSON/CSV（无显式目录参数），`download_job` 写 `FANQIE_JOB_DIR`/`jobs/` 任务状态（TXT 仍由 `output_dir`/`FANQIE_DOWNLOAD_DIR` 决定）。目录可用 `FANQIE_BOOKSHELF_DIR`/`FANQIE_DOWNLOAD_DIR`/`FANQIE_EXPORT_DIR`/`FANQIE_JOB_DIR` 覆盖，`output_dir` 相对值以服务器目录为基准、相对环境变量值按进程 cwd 解析；显式参数优先。不设置共享变量时不承诺不同入口/cwd 自动共享；`storage`/`store` 仅为按配置计算的隐私友好显示名，稳定逻辑标识为 `storage_id`，自定义目录时不要用默认路径描述实际文件。它不会访问登录态/他人书架，也不提供“小黑屋”下架书获取（详见项目 `docs/SHELF_AND_PERFORMANCE_AUDIT.md`）。
- 全部使用相对路径：`command: python`（需在 PATH 中），脚本 `fanqie_mcp.py` 与依赖随本 bundle 一起分发；`cwd` 相对 DSH profile 指向安装后的 `node_modules/@local/fanqie-mcp`。移动项目后通过 `plugin_manager` 重新安装/链接 bundle 即可，不需要改路径常量。通用 harness 可使用项目根 `.mcp.json` 的相对配置。
- 仅访问匿名接口，不包含登录态账号能力；数据是动态的。请仅用于个人学习、研究与备份，遵守平台条款与版权要求。
- 服务指令很短；工具 schema 完整说明在调用时可见。Agent 标准版只装纯 MCP 指南 Skill `fanqie-novel`（`skills/fanqie-novel/SKILL.md`）；自包含 CLI 兼容 Skill 是 `fanqie-novel-api`。同一宿主只启用一个番茄 Skill，已连接 MCP 时不要用兼容 CLI Skill。开发版的命令行与 Web 能力见项目 `README.md`。
