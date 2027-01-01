# 番茄小说 App / Web 接口逆向记录

**2027-01-01 7.5.1.32 增补（当前基线）**：目标 `fanqie_ver_7.5.1.32.apk`（`com.dragon.read`，`versionName=7.5.1.32`，`versionCode=75132`，SHA-256 `716e932226fe2c8c70464a9b78512f42fe850013e3ee202f015e5a1d8687794e`）。本轮只做只读逆向/抓包/匿名核对，新增记录在 [research/audit/apk_75132_20270101/REPORT.md](research/audit/apk_75132_20270101/REPORT.md)。要点：

- **小说 11 榜为唯一权威小说榜**：仍走 `bookmall/cell/change/v1/`、cell `7098235271900037133`；小说 11 项为推荐/完本/新书/书友/追更/黑马/巅峰/书荒/礼物/阅读/作者。旧 65 榜与 Web 榜保留为扩展/历史层。
- **新分类页默认**：`GET /reading/bookapi/new_category/front/v/`，7.5.1.32 真机请求参数为 `category_new_page_715=0`、`new_category_tab=-1`、`category_tab_v2=0`、`last_choose_tab_v2=0`、`source=''`、`distinct_style=1`；返回 6 个频道 tab（男生/女生/听书/出版/短剧/漫画）和男生 4 个维度（热门标签/主题/角色/情节）。旧 7.1.5+ 8 tab/9 维需显式 `category_new_page_715=1`。7.5.1.32 的 `tab_list` 可能不下发 `new_category_type`，原子调用落地页时可省略 `category_type`，使用 `category_id`/`genre_type`/`gender`/`selected_items`。
- **广场四 tab**：`GET /reading/bookapi/bookmall/tab/...`（`from=community_square`，`tab_type` 40–43，标题综合/书荒/讨论/创作），返回帖子/话题/书单/模块；不是书圈 `forum/square`。
- **书圈**：`forum/desc`、`forum/detail`、`forum/square`、`forum/square_cell`；单本书帖子流实际走 `GET /reading/bookapi/bookmall/cell/change/v:version/`（`from=forum_double_col`，cell `7011478717935386631`，`tab_type` 推荐=54/创作=50/作者下场=51；推荐下 综合/最热/最新 用 `selected_items=recommend_common/recommend_hot/recommend_create_time`，请求没有独立 `sort` 字段）。
- **Web/MCP/CLI**：新增 `community_square`、`book_circle` MCP 工具与 `/api/square`、`/api/forum` Web API；`categories` 默认 7.5.1.32 新分类页；旧入口与参数保留。下方 7.4.9.32 及更早的逆向章节为历史证据，7.5.1.32 增补优先。

**2026-12-24 深度逆向目标 APK**：`novelapp_43536163a_v1327_74932_74932_8f2b_1797335994.apk`（SHA-256 `9d201cb3315a529069b9b04572567bc9467b3789b7587c1c4458e6b6e6db57a5`）

- 包名：`com.dragon.read`
- `versionName`：`7.4.9.32`
- `versionCode`：`74932`
- 应用：番茄小说（`assets/custom_build.properties` 中 `flavor=fanqie`）
- 本轮实测日期：2026-12-23/24（历史 7.4.7.3x 证据保留在下文各节）
- 分析方式：APK 静态字符串/DEX 模型定位 + 对真实网关联网核对；没有修改 APK。
- 新增能力：匿名书评/点评人数/书评条数、作品创建/最近更新/末章更新/完结时间；详见 [docs/APK_74932_REVERSE_AUDIT.md](docs/APK_74932_REVERSE_AUDIT.md)。
- Agent 接入：纯标准库 MCP stdio 服务 `fanqie_mcp.py`（**当前候选 1.3.0 / MCP 0.6.0，共 20 个工具**；1.3.0 签收时 18 个，7.5.1.32 候选新增 `community_square`、`book_circle`）与 Agent 交付包：标准版 `fanqie-agent.zip` 只带 MCP + 纯指南 Skill `fanqie-novel`；兼容版 `fanqie-cli-skill.zip` 带自包含 CLI Skill `fanqie-novel-api`（仅无 MCP/明确 CLI 时用）。安装、工具表与验证见 [MCP_AND_SKILL.md](MCP_AND_SKILL.md)、[P1/P2 规格](docs/FANQIE_AGENT_P1_P2_SPEC.md)、[1.2.2 验收记录](docs/FANQIE_AGENT_P1_P2_ACCEPTANCE_1.2.2_R03.md) 与 [P1/P2 交付报告](docs/AGENT_P1_P2_DELIVERY_REPORT.md)（1.2.0 历史）；[P0 交付报告](docs/AGENT_DELIVERY_REPORT.md) 为历史记录，已由 FQ-AGENT-002 取代。
- **2026-12-24 续作增补**：阅读/书城 API 主机切到新 APK 使用的 `api5-normal-sinfonlinea.fqnovel.com`（下载链 `official_api.HOST` 保持 `sinfonlinec`）；`web_server.Discovery` 新增短 TTL 缓存与 `refresh=1` 绕过；Web 重做为深色工作室 UI 并新增本地书架 API/CLI/MCP。详见 [docs/SHELF_AND_PERFORMANCE_AUDIT.md](docs/SHELF_AND_PERFORMANCE_AUDIT.md)。
- **2026-12-24 第二轮性能/闪烁修复**：新增 `GET /api/book/overview`（详情 + 首屏书评 + 本地书架状态，服务端并行）；`Discovery.cached` 增加同 key 并发的 single-flight；静态资源 ETag/304/gzip + 版本化 `immutable`，JSON 响应 gzip；Web 弹窗一次挂载、只增量更新变化区域（修复打开作品时 `modal-in` 动画重播造成的闪烁）。详见 [docs/SHELF_AND_PERFORMANCE_AUDIT.md](docs/SHELF_AND_PERFORMANCE_AUDIT.md) 第 7 节。

> 所有“实测”结论只对当天线上接口和该 APK 负责。服务端随时可能调整参数或签名常量。

## Agent MCP P1/P2 合同（当前 0.5.2 / 1.2.2 R02 修复，非上游接口）

- **1.2.2**　礼物榜按 `page_index` 翻页。单页正常取到书目且还有后页时，`prepare_export=true` 返回可直接导出的快照，`page_summary.resume` 指向下一页。普通榜仍按 `offset` 翻页。可选参数缺失时省略该键，续查时不要传入 `null`。

- **工具与分页**：`fanqie_mcp.py` 提供 15 个 `mcp__fanqie__*` 工具。`search` 的 `pages=1..10` 多页结果顶层是 `books`，`book_comments` 多页结果顶层是 `comments`；两者均保留 `count` 与身份/统计/续页字段，停止原因在 `page_summary.stop_reason`，续查参数在 `page_summary.resume`。`pages=1` 保持旧结构。
- **停止条件优先级（R01/B04）**：异常/终止状态先于页数上限判断：`exhausted`（`has_more=false`）→ `empty_page` → `no_new_items` → `missing_state` → `stalled`（当前游标停滞或下一游标已访问，含非零初始游标/多节点循环）→ 最后才是 `page_limit`。`book_comments` 0→A→0 且 `pages=2` 与多节点循环在最后一页都会返回 `stalled`、`partial=true`、`resume=null`，保留已取得书评并不额外请求确认页；正常 `page_limit` 的 `resume` 指向未访问状态，`exhausted` 的 `resume=null`。搜索以严格 offset 前进检查 + 已访问状态检查保持同一优先级。
- **可快照查询**：`prepare_export=true` 仅支持 `app_rank`、`web_rank`、`app_category_books`、`web_category_books`、`search(mode="books")`、`recommend(source="book")` 与 `batch_book_detail`；不支持 `book_comments`、联想或其它推荐模式。prepare 只创建同进程内存快照。
- **联想单页（R01/B01）**：`search(mode="suggest")` 省略 `pages`、显式 `pages=1`、显式 `prepare_export=false` 三种形态等价（同结构/同类型/同一次上游请求）；`pages=2..10`、`0/11`、布尔/小数/null/字符串与 `prepare_export=true` 在调用上游前拒绝。
- **同类审计修复（1.2.1）**：单页导出（`web_rank`/`web_category_books`/`app_category_books`/`recommend(source="book")`）顶层 `resume` 与 `page_summary.resume` 一致，尾页/缺下一 offset 为 `null`（缺 offset 时 `missing_state`/`partial=true`）；`web_rank` 接受显式 `rank_version=""`；`app_category_books` 的 `resume` 携带全部过滤参数。真实 `fanqie_api.app_rank_pages` 的停止优先级为 `exhausted`（忽略残留 next_offset）/空页/缺 next_offset/停滞/无新增/`page_limit`，仅可安全续查时 `resume` 非空。导出在途被淘汰的快照拒绝写入（`unknown_snapshot`）。后台任务记录读写对 Windows 共享冲突做有限重试；进度持久化失败不触发取消、不永久 poison 存储；只读第二实例并发轮询不误报任务不存在。
- **快照字段一致性（R01/B06、B07）**：六个列表来源的快照只基于响应中实际返回的 `books`（已按 `detail` 裁剪并完成去重）建立；省略/`brief` 未返回的 `word_count`、`read_count` 等字段在 JSON 导出中为 `null`、CSV 为空单元格，绝不从内部完整对象补回；`full` 导出其已返回字段；合法零值保留，固定列序、书号原样、返回顺序与重复情况保持；导出不联网、不补详情。`batch_book_detail` 保持已选字段投影与快照行为。
- **导出参数**：`export_books(snapshot_id, format="json"|"csv", filename, overwrite=false, allow_partial=false)`。没有 `mode/query_snapshot/output_dir/formats/fields/filename_stem` 参数；导出不联网、不补详情、不去重，返回单个文件回执而非文件列表。
- **快照限制**：每份最多 **1000 行 / 4 MiB**，实例内最多 **8 份**，**10 分钟**过期；超限不截断、不写文件。正常空结果可导出空数组或仅表头；部分结果默认拒绝，须显式 `allow_partial=true`。
- **P2 字段白名单**：默认组 `book_id,title,author,category,status,score,score_count,comment_count`；规模组 `word_count,word_count_text,read_count,read_count_text,read_count_all,all_bookshelf_count,chapter_count`；时间组 `created_at,updated_at,updated_at_source,last_chapter_update_at,first_online_at,finished_at`。`book_id` 始终保留，未选字段不补回。
- **MCP 本地目录**：`FANQIE_BOOKSHELF_DIR`、`FANQIE_DOWNLOAD_DIR`、`FANQIE_EXPORT_DIR`、`FANQIE_JOB_DIR`；未设置时分别默认服务入口旁 `bookshelf/`、`downloads/`、`exports/`、`jobs/`。相对环境值按 MCP 进程 cwd 解析；`export_books` 无目录参数，`download_job.output_dir` 只决定 TXT 输出，不改变任务状态目录。
- **宿主验证状态（2026-12-25 1.2.1）**：正式包直连 stdio 已验证 **0.5.1**、15 工具与 `catalog`；1.2.0 曾因隔离环境未登录导致真实 Codex CLI 自然语言场景受阻（历史）。1.2.1 的 Codex 五场景、DSH 新会话/连接器、安装副本实况及受阻项以 [1.2.1 返工报告](docs/AGENT_P1_P2_REWORK_1.2.1.md) §8 为准；P0 宿主记录为历史，已由 FQ-AGENT-002 取代。

## 0. 本地书架 Web API（2026-12-24 新增，非上游接口）

| 方法/路径 | 参数 | 行为 |
|---|---|---|
| `GET /api/bookshelf` | `q` 可选 | 读取实际解析到的本地书架索引，返回 `source/books/count/query` 与 `store`（按配置计算的相对显示名，不回显绝对路径）、`storage_id=local_bookshelf.index`；不访问上游 |
| `GET /api/bookshelf/<book_id>` | `refresh=1` 可选 | 返回本地快照（归一化 book + raw）；`refresh=1` 尝试用匿名详情刷新，失败保留旧快照并返回 `stale/refresh_error` |
| `POST /api/bookshelf` | JSON `{book_id, book?}` | 获取匿名详情并保存完整元数据快照（写索引/snapshots）；若上游暂不可用但页面已带元数据可回退保存；已有快照不会被低质量元数据覆盖 |
| `DELETE /api/bookshelf/<book_id>` | — | 移出书架，清理索引与 `snapshots/<id>.json`；**不删除已下载 TXT**；响应 `note` 为“已下载的离线 TXT 仍保留在原位置。” |
| `POST /api/bookshelf/<book_id>/offline` | JSON `{force?}` | 加入后台队列下载整本 TXT（写 TXT 并更新索引）；返回 `202`+job；已有 `status=ready` 文件且有效时复用；进行中返回 `409`；回调更新本次 `offline.status`/`attempt`，失败不丢 `last_success` |
| `GET /api/bookshelf/<book_id>/file` | — | 取回已保存离线全文（attachment TXT）；只允许本次配置的 TXT 目录（`manager.output_dir`）或书架根内路径；失败重试后仍可下载 `last_success` 的旧文件 |

- 本地文件与状态（当前 1.2.2）：默认书架在服务/项目目录旁的 `bookshelf/`（索引 `shelf.json`、快照 `snapshots/<book_id>.json`），默认 TXT 在 `downloads/`（Web/MCP 在服务脚本旁；CLI 在 cwd）；这些**只是默认**，文档示例不将自定义目录冒充默认。**P0 统一规则**：优先级 显式参数（Web `--bookshelf`/`--downloads`，CLI `--shelf-dir`/`--out`/`--download`，MCP `output_dir`）> 共享环境变量 `FANQIE_BOOKSHELF_DIR`/`FANQIE_DOWNLOAD_DIR` > 各入口旧默认。相对环境值按进程 cwd；MCP 显式相对 `output_dir` 仍相对服务器目录。未设置环境变量不承诺跨入口/跨 cwd 自动共享；同一目录顺序写入可互读，非并发写保证。
- **离线状态模型（R1 返工）**：`offline.status` 与 `offline.attempt` 是本次尝试（`queued`/`saving`/`failed`/`stale`/`ready`）；`offline.last_success` 是上次成功 TXT 的元数据（及仅存于私有索引的 `_path`）。为兼容旧客户端，`file`/`bytes`/`chapters`/`missing`/`chars`/`saved_at` 继续在顶层镜像上次成功信息（旧 `ready` 记录的顶层 `_path` 仍可读并会在刷新时归一化）；公开 API/MCP 条目递归移除所有 `_` 前缀私有键，尤其不出现在 `last_success._path`。首次失败无 `last_success`；已成功后同名冲突（`overwrite=false`）或上游异常重试失败时 `status=failed`、`attempt.status=failed`，不冒充成功，但 `last_success`/原文件关联保留，旧 TXT 字节不变、Web 文件接口继续返回 200；只有显式覆盖写入成功才切回 `ready` 并更新 `last_success`。协议默认 `download_book overwrite=false`、`local_bookshelf(save_offline) overwrite=true` 保持不变。第二至四轮 A12/A16 起，TXT 在同目录唯一临时文件中完成写入/刷新/关闭后原子提交，写入中断、磁盘不足或提交失败会清理临时文件并完整保留旧 TXT；仅公开条目的错误、异常与历史诊断字段（含嵌套 `attempt` 与历史记录）处理本地路径：新系统异常按类型/错误码转译为安全原因与重试提示，历史诊断无法可靠判断边界时整条降级为安全提示，书名、分类、简介、标签等业务数据保持原文，显式下载成功结果路径不受影响。详见交付报告 A11/A12、R1 与第二至四轮复验回归。
- 书架不是上游接口；它只保存已匿名获取的内容。关于“小黑屋/下架”机制与登录态边界见 [docs/SHELF_AND_PERFORMANCE_AUDIT.md](docs/SHELF_AND_PERFORMANCE_AUDIT.md)。
- 主服务缓存 TTL：App/Web 榜单/分类落地页/详情 45s、搜索 30s（联想 120s）、推荐 45–60s、书评 60s、分类树 300–600s；所有客户端可传 `refresh=1`（或 `true`）跳过读取缓存重新请求上游。
- **并发去重（single-flight）**：同一个缓存 key 同时有多个未命中请求时，只有一个请求访问上游，其余等待并复用结果（`Discovery.cache_stats()` 可见 `hits/misses/waiters/refresh`；`/api/health` 的 `cache` 字段即此统计）。`refresh=1` 始终重新请求上游，不加入旧的在途请求。
- **弹窗聚合**：`GET /api/book/overview?bookId=<id>&sort=smart&count=10&cursor=0[&refresh=1]` → `{book_id, source:"book_overview", detail, comments, detail_error, comments_error, shelf_entry, fetched_at}`；`detail` 同 `/api/book`，`comments` 同 `/api/book/comments`。服务端并行加载 detail 与 comments；任一部分失败只在对应 `*_error` 返回，两个都失败才返回 502。Web 打开详情只用这一个请求。
- **静态资源与压缩**：`/static/<file>?v=<版本>` 返回 `ETag`，支持 `If-None-Match` → `304`、`Accept-Encoding: gzip`，且 `Cache-Control: public, max-age=31536000, immutable`；不带 `v` 的资源与 `/` 入口为 `no-cache`。`/api/*` JSON 响应在 ≥1KB 且客户端接受 gzip 时压缩（`Vary: Accept-Encoding`）。

---

## 1. 网关与请求头

### App 网关

阅读/榜单/详情/搜索/书评客户端（`fanqie_api.APP_HOST`，新 APK 的阅读数据主机）使用：

```
https://api5-normal-sinfonlinea.fqnovel.com
```

下载链（设备注册/官方阅读链，`official_api.HOST`）保持：

```
https://api5-normal-sinfonlinec.fqnovel.com
```

备用/同样可用的网关：

```
https://api5-normal-lf.fqnovel.com
```

App 请求的公共 query 由 `official_api.OfficialClient.common_query(device_id, install_id, ts_ms)` 生成，主要字段：

```
aid=1967
app_name=novelapp
version_code=74332
version_name=7.4.3.32
device_platform=android
os=android
device_type=P30
device_brand=OPPO
iid=<install_id>
device_id=<device_id>
_rticket=<unix_ms>
...（其余为设备/渠道/分辨率等固定参数）
```

- `aid=1967` 是该 App 的 App ID。
- 多数 App 接口要求匿名设备身份 `device_id` 和 `install_id`，以及：
  - `X-Argus`
  - `X-Ladon`
  - `X-Khronos`
  - `X-Helios`
  - `Cookie: ... install_id=<install_id>`
- 实测里，App 榜单 `cell/change` 与 `homepage` 在只带完整 public query 时也可以返回；`new_category/front`、`new_category/landing` 等必须签名，因此客户端对 App 请求统一签名。
- 匿名设备注册入口：

```
POST https://log.snssdk.com/service/2/device_register/
Content-Type: application/json
```

响应取 `device_id_str` 和 `install_id_str`。本工具把结果写到 `.cache/device.json` 复用，避免每次请求重新注册。
可覆盖的环境变量：`FANQIE_DEVICE_CACHE`、`FANQIE_DEVICE_ID`、`FANQIE_INSTALL_ID`。

### Web 网关

```
https://fanqienovel.com
```

Web 查询接口不需要登录 Cookie，也不需要 `a_bogus`。请求带浏览器 UA、`Referer: https://fanqienovel.com/`。

### 两套 PUA 文本编码

Web 榜单和 Web 书库会把书名/作者/简介中的部分字符替换成私用区码位（约 `U+E3E8`–`U+E55B`），且两套接口使用**不同的映射表**：

| 接口 | 解码表 | 已映射码位 |
|---|---|---|
| `/api/library/book_list`、`/api/author/library/book_list/v0` | `pua_tables.json["web"]` | 356 |
| `/api/rank/category/list` | `pua_tables.json["rank"]` | 361 |

实测解码后样本中的 PUA 残留为 0。两表不可混用，否则会得到“看起来通顺但实际错误”的中文。
映射表来自公开参考项目 [hesan1232/fanqie.koplugin](https://github.com/hesan1232/fanqie.koplugin)（GPLv3）并通过样本交叉核对。

---

## 2. App 榜单接口

### 2.1 榜单列表

```
GET /reading/bookapi/bookmall/cell/change/v1/
```

响应书在 `data.cell_view.book_data`，**不是** `data.book_data`。榜单元信息在 `data.cell_view`：

- `cell_name`：实际返回的榜名（中文）
- `cell_alias`：榜单副标题，例如“根据实时阅读人气排行”
- `book_data`：最多约 30 本书
- 外层 `data.has_more`、`data.next_offset`

参数（本工具实测值）：

| 参数 | 值 | 说明 |
|---|---|---|
| `change_type` | `1` | 固定 |
| `cell_id` | 见下表 | 男频/女频共用一个 cell，出版物是另一个 cell |
| `algo_type` | 见下表 | `BookAlbumAlgoType` 枚举；同一 cell 可接受多组算法 |
| `category_id` | `0` 或主分类 ID | `0`=全部；实测 `37`(穿越)、`511`(东方玄幻) 等按主分类过滤榜单，推荐/阅读/口碑/高分/黑马/人气/热评等生效，追更/巅峰等忽略 |
| `list_type` | `daily` | |
| `gender_list_type` | 女频 `0`，男频 `2`，出版物 `1` | **区分男女频的关键参数**：同一 `cell_id` 下 `0` 返回女频书，`1/2` 返回男频书（实测） |
| `genre_type` | 小说 `0`，听书 `1`，出版物 `160` | 听书扩展榜实测用 `1` |
| `offset` | 默认 `0` | 下一页偏移；见下文分页机制 |
| `limit` | `30` | 服务端实际仍会返回整页（通常 30）；客户端另行截断 |
| `session_id` | 可不传，或传上一页返回的 `session_id` | H5 页面翻页参数；部分榜单/性别组合需要 |
| `client_req_type` | `0` 未知、`1` 刷新、`2` 加载更多、`3` 打开、`4` 其他 | H5 封装枚举；首屏用 1，翻页用 2 |
| `rank_sub_info_type` / `rank_sub_info_id` | 可选 | H5 传入；实测在已知 cell 上不改变主分类过滤结果 |

**cell 与已接入 algo 对照（共 65 项：男频 11 + 女频 11 + 出版物 9 + 礼物 4 + 听书 10 + 知识 9 + 经典 7 + 特色 1 + 分类子榜 3）：**

历史版本 `7.4.7.32` 中（新 APK 7.4.9.32 的书评/时间增补见 4.4 与 docs/APK_74932_REVERSE_AUDIT.md）：

- 男频/女频：**同一个** `cell_id = 7012498777642631182`，`genre_type=0`；男频 `gender_list_type=2`，女频 `gender_list_type=0`
- 出版物：`cell_id = 6943473182519066661`，`genre_type=160`，`gender_list_type=1`
- 听书扩展：同一 `cell_id = 7012498777642631182`，`genre_type=1`，男/女 `gender_list_type=2/0`

| 分组 | 榜名 | algo_type | 备注 |
|---|---|---:|---|
| 男频/女频 | 推荐、完本、追更、黑马、巅峰、阅读、口碑、高分、人气、热评、热搜 | 101、100、109、102、200、111、104、115、146、110、103 | 每性别 11 项；女频 key 前缀 `female_` |
| 出版物 | 推荐、阅读、名著、收藏、新书、典藏、影视、高分、飙升 | 112、113、114、129、131、196、165、166、197 | key 前缀 `pub_` |
| 听书（男/女） | 推荐、热播、高分、完本、听书 | 105、132、133、134、201 | cell 返回榜名分别为 推荐榜/热播榜/高分榜/完本榜/听书榜；key 前缀 `audio_male_`、`audio_female_` |
| 知识 | 推荐、高分、阅读、飙升、收藏、热搜、推荐V2、阅读V2、新书V2 | 123、124、125、126、127、128、185、186、187 | key 前缀 `knowledge_` / `knowledge2_` |
| 经典 | 推荐、阅读、名著、影视、高分、新书、推荐V2 | 179、180、181、182、183、184、202 | key 前缀 `classic_` / `classic2_` |
| 特色 | 抖音榜 | 156 | key `special_douyin` |
| 分类子榜 | 新书榜、完本榜、推荐榜 | 108、116、135 | key `category_new_108`、`category_completed_116`、`category_recommend_135`；需 `category_id`，未指定时默认 37（穿越）；`108` 在 `category_id=0` 时为空 |

完整 key→algo 表见 `fanqie_api.APP_RANKS` 与 [AUDIT_REPORT.md](AUDIT_REPORT.md)；本轮逐个联网验证，全部返回预期 `cell_name`。此前只接入 28 项，遗漏了同一 cell 上可用的听书/知识/经典/抖音、出版物扩展算法以及分类子榜（共新增 33 项）。

> `category_id` 缺省语义：普通榜单不传时=0（全部）；分类子榜不传时使用 catalog 的 `default_category_id=37`；显式传 `0` 表示全部（可能为空）。Web `/api/ranks/app` 只有收到 `categoryId` 参数才显式覆盖该默认值。

> 排查记录（2026-12-16）：最初只跑通 `gender_list_type=2`（男频）与出版物 `1`，因此文档/界面只列了男频；后对同一 `cell_id` 枚举 `gender_list_type`，确认 `0` 返回女频书目，11 个女频榜名全部匹配。`cell_gender` 参数在测试中未改变结果。

注意点：

1. **分页按榜而异，并非全局失效**：初始 `has_more=true` 的榜（如推荐 101、完本 100、出版物推荐 112）用 `offset + session_id + client_req_type=2` 可继续翻页，实测可达数百至上千本；首屏 `has_more=false` 且 `next_offset=0` 的榜（如追更 109、巅峰 200）只有首屏；人气榜和部分分类子榜后页可能重复或夹杂少量新书。服务端在第二页起常返回 `has_more=false`，但仍可用 `next_offset` 继续，直到空页/重复。工具以 `next_offset` 和去重结果为准。**三类接续参数不能混用**：以上 `offset + session_id` 只用于 App 榜/推荐（MCP `app_rank`/`recommend` 的 `pages` 自动接续）；搜索续页必须整体传回 `search_id + passback + offset=next_offset`（只给 offset 会重复首页，MCP `search --pages` 自动携带）；书评 `smart/latest` 用响应 `next_cursor` 传给 `cursor`（MCP `book_comments --pages`）。“App 榜已支持多页”不等于所有榜都有多页，也不代表搜索/书评可以不带各自游标。
2. **主分类过滤**：`category_id` 非 0 时，多组榜单按主分类过滤。分类列表可从 `cell_url` 内层 H5 URL 的 `category_ids` / `category_names` 解析（男频示例 16 项：全部 0、穿越 37、系统 19、都市 1、现代言情 3、玄幻 7、古代言情 5、重生 36、架空 452、东方玄幻 511、打脸 522、奇幻仙侠 259、都市脑洞 262、科幻末世 8、玄幻脑洞 257、衍生 1079；同 cell 的女频书也用这套 ID）。追更/巅峰等忽略该参数，热搜在部分分类下可能返回空。
3. **未知 algo 不报错**：服务端会静默回退到其他榜，因此客户端必须读取并校验 `cell_view.cell_name`；本工具对 65 项逐个校验，扩展榜用 `expected_cell_name`（显示名可带“知识·推荐榜”等前缀）。
4. `cell_url` 是 `dragon1967://webview?...&url=<H5 URL>`；解析其中的 `main_algo_type/main_algo_name`、`sub_algo_type/sub_algo_name`、`category_ids/category_names` 可还原 App 榜单 H5 页的完整选项。H5 页面 JS（`rank-list.*.js` + 公共 bundle）的解包请求与 `client_req_type` 枚举证实了上述翻页参数。
5. 榜单是动态的，推荐/阅读等算法会随时间和匿名设备变化，样本排名不能当固定快照。

### 2.2 礼物榜

```
GET /reading/ugc/praise/rank/v1/
```

参数：

| 参数 | 值 |
|---|---|
| `rank_type` | `0`=男频礼物榜，`1`=女频礼物榜，`9`=男频礼物·书籍，`10`=女频礼物·书籍 |
| `page_index` | `0` 起；实测 `0` 返回第 1 页（`rank` 1–20 档），`1` 返回第 2 页（`rank` 21–40 档） |
| `offset` | 传入但不影响分页（实测同 `page_index` 下改 offset 返回相同列表） |
| `limit` | 默认 `30`（服务端返回整页约 17 本，客户端按 limit 截断） |

响应：

```
data.book_list[]:
  book: {book_id, book_name, author, abstract, category, creation_status,
         word_number, read_count, thumb_url, ...}
  gift_value: 礼物数值
  rank: 名次
data.has_more
data.act_state
```

`cell/change` 取不到礼物榜，必须走这个独立接口。

---

## 3. App 推荐流接口

### 3.1 书城首页

```
GET /reading/bookapi/bookmall/homepage/v/
```

响应 `data` 是模块数组，每个模块主要字段：

- `cell_name`、`cell_id`/`cell_id_str`、`show_type`
- `cell_alias`、`cell_url`
- `book_data`：书籍数组
- `cell_data`：嵌套子模块，例如首页“排行榜”模块下有“完本榜/推荐榜/番茄榜/黑马榜”

实测默认匿名请求返回 3 个顶层模块：排行榜、高分佳作、猜你喜欢；其中排行榜会嵌套子榜。**推荐结果是动态的，模块和书目会变。**

### 3.2 底部 tab 推荐流

```
GET /reading/bookapi/bookmall/tab/v/
```

可选参数（实测）：

| 参数 | 说明 |
|---|---|
| `tab_type` | 指定 tab 类型；不传时 `tab_index=0`（推荐） |
| `tab_index` | 页内序号，效果不如 `tab_type` 明确 |

`tab_type` 对应（来自默认响应的 `tab_item[]`）：

| tab | tab_type |
|---|---:|
| 推荐 | 2 |
| 小说 | 25 |
| 经典 | 11 |
| 知识 | 12 |
| 听书 | 5 |
| 看剧 | 8 |
| 视频 | 16 |
| 短篇 | 103 |
| 漫画 | 9 |
| 新书 | 31 |
| 商城 | 15 |

响应 `data.tab_item[]` 包含全部 tab 的元数据；指定 `tab_type` 后，通常只有被选中的 tab 的 `cell_data` 含模块，其余为空数组。模块结构同首页（`cell_name` + `book_data` / `cell_data`）。实测 `25/11/12/5/103/9` 这几种类型能返回对应内容；`推荐(2)` 默认也有数据。

---

## 4. App 分类接口

### 4.1 分类落地页（按分类取书）

```
GET /reading/bookapi/new_category/landing/v/
```

APK 模型：`GetNewCategoryLandingPageRequest`、`GetNewCategoryLandingPageResponse`。

参数：

| 参数 | 说明 |
|---|---|
| `query_gender` | `1`=男频，`0`=女频，`2`=中性/出版/听书场景 |
| `genre_type` | `0`=小说，`1`=听书，`160`=出版 |
| `category_id` | 分类 ID；**可直接使用 Web 分类树的主分类 ID**，实测男频 `1140` 和女频 `748` 都有效 |
| `offset` | 记录偏移，默认 `0` |
| `limit` | 每页数量，默认 `20` |
| `sort_by` | 可选：`0`/综合，`24`/热门，`76`/最新，`12`/评分 |
| `book_status` | 可选：`2`/全部，`0`/完结，`1`/连载，`3`/今日更新 |
| `word_number` | 可选：`0`/全部，`1`/100 万字以下，`2`/100 万–300 万，`3`/300 万以上 |
| `sub_category_id` | 可选：次级分类/标签 ID |
| `category_type` | 新版 App 分类 Tab 类型：男生=7，女生=8，经典=2，知识=3，有声=4，短剧=5，漫画=6，漫剧=9（来自新分类页 config） |
| `category_new_page_715` | `1` 启用 7.1.5+ 新版分类页/落地页；模型字段为 short |
| `selected_items` | 新版筛选原子：分类 ID 或过滤 token，可用逗号拼接（如 `326956014,creation_status_end`） |
| `selected_item_from_front_page` | 新版筛选来源原子，通常与 `selected_items` 一致；分类页深链会同时携带 |
| `source` | 新版页面来源，深链固定为 `front_category` |
| `algo_type` | 模型字段 `BookAlbumAlgoType`，可选；未逐项验证 |
| `front_page_selected_category` / `selected_order` / `book_status` / `word_number` 等旧字段 | 模型存在；新旧页面可能各自使用。新版实际验证的主过滤入口是 `selected_items` token |
| `session_id` / `client_req_type` / `page_version` | 分页/刷新参数，模型字段；分类落地页模型中有定义 |

新版页面（App 7.1.5+）的典型请求（实测）：

```
category_id=326956014&query_gender=2&genre_type=0&category_type=8
&category_new_page_715=1&source=front_category
&selected_items=326956014&selected_item_from_front_page=326956014
&offset=0&limit=20
```

其中分类 ID（如 326956014 穿越）和 `category_type` 要成对取自新分类页，不能用 Web 分类树 ID 代替。此请求返回 20 本、`has_more=true`、`offset=20`；`query_gender` 对最终内容影响很小，实际由 `category_type` 决定 Tab 频道。

响应 `data`（旧/Web-ID 模式）：

```
category:        {id, name, gender, description, extra_info, ...}
category_desc:   {name, desc}
book_info:       [书籍对象...]
offset:          下一页应传的 offset（注意是“下一页起点”，不是本次起点）
has_more:        bool
rule:            {word_type, book_status, sort_by, sub_category, ...}
```

响应 `data`（新版 `category_new_page_715=1` 实测）：

```
book_info:       [书籍对象...]
offset:          下一页起点（如 20）
has_more:        bool
RankListSchema:  排序/筛选 schema 字符串（原始键名首字母大写）
order:           排序选择器
selector:        筛选选择器（含 category/status/word/time 等维度，字段随页面变化）
```

实测：

- 旧模式和 Web-ID 模式第一页 `offset=0&limit=20` 返回 20 本，响应 `offset=20`、`has_more=true`；第二页传 `offset=20` 返回不同书，**页面交集 0**。
- `sort_by=12` 会改变排序（分数从高到低），`book_status=0/1` 会筛出完结/连载书，`word_number=1`、`sub_category_id=511` 生效。
- **新版模式**下 `selected_items` 支持新分类 ID 和过滤 token：状态类 `creation_status_end`（完结）、`creation_status_loading`、`creation_status_3day_update`；字数类 `word_num_gte300`、`word_num_gte100`、`word_num_50_100`、`word_num_under50`、`word_num_under20`；上架时间类 `online_time_7d`、`online_time_half_year`；以及“口碑/口味/角色”等 token。实测 `326956014,creation_status_end`、`word_num_gte300` 会返回不同书目；这些 token 由新分类页各维度的 `category_data` 下发。
- App 分类落地页的 `category_id` 有三种可用 ID 体系：① 旧 App 分类页的卡片 ID（如 7、19）；② Web 分类树 ID（如男频 1140、女频 748）；③ 新版 7.1.5+ 新分类页 ID（如 326956014、1700869633），后者必须配合 `category_new_page_715=1`、`category_type`、`selected_items`。工具会根据 `--app-new-page` 选择对应模式。
- `creation_status` 字段：`0`=已完结，`1`=连载中。

### 4.2 分类首页（App 分类卡片）

```
GET /reading/bookapi/new_category/front/v/
```

响应：

```
data.rule:
  tab: [{name:"出版",value:"4"},{name:"男生",value:"1"},
        {name:"女生",value:"2"},{name:"有声书",value:"3"}]
  tab_map（原始字段名 categoy_tab_dic）:
    "1": {genre_type:0, query_gender:1}
    "2": {genre_type:0, query_gender:0}
    "3": {genre_type:1, query_gender:2}
    "4": {genre_type:160, query_gender:2}
  dim: 主题/角色/情节 等维度
data.down_category: 194 张分类/标签卡：
  id, name, dim, tag, genre_type, book_type, description, cover, ...
```

**旧版模式的实际参数（本轮重新核对）：** 默认响应是男生频道 194 张卡片。`category_tab_v2` 是旧版频道选择参数（实测 `1`/`0` 仍为默认 194 卡，`2` 返回 213 张女生卡片，`3` 返回 55 张音频卡，`4` 返回 39 张出版卡，`6`/`7` 返回 111 张另一频道卡）；`category_tab`（无 `_v2`）、`query_gender`、`new_category_tab` 在该旧版默认流程下单独传不生效。旧版 `data.rule` 含 `tab`、`categoy_tab_dic`（模型原始拼写）、`dim`；`data.down_category` 为卡片数组（`id,name,dim,tag,genre_type,book_type,description,cover,...`）。

### 4.2.1 App 7.1.5+ 新分类页（`category_new_page_715=1`）

```
GET /reading/bookapi/new_category/front/v/?category_new_page_715=1[&new_category_tab=0][&need_hot=1]
```

模型：`GetNewCategoryFrontPageRequest/Response`、`NewCategoryFrontPageData`、`CategoryTabConfig`、`CategoryTabData`。

实测参数：

| 参数 | 说明 |
|---|---|
| `category_new_page_715=1` | 必须；返回新版 `category_tab_config` + `category_tab_data`，而不是旧 `rule/down_category` |
| `new_category_tab` | 0=女生，1=男生（默认），2=出版，3=有声，4=视频，5=漫画，6=短剧，7=男生（重复值），8=全部，9=经典，10=知识，11=漫剧；默认 config 只列出 8 个 Tab，2/4/8 等隐藏 Tab 也能返回数据 |
| `need_hot=1` | 同时返回 `hot_category`（实测返回 2 个热门分类） |
| `category_tab_v2` / `category_tab` / `sub_category_tab` | 在 `category_new_page_715=1` 流程中不改变选中 Tab；旧流程用 `category_tab_v2` |
| `new_category_type` | 影响当前 Tab 的 cell 数量；正常由选中 Tab 的 config `new_category_type` 决定 |

响应结构（实测）：

```
data.category_tab_config:
  default_tab: 1
  tab_type_list: [1,0,9,10,3,6,11,5]
  tab_name_list: [男生,女生,经典,知识,有声,短剧,漫剧,漫画]
  tab_list:
    [{category_tab:1, tab_name:"男生", new_category_type:7, hide_side_bar:false, sub_tabs:null, cell_data:null},
     {category_tab:0, tab_name:"女生", new_category_type:8, ...},
     {category_tab:9, tab_name:"经典", new_category_type:2, ...},
     {category_tab:10, tab_name:"知识", new_category_type:3, ...},
     {category_tab:3, tab_name:"有声", new_category_type:4, ...},
     {category_tab:6, tab_name:"短剧", new_category_type:5, ...},
     {category_tab:11, tab_name:"漫剧", new_category_type:9, ...},
     {category_tab:5, tab_name:"漫画", new_category_type:6, ...}]

data.category_tab_data:
  category_tab, tab_name, hide_side_bar, sub_tabs, cell_data[]
  cell_data[i]:
    cell_name: 热门 / 主题 / 情节 / 角色 / 口碑 / 口味 / 状态 / 篇幅 / 时间（共 9 个维度）
    show_type, need_cell_change, atom_data[]
    atom_data[j].category_data:
      name, category_id（新数字 ID，或 null）, style,
      category_landpage_url: "dragon1967://categorySearch?...&category_id=...&category_type=...&category_new_page_715=1&genreType=0&gender=2&source=front_category&selected_items=...&selected_item_from_front_page=..."
```

每个 Tab 的 9 个维度和原子数量因 Tab 而异（实测女生 Tab：热门 27、主题 42、情节 81、角色 23、口碑 3、口味 5、状态 3、篇幅 5、时间 2）。原子分两类：

1. **分类原子**：有 `category_id`（新 ID）；`selected_items` 与 `selected_item_from_front_page` 都是该 ID；
2. **过滤原子**：无分类 ID，但 `selected_items` 是 token（如 `creation_status_end`、`word_num_gte300`、`online_time_half_year`、口碑/口味 ID 等）。

请求分类页时以当前 Tab 的 config `new_category_type` 为准：例如女生 Tab 的原子深链里 `category_type` 常写成 7，但实测用 8 才能正确取到女生频道书；工具 `app_category_front_new()` 已用 config 值覆盖返回的原子 `category_type`。默认 config 不包含出版(2)/视频(4)/全部(8) 等隐藏 Tab 的 config 项，这些 Tab 的 `new_category_type` 未从 config 中证实。

另一个已观察到的接口：

```
GET /reading/bookapi/category/list/v/
```

返回 13 个粗略内容类型（现代都市、异世玄幻、官场职场、…、二次元），不是主分类树，本工具未作为分类索引使用。

### 4.3 Web 分类树（推荐作为分类索引）

```
GET https://fanqienovel.com/api/author/book/category_list/v0/?gender=1|0
```

- `gender=1` 男频，`gender=0` 女频（**不要搞反**）。
- 响应 `data[]` 每项：

```
category_id: 1140
name: "东方仙侠"
label: "主分类" | "主题" | "角色" | "情节"
description: ...
cover_uri: ...
```

实测数量：

| 频道 | 总数 | 主分类 | 主题 | 角色 | 情节 |
|---|---:|---:|---:|---:|---:|
| 男频 | 155 | 19 | 34 | 22 | 80 |
| 女频 | 182 | 21 | 25 | 41 | 95 |

女频示例主分类：`女频悬疑(747)`、`古风世情(1139)`、`豪门总裁(748)`、`年代(79)`、`种田(23)`、`快穿(24)` 等。
男频示例主分类：`西方奇幻(1141)`、`东方仙侠(1140)`、`都市高武(1014)`、`历史古代(273)`、`传统玄幻(258)` 等。
本工具支持直接传数字 ID 或中文名（自动从该树解析）。定期用接口刷新，不要长期写死 ID。

---

### 4.4 书籍详情、搜索与相关接口（本轮新接入）

#### 书籍详情

```
GET /reading/bookapi/detail/v1/?book_id=<书号>
```

- 参数：`book_id`（必需）。
- 匿名可用；响应 `data` 是 217+ 个字段的 `BookDetailData`（`book_name/author/abstract/category/creation_status/word_number/score/read_count/thumb_url/tags/chapter_info/related_bookids/rank_list_award_array/...`）。
- 工具 `book_detail()` 返回常用归一化字段 + `chapter_count/serial_count`、首末章、出版信息、关联书号、`raw` 原始详情。
- **2026-12-24 新增归一化字段**：`created_at/created_at_ts`（`create_time`）、`updated_at/updated_at_ts/updated_at_source`（取 `last_publish_time`，缺失回退 `last_chapter_update_time`）、`last_chapter_update_at`、`first_online_at`（`first_online_time` 为渠道映射，取最早值）、`finished_at`（`creation_latest_finish_time`）、`book_short_name`、`read_count_all`、`all_bookshelf_count`、`listen_count`、`last_publish_at`、`last_publish_time`。`include_comment_summary=true` 时额外附带 `score_count`、`score_text`、`comment_count`、`comments_source`（一次匿名书评 SmartHot count=1 请求；失败写 `comments_error`，不阻塞详情）。
- **P2 字段投影与批量**：MCP `book_detail(fields=[...])` 仅允许 `book_id/fields/include_comments`，按白名单与调用方顺序返回 `book`，统计失败附 `warnings`；`batch_book_detail(book_ids=[...], fields=..., include_comments=..., prepare_export=...)` 接受 1–20 个字符串书号，按首次出现顺序去重并返回 `input_indices`、逐项 `ok/partial/failed` 与 `requested_count/unique_count/ok_count/partial_count/failed_count/partial`。默认组为 `book_id,title,author,category,status,score,score_count,comment_count`；还可选规模组 `word_count,word_count_text,read_count,read_count_text,read_count_all,all_bookshelf_count,chapter_count` 与时间组 `created_at,updated_at,updated_at_source,last_chapter_update_at,first_online_at,finished_at`。仅选统计时请求书评摘要，全批失败仍返回可解析 JSON。
- H5 bundle 里同组接口还有 `GET /reading/bookapi/multi-detail/v1/`（H5 参数 `book_id/from/book_type/source_page`），本轮未接入/未逐项实测；`plan/v1`（新书首秀）已在 4.3 节接入。
- `GET /reading/bookapi/detail/rank/v1/`（H5 参数带 `from=1`）返回 `data.bookList` 与 `see_more_schema`，更像是“某书在榜单中的排名说明”，本轮未接入。
- `GET /reading/bookapi/category_daily_ranklist/v1/`：H5 参数 `category/category_id/category_id_list/rank_gender`。实测返回的是**分类列表**（`category_id/category_show_name/is_new_category`），不是书目；榜单 cell 的 `category_ids/category_names` 已能解析分类，因此未把它作为取书接口。

#### App 搜索

```
GET /reading/bookapi/search/suggest/v/?q=<关键词>
GET /reading/bookapi/search/tab/v/?query=<关键词>&offset=0&tab_type=3
```

搜索联想：

- 参数：`q`；匿名可用。
- 响应 `data.query_result`（字符串数组）和 `data.query_result_v2[]`（`name/keyword/word_type/word_type_str/pic_url/extra_info`），工具返回统一的 `suggestions[]`。

搜索 tab：

- 参数：`query`、`offset`、`tab_type`；翻页还需要 `search_id`、`passback`（第一页响应的 `search_tabs[].search_id/passback`）。仅传 `offset=10` 服务端会忽略并重复第一页；带上两者后第二页与第一页交集 0。`search_source` 可选（不传也能成功）。H5 `SearchTabType` 枚举：None=0、Common=1、Voice=2、Book=3、Topic=4；工具默认 `tab_type=3`（书籍）。
- 响应顶层是 `search_tabs[]`（不是 `data`），每项含 `tab_type/title/query/has_more/next_offset/search_id/passback/data[]` 等；书籍 tab 的 `data[]` 是搜索 cell，书目在 `book_data` **数组**里（`book_data` 也偶尔为对象/直接 cell 字段，工具做了兼容）。
- 工具 `search_books()` 归一化书名/作者/分类/字数/评分/在读等，并保留 `tabs` 摘要、`selectors`、`search_id`、`passback`；新增 `search_id/passback` 参数，`--pages N` 会自动逐页携带。实测 `斗破` 第一页 10 本、`next_offset=10`；携带第一页 `search_id`（形如 `####3@...`）和 `passback=10` 请求 `offset=10` 返回 10 本新书，交集 0。
- 搜索 cell 的 `book_data` 可能包含多本书或衍生推荐，工具按 `book_id` 去重；Web 搜索页“加载更多”会自动传 `searchId/passback`。

#### 新书首秀与按书推荐（本轮接入）

新书首秀：

```
GET /reading/bookapi/plan/v1/?scene=10&from=pk_new_book
```

- 匿名可用；响应 `data[]` 为 cell 列表，实测返回 1 个模块“新书首秀”（`cell_id=6790272577643216909`，`book_data` 30 本）。
- 工具 `plan_books()`、CLI `recommend --source plan`、Web `/api/recommend?source=plan` 与推荐流页面“新书首秀”均已接入。

按书推荐：

```
GET /reading/reader/recommend/book/?book_id=<书号>&book_num=10&offset=0&enable_page=1
```

- 匿名可用；请求模型 `GetRecommendBookRequest`，工具实际发送 `book_id/book_num/offset/enable_page`，可选 `session_id`。
- 响应顶层 `data[]` 为书对象数组；同时返回 `has_more`、`next_offset`、`session_id`。实测 5 本页 `next_offset=5`，`offset=5` 第二页与第一页无交集。
- 工具 `book_recommendations()`、CLI `recommend --source book --book-id ... --offset/--limit ...`、Web `/api/recommend?source=book&bookId=...` 与推荐流页面“按书推荐”均已接入。
- `GET /reading/reader/book/lastpage/recommend/v1/` 用猜测参数（`book_id/offset/limit`）实测 `code=100201, message=fail`，未确认正确参数；`GET /reading/bookapi/bookshelf/recommend/v1/` 匿名返回 `recommend_data=null`（疑似登录态）；`/app/book/recommend_info/v1/` 返回“请先进行登录”。`recommend_data_plan/v1` 返回空对象；`surl/recommend` 返回空推荐结构。这些未纳入工具。

#### 书评 / 点评人数 / 书评条数（7.4.9.32 新接入，匿名可用）

```
POST /novel/commentapi/comment/list/<book_id>/v1/?<官方匿名公共参数>
Content-Type: application/json; charset=utf-8
```

请求 JSON（来自 `BookDetailCommentRepository` 构造的 `GetCommentListRequest`；枚举数值由 `classes11.dex` `<clinit>` 还原并在线上验证）：

```json
{"comment_source":1,"server_channel":6,"group_id":"<book_id>","group_type":1,"comment_type":2,"sort":1,"business_param":{"book_id":"<book_id>"},"count":10,"cursor":"0","aid":1967,"compliance_status":0}
```

- 枚举：`comment_source=1` NovelBookComment；`server_channel=6` NovelBookExposedBookDetail；`group_type=1` Book；`comment_type=2` Book（3 会 `comment_type invalid`）；`sort=1` SmartHot / `3` TimeDesc（`2` TimeAsc 返回 `103001 sort is not time_desc`）。
- 签名：与 App GET 相同，`sign_headers(query, b"", did, iid)`；POST body 不参与签名；只加一次 `Content-Length`。
- 响应 `data.common_list_info`：`total`（**书评总条数**）、`has_more`、`cursor`；`data.extra`：`score_cnt`（**点评人数**精确值）、`score_text`（“8.1万人点评”等展示文案）、`book_info`（含 `score/book_name` 等）、`filter_tag`（样本空）。书评在 `data.data_list[].comment`。
- `sort=smart` 返回统计；`sort=latest` 只返回最新书评，`total/score_cnt` 为 0 且无 `score_text`，客户端将统计置 `null` 并 `stats_available=false`。
- 翻页：首页 `cursor="0"`，下一页原样传上一页 `next_cursor`（smart 是含 `session_id/offset` 的 JSON 字符串，latest 是偏移数字字符串）；实测连续页无重叠。
- 响应负例：空 body → `code=103001 debug_info="source:0 channel:0 aid:1967 cannot found handler key:0:0:1967:SmartHot"`；`sort:"SmartHot"` 字符串 → HTTP 400 `expected int`；缺 `business_param.book_id` → `debug_info="lack book_id"`。
- 工具：`FanqieClient.book_comments/book_comment_summary`；CLI `comments BOOK_ID`；Web `/api/book/comments`；MCP `book_comments`。归一化字段、样本与原始证据见 [docs/APK_74932_REVERSE_AUDIT.md](docs/APK_74932_REVERSE_AUDIT.md)。

#### 其它静态定位、未逐项接入的接口

- `GET /reading/bookapi/detail/related_book/v1/`（`book_id`）：实测该示例书返回 `data.show=false`（没有相关书卡片）；未做界面接入。
- `GET /reading/bookapi/ranklist/sequence/v1/`、`/ranklist/random/v1/`：当前参数下返回 `PARAM_INVALID`，请求模型/参数未完全复原，未接入。
- `GET /reading/bookapi/category/booklist/v1/`、`category/newbooklist/v1/`：当前猜测参数返回空数据，未确认完整参数；未接入。
- `GET /reading/bookapi/search/tab/v/` 的筛选态：模型与响应含 `selector`（状态/字数/时间/口碑等），H5 搜索页可选择；工具目前只透传页面返回的 `selectors`，未展开筛选 UI。
- 其它已定位路由（登录/账号侧、评论/段评、作者后台、书架、礼物赠送、推荐相关）见 [AUDIT_REPORT.md](AUDIT_REPORT.md) 的“覆盖与未接入”清单；许多接口需要登录态或风控 token，本轮没有把它们伪装成匿名可用。

## 5. Web 榜单接口

```
GET https://fanqienovel.com/api/rank/category/list
```

参数：

| 参数 | 说明 |
|---|---|
| `app_id` | `2503` |
| `rank_list_type` | 必须 `3` |
| `offset` | 记录偏移，默认 `0` |
| `limit` | 每页数量，默认约 20，实测可到 100 |
| `category_id` | 分类 ID（来自 Web 分类树，主分类可用） |
| `rank_version` | **参数必须出现**；第一页传空串 `rank_version=`，翻页传上一页响应的 `rankVersion`；给错值会返回空列表 |
| `gender` | `1`=男频，`0`=女频 |
| `rankMold` | `1`=新书榜，`2`=阅读榜 |

响应：

```
data.book_list[]:
  bookId, bookName, author, abstract, category, categoryV2,
  creationStatus, currentPos, readCount/read_count, wordNumber,
  thumbUri, firstChapterItemId, lastChapterItemId, ...
data.rankVersion        下一版页码必须带上的版本
data.total_num          实测为 100
data.rankTypeText       榜单文本
```

要点：

- `bookName`、`author`、`abstract` 等文本需要 **rank PUA 表** 解码；本工具已处理。
- 服务端 `offset` 超过 `total_num` 后可能仍返回数据，客户端按 `total_num` 截断并计算 `has_more`、`next_offset`。
- 分类为空的页面会返回空表；先用分类树确认 `category_id` 真实存在。
- 与 App 榜单不同，Web 榜单支持稳定的 `offset/limit` 分页。

---

## 6. Web 书库接口

```
GET https://fanqienovel.com/api/library/book_list
```

参数：

| 参数 | 说明 |
|---|---|
| `page_count` | 每页数量 |
| `page_index` | 0 起页索引 |
| `gender` | `1` 男频，`0` 女频 |
| `category_id` | 分类 ID |
| `creation_status` | `-1` 全部；其他取值原样传 |
| `word_count` | `-1` 不限 |
| `book_type` | `-1` 不限 |
| `sort` | `0` 最热，`1` 最新，`2` 字数 |

响应：

```
data.book_list[]:
  book_id, book_name, author, abstract, read_count, word_count,
  category, creation_status, thumb_uri/thumb_url, ...
data.has_more
data.total_count（实测 10000，等于站点上限）
```

`book_name`、`author`、`abstract`、`read_count`、`word_count` 等需要 **web PUA 表** 解码；解码后 `word_count` 可能是“832.8万字”这样的文本，客户端同时保留 `word_count_text`。

参考项目还记录了 `GET /api/author/library/book_list/v0/`（1 起页码、同类 PUA、同一批书不同排序）；本工具未接入，因为上面这个 0 起接口已足够。

---

## 7. 正文下载链（App 官方阅读协议）

这部分复用已验证的 `official_api.py`（来源：本机已有 `tomato-novel-download` 技能）：

```
[1] POST https://log.snssdk.com/service/2/device_register/
        -> device_id / install_id（匿名设备注册）
[2] GET  /reading/bookapi/directory/all_items/v?<common_query>&book_id=<id>&book_type=0&...
        -> data.book_info（元数据/付费标记）+ data.item_data_list（章节顺序）
[3] POST /reading/crypt/registerkey?aid=1967&device_platform=android
        body: {"content":"<base64>","keyver":1}
        -> data.key（48 字节 blob）
[4] GET  /reading/reader/batch_full/v?<common_query>&item_ids=a,b,...&book_id=<id>&...
        每批 ≤15 章 -> 每章 content 为 base64(iv[16] + AES-128-CBC(gzip(XHTML)))
```

关键点：

- `X-Argus` 必须签 **URL query**，body 哈希使用空 body；对 `registerkey` 的 JSON body 签名会得到 200 + 0 字节空响应。
- `X-Ladon` 必填，34 轮 Feistel；`X-Khronos` 当前 Unix 秒。
- `registerkey` 每次会话都要重新调用，`keyver` 每次变化，不能硬编码。
- `REGISTER_KEY_HARD = ac25c67ddd8f38c1b37a2348828e222e` 解出 48 字节 key，取第 16–32 字节作为章节 AES key。
- 章节响应 `crypt_status != 0` 表示该章不可解；`fetch_book` 会把它记入 `missing`。
- 目录 `item_data_list` 按顺序即阅读顺序，**不要使用书目 `itemIds` 逆序**。
- 目录 `book_info.total_price > 0` 是付费标记；匿名官方 API 实测仍能取到付费章，但平台未来可能改变策略。

`official_api.py` 已用真实响应验证，包含 `X-Argus/X-Ladon` 的纯 Python 实现、章节解密和 `write_txt`。

---

## 8. 本工具的字段归一化

所有列表接口整理为统一的书籍字段：

| 字段 | 来源说明 |
|---|---|
| `book_id` | App `book_id` / Web `bookId` |
| `title` | `book_name` / `bookName` |
| `author` | `author` |
| `category` | `category`（分类/标签串） |
| `abstract` | `abstract`（App）或解码后的 Web 摘要 |
| `status` | 列表字段 `creation_status/creationStatus`：0=已完结，1=连载中；若只有 `status` 则按 0=连载、1=完结、2=下架 |
| `creation_status` | 原始值 |
| `word_count` / `word_count_text` | 数字与展示文本（如“832.8万字”） |
| `score` | 评分（Web 榜单可能为空） |
| `read_count` / `read_count_text` | 在读人数与展示文本（如“13万人在读”） |
| `tags` | App `tags` 或 Web 分类标签 |
| `cover` | 归一化为无签名静态 CDN；支持 `novel-pic/`、`novel-pic-r/`、`novel-images/`、`novel-static/` |

---

## 9. APK 中定位到的其他线索

本轮重新做了全量 DEX 静态盘点，结果保存在 `research/audit/`：

- `service_routes.tsv`：1177 条 `$GET/$POST` 服务定义路由（含大量重复版本/变体）；
- `all_routes_full.txt`：1355 个路径；
- `service_method_map.tsv` / `route_to_service_methods.txt`：223 个路由到实现方法/请求响应模型的对应关系；
- `class_index.tsv`：344,819 个类的索引（含多 dex 重复类）；
- `rank_algo_enum.tsv`：`BookAlbumAlgoType` 全枚举（100+ 算法，从 DEX 字节码还原）；
- `model_fields_1.txt` / `model_fields_2.txt`：榜单/分类/详情/搜索请求响应模型字段；
- `extra_algo_probe.json`、`verify_all_ranks.txt`：扩展榜单算法/全部 65 项的联网验证；
- `recommend_api_probe.txt`、`search_pagination_probe.txt`：推荐接口与搜索翻页参数的原始探测；
- `rank_extra_probe.txt`：`cell_url` 内嵌 H5 参数与分类列表证据；
- `h5/rank-list.html` + `h5/*.js`：App 榜单 WebView 的 H5 bundle（`rank-list.*.js`、runtime、公共 bundle），从中还原了 `client_req_type`、`session_id`、`category_id` 等分页/分类参数。

静态扫描出现的大量阅读相关路由示例：

- 推荐/榜单：`/reading/bookapi/bookmall/homepage/v`、`/reading/bookapi/bookmall/tab/v`、`/reading/bookapi/bookmall/cell/change/v1/`、`/reading/bookapi/detail/rank/v`、`/reading/bookapi/ranklist/sequence/v`、`/reading/bookapi/category_daily_ranklist/v`
- 分类：`/reading/bookapi/new_category/front/v`、`/reading/bookapi/new_category/landing/v`、`/reading/bookapi/category/list/v`、`/reading/bookapi/category/booklist/v`、`/reading/bookapi/new_category/cell/v`
- 详情/搜索：`/reading/bookapi/detail/v1/`、`/reading/bookapi/multi-detail/v1/`、`/reading/bookapi/search/suggest/v/`、`/reading/bookapi/search/tab/v/`、`/reading/bookapi/plan/v1/`
- 阅读器：`/reading/reader/batch_full/v`、`/reading/reader/book/lastpage/recommend/v`、`/reading/reader/recommend/book/`
- 推荐/社区：`/reading/ugc/topic/get_by_recommend/v`、`/reading/ugc/editor/recommend/v`、`/reading/ugc/praise/rank/v1/`、`/reading/ugc/fan_rank/list/v1/`、`/reading/ugc/activity/get_rank/v`

APK 中可确认的 DTO 类包括 `GetBookMallCellChangeRequest/Response`、`GetBookMallHomePageRequest`、`BookstoreTabRequest/Response`、`GetNewCategoryLandingPageRequest/Response`、`GetNewCategoryFrontPageRequest`、`ReadingBookapiCategoryListRequest`、`BookDetailRequest/Response`、`GetSearchPageRequest`、`GetSearchTabDataResponse` 等；参数名和值通过上述真实请求逐一核对。

**2026-12-24 已接入并验证**：书评列表、点评人数、书评条数、创建/最近更新等时间字段（见上）。仍**未接入**的包括：登录/账号侧（书架增删、阅读进度、个人推荐、作者后台）、书评的发表/点赞/回复等写操作、段评、具体书评回复列表、`multi-detail`、`related_book`（示例书 show=false）、`ranklist/sequence`、`ranklist/random`、`category/booklist`、`category/newbooklist`、`category_daily_ranklist`（实测只返回分类表）、`bookshelf/recommend`（匿名空）、`lastpage/recommend`（猜测参数失败）、`ugc/fan_rank`、`ugc/activity/get_rank`、礼物活动、图片书评结构等；这些路由已在 DEX 中定位，但有些需要账号 Cookie/额外安全 SDK 或属于非阅读数据，详见 [AUDIT_REPORT.md](AUDIT_REPORT.md) 与 [docs/APK_74932_REVERSE_AUDIT.md](docs/APK_74932_REVERSE_AUDIT.md)。

---

## 10. 参考与验证记录

验证日期：2026-12-16（第二轮源码审计后逐项复测）。

| 验证项 | 结果 |
|---|---|
| APK Manifest | 历史 7.4.7.32/74732 证据保留；**2026-12-24 新目标 7.4.9.32/74932**（SHA-256 `9d201c…57a5`） |
| App 榜单 65 项（男 11 + 女 11 + 出版 9 + 礼物 4 + 听书 10 + 知识 9 + 经典 7 + 特色 1 + 分类子榜 3） | 逐个调用并校验 `cell_name`（扩展榜用 `expected_cell_name`）；`verify_all_ranks.txt` 65 项 0 失败；分类子榜默认 category_id=37 |
| App 榜单翻页 | 推荐/完本/出版物推荐等实测可连续翻多页；`app_recommend` 按 `session_id+client_req_type=2+offset` 实测至少 1000 本（动态榜），`app_completed` 1400+、`pub_recommend` 799、`female_recommend` 435、`female_completed` 259（不同时间会有波动）；首屏 has_more=false 的榜不强行翻 |
| App 榜单主分类过滤 | `category_id=37/511` 下阅读/推荐/完本/口碑/高分/黑马/人气/热评等返回不同书目；追更/巅峰忽略；`categories=16` 来自 `cell_url` |
| App 礼物榜 | 返回 `book_list[].{book,gift_value,rank}`；`page_index` 翻页实测成功 |
| App 首页推荐 | 返回 3 个顶层模块，模块内书籍可递归解析 |
| App tab 推荐 | 默认“推荐”可解析；`tab_type=25/11/12/5/103/9` 等可返回对应 tab |
| App 旧版分类页 | 默认 194 张卡；`category_tab_v2=2` 213 张女生卡、`3` 55 张、`4` 39 张、`6/7` 111 张（本轮实测） |
| App 7.1.5+ 新分类页 | `category_new_page_715=1` 返回 8 个 config Tab（另 2/4/8 隐藏 Tab 可请求）；每 Tab 9 个维度，女生 Tab 原子数 27/42/81/23/3/5/3/5/2；新分类落地页返回 20 本、`has_more=true`、`next_offset=20` |
| App 分类落地页（旧/Web ID） | 男频 1140、女频 748 均返回分类书目；两页无重叠；排序/状态/字数筛选生效 |
| App 书籍详情 | `detail/v1` 返回 `丹经，丹道，丹圣！`，`raw` 217 个字段，`chapter_count=870` |
| App 搜索 | `search/suggest` 返回 10 条联想；`search/tab` tab_type=3 返回 10 本，`has_more=true,next_offset=10` |
| 新书首秀 / 按书推荐 | `plan/v1` 返回 1 个模块“新书首秀”30 本；`reader/recommend/book` 5 本页 `next_offset=5`，第二页与第一页交集 0 |
| Web 新界面 | 浏览器实测：搜索页书籍搜索 10 本 + 联想 10 条；App 新分类页 8 个 Tab/9 个维度，切女生 Tab 后选中“穿越”、20 本；推荐流“新书首秀”30 本、“按书推荐”10 本；分类子榜默认 category_id=37、30 本 |
| Web 分类树 | 男频 155 项（主分类 19），女频 182 项（主分类 21） |
| Web 榜单 | 分类榜返回 20 本、`total_num=100`；解码后标题无 PUA 残留 |
| Web 书库 | 返回 18 本、`has_more`、`total_count`；PUA 解码正确 |
| Web 界面 | 浏览器实测 65 项/10 组展示、App 推荐榜翻页到 60 本、阅读榜主分类过滤从“请活到天明时分”变为“罪名不朽”、扩展榜“经典·名著榜”可打开、搜索/App 新分类/新书首秀/按书推荐均可用，console 无报错 |
| 整本下载 | 实测按范围下载 2 章成功，包含头部元数据与正文 |
| 自动化测试 | `tests/test_offline.py`（8 项）、`tests/live_smoke.py`（含扩展榜/翻页/新分类/详情/搜索）、`tests/web_smoke.py`（含 App 翻页/新分类/详情/搜索 API/下载取回）全部通过 |

公开参考（仅用于协议/参数与 PUA 表核对）：

- [hesan1232/fanqie.koplugin](https://github.com/hesan1232/fanqie.koplugin)（GPLv3）
- [zack-sys/FQWeb](https://github.com/zack-sys/FQWeb)
- [wengchengjian/fanqie-rank-mcp](https://github.com/wengchengjian/fanqie-rank-mcp)

再次提醒：接口、算法常量和 PUA 映射都可能随 App/网站版本变化；遇到全部请求返回空、401 或行为突变时，优先按本记录重新核对 APK 版本、公共 query 和签名常量。
