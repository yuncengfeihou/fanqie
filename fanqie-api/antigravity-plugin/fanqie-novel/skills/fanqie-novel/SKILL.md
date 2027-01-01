---
name: fanqie-novel
description: >-
  仅在会话已连接 fanqie MCP 服务时使用的番茄小说数据指南：按真实分页取排行榜、搜索、分类、推荐、
  详情与书评，区分评分/点评人数/书评条数，管理本地书架，按明确意图投影/批量比较详情、导出 JSON/CSV 或后台保存 TXT。
  未连接 fanqie MCP 时只提示启用服务，不使用 CLI、脚本或网页抓取替代。
whenToUse: >-
  用户要查番茄小说榜单、按分类找书、搜索、推荐、作品详情、点评人数或书评，或要把书加入本地书架/导出查询结果/后台保存 TXT，
  且当前会话的工具里有归属于 fanqie 的 MCP 工具。若没有 fanqie 工具，也要用本指南判断缺什么服务并停止业务执行。
disable-model-invocation: false
---

# 番茄小说 MCP 使用指南

> 适用：fanqie MCP **0.6.0** / 标准版交付包 **1.3.0**（开发候选；正式签收状态见交接单）。本候选以 **7.5.1.32** 为当前基线。

业务只通过**已连接的 fanqie MCP 服务**完成。本指南不附带脚本、命令行入口或备用数据抓取方式。

## 1. 先确认工具归属

- 宿主可能把工具显示为 `mcp__fanqie__catalog`、带别名/前缀的名称，或裸名 `catalog`。按**服务归属 + 工具名**匹配 fanqie；不要仅因另一个服务也有 `search` 就调用它。
- 找不到归属于 fanqie 的工具，或服务被停用/未连接：告诉用户需要连接并启用 **fanqie MCP stdio 服务**（按包内 README 的 `.mcp.json` 配置，入口为 `mcp/fanqie_mcp.py`），然后停止本次业务。不要改走 CLI、执行包内脚本、读取本地缓存/书架文件或抓取网页来冒充 MCP 结果。
- 连接刚建立、服务版本变化、或某个目录 key 突然无效时，可调用 `catalog` 重新确认。**key 已知且无歧义时直接调用业务工具，不必每次先查目录**；同一连接内可复用目录结果。
- 只调用 fanqie 自己的业务工具。0.6.0 共 20 个：`catalog`、`app_rank`、`web_rank`、`categories`、`app_category_books`、`web_category_books`、`recommend`、`search`、`book_detail`、`batch_book_detail`、`book_comments`、`local_bookshelf`、`download_book`、`export_books`、`download_job`、`complete_rank`、`author_works`、`book_topics`、`community_square`、`book_circle`。

## 2. 榜单与目录

- key 不确定、名称有歧义（例如多个分组都有“推荐榜”）或首次探索：先 `catalog`，按返回的 `key`/分组确认；确定后直接传 `rank`。
- 普通 App 榜连续取页保持 `limit=30`：首屏返回的 `pagination.next_offset` 与 `pagination.session_id` 原样传给下一页的 `offset`、`session_id`；也可以一次调用传 `pages=1..10` 让工具内部组合。礼物榜按 `page_index` 翻页。
- `limit<30` 只会截断已按 30 本切好的服务端页，不能靠下一页补齐；报告实际取到的数量时不要说成完整榜。
- 每页核对返回身份（榜名/key、分组、实际条数）、续页状态（`pagination.next_offset/session_id` 或 `has_more`）和按 `book_id` 的去重结果。出现重复/停滞连续发生或达到自定页数上限就停止，并如实说明停止原因与覆盖范围。
- `detail="brief"` 是默认精简结构；确实需要归一化全字段时才传 `detail="full"`，不要把原始字段默认全量输出。
- `recommend` 的 `source` 取 `home`、`tab`、`plan`、`book`：`home` 是首页模块，`tab` 需要 `tab_type`，`plan` 是新书首秀，`book` 需要 `book_id` 并可用返回的 `next_offset` 续页。

## 2.1 App 7.5.1.32 小说 11 榜 / 作者作品 / 旧书荒（0.6.0 候选）

- **唯一小说榜基线**：`complete_rank` 是 App **7.5.1.32**「完整榜单」新 cell（`7098235271900037133`）的对齐层；**小说 11 项是当前唯一权威小说榜**。`app_rank` 仍是旧 65 榜（另一套 cell/算法，作为扩展/历史研究层），`web_rank` 是 Web 扩展层；不要用旧 key 冒充新完整榜，也不要把新榜的 `complete_*` key 传给 `app_rank`。`complete_rank(mode="catalog")` 列出 18 个 key：小说 11（推荐/完本/新书/书友/追更/黑马/巅峰/书荒/礼物/阅读/作者）+ 出版 7（热门/热搜/影视原著/典藏/知识/名家/飙升）；出版 7 项仅保留为兼容/扩展，不作为网络小说基线。
- `complete_rank(mode="rank", rank=...)`：书籍榜 `books`；**作者榜返回 `authors`、书荒榜返回 `topics`，不是 `books`**。巅峰榜是嵌套子榜：默认 `月榜`，传 `sub_cell="男生榜"` 或 `"女生榜"` 可切换（三子榜均有书，约 30 本；单次响应只填充被选子榜，未选子榜的 `sub_cells[].count` 为 `null`，不要当成 0 本）。男生/女生子榜为单页，`has_more=false` 时不要继续 offset。书籍榜无损翻页保持 `limit=30`；作者榜 50 位/书荒榜 14 个话题一次返回，不受默认 limit 截断。`prepare_export` 只对书籍榜有效。
- **作者作品**：`author_works(author_id=...)`；`author_id` 可用作者榜的 AuthorId 或 `2_<AuthorId>`，接口内部会补 `2_`；裸数字直接拼 `user_id` 会得到 total=0。`offset/limit` 翻页，报告 `total` 与 `has_more`。
- **旧书荒**：`book_topics(action="rank")` 为 14 个话题（不是书籍名次榜）；`action="detail"` 取话题正文 + 10 本热读榜；`action="posts"` 取帖子，按 `next_offset + session_id` 续页，`comment_count` 与话题的 `comment_count` 口径不同，不可混用。7.5.1.32 的新「广场」四 tab 请用 `community_square`；旧 `book_topics` 保留为历史/兼容入口，不要把两者说成同一个接口。
- 非小说媒体（短剧/漫剧/听书/短篇/漫画）不进入网络小说主产品；完整榜单目录里的这些 Tab 不要当作小说榜调用。7.5.1.32 新分类页会返回 6 个频道 tab（男生/女生/听书/出版/短剧/漫画），其中只有男生/女生是网络小说主范围；其余 tab 为结构保留/扩展，不要当作小说榜单。

## 2.2 广场四 tab 与书圈（7.5.1.32）

- **广场**：`community_square(tab="综合"|"书荒"|"讨论"|"创作", offset=0, limit=20)`；服务端走 `bookmall/tab?from=community_square`，`tab_type` 40–43。返回 `posts/topics/book_groups/modules/tabs`，其中话题、帖子、书单都是广场编排模块；用返回的 `has_more/next_offset`（或 `page_summary.resume`）续页，不要自行拼参数。广场不是书圈。
- **书圈广场**：`book_circle(action="square", tab="全部圈子"|"最近浏览"|"我订阅的")`；`tab` 对应 `tab_type` 1/3/2。返回 `cells[].categories[]`；多数分类只给 `has_more=true`，用 `action="square_cell", tab_type=..., cell_id=..., cell_name=..., offset=..., limit=20` 加载圈子列表，续页用返回的 `next_offset`。
- **单本书书圈**：`book_circle(action="desc", book_id=...)` 用书号找书圈；`action="detail", forum_id=...` 取书圈详情、关联书籍、作者与其它相关书圈；`action="feed"` 取帖子流，必须给 `book_id` 或 `forum_id`。
- **帖子流**：`book_circle(action="feed", book_id=..., tab="recommend"|"creation"|"author", sort="common"|"hot"|"new", offset=0, limit=10)`。实际请求是 `bookmall/cell/change?from=forum_double_col`（`cell_id=7011478717935386631`）；`tab_type` 推荐=54、创作=50、作者下场=51；推荐下 综合/最热/最新 映射 `selected_items=recommend_common/recommend_hot/recommend_create_time`，**没有独立 sort 字段**。`has_more` 为 false 或 `next_offset` 缺失时停止。匿名状态下「最近浏览」「我订阅的」可能为空，这是不绕登录的正常结果。
- 书圈与广场内容含 UGC；只按用户任务最小引用标题/短片段，不批量复述正文、图片或用户资料，遵守版权与隐私。

## 3. 搜索、分类与推荐

- 搜索保持同一个查询词与 `tab_type`。可传 `pages=1..10` 做站内连续分页；多页返回顶层 `books`、`count`、身份/续页字段与 `page_summary`，停止原因在 `page_summary.stop_reason`，续查参数在 `page_summary.resume`。`resume` 非空时，把它包含的 `offset/search_id/passback` 及原查询参数原样用于下一次调用；为空表示终止或不可安全续查。`resume` 只在安全可续时非空：循环/原地停滞（`stalled`）、尾页（`exhausted`）、空页/无新增或缺少下一续页状态时均为 `null`（`partial` 如实标示），此时不要自行拼下一页参数重试。`pages=1` 保持旧单页结构。`mode="suggest"` 仅支持单页：省略 `pages` 与显式 `pages=1` 等价，`pages>1`、`pages=0/11`、非整数/布尔/null 以及 `prepare_export=true` 都会被拒绝且不发上游请求；只返回联想词。长书号按字符串传递，避免精度丢失。
- **搜索筛选**：`search(mode="books", selected_items="id1,id2")`，ID 来自搜索响应 `selector_rows`（更新状态/字数篇幅/排序）；逗号分隔，翻页时保持同一组筛选；不要传 JSON 或分号格式。
- **分类榜（分类标签书单）**：没有独立名次榜路由。先 `search(mode="suggest", query=...)`，从 `category_suggestions[]` 取 `search_source_id`；再 `search(mode="books", query=分类名, search_source_id=..., clicked_content="auto")`。结果是算法排序的标签书单，不保证固定名次；不要伪造 `search/rank_list`。
- Web、旧 App、新 App 是三套分类 ID：调用前先确认来自哪个 `categories(source=...)` 结果，不能互相硬套。
- 新 App 分类流程：`categories(source="app_new", tab=<Tab>, dimension=<维度>)` 取原子；默认是 **7.5.1.32 新分类页**（6 个频道 tab、4 个维度：热门标签/主题/角色/情节）。把同一原子的 `category_id`、`genre_type`、`gender`、`selected_items`、`selected_item_from_front_page` 交给 `app_category_books(new_page=true, category=..., ...)`；**7.5.1.32 响应可能不下发 `category_type`**，此时省略即可，不要自行猜值；旧 7.1.5+ 原子才带 `category_type`。需要旧 8 tab/9 维配置时显式 `categories(..., legacy=true)`。先看维度摘要，只有需要原子时才请求该维度，避免返回体积膨胀。

## 4. 详情、书评与指标口径

- `book_detail` 默认已带 `score_count/score_text/comment_count`（一次匿名书评统计请求）；只为查看统计时不用再调 `book_comments`。只有需要具体书评、排序或续页时才调 `book_comments`；只要详情时可传 `include_comments=false` 少一次请求。
- `book_comments` 默认 `sort="smart"` 返回统计与热门样本；要最新书评传 `sort="latest"`。可传 `pages=1..10` 连续分页，多页返回顶层 `comments`、`count`、身份/统计/续页字段与 `page_summary`，停止原因在 `page_summary.stop_reason`，续查原样带 `resume.cursor` 与 `sort/count/book_id`。`pages=1` 保持旧结构。`latest` 上游不返回统计，`score_count/comment_count` 是 `null`，不是 0；报告时不要填零或拿另一页补值。
- 指标不可混用：`score` 是作品评分（10 分制）；`score_count` 是**点评人数**；`comment_count`（书评响应中也可能叫 `total`）是**书评条数**，不是去重人数；`read_count_text`（在读）、`read_count_all`（累计阅读）、`all_bookshelf_count`（收藏）各自单列。没有下发的值保持缺失并说明。
- 报告动态数据时记录：查询日期/时间与时区、书号或榜单 key、来源工具与参数、采样页数、去重前后数量、缺失值和局限；不要用旧页或旧会话的目录/统计冒充本次结果，不要硬编码会变的书名、名次或人数。
- 跨榜比较时先各榜按 `book_id` 去重，求交集保留每本书在两边各自的名次；报告两边实际取到的数量与覆盖边界。只引用必要的短书评片段，不批量复述正文。

## 5. 书架、下载与写入副作用

- **只分析、不落盘**：用户只要求查询/分析/对比时，不调用任何写入动作，不加入书架、不下载 TXT。
- 本地书架与平台账号书架无关。`local_bookshelf` 支持：
  - `list/get`：只读本机索引/元数据快照；
  - `add`：匿名取详情并写本地元数据快照；
  - `save_offline`：**必须先有书架条目**，下载 TXT 到本地并关联到该书架条目；可传 `output_dir`；
  - `remove`：移出书架，删除索引与元数据快照，但**保留已经下载的 TXT**。
- `download_book` 只下载独立 TXT，不自动加入书架；`add` 只保存元数据快照也不会下载正文。用户明确要保存时先说明这三种状态。
- **两个保存入口都显式传 `overwrite:false`**：`download_book(... overwrite=false)` 与 `local_bookshelf(action="save_offline", overwrite=false)`；只有用户明确允许替换时才传 `true`（服务协议默认值不代替你的明确选择）。遇到同名文件先报告返回的文件名与错误，不要把本地绝对路径当作公开结果，也不要偷偷覆盖。`overwrite:false` 同名冲突或上游异常使本次尝试 `status=failed` 时，如实说本次重存失败；若返回的 `offline.last_success` 仍存在，说明上次成功保存的 TXT 关联仍保留、原文件未被改写且仍可从 Web 书架下载，不能声称已重新保存或文件丢失；只有显式允许覆盖并成功后 `status` 才回到 `ready`。
- 目录可由共享配置 `FANQIE_BOOKSHELF_DIR` / `FANQIE_DOWNLOAD_DIR` / `FANQIE_EXPORT_DIR` / `FANQIE_JOB_DIR` 或工具参数决定；未设置时分别默认服务入口旁 `bookshelf/`、`downloads/`、`exports/`、`jobs/`，相对环境值按 MCP 进程 cwd 解析。`export_books` 没有目录参数；`download_job.output_dir` 只决定 TXT 输出，不改变任务状态目录。不要猜测或改写用户目录，使用返回的 `storage`/`storage_id`（按实际配置的显示名与逻辑标识），不要假定文件总在默认 `bookshelf/`/`downloads/`。`remove` 只清索引/快照，TXT 保留在原位置；工具返回的条目不包含私有 `_path`。成功后报告返回的路径/大小/缺失章节，失败就如实报告，不把失败写成已完成。仅用于个人学习、备份，遵守版权，不批量传播正文。
- TXT 采用同目录唯一临时文件原子提交：写入中断、磁盘空间不足或提交失败时旧成功文件完整保留，临时片段会被清理。仅错误、异常与历史诊断字段处理本地路径：新系统异常按类型/错误码转译为安全原因与重试提示，不拼接系统路径文本；历史诊断若无法可靠判断路径边界，则整条降级为安全提示，避免目录名中的逗号、引号、分号等留下残片。书名、分类、简介、标签等业务数据保持原文。需要定位文件时使用成功结果返回的 `download.path`，不要从错误文本推断或索要绝对路径。

## 6. 查询快照、导出与后台下载（P1）

- 用户要求“连续翻页并导出”时，使用支持快照的查询工具并传 `prepare_export=true`：`app_rank`、`web_rank`、`app_category_books`、`web_category_books`、`search(mode="books")`、`recommend(source="book")` 或 `batch_book_detail`；**`book_comments` 不支持 `prepare_export`**。先核对 `page_summary.stop_reason`/`resume`，再读取返回的 `export_snapshot.snapshot_id`，不要传整个查询对象。
- 导出调用 `export_books(snapshot_id=<ID>, format="json"|"csv", filename=<单文件名>, overwrite=false, allow_partial=false)`；没有 `mode/query_snapshot/output_dir/formats/fields/filename_stem` 参数。快照限 **1000 行 / 4 MiB / 8 份 / 10 分钟**，只在当前 stdio 实例有效；超限不截断、不写文件。正常空结果可导出空数组或仅表头；部分结果默认拒绝，显式 `allow_partial=true` 才写已取得数据；导出执行前若该快照已被淘汰/过期会直接报错且不写文件，需重新查询。**快照只记录本次实际返回的行与字段**：`detail` 省略/`brief` 未返回的 `word_count`、`read_count` 等字段在 JSON 导出中为 `null`、CSV 中为空单元格，不会从内部完整对象补回；合法零值（如 0 分、0 字）保留；导出不联网、不重新查询、不补详情。
- 导出前确认目标目录与覆盖意图；目录由 `FANQIE_EXPORT_DIR` 决定，`export_books` 不接收目录参数。默认不覆盖，显式 `overwrite=true` 才替换；返回的是单个文件回执（`filename/format/rows_written/bytes/.../location`），不是 `files` 列表。`download.path` 含绝对路径时只用于本机定位，不要公开传播。快照过期、部分结果未允许或未授权字段会明确报错，不要用旧快照冒充新查询。
- 用户明确要求后台下载单本书时，用 `download_job(action="submit", book_id=..., start_chapter=..., end_chapter=..., overwrite=false)`。**关闭宿主会话会停止后台任务；未结束任务在下次启动同一 `FANQIE_JOB_DIR` 时标记 `interrupted`，不自动续跑。** 提交成功只表示任务已受理；随后用 `get/list` 读取 `status/progress/result/error`。`succeeded/partial` 才是文件已提交，`cancelled/interrupted/failed` 不是成功。取消用 `action="cancel"`，重复取消幂等。正文与绝对路径不进入任务记录。
- `download_job` 的 `book_id` 必须是字符串；章节范围、`indent`、`overwrite` 按 schema 传严格类型。排队或运行中同书同参数会去重，参数冲突会报错，不要反复提交制造重复任务。

## 7. 字段投影与批量详情（P2）

- `book_detail(fields=[...])` 只允许 `book_id/fields/include_comments`；字段按白名单与调用方顺序返回，`book_id` 始终保留。仅选 `score` 不请求书评；选 `score_count/comment_count` 才请求统计，显式 `include_comments=false` 与统计字段冲突时先拒绝。
- 比较多本书时用 `batch_book_detail(book_ids=[...], fields=[...])`，书号必须是字符串数组，1–20 项，按首次出现顺序去重并返回 `input_indices`。每项状态为 `ok/partial/failed`；部分统计失败保留详情并把统计置 null，全批失败仍返回逐项原因。
- 默认字段组为 `book_id,title,author,category,status,score,score_count,comment_count`；规模组为 `word_count,word_count_text,read_count,read_count_text,read_count_all,all_bookshelf_count,chapter_count`；时间组为 `created_at,updated_at,updated_at_source,last_chapter_update_at,first_online_at,finished_at`。`include_comments=false` 会移除默认统计。`prepare_export=true` 只为已选字段生成快照，部分结果导出仍需 `allow_partial=true`，不得恢复未选字段。

## 8. 异常与停止条件

- 区分：**缺工具**（提示连接/启用服务并停止）、**参数错误**（按 `isError` 文本修正 schema 后再试）、**上游失败**（有限重试/换小样本，仍失败则报告）、**空结果**（可能确无数据或筛选过窄，换条件并说明）、**部分结果**（保留成功项，标明失败项与覆盖不全）。
- 每轮翻页设上限并检查重复/停滞；到用户要求的页数、无下一 token、达到上限或连续无新 `book_id`（书评为 `comment_id`）时停止，报告实际页数、条数、去重前后数量与停止原因。
- 不猜接口、不调用其它服务/备用脚本、不用网页抓取替代、不编造统计或正文；工具没有返回的内容就说未取得。

## 9. 两个任务示例

### 示例 A：跨榜去重

任务：“查 7.5.1.32 小说完本榜和阅读榜各前两页，找出重复作品，保留两边的排名，告诉我实际查了多少本。”

1. 若 key 不确定先用 `catalog` 确认 `complete_completed`、`complete_reading`；确认后直接调 `complete_rank(mode="rank", rank=...)`。这两个是 7.5.1.32 小说统一榜，不再按男频/女频拆分；旧 65 榜的男/女频榜只作扩展研究。
2. 每个榜按 `limit=30` 取第一页，再用返回的 `pagination.next_offset` + `pagination.session_id` 取第二页（或用 `pages=2`）；记录每页原始条数、按 `book_id` 去重后的累计条数、每本书在该榜的名次，以及是否还有下一页。
3. 两个榜都取完后按 `book_id` 求交集，列出重复作品在两边的名次与各自实际取到的总数（含去重前后数量、查询时间/时区与两榜 key）。若第二页遇到重复/无下一页，报告真实覆盖与停止原因，不把“请求了两页”写成“拿到两页”。
4. 结束条件：两榜各完成两页或各自到达终止状态。此任务全程只读，不写书架、不下载。

### 示例 B：比较热门与最新书评

任务：“搜索一个题材，翻到第二页挑一本书，查有多少人点评、有多少条书评，再对比热门和最新书评。”

1. 用同一个查询词与 Tab 搜索：第一页取 `next_offset/search_id/passback`，第二页以 `offset=next_offset` 并原样带两个 token；从第二页挑一本（带回 `book_id` 字符串）。若第二页无新增或 token 缺失，如实报告并按需要从第一页另选或停止。
2. 用 `book_comments(book_id, sort="smart", count=10)`（或 `book_detail` 的默认统计）读取 `score_count` 点评人数与 `comment_count`/`total` 书评条数；要对比样本时再取 `book_comments(book_id, sort="smart", count=10)` 与 `book_comments(book_id, sort="latest", count=10)` 各一页。续页时只把上一页的 `next_cursor` 传给 `cursor`。
3. 输出：书名/书号、查询时间与时区、搜索两页的覆盖、点评人数、书评条数、两类书评的样本条数与典型差异、`latest` 统计为 `null`（未下发）的说明、样本非全量的局限。不要把 `score_count` 当书评条数，不要把 `latest` 的 `null` 当 0。
4. 结束条件：搜索到第二页并选定一本书、两类书评各取一页样本（用户要求更多时才按游标续页）。只分析不写任何本地文件。
