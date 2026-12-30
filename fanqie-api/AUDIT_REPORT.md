# 番茄小说 App 接口第二轮全面审计报告

> **2026-12-24 增补（新 APK 7.4.9.32 / 74932）**：本报告正文的 7.4.7.32 时代结论中，“评论/书评必须登录、未接入”已被新 APK 推翻。7.4.9.32 的 KMP 书评模块（`BookDetailCommentRepository` → `l0.g` → `POST /novel/commentapi/comment/list/<book_id>/v1/`）**匿名可用**，可取点评人数 `extra.score_cnt`、书评条数 `common_list_info.total`、具体书评（正文/评分/作者/时间/点赞/回复/阅读时长），并支持 `SmartHot`/`TimeDesc` 排序与游标翻页；详情新增创建时间 `created_at`、最近更新 `updated_at`、末章更新、最早上线、完结时间。新增 `book_comments` MCP 工具、CLI `comments`、Web 书评弹窗/排行/时间与控制台 `/api/book/comments`。完整静态/动态证据、枚举、负例、字段清单与优化项见 **[docs/APK_74932_REVERSE_AUDIT.md](docs/APK_74932_REVERSE_AUDIT.md)**；本文正文保留为旧 APK 历史证据（不再将“评论/段评”整体列为未接入，仅登录态写操作/段评/回复正文等未接入）。

- 审计日期：2026-12-16（历史）；2026-12-24 新 APK 增补
- 历史目标 APK：`novelapp_43536163a_v1327_74732_74732_747e_1795763001.apk`
- 包名/版本：`com.dragon.read` / `7.4.7.32`（versionCode `74732`）
- 范围：在原有 CLI、下载工具和本地 Web 界面之上，重新检查榜单 cell/算法、分页、分类体系、详情/搜索以及未接入路由。
- 结论先行：上一轮存在两处**结论过早**——女频榜因只验证了 `gender_list_type=2/1` 而被遗漏；App 榜单分页因只试了阅读/巅峰等少数榜而被概括成“整体失效”。这两处都已纠正。另发现同一 cell 可接受大量额外 `BookAlbumAlgoType`、榜单支持按主分类过滤、App 7.1.5+ 新分类页，以及匿名可用的书籍详情与搜索接口。

## 1. 方法与证据

1. **全量 DEX 静态盘点**（只用 Python 解析 APK 内 DEX，不执行 App）：
   - `research/audit/service_routes.tsv`：1177 条服务定义路由；
   - `research/audit/all_routes_full.txt`：1355 个路由路径；
   - `research/audit/service_method_map.tsv`：245 行路由→实现类/方法→请求/响应模型映射；
   - `research/audit/route_to_service_methods.txt`：223 个已解析模型路由；
   - `research/audit/class_index.tsv`：约 34.5 万条类记录（多 DEX 重复类保留原索引）；
   - `research/audit/class_index.tsv` / `model_fields_1.txt` / `model_fields_2.txt`：请求响应 DTO 字段；
   - `research/audit/rank_algo_enum.tsv`：从 DEX 字节码还原的 `BookAlbumAlgoType` 全枚举（含 900/901/999 测试项）。
2. **反编译尝试**：JADX 1.5.7 单类反编译两次超时，改用自写 DEX 解析器（指令、const-string、字段、枚举、注解、RPC 模型）完成主要还原；`research/tools/` 的重型工具与大体积 DEX 副本已从交付目录清理，需要时可用 `research/extract_all_dex.py` 从 APK 重新生成。
3. **App 榜单 H5 证据**：榜单 `cell_view.cell_url` 指向 `reading.snssdk.com/reading_offline/drweb/page/rank-list.html`。抓取了页面、runtime、公共 bundle 和懒加载 chunk，保存在 `research/audit/h5/`；从中还原了真实请求参数、`client_req_type` 枚举、`session_id`/`offset` 行为以及 `category_ids`/`category_names`。
4. **联网验证**：所有已接入榜单/分类/详情/搜索/下载均通过当天匿名请求验证；探索脚本见 `research/probe_*.py`、`research/verify_all_ranks.py` 等，结果见 `research/audit/` 下对应文件。

> 说明：1177 条服务定义路由不等于 1177 个匿名可用接口。大量路由属于登录态、作者后台、评论/社区、推荐活动等；本报告对“已接入/已实测”和“仅静态定位”严格区分。

## 2. 榜单全量复原

### 2.1 cell 与性别/内容类型

| 场景 | cell_id | genre_type | gender_list_type |
|---|---|---:|---:|
| 男频榜单 | `7012498777642631182` | 0 | 2 |
| 女频榜单（与男频同 cell） | `7012498777642631182` | 0 | 0 |
| 出版物榜单 | `6943473182519066661` | 160 | 1 |
| 听书扩展榜（男/女） | `7012498777642631182` | 1 | 2 / 0 |

榜单接口：`GET /reading/bookapi/bookmall/cell/change/v1/`。书目在 `data.cell_view.book_data`；榜名在 `cell_view.cell_name`。

> 上一轮只跑通 `gender_list_type=2`（男频）和 `1`（出版物），错把 `cell_gender` 当作性别开关，漏了女频 `0`。本轮对同一 cell 直接枚举 `gender_list_type=0`，女频 11 榜全部返回预期榜名；后续所有榜都以 `cell_name` 校验。

### 2.2 已接入榜单（65 项）

`fanqie_api.APP_RANKS` 目前有 61 项，加 4 项礼物榜共 **65** 项：

| 分组 | 数量 | 算法/说明 |
|---|---:|---|
| 男频 | 11 | 101 推荐、100 完本、109 追更、102 黑马、200 巅峰、111 阅读、104 口碑、115 高分、146 人气、110 热评、103 热搜 |
| 女频 | 11 | 与男频相同 11 个算法，key 前缀 `female_`，`gender_list_type=0` |
| 出版物 | 9 | 112 推荐、113 阅读、114 名著、129 收藏、131 新书、196 典藏、165 影视、166 高分、197 飙升 |
| 礼物榜 | 4 | `rank_type=0/1/9/10`，独立接口 `/reading/ugc/praise/rank/v1/` |
| 听书（男/女） | 5×2 | 105 推荐、132 热播、133 高分、134 完本、201 听书；cell 返回榜名分别为 推荐榜/热播榜/高分榜/完本榜/听书榜 |
| 知识 | 9 | 123 推荐、124 高分、125 阅读、126 飙升、127 收藏、128 热搜、185 推荐V2、186 阅读V2、187 新书V2 |
| 经典 | 7 | 179 推荐、180 阅读、181 名著、182 影视、183 高分、184 新书、202 推荐V2 |
| 特色 | 1 | 156 抖音榜 |
| 分类子榜 | 3 | 108 新书榜、116 完本榜、135 推荐榜；按主分类过滤，默认 category_id=37（穿越）；`108` 在 0 时为空 |

验证记录：`research/audit/verify_all_ranks.txt`（脚本 `research/verify_all_ranks.py`）逐个请求 65 项，全部返回预期 `cell_name`；扩展榜用 `expected_cell_name` 做校验（显示名可带“知识·推荐榜”等前缀，服务端 `cell_name` 仍是裸榜名）。少数榜（如知识·高分、知识·热搜）当时返回书数很少或为 0，属动态/题材池大小，不代表请求失败。

分类子算法补充：

- `135` 推荐榜、`116` 完本榜、`108` 新书榜；H5 `rank-list` URL 还列出子算法 `111/104/115` 等。
- `108` 在 `category_id=0` 时返回 0 本，`category_id=37/511` 时返回 30 本；`116/135` 在分类 ID 下返回 30 本。
- 三个子算法现已作为独立 key 接入客户端/CLI/Web：`category_new_108`、`category_completed_116`、`category_recommend_135`；不显式传 `category_id` 时使用 catalog 默认值 37，显式传 0 才取全部（108 会为空）。

### 2.3 分页机制（纠正旧结论）

从 H5 bundle 与实测还原：

- H5 `cell/change` 封装参数包括 `client_req_type`（0 未知、1 刷新、2 加载更多、3 打开、4 其他）、`session_id`、`offset`、`limit`、`category_id` 等；返回 `data.cell_view.book_data`、`data.has_more`、`data.next_offset`、`data.session_id`。
- H5 页面把 `hasMore` 计算为“列表非空 && data.has_more”，因此页面从第二页起可能误以为到底；**直接请求可以继续按 `next_offset` 翻**。客户端/CLI/Web 现在按 `next_offset` + 去重判断，而不是盲信 `has_more`。
- 首屏 `has_more=false` 且 `next_offset=0` 的榜（追更、巅峰等）确实只有约 30 本；`offset` 超过后返回重复列表，代码不会继续。
- 初始 `has_more=true` 的部分榜可在第二页起继续：

| 榜 | 2026-12-16 实测可去重抓取数量（动态榜，会变化） | 备注 |
|---|---:|---|
| 男频推荐 `app_recommend` | 约 1000 本 | 约 34 页；末页后 `next_offset` 不再推进 |
| 男频完本 `app_completed` | 约 1400+ 本 | 页数为 50 左右 |
| 出版物推荐 `pub_recommend` | 约 799 本 | |
| 女频推荐 `female_recommend` | 约 435 本 | |
| 女频完本 `female_completed` | 约 260 本 | 后段有大量重复页，需去重 |
| 男频人气 `app_popular` | 首页 30，多页合计约 34–35 本 | 首屏 has_more=true，但后续重复率高 |
| 阅读/追更/巅峰等 | 约 30 本 | 首屏 has_more=false，无下一页 |

客户端 `app_rank_pages(..., pages=N)` 与 CLI `--pages` 已封装：首屏 `client_req_type=1`，后续 `client_req_type=2` 并携带 `session_id`；`--pages 0` 翻到无新书/无下一页（最多 100 页保护）。Web UI 的“加载更多（继续翻页）”按页请求合并去重，并容忍少量无新书页（连续两页无新书才停），避免人气榜/分类子榜的重复导致过早停止。

### 2.4 主分类过滤（此前完全未暴露）

`cell/change` 的 `category_id` 并非固定 0：

- 实测 `category_id=37`（穿越）、`511`（东方玄幻）时，阅读、推荐、完本、口碑、高分、黑马、人气、热评等返回与全部分类不同的书目；
- 追更、巅峰等榜忽略 `category_id`（返回与 0 相同）；
- `app_hotsearch` 在部分分类下可能返回空；
- `108` 新书榜只在非零 `category_id` 下返回书目；`116/135` 也支持分类过滤但后续分页重复较多；
- 分类列表来自 `cell_url` 内层 H5 URL 的 `category_ids`/`category_names`（男频示例：全部 0、穿越 37、系统 19、都市 1、现代言情 3、玄幻 7、古代言情 5、重生 36、架空 452、东方玄幻 511、打脸 522、奇幻仙侠 259、都市脑洞 262、科幻末世 8、玄幻脑洞 257、衍生 1079；共 16 项）。工具在每次榜单结果的 `categories` 字段返回解析后的列表。

CLI 新增 `--category-id`（0=全部），Web API `/api/ranks/app?...&categoryId=37`，Web 界面在 App 榜单结果右上角提供“主分类”下拉；切换分类后会重新请求首屏。

### 2.5 BookAlbumAlgoType 以外的榜单线索

`research/audit/rank_algo_enum.tsv` 保存完整算法枚举（从 0 Fixed 到 999 Mock）。本轮验证到的可用扩展大多落在 100–202 区间；更高值（如 700+ 的 VIP/Forum/Character/Comic 系列）属于其它业务 cell/页面（书籍详情、主题、漫画、活动等）的算法常量，本轮没有把它们硬接到榜单 cell，以免出现“算法名存在但语义不对应”的误接。`BookAlbumAlgoType` 中未在已知 cell 生效的算法（如 117–122、130、137、141–143、147、159–161、169–173、204–210、219–220 中部分）在 `extra_algo_probe.json` 保留返回 0 本/错误的记录，未纳入目录。

## 3. 分类体系

### 3.1 Web 分类树（继续作为最完整分类索引）

`GET https://fanqienovel.com/api/author/book/category_list/v0/?gender=1|0`：男频 155 项、女频 182 项，标签类型分主分类/主题/角色/情节；PUA 文本自动还原。新分类页的筛选 token 可作为落地页额外筛选，但不能替代该分类树的书目 ID 体系。

### 3.2 旧版 App 分类首页（`new_category/front/v/` 默认流程）

- 默认返回男生视图 194 张分类卡（`down_category`），字段含 `id/name/dim/tag/genre_type/book_type/description/cover`；
- 本轮确认旧版频道选择参数是 **`category_tab_v2`**，不是 `category_tab`：
  - `0/1/5` → 194 张（男频视图；`5` 与默认相同）；
  - `2` → 213 张（女生：双男主、现代言情、系统、双女主…）；
  - `3` → 55 张（女性、搞笑段子、中国史、名著解读…；对应音频/知识混合页）；
  - `4` → 39 张（中国名著、当代文学、经济管理、个人成长…；出版）；
  - `6/7` → 111 张（都市、神医、玄幻、战神赘婿…；男频另一频道）。
- `category_tab`、`query_gender`、`category_new_tab` 等单独传参不改变旧流程返回；上一轮误以为“分类首页所有参数都无效”，现纠正为“旧版用 `category_tab_v2`，新版用 `category_new_page_715=1` + `new_category_tab`”。

### 3.3 App 7.1.5+ 新分类页（`category_new_page_715=1`）

新分类页的完整结构、Tab 映射、9 个维度、原子结构和 token 示例已写入 `API_REFERENCE.md` 的 4.2.1 与 4.1 节，这里只列核心结论：

- **Tab**：请求参数 `new_category_tab` 与配置 `category_tab` 对应，默认 config 8 个 Tab 为 男生(1,type=7)、女生(0,type=8)、经典(9,type=2)、知识(10,type=3)、有声(3,type=4)、短剧(6,type=5)、漫剧(11,type=9)、漫画(5,type=6)；实测 `2`=出版、`4`=视频、`8`=全部 也可返回 cell 数据（但未在默认 config 中列出其 `new_category_type`）。
- **筛选维度**：每个 Tab 返回 9 个 cell（热门/主题/情节/角色/口碑/口味/状态/篇幅/时间）；每个 cell 含 `atom_data[]`，原子中 `category_data` 提供新 `category_id` 或过滤 token、深链 URL。女生 Tab 实测原子数为 27/42/81/23/3/5/3/5/2。
- **落地页**：使用 `category_new_page_715=1`、`category_type`（当前 Tab 的 config `new_category_type`）、`selected_items`、`selected_item_from_front_page`、`source=front_category` 请求 `new_category/landing/v/`；返回 `book_info/has_more/offset/order/selector/RankListSchema`。实测分类 326956014（穿越）在女生 Tab（type=8）返回 20 本、`next_offset=20`。
- **过滤 token**：状态 `creation_status_end/creation_status_loading/creation_status_3day_update`；字数 `word_num_gte300/gte100/50_100/under50/under20`；上架时间 `online_time_7d/half_year`；以及口碑/口味/角色等各维度的原子值。token 可放进 `selected_items`（组合用逗号）。
- **注意**：原子深链里的 `category_type` 偶尔与当前 Tab config 不一致（例如女生 Tab 第一个原子的深链仍写 7），客户端已用 config 的 `new_category_type` 覆盖，实际取书必须用 Tab 对应值。
- **分类子算法**：`cell/change` 的 `algo_type=108/116/135` 在 `category_id` 非零时可用；`108` 在 0 时为空。这解释了 H5 页面的 sub algo 列表（135/111/104/108/116/115），也说明“分类 × 榜单算法”是独立维度，不能仅靠 Web 分类树覆盖。

### 3.4 其它分类相关接口

- `GET /reading/bookapi/category_daily_ranklist/v1/`：实测返回**分类列表**，不是书目；参数 `category/category_id/category_id_list/rank_gender`。与 H5 页面显示的“分类按钮”用途一致。
- `GET /reading/bookapi/category/list/v/`：返回 13 个粗内容类型，非主分类树。
- `GET /reading/bookapi/new_category/cell/v/` 等路由在 DEX 中可定位，未发现需要单独接入才能拿到当前数据（当前 front + landing 已覆盖分类 Tab/筛选/书目）。

## 4. 详情、搜索与其它新接口

### 4.1 书籍详情

- `GET /reading/bookapi/detail/v1/?book_id=...`：匿名可用；实测 `7297316760233970688` 返回 217 个 `raw` 字段（书名、作者、简介、分类、状态、字数 1,879,524、评分 9.3、870 章、首末章、关联书号、榜单奖项等）。
- 工具 `FanqieClient.book_detail()` 和 CLI `info` 已接入；Web 服务新增 `/api/book?book_id=...`。
- 相关但未接入：`/reading/bookapi/multi-detail/v1/`（H5 参数 `book_id/from/book_type/source_page`）、`/reading/bookapi/detail/rank/v1/`（H5 参数带 `from=1`，返回 `data.bookList` 与 `see_more_schema`，更像“书籍榜单排名信息”）、`/reading/bookapi/detail/related_book/v1/`（示例书 `show=false`）。`plan/v1`（新书首秀）已在本轮 4.3 节接入。

### 4.2 搜索

- `search/suggest/v/`：参数 `q`，返回 `data.query_result` 与 `query_result_v2`（10 条联想，字段 `name/keyword/word_type/word_type_str/pic_url/extra_info`）。
- `search/tab/v/`：参数 `query/offset/tab_type`（`search_source` 可选），返回顶层 `search_tabs[]`。Book=3；`data[]` 是 cell，书目在 `book_data` 数组中（代码兼容对象/列表）。实测 `斗破` 首页 10 本，`has_more=true,next_offset=10`。**翻页需要同时携带第一页的 `search_id` 与 `passback`**；只传 `offset=10` 服务端会忽略并重复第一页。实测携带 `search_id=####3@20261216030545AC05BD3825673EA11441`、`passback=10` 后，第二页 10 本与首页交集 0，`next_offset=20`。
- 搜索 cell 可能带 `selector`（状态/字数/时间等）；工具保留 `selectors` 但未做搜索筛选 UI。搜索 tab 的 H5 模块枚举为 None=0/Common=1/Voice=2/Book=3/Topic=4，工具默认使用书籍 tab，其它 tab 透传整数。
- 工具已接入 `search`（含 `--suggest`、`--offset/--search-id/--passback`、`--pages`、`--limit`、`--download`），Web API 新增 `/api/search`（支持 `searchId/passback`）；Web 界面新增独立“搜索”页，书籍搜索/联想/加载更多均已浏览器实测。

### 4.3 新书首秀与按书推荐

- `GET /reading/bookapi/plan/v1/?scene=10&from=pk_new_book`：匿名返回 1 个“新书首秀”cell（`cell_id=6790272577643216909`），30 本；客户端 `plan_books()`、CLI `recommend --source plan`、Web `/api/recommend?source=plan` 与推荐流页面均已接入。
- `GET /reading/reader/recommend/book/`：请求模型 `GetRecommendBookRequest`，实测参数 `book_id/book_num/offset/enable_page=1`（可选 `session_id`）。返回 `data[]` 书对象、`has_more/next_offset/session_id`；5 本页的第二页 `offset=5` 与首页无交集。客户端 `book_recommendations()`、CLI `recommend --source book --book-id ...`、Web `/api/recommend?source=book&bookId=...` 与推荐流页面“按书推荐”（支持加载更多）均已接入。
- 其它探测：`lastpage/recommend/v1` 返回 `100201 fail`；`bookshelf/recommend/v1` 匿名 `recommend_data=null`；`/app/book/recommend_info/v1` 要求登录；`recommend_data_plan/v1` 返回空对象；`surl/recommend/v1` 返回空字段结构；`detail/related_book/v1` 示例书 `show=false`；`ranklist/sequence|random/v1` 返回 `PARAM_INVALID`；`category/booklist|newbooklist/v1` 猜测参数返回空数据。上述未接入。

### 4.4 其它已定位但没有匿名验证的路由

见 `research/audit/service_routes.tsv` 与 `route_to_service_methods.txt`。按业务归纳：

- **账号/登录态**：书架、阅读进度、个人推荐、礼物活动、作者后台（`/reading/bookapi/bookshelf/...`、`/reading/user/...`、`/reading/reader/...` 的个人化接口）；
- **社区/评论**：`/reading/ugc/...` 下评论、段评、话题、书圈、粉丝榜；其中 `praise/rank/v1` 礼物榜匿名可用，但 `fan_rank/list/v1`、`activity/get_rank/v` 等未验证；
- **阅读器**：`/reading/reader/batch_full/v` 用于已接入的下载链，其它推荐/阅读进度路由未接入；
- **其它榜单/序列**：`/reading/bookapi/ranklist/sequence/v`、`category/booklist/v` 等仅在静态层定位；
- **旧 H5/直播/漫画/视频/短剧接口**：`service_routes_preview.txt`、`service_routes_reader.txt` 中可查，不在本次读书主线接入范围。

这些接口“存在”由 DEX 路由/模型与部分 H5 代码证实，但匿名可调用性、参数、风控要求未逐项实测；报告不把它们计为可用能力。

## 5. 工具/文档/界面更新清单

- `fanqie_api.py`：
  - `app_rank_books` 新增 `session_id`、`client_req_type`、`category_id`；返回 `session_id`、`rank_page`（含 `categories/main_algos/sub_algos`）与 `categories`；校验 `expected_cell_name`；
  - `app_rank_pages` 连续翻页 + 主分类参数 + 礼物榜分页；`app_rank_catalog` 65 项；分类子榜 `default_category_id` 默认值；
  - `app_category_front_new`；`category_books` 新参数（`category_type/category_new_page/selected_items/selected_item_from_front_page/source/algo_type/session_id/client_req_type`）；
  - 新增 `book_detail`、`search_suggest`、`search_books`、`plan_books`、`book_recommendations`。
- `fanqie_cli.py`：`rank --pages/--category-id`、扩展榜与分类子榜、`categories --source app --app-mode new --tab`、`category-books --app-new-page/--category-type/--selected-items`、`info`、`search`（含 `--pages` 与 `--search-id/--passback`）、`recommend --source plan|book ...`。
- `web_server.py`：`/api/ranks/app` 支持 `categoryId/sessionId/clientReqType`（缺省 categoryId 用 rank 默认值）；`/api/category/books` 支持 `categoryNewPage/categoryType/selectedItems/selectedItemFromFrontPage/frontSource`；`/api/recommend` 支持 `source=plan|book`；新增 `/api/book`、`/api/search`、`/api/categories?source=app&mode=new&tab=N`。
- `web/app.js` / `style.css`：10 组 65 项 App 榜单展示、加载更多、主分类下拉、分类子榜默认分类；新增独立“搜索”页、“App 新分类”页；推荐流新增“新书首秀/按书推荐”；新增 `.suggest-*` / `.appcat-*` 样式。
- 测试：`tests/test_offline.py` 校验 65 项目录/扩展组/分类子榜默认值；`live_smoke.py` 覆盖翻页、扩展榜、分类过滤、分类子榜、新分类页/落地页、详情、联想、搜索、新书首秀、按书推荐；`web_smoke.py` 覆盖 Web 分页 API、新分类页/落地页 API、详情/搜索 API、推荐流新来源和下载取回。
- 文档：`README.md` 与 `API_REFERENCE.md` 已更新；`docs/web-ui.png` 仍是较早截图（实际页面已增加搜索/App 新分类/推荐来源，建议按当前页面重拍）。
- 浏览器验证（2026-12-16，本地 8765）：65 个榜单 chip/10 组正确渲染；分类子榜“分类·新书榜”默认 category_id=37、30 本；推荐榜加载更多后 60 本；阅读榜主分类切换 37 后首本变化；扩展榜“经典·名著榜”可打开；搜索页书籍搜索 10 本/联想 10 条；App 新分类页 8 个 Tab/9 个维度，切女生 Tab 后选中“穿越”、20 本；推荐流“新书首秀”30 本、“按书推荐”10 本且可加载更多；console 无报错。

## 6. 仍存在的未知/边界

1. **动态数据**：榜单书数、排名、分类 atom 数量会随时间/设备 IID/活动变化；上文的 1000+/1400+/799 等是当天观测值，不是稳定上限。
2. **未完整测试所有算法 × 分类 × 性别组合**：已接入 65 项和一组主分类，但 `BookAlbumAlgoType` 有 100+ 项，部分属于其它业务 cell 或需要活动参数；未在未知 cell 上盲试所有组合。
3. **隐藏 Tab 的 `new_category_type`**：出版(2)/视频(4)/全部(8) 可返回 front 数据，但默认 config 没有给出其 `new_category_type`，需其它页面/网络证据才能完整接入；已接入的 8 个 Tab 都来自 config。
4. **登录/风控接口**：未验证；不能承诺匿名可用。
5. **Web UI 仍有未图形化项**：搜索、App 新分类、新书首秀、按书推荐已加入；但 `info` 的 217+ 字段完整详情、`multi-detail`、`related_book`、`plan` 其它 scene、搜索筛选器（selector 多选）仍只在 CLI/API/报告层，未做 Web 页面。Web 搜索结果页和 App 新分类页在窄屏下的布局也未做专门响应式调优。
6. **主分类过滤并非全榜生效**：追更、巅峰等忽略；`category_id` 的可用性取决于算法，UI 下拉对所有榜显示，选中后是否变化以服务端为准。
7. **JADX 失败原因未查明**：单类反编译超时；未继续重试，因为 DEX 解析已足够支撑本轮还原。
8. **H5 bundle 只覆盖榜单页及公共 API 库**：其它 WebView 页面（搜索、分类落地页等）前端未逐页抓取；本报告的分类/详情/搜索参数来自 DEX 模型和 App API 实测。

## 7. 证据文件索引（均在 `research/audit/`）

- 路由：`service_routes.tsv`、`all_routes_full.txt`、`service_method_map.tsv`、`route_to_service_methods.txt`、`service_routes_core.txt`、`service_routes_reader.txt`、`service_routes_preview.txt`
- 模型：`model_fields_1.txt`、`model_fields_2.txt`
- 类索引：`class_index.tsv`
- 枚举：`rank_algo_enum.tsv`
- 榜单验证：`extra_algo_probe.json`、`verify_all_ranks.txt`（65 项）、`rank_extra_probe.txt`、`test_rank_pages.json`
- 推荐探测：`recommend_api_probe.txt`（新书首秀/按书推荐/其它推荐接口的原始探测）
- 搜索翻页探测：`search_pagination_probe.txt`（仅 offset 重复首页，携带 search_id/passback 后交集 0）
- 分类新页：`front_new_page_715.json`
- H5：`h5/rank-list.html`、`h5/script_0*.js`、`h5/chunk_*.js`
- 其它：`asset_routes.txt`、`hosts.txt`、`keyword_strings.txt`、`url_inventory.txt`、`summary.json`

复现入口（按需运行，部分需联网/APK）：`research/extract_all_dex.py`、`research/verify_all_ranks.py`、`research/probe_rank_boundary.py`、`research/probe_category_cell_urls.py`、`research/probe_extra_algos.py`、`research/probe_front_params.py`、`research/probe_category_tabs.py`、`research/probe_new_landing.py`、`research/probe_discovery_apis.py`、`research/probe_recommend_apis.py`、`research/fetch_h5_rank.py`、`research/js_context.py`。

## 8. 2026-12-24 新 APK 7.4.9.32 增补审计（摘要）

- **新目标身份**：`novelapp_43536163a_v1327_74932_74932_8f2b_1797335994.apk`，SHA-256 `9d201cb3315a529069b9b04572567bc9467b3789b7587c1c4458e6b6e6db57a5`，`com.dragon.read` 7.4.9.32（74932），26 个 DEX；原 APK 未修改。
- **新静态证据**（`research/audit/new_apk/`）：`comment_related_routes.tsv`、`comment_route_strings2.txt`、`comment_time_fields.tsv`、`comment_time_chinese.tsv`、`routes_all.tsv`、`comment_classes.tsv`、`bookcomment_models.txt`、`bookcomment_kmp.txt`、`bookcomment_kmp_classes.tsv`、`getcommentlist_req.txt`、`getcommentlist_details.txt`、`comment_enums.txt`、`methods_last_update.txt`、`methods_score_comment.txt` 等；脚本 `research/audit_new_strings.py`、`research/find_new_classes.py`、`research/find_new_method_refs.py`、`research/probe_book_comment_live.py`。大体积临时 DEX 解包目录已清理。
- **新匿名接口**：`POST /novel/commentapi/comment/list/<book_id>/v1/`（`comment_source=1, server_channel=6, group_type=1, comment_type=2, aid=1967`，`sort=1` SmartHot / `3` TimeDesc；`GetCommentListRequest` 字段序列名与枚举由 DEX `<clinit>` 还原）。返回 `score_cnt`（点评人数）、`score_text`、`common_list_info.total`（书评条数）、`data_list[].comment`。
- **新详情时间**：`create_time`（创建）、`last_publish_time`（App 最近更新）、`last_chapter_update_time`（末章更新）、`creation_latest_finish_time`（完结）、`first_online_time`（渠道映射，取最早值）；旧 CLI 把 `first_online_time` JSON 映射误当单个“首发时间”展示，已纠正。
- **口径纠正**：`comment_count/total` ≠ `score_count`；`latest` 排序返回的 `total=0/score_cnt=0` 是未计算统计，客户端置 `null`+`stats_available=false`；`comment_count` 未按用户去重，不称“独立评论人数”；书评数字随实时新增变化（示例《丹经，丹道，丹圣！》81,062→81,063 人点评、11,508 条书评；《十日终焉》1,919,767→1,919,803 人点评、445,400→445,403 条书评，观测于 2026-12-23/24）。
- **产品同步**：核心 `fanqie_api.py`（`_app_post_json`、`book_time_fields`、`normalize_comment`、`book_detail(include_comment_summary=...)`、`book_comments`、`book_comment_summary`）；CLI `info`/`comments`；Web 详情弹窗（时间、点评人数、书评条数、书评列表、智能热门/最新排序、加载更多）+ `/api/book/comments` + `/api/meta` 目标版本 7.4.9.32；MCP 0.2.0（11 工具，新增 `book_comments`，`book_detail` 新字段/`include_comments`）；Skill 与 DSH bundle 源同步。
- **验证**：`tests/test_offline.py` 11、`tests/live_smoke.py` 全部通过、`tests/web_smoke.py` 全部通过、`tests/test_mcp.py` 5 项通过；真实浏览器 1440×900 证据 `docs/web-ui-reviews.png`；日志 `research/audit/new_apk/live_smoke_run.txt`、`web_smoke_run.txt`。原始书评 JSON 落盘在 `research/audit/new_apk/raw/`。
- **完整细节**：[docs/APK_74932_REVERSE_AUDIT.md](docs/APK_74932_REVERSE_AUDIT.md)。

## 9. 2026-12-24 续作：书架 / 性能 / UI / “小黑屋”审计

- 完整报告：[docs/SHELF_AND_PERFORMANCE_AUDIT.md](docs/SHELF_AND_PERFORMANCE_AUDIT.md)。
- **“小黑屋”**：新 APK 搜索到的“小黑屋”字符串仅为任务/激励文案（“关小黑屋中”）；书籍下架在 App 内叫“已下架/全面下架”，对应 `BookStatus.OFFLINE=3`。未发现匿名可用的“小黑屋书库/下架全文”接口。个人书架路由（`/reading/bookapi/bookshelf/list|info|del/info/v1/` 等）是登录态接口；匿名探测只返回空骨架，不返回任何人的书架。App 下载列表有“已下架 · 已下载%d章 · %s”本地展示与缓存清理逻辑，但不能当作绕过下架的可读全文接口；登录态真实行为未验证。
- **性能**：阅读 API 改用新 APK 主机 `api5-normal-sinfonlinea.fqnovel.com`；Web 后端新增短 TTL 缓存（榜单/详情/分类书目 45s、搜索 30s/联想 120s、推荐 45–60s、书评 60s、分类树 300–600s），`refresh=1` 可绕过；重复访问实测由约 1.4–2.5s 降至约 3–6ms（第一轮样本；第二轮 keep-alive 复测见第 10 节）。下载链主机保持 `sinfonlinec`。
- **UI**：新增 `web/theme.css` 深色 Obsidian 工作室主题；榜单选择器折叠为首屏摘要；书卡收藏标记；空徽标隐藏；全组件深色/响应式；截图 `docs/web-ui-redesign-rank.png`、`docs/web-ui-bookshelf.png`、`docs/web-ui-shelf-detail.png`。
- **本地书架**：`bookshelf_store.py` + `bookshelf/`（shelf.json、snapshots）+ `downloads/` 离线 TXT；Web API/弹窗操作条/“我的书架”页面；CLI `shelf list|add|get|remove`；MCP 第 12 个工具 `local_bookshelf`（list/add/get/remove/save_offline）。移出书架保留已下载 TXT；上游失效保留本地快照并标记错误，不编造内容。
- **测试**：离线 14 + live 29 + Web 52 + MCP 6 = **101 项通过**；证据见 `research/audit/new_apk/web_smoke_run_optimized.txt`、`live_smoke_run_optimized.txt` 及报告。

## 10. 2026-12-24 第二轮：打开作品闪烁修复 / 聚合接口 / single-flight / gzip+ETag

- 完整记录：[docs/SHELF_AND_PERFORMANCE_AUDIT.md](docs/SHELF_AND_PERFORMANCE_AUDIT.md) 第 7 节。
- **打开作品闪烁（已修复）**：根因是打开/详情加载/书评加载/排序/加载更多等多个异步点都调用 `renderModal()` 全量替换 `modalRoot.innerHTML`，每次都新建 `.modal-card`，触发 `.modal-card { animation: modal-in .2s ease both; }` 重播（浏览器探针：650ms 内 `animationstart` 记录 `modal-in` 3 次）。修复为 `modalShellHtml()` 一次挂载 + `updateModalRegions()` 只 patch 变化 slot（封面 `<img>` 不重建、保留滚动/输入）；修复后 `modal-in` 仅 1 次、`.modal-card` 节点 identity 不变，切“最新书评”/加载更多后仍 1 次。
- **聚合接口**：新增 `GET /api/book/overview?bookId=...&sort=smart&count=10&cursor=0[&refresh=1]` → `detail + comments + shelf_entry`；服务端 `ThreadPoolExecutor(2)` 并行取详情与书评，单边失败写 `detail_error/comments_error`，都失败才 502；Web 弹窗首开只发这一个请求。
- **并发去重**：`Discovery.cached` 同 key 并发未命中只放行一个 loader（single-flight），等待者复用结果；`refresh=1` 直连上游、不加入旧在途请求；`/api/health` 升 version 2.1 并带 `cache` 统计（测试：4 线程 → loader 只调 1 次、waiters=3）。
- **静态/传输**：`/static/...?v=...` 支持 ETag、`If-None-Match`→304、gzip（app.js 128,760→30,166 字节，−76.6%）、`Cache-Control: public, max-age=31536000, immutable`；未版本化资源/HTML `no-cache`；JSON ≥1KB 按 `Accept-Encoding: gzip`（`/api/meta` 7,506→1,467 字节，−80.5%）。
- **复测数字**（`research/bench_web_cache.py`，keep-alive 本机回环，2026-12-24 17:14 左右，JSON observed_at 17:13:52）：App 推荐榜冷 1.084s/热 0.6ms、详情 0.231s/0.6ms、书评 0.360s/0.5ms、搜索 1.472s/0.6ms、首页推荐 2.090s/1.4ms、overview 0.393s/1.6ms；弹窗冷路径旧两请求 0.573s → 新聚合 0.392s；热路径 1.0ms vs 1.6ms（同量级）。**冷仍走上游 0.2–2.5s；缓存是 Web 进程内 TTL（30–600s、`refresh=1` 绕过），不跨进程、不落盘，CLI/MCP 不共享；第一轮 3–6ms 为另一时段/每次新建连接取样，新建 TCP 回环偶发约 14ms 开销。**
- **测试**：离线 14 + live 29 + Web 62 + MCP 6 = **111 项通过**；证据 `research/audit/new_apk/web_smoke_run_round2.txt`、`live_smoke_run_round2.txt`、`mcp_test_run_round2.txt`、`web_cache_bench_round2.json`。经验已写入 `AGENTS.md` 与 `apk-to-product` skill（§1.2、§8.2、§9、§11.2 与案例第 8 节）。

## 11. 2026-12-24 P0 Agent 交付改造（FQ-AGENT-001 v1.0）

- **范围与结论**：按 [docs/FANQIE_AGENT_DELIVERY_SPEC.md](docs/FANQIE_AGENT_DELIVERY_SPEC.md) 完成 P0 的 **A01–A16**，并签收为 1.0.4；随后按 [docs/FANQIE_AGENT_P1_P2_SPEC.md](docs/FANQIE_AGENT_P1_P2_SPEC.md) 完成 **P1/P2**，最终发布 **1.2.0 / MCP 0.5.0**（该版本经维护方 R01 独立验收发现三处缺陷，已由 **1.2.1 / MCP 0.5.1** 返工取代；1.2.0 原件与历史报告保留）。P0/1.0.4 签收与宿主记录保留为历史，已由 FQ-AGENT-002 取代。匿名接口范围未变，未修改 APK 或原项目。完整矩阵、实际命令、哈希与脱敏证据见 [P0 交付报告](docs/AGENT_DELIVERY_REPORT.md) 与 [P1/P2 交付报告](docs/AGENT_P1_P2_DELIVERY_REPORT.md)。
- **两个发布包**：`dist/fanqie-agent.zip`（现行标准版 **1.2.2**，MCP **0.5.2** + 唯一纯说明 Skill `fanqie-novel`；无 CLI/Web/源码仓库）与 `dist/fanqie-cli-skill.zip`（现行兼容版 1.2.2，自包含 CLI Skill `fanqie-novel-api`；仅无 MCP 或明确 CLI 时使用）。1.2.0 原件与哈希保留在 `research/audit/agent_p1_p2/rework_1.2.1/original_1.2.0_dist/`。两者带独立 manifest，`dist/SHA256SUMS.txt` 为校验值；`tools/build_agent_packages.py --check` 为只读验包。1.2.2 的修复、回归与宿主补验见 [1.2.2 验收记录](docs/FANQIE_AGENT_P1_P2_ACCEPTANCE_1.2.2_R03.md)。
- **代码变更**：新增 `fanqie_paths.py`，统一 MCP/CLI/Web/兼容 Skill 的 `FANQIE_BOOKSHELF_DIR`、`FANQIE_DOWNLOAD_DIR` 与“显式参数 > 环境 > 原默认”解析，保留旧默认和明确相对值语义；MCP 0.5.0 保留原 12 工具的参数 Schema、默认值与返回字段，新增 `export_books`、`download_job`、`batch_book_detail` 共 15 工具，`save_offline` 失败标 `offline.status=failed` 不标 `ready`。第二轮 A12/A16 增加同目录临时文件原子提交与公开错误递归脱敏，旧成功 TXT 在写入/提交异常时逐字节保留；第三轮将 A16 路径处理限定到错误/异常/历史诊断字段并修复括号目录名残留；第四轮改为新异常按类型/错误码结构化转译、历史诊断无法可靠判断边界时整条安全降级，覆盖 8 组目录的 72 次标记检查，业务元数据保持原文。P1 增加 `agent_exports.py`（同进程快照、字段白名单、确定性 JSON/CSV 单文件与原子写入）、`download_jobs.py`（持久化后台任务、跨进程锁与取消竞态）；P2 增加 `detail_projection.py`（字段白名单、单/批量投影、按需统计与部分失败）。旧 catalog 键保持，新增投影字段与批量默认字段说明；0.2.0 基线其余字段逐项对照相同。
- **宿主与浏览器验证状态**：1.0.1 的真实 DSH 重载、同会话 `mcp__fanqie__catalog`/`app_rank`（0.3.1）、连接器 UIA 与标准 Skill 加载作为历史证据保留，已由 FQ-AGENT-002 取代；1.2.0 重建后核对已安装 bundle 仍为源目录 symlink，八个核心文件与源一致，并从安装 cwd 直接启动真实 stdio，initialize/catalog 返回 0.5.0、15 工具、10 组/65 key，`app_rank` 返回 3 条，标准 Skill 源/安装哈希一致。旧版已备份到 `~/.dsh/agent-delivery-backup/20261224-p0/skills/fanqie-novel-api`。**真实第三方 Codex CLI 0.177.4 的自然语言有/无 MCP 两场景因隔离环境未登录而受阻，不能记通过；真实 Chromium 的 1.2.0 核心流程仍待最终复验，不把 P0 历史浏览器轨迹当作本轮证据。** 证据在 `research/audit/agent_delivery/`（`host_dsh_verification.json`、`installed_copy_verification_1.2.0.json`、截图与 `final_*.txt`）及 `research/audit/agent_p1_p2/host/`；第三方与浏览器最终状态以 [P1/P2 交付报告](docs/AGENT_P1_P2_DELIVERY_REPORT.md) 为准。
- **最终实跑**：离线 14/14、live 29/29、Web 62/62、MCP 6/6（旧四层 111 项）、交付回归 23/23、P1 合同 52/52、P2 合同 24/24，强制套件合计 210 项均退出 0、无跳过；另运行导出 17、任务 23、投影 35 个单元测试，共 75 项通过；构建只读校验退出 0。制品哈希见 `research/audit/agent_delivery/package_hashes.json`。调试原始 JSONL、临时 Cookie/auth 与开发日志未进入证据或交付包。

## 12. 2026-12-25 P1/P2 文档合同校正（FQ-AGENT-002）

本节只校正当前用户文档与实现合同，不改动上文历史审计原文。权威为 [P1/P2 规格](docs/FANQIE_AGENT_P1_P2_SPEC.md) 与 `fanqie_mcp.py`、`agent_exports.py`、`detail_projection.py`、`download_jobs.py`。

- **工具数**：MCP 0.5.2 为 **15 个工具**（0.5.0 同为 15 个），不是 12 或 14；新增 `export_books`、`download_job`、`batch_book_detail` 的名字与参数合同自 0.5.0 保持兼容。
- **多页返回**：`search` 多页顶层为 `books`，`book_comments` 多页顶层为 `comments`；停止原因在 `page_summary.stop_reason`，不是顶层 `items/stopped_reason`。
- **导出合同**：`export_books` 仅接受 `snapshot_id/format/filename/overwrite/allow_partial`；没有 `mode/query_snapshot/output_dir/formats/fields/filename_stem`。prepare 支持 `app_rank`、`web_rank`、`app_category_books`、`web_category_books`、`search(mode="books")`、`recommend(source="book")` 与 `batch_book_detail`，不支持 `book_comments`。
- **快照边界**：每份最多 1000 行、紧凑 UTF-8 JSON 最多 4 MiB；实例内最多 8 份、10 分钟过期。正常空结果可导出；部分结果默认拒绝，须显式 `allow_partial=true`。超限不截断、不写文件。
- **P2 白名单**：默认组 `book_id,title,author,category,status,score,score_count,comment_count`；规模组 `word_count,word_count_text,read_count,read_count_text,read_count_all,all_bookshelf_count,chapter_count`；时间组 `created_at,updated_at,updated_at_source,last_chapter_update_at,first_online_at,finished_at`。
- **MCP 目录**：`FANQIE_BOOKSHELF_DIR`、`FANQIE_DOWNLOAD_DIR`、`FANQIE_EXPORT_DIR`、`FANQIE_JOB_DIR`；默认分别为服务入口旁 `bookshelf/`、`downloads/`、`exports/`、`jobs/`。导出无目录参数，任务状态目录与 TXT 输出目录分离。
- **宿主状态**：正式包直连 stdio 已验证 15 工具与 `catalog`；真实第三方 Codex CLI 自然语言两场景因隔离环境未登录受阻，未通过；1.2.0 真实浏览器与 DSH 新会话/连接器最终状态以交付报告为准，不能沿用 P0 历史“已通过”结论。

## 13. 2026-12-25 FQ-AGENT-002 R01 返工：1.2.1 / MCP 0.5.1

本节记录 R01 三处缺陷返工与主动同类问题排查，不修改上文历史审计原文；完整命令、矩阵与证据索引见 [1.2.1 返工报告](docs/AGENT_P1_P2_REWORK_1.2.1.md)。

- **三处缺陷关闭**：B04 书评游标在页数上限处回环（`0→A→0`，`pages=2`）改为在交出下一游标前先查已访问状态，`stalled/partial=true/resume=null`、2 次请求且不多请求确认页，正常 `page_limit`/`exhausted` 不变；搜索采用同一显式已访问检查与严格前进。B06/B07 六个列表来源快照只从本次实际返回、已按 `detail` 裁剪的 `books` 建立（`_returned_books`），`brief` 未返回字段 JSON 为 `null`/CSV 为空，不从内部完整对象补回，合法 0 值/顺序/重复保持，36 组合导出矩阵逐字段回读通过。B01 `search(mode="suggest")` 省略 `pages`、显式 `pages=1`、显式 `prepare_export=false` 等价且各一次上游请求；仅多页/导出非法值零上游拒绝，旧错误“拒绝 pages=1”断言已纠正。
- **同类问题一并修复**：只读审计 `research/audit/agent_p1_p2/rework_1.2.1/audit/similar_issues_review.md` 发现 S1–S6，均已修复并新增回归：S1 Windows 只读第二实例轮询与 owner 原子替换任务记录的共享冲突（读写两侧有限重试；进度写失败不再误取消、不永久毒化存储，读侧不再瞬时漏任务）；S2 `web_rank` 显式 `rank_version=""` 被拒；S3 四个单页导出 `resume` 与 `page_summary.resume` 不一致、缺 next_offset 误判 `page_limit`、分类 resume 丢过滤；S4 真实 `fanqie_api.app_rank_pages` 的 `exhausted/empty_page/missing_state/stalled/no_new_items` 同类停止与 resume 边界；S5 导出在途被 LRU 淘汰的快照仍写文件（改为复查成员、`unknown_snapshot` 不写）；S6 Schema/描述层对 `include_raw` 单页、`fields` 默认、严格 Tab、`download_job` action 参数的文字澄清。`app_rank_pages` 顶层 `has_more` 在不可续/终止停止时为 false；仅在 `page_limit`/可重试失败保留 resume。
- **最终制品**：`dist/fanqie-agent.zip` 131,352 字节 SHA-256 `81cc8b39c641d23252af4e2a14b289278325055e249338b85ac0e596444f1359`；`dist/fanqie-cli-skill.zip` 100,387 字节 SHA-256 `4a98724a949eb306b015a2aecbc595a21680ee2a2cb7293389923623bb5f8b60`；清单与 `SHA256SUMS.txt` 见 §9 返工报告。1.2.0 五件原件与历史报告保留未改。
- **最终自测**：隔离副本 10 套 **324/324 通过、0 失败、0 跳过**（307 基线全部保留 + R01 11 + 同类 6；p1 74、delivery 23、p2 31、exports 20、jobs 30、projection 35、offline 14、live 29、web 62、mcp 6）；两套旧回归/历轮附录含 A01–A16、72 次路径检查、R1/R2 全通过。隔离两次重建与正式 `dist/` 字节一致（`migration/rework121_results.json`，8 子项全通过）；正式 ZIP 隔离解压真实联网小样本 22/22 通过（`live/formal_zip_live.json`）；原维护方 `probe.py`/`sources.py` 未修改并在最终 ZIP 隔离解压重跑，B04/B06/B07/B01 关闭条件全部满足（`after/probe_after.json`、`after/sources_after.json`）。隐私/宿主证据见返工报告 §8 与 `final/privacy_audit.json`；最终仅实施方自测结论，签收由维护方对正式 1.2.1 ZIP 的独立验收决定。

## 14. 2026-12-25 礼物榜导出与续页修复

1.2.2 / MCP 0.5.2 保留原 15 个工具和参数合同。礼物榜按 `page_index` 翻页。单页正常取到书目且还有后页时，`prepare_export=true` 返回可直接导出的快照，`page_summary.resume` 指向下一页。普通榜仍按 `offset` 翻页。可选参数缺失时省略该键，续查时不要传入 `null`。 本次核验结果见 [R03 验收记录](docs/FANQIE_AGENT_P1_P2_ACCEPTANCE_1.2.2_R03.md)。
