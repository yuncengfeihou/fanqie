# 番茄小说 App 7.4.9.32 榜单 / 搜索 / 作者 / 书荒只读盘点

- 盘点日期：2026-12-31（Asia/Shanghai）
- 目标 App：`com.dragon.read` 7.4.9.32（versionCode 74932）
- 设备：MuMu 12，Android 12，`900x1600 @ 240dpi`（匿名态；`is_android_pad_screen=1`）
- 结论状态：**只读盘点完成；未改产品代码，未改历史验收报告、探针或夹具；尚未开始实施。**
- 本轮产出：本报告、可复现匿名探测 [`probe_surfaces.py`](probe_surfaces.py) / [`probe_surfaces.json`](probe_surfaces.json)。
- 原始抓包在 `fanqie-api/.cache/app_capture/`（已 gitignore）；截图在 `shots/`（含 UGC，未入库，仅本机查看）；本报告不收录令牌、设备标识、用户资料、正文或评论原文。

> 证据口径：本文的“已确认”均来自 **74932 真实 App 请求（mitmproxy 匿名抓包）** 与 **匿名直连复测**；JADX/REA 只用于解释请求字段和模型。旧 74732 审计与静态候选路由仅作对照，不把“存在路由”写成“App 当前在用”。

---

## 0. 结论摘要（先看）

1. **App 当前“完整榜单”不是一条新路由，而是旧的 `bookmall/cell/change` 接口换了新的 cell 与参数。**
   - 新参数：`cell_id=7098235271900037133`、`web_page_key=common-rank-list-v1`、`main_algo_type`（11 项）、`main_algo_name`、`genre_tab`、`tab_type=2`、`list_type=daily` 等。
   - 响应：`cell_name=排行榜`、`cell_operation_type_text=完整榜单`；榜单内容在 `cell_data`（旧实现读 `book_data`，不兼容）。
   - 顶部分类 6 个：小说、出版、短剧、漫剧、听书、短篇；小说 11 项：推荐 101、完本 100、新书 108、书友 207、追更 109、黑马 102、巅峰 200、书荒 208、礼物 188、阅读 111、作者 205；出版 7 项：热门 210、热搜 214、影视原著 211、典藏 196、知识 212、名家 213、飙升 197。
   - 新榜与现有 65 榜不是同一套：新 cell、新参数、新算法 ID；旧榜保留为“扩展/历史研究榜”，不能和新“完整榜单”混成一套。实测 101/100 新旧首屏不同，111 首屏一致，200 为嵌套月榜结构。

2. **搜索筛选参数已确认：`selected_items`，逗号分隔的 selector ID。**
   - 搜索响应 `search_tabs[0].selector.rows` 驱动三行：更新状态 6 项、字数篇幅 9 项、排序 3 项。
   - 实测 `selected_items=creation_status_loading,word_num_gte100,sort_score` 会生效；过滤后翻页用 `search_id + passback + offset`，实测两页无重叠。
   - 现有 `search_books` 只传 `query/offset/tab_type/search_source/search_id/passback`，**没有接入筛选**。

3. **“分类榜”不是 App 新分类页，也不是独立榜单接口。**
   - 搜索联想里的“女强 [分类]”是带 `tag=["分类"]`、`word_type=4`、`word_type_str=short_play_category` 的联想项；点击后 App 调用 `search/tab`，把该联想项的 `search_source_id` 一起传入（`clicked_content=auto`），得到按算法排序的标签书单。
   - 没有观察到 `search/rank_list` 或 `ranklist/sequence` / `ranklist/random` 被当前 App 调用；不能把它们写成已确认。
   - App 新分类页是 `new_category/front`（男生/女生/听书/出版/短剧/漫画 + 热门标签/主题/角色/情节），现有 `categories(source=app_new)` 已覆盖，**不要把它当“分类榜”**。

4. **作者作品接口已确认：`author_book/get`，`user_id` 必须是 `2_<AuthorId>`。**
   - 作者榜返回原始 `AuthorId`（如三九音域 `6981651790227838222`），作者页请求 `user_id=2_6981651790227838222`。
   - 直接传裸数字 `698...` 返回 `total=0`；传 `uid`/`author_id` 返回 `PARAM_INVALID`。
   - `offset/count` 有效；三九音域 `total=3`，`count=2` 时第 1 页 2 本、`has_more=true`，第 2 页 1 本、`has_more=false`。

5. **书荒广场：书荒榜是 14 个话题的名次榜，话题详情 + 热读榜 + 帖子分页已确认；完整“广场混合流”尚未抓到。**
   - 书荒榜：`algo_type=208`，`cell_data` 14 项，`has_more=false`、`next_offset=0`；每项是 `topic_data`（含 `topic_desc` 的 `comment_count/with_book_count/visit_count`）。
   - 话题详情：`topic/content`；书友热读榜：`rank_book/get`（10 本）；帖子：`novel_comment/topic`（`comment_cnt`、`has_more`、`next_offset`、`session_id`，`sort=smart_hot`、`tag_id=1`）。
   - `forum/square` 返回的是“全部圈子/最近浏览/我订阅的”圈子列表（推荐 18 个圈子），**不是**截图里的综合/书荒/讨论/创作帖子流；后者候选为 `forum/get_mixed` / `forum/square_cell`，尚未抓到。

6. **当前“完整榜单”小说 11 项，与您此前截图 14+ 的差异尚未复现。**
   - 7.4.9.32 在 900x1600@240（pad=1）与 480dpi 手机密度（pad=0）下均为 11 项；未见 pad 开关导致 11/14 差异。
   - 可能是旧版本、AB 或频道差异；本轮未登录、未改账号/渠道，不能确认 14+ 来源。需要您那张截图对应的 App 版本或再核对。

---

## 1. 方法与证据链

| 步骤 | 做法 | 证据 |
|---|---|---|
| UI 盘点 | ADB 截图 + 点击走查“完整榜单/作者榜/作者页/书荒榜/话题/广场/搜索/分类” | `shots/01`、`14-*`、`15/16`、`22/24`、`31/38`、`39`、`42`、`49-55`、`59`、`63`、`74`、`76`（本地） |
| 真实请求 | mitmproxy 12.3.2，仅抓 `fqnovel.com` 的 `/reading/`、`/novel/`、`/api/`、`/author/`、`/user/`；匿名态，无登录 | `.cache/app_capture/requests.jsonl`（原始，未入库） |
| 字段定位 | JADX 1.5.7 / REA `inspect_android_class` 查 `GetSearchPageRequest`、`GetForumSquareDataRequest` 等 | REA 工具结果（JADX 类结构）；未修改 APK |
| 匿名复测 | 直接 `FanqieClient._app_get` 调用新接口；不写 App 数据、不登录 | `probe_surfaces.py` → `probe_surfaces.json` |
| 旧能力核对 | 读 `fanqie_api.py` 的 `APP_RANKS` / `APP_RANK_GROUPS` / `app_rank_books` / `search_books` / `categories` | 当前源码；未改 |

**边界**：只读；不绕登录/付费/验证码/风控/加密/版权；不批量取正文；抓包与截图只留在本机；报告去除令牌、设备标识、用户资料、正文、评论原文。

---

## 2. App 可见项盘点

### 2.1 完整榜单（当前 7.4.9.32）

| 层级 | 可见项 | 说明 |
|---|---|---|
| 顶部内容 | 小说、出版、短剧、漫剧、听书、短篇 | 对应 `genre_tab=2..7`；短剧/漫剧/听书为非小说，不进入主产品 |
| 小说左栏（11） | 推荐榜 101、完本榜 100、新书榜 108、书友榜 207、追更榜 109、黑马榜 102、巅峰榜 200、书荒榜 208、礼物榜 188、阅读榜 111、作者榜 205 | 每项有榜名、说明（如“根据阅读热度排行”）、名次与书籍卡 |
| 出版左栏（7） | 热门榜 210、热搜榜 214、影视原著榜 211、典藏榜 196、知识榜 212、名家榜 213、飙升榜 197 | 卡片展示评分/读过人数；首屏“毛选的底层逻辑…”与直连复测一致 |
| 短剧/漫剧/听书/短篇 | 短剧 7、漫剧 7、听书 1、短篇 1 | 仅盘点；按既定原则不纳入小说主产品 |
| 巅峰榜 | 月榜、男生榜、女生榜 + 往期 | 返回为**嵌套 cell**：`cell_data[0].cell_name=月榜` 含 30 本；本轮男生/女生子 cell 为空，需进一步验证参数 |
| 书荒榜 | 14 个话题名次（1..14） | 话题标题 + 参与人数/讨论量；不是书单名次 |
| 作者榜 | 男生榜/女生榜，各 50 位作者 | 卡片含作者名、代表作品、标签（殿堂作家/金番作家）、头像、排名变化；无分页（`has_more=false`） |

截图：`shots/01-complete-rank.png`、`shots/14-novel-01..09-*.png`、`shots/50-rank-recapture.png`、`shots/51-rank-shuhuang.png`、`shots/52-rank-author.png`、`shots/53-rank-gift.png`、`shots/74-pub-tab2.png`。

### 2.2 作者页

- 入口：作者榜 → 作者卡；三九音域页显示作品 3 本：《我不是戏神》《我在精神病院学斩神》《超能：我有一面复刻镜》。
- 页面元素：作者头像/名/标签、作品数、书架/作者说/创作/点评/讨论等 Tab。
- 作品接口返回 `data` 列表（`book_id/book_name/abstract/author/word_number/score/...`）+ `total` + `has_more`；分页用 `offset/count`。
- 截图：`shots/15-author-page.png`、`shots/16-author-page-loaded.png`、`shots/54-author-capture.png`、`shots/77-author-recapture.png`。

### 2.3 书荒榜 / 话题 / 广场

- 书荒榜 14 个话题（示例）：`9.9分，值得通宵熬夜追！`、`求那种可以让我在床上扭成蛆的甜文`、`顶级书荒，嘴很叼，无神作勿入`；均有话题 ID、评论数、带书数、访问量。
- 话题详情：标题、话题正文/图片、关联书、书友热读榜（10 本）、全部/最新帖子、去广场/收藏/推书；匿名可看。
- 帖子列表：`comment_cnt=586`、`has_more=true`、`next_offset=10`、`session_id`；第 2 页 10 条仍 `has_more=true`。
- 广场：截图 `07/08/09/10` 是综合/书荒/讨论/创作混合流；本轮 `forum/square` 抓到的却是“全部圈子/最近浏览/我订阅的”圈子列表（推荐 18 个圈子）。混合流入口未抓到，见未决项。
- 截图：`shots/04-shuhuang-rank.png`、`05/06`、`51`、`55`、`07/08/09/10`。

### 2.4 搜索

- 搜索联想：输入“女强”返回 10 条；其中“女强”带“分类”标签；另有“女强男弱”“女强无CP”“女强爽文”等。
- 结果页 10 个 Tab：综合 1、社区 4、短剧 11、漫剧 19、漫画 8、听书 2、书籍 3、买书 13、全文 5、用户 6。
- “综合”有筛选；书籍 Tab 无筛选按钮（筛选入口在综合页）。筛选面板：更新状态 6 项、字数篇幅 9 项、排序 3 项；面板截图 `22`、`24` 显示“50万字以内 + 字数优先”可选。
- 结果卡不显示名次；综合页含书籍、话题、短剧等混合卡。
- 截图：`shots/31/38`（联想）、`32/39/59`（结果）、`22/24`（筛选）、`63`（联想）。

### 2.5 分类页（App 新分类）

- 顶部频道：男生、女生、听书、出版、短剧、漫画；左侧：热门标签、主题、角色、情节；右侧标签宫格。
- 这是 **标签分类落地页**，不是搜索下拉里的“分类榜”。
- 截图：`shots/42-category-page-home.png`、`shots/76-category-page.png`。

---

## 3. 新接口矩阵（均匿名实测）

| 能力 | 方法与路径 | 关键参数 | 分页/边界 | 关键响应 | 证据 |
|---|---|---|---|---|---|
| 完整榜单（小说/出版等） | `GET /reading/bookapi/bookmall/cell/change/v1/` | `cell_id=7098235271900037133`、`web_page_key=common-rank-list-v1`、`main_algo_type`、`main_algo_name`、`algo_type`、`genre_tab`、`genre_tab_list=2,3,4,5,6,7`、`tab_type=2`、`list_type=daily`、`offset`、`limit=12` | `cell_data` 30 条；`has_more`、`next_offset=30`；`limit=12` 实际仍返回 30 条 | `cell_view.cell_name=排行榜`、`cell_operation_type_text=完整榜单`、`cell_selector`、`cell_data`、`rank_with_category_data` | 抓包 03:00:40；probe `complete_rank_novel`/`_pub`/`_peak` |
| 作者榜 | 同上 | `algo_type=205`；男：`cell_gender=2,list_gender=1,gender_list_type=1,rank_sub_info_id=2`；女：`cell_gender=1,list_gender=2,gender_list_type=0,rank_sub_info_id=1` | 50 位；`has_more=false` | `cell_data[].book_data[0]` 的 `original_author_infos`、`book_name`、`recommend_tags`、`avatar_url`、`rank_list_raised_rank` | probe `author_rank_male/female` |
| 作者作品 | `GET /reading/user/author_book/get/v:version/` | `user_id=2_<AuthorId>`、`offset`、`count` | `total`、`has_more`；三九音域 total=3；count=2 分两页 | `data[]` 书籍；`has_more`、`total` | probe `author_works`；抓包 03:05:39 |
| 书荒榜 | `GET .../cell/change/v1/` | `algo_type=208`；其余同完整榜单 | 14 个话题；`has_more=false`、`next_offset=0` | `cell_data[].topic_data[]`；`topic_desc` 含标题/评论数/带书数/访问量 | probe `topic_rank`；抓包 02:43:53 |
| 话题内容 | `GET /reading/ugc/topic/content/v:version/` | `topic_id`、`book_id=11111`、`source_type=20`、`forum_id=`、`check_red_packet=false`、`no_need_rank_book=true`、`os=android` | 单话题 | `topic_id/title/content/comment_count/topic_schema/topic_square_schema/user_info` | probe `topic_detail`；抓包 02:45:39 |
| 话题热读榜 | `GET /reading/ugc/rank_book/get/v:version/` | `scene=1`、`group_id=<topic_id>`、`os=android` | 10 本 | `book_rank_list`、`show_rank_book`、`booklist_recommend_info` | probe `topic_detail`；抓包 02:45:39 |
| 话题帖子 | `GET /reading/ugc/novel_comment/topic/v:version/` | `topic_id`、`book_id=11111`、`offset`、`count=10`、`has_book=false`、`sort=smart_hot`、`service_id=6`、`session_id`、`hot_comment_id=`、`source_type=20`、`tag_id=1`、`os=android` | `comment_cnt=586`；`has_more`、`next_offset=10`、`session_id`；第 2 页 10 条 | `comment[]`、`comment_cnt`、`has_more`、`next_offset`、`session_id` | probe `topic_posts`；抓包 02:45:39–41 |
| 搜索联想 | `GET /reading/bookapi/search/suggest/v:version/` | `q=女强` | 10 条 | `query_result`、`query_result_v2[]`；分类项带 `tag`、`word_type_str`、`search_source_id` | probe `search_suggest`；抓包 02:47:11 |
| 搜索/筛选/分类书单 | `GET /reading/bookapi/search/tab/v`（或 `v:version/`） | `query`、`offset`、`tab_type=3`（书籍）/`1`（综合）、`selected_items`（逗号分隔）、`search_source_id`（分类联想）、`clicked_content=auto`；翻页加 `search_id`、`passback` | 每页 10；`has_more`、`next_offset`；过滤+翻页实测无重叠 | `search_tabs[]`：`title/tab_type/data/has_more/next_offset/search_id/passback/selector` | probe `search_selector`/`search_filters`/`category_board`；抓包 02:47:12、02:52:56 |
| 新分类页 | `GET /reading/bookapi/new_category/front/v:version/` | `need_hot=0`、`category_tab_v2=0`、`last_choose_tab_v2=0`、`source=`、`distinct_style=1`、`new_category_tab=-1`、`category_new_page_715=0`、`gender=2`、`is_android_pad_screen=1` | 频道 6 个；默认男生 | `category_tab_config`、`category_tab_data`、`hot_category`、`down_category` | 抓包 03:02:48；probe `new_category` |
| 圈子广场 | `GET /reading/ugc/forum/square/v:version/` | `os=android`（`tab_type` 未影响本轮返回） | 全部圈子/最近浏览/我订阅的；推荐 18 个圈子 | `tab_info`、`cell_data`（1/2/3） | probe `forum_square` |

补充：
- `GetSearchPageRequest`（JADX）含 `selectedItems`、`tagName`、`searchSourceId`、`clickedContent`、`tabType`、`searchId`、`passback` 等字段；`selectedItems` 是逗号分隔字符串。
- `search/tab` 的“综合”selector：`selection_type=2`；行名/ID 见 `probe_surfaces.json.search_selector`。
- `search/tab` 的 `tab_type=3` 结果项是 `cell`，书籍在 `book_data` 列表；不是顶层 `book_data`。
- 分类联想项 `word_type=4`、`word_type_str=short_play_category`；`tag_name` 单独传不改变结果；必须带联想项的 `search_source_id`。
- 分类书单与普通关键词搜索：本轮 `category_board` 前 3 本与 baseline 为**同集合不同顺序**（overlap=3）；分类入口与关键词搜索共用 `search/tab`，不是独立榜单接口；不同 `search_source_id` 是否改变召回/排序需按具体 source 验证。

---

## 4. “App 可见项 vs 现有能力 vs 待扩展”对照表

| App 可见能力 | 现有产品（只读核对） | 差距 | 建议归属 |
|---|---|---|---|
| 完整榜单·小说 11 项 | `APP_RANKS` 61 项（男/女/出版/听书/知识/经典/分类等）+ 礼物 4；`app_rank_books` 用旧 cell 组（`7012498777642631182` 等），读 `cell.book_data` | 缺新 cell `7098235271900037133`、`main_algo_type`/`main_algo_name`/`genre_tab`；读不到 `cell_data`；`cell_name` 期望值也不同（旧榜名 vs 新“排行榜”） | **App 对齐层**：新增“完整榜单”适配；旧 65 榜保留为**扩展研究榜/历史榜** |
| 完整榜单·出版 7 项 | 现有 `pub` 组 10 项（112/113/114/129/131/196/165/166/197 等） | 新 210/214/211/196/212/213/197 与旧集合仅部分重叠；`genre_tab=3`、`cell` 不同 | 同上；出版是否纳入小说主产品可单列“出版物”模块 |
| 巅峰榜 200 | 现有 `app_peak` 平铺 30 本 | 新响应为嵌套 `月榜/男生榜/女生榜`；男生/女生子 cell 为空待证；`往期` 未抓 | 适配器需支持嵌套 cell；旧平铺榜保留 |
| 作者榜 205 | 无作者榜 | 新增；男/女各 50；无分页 | App 对齐层（榜单）+ 作者模块入口 |
| 作者作品 | 无 | 新增 `author_works`；`user_id=2_<AuthorId>`；分页 | 作者模块（高价值） |
| 书荒榜 208 | 无 | 新增 14 个话题；`has_more=false`，不是长列表 | 书荒广场模块（话题榜） |
| 话题详情/热读榜/帖子 | 无 | 新增话题内容、热读 10 本、帖子分页 | 书荒广场模块（核心） |
| 广场混合流 | 无 | `forum/square` 是圈子列表；混合流未抓到；`forum/get_mixed`/`square_cell` 候选 | 待验证后再定；可先上“话题榜+话题详情” |
| 搜索筛选 | `search_books` 无 `selected_items`；响应 `selectors` 已存在但未接 | 新增 `selected_items` 参数、selector 输出；翻页需带 `search_id/passback/selected_items` | 搜索模块（高价值） |
| 搜索“分类”联想/标签书单 | 现有 `search_suggest` 返回联想；`categories(app_new)` 是分类页；无“分类榜” | 新增 `category_board`/`tag_board`：suggest 找分类项 → `search/tab` + `search_source_id`；不新建“榜单”假接口 | 搜索模块 + 标签发现 |
| 分类页（App 新分类） | `categories(source=app_new)` 已用 `new_category/front` | 已有；本轮只确认请求参数/结构，不需重做 | 保持现有；与“分类榜”区分命名 |
| 礼物榜 188 | 现有 `APP_GIFT_RANKS` 4 项（男/女礼物、男/女礼物书籍） | 新 188 是完整榜单里的礼物榜，旧 gift 是另一套；不混 | 新榜入完整榜单；旧 gift 保留扩展 |
| 短剧/漫剧/听书/短篇/漫画 | 现有听书、知识、经典、部分短篇相关；无短剧/漫剧 | 非小说媒体不进主产品；现有非小说旧接口不删除，但不提升为主导航 | 旧接口保留；主产品只做小说 |
| `ranklist/sequence` / `ranklist/random`、`search/rank_list` | 旧审计曾见候选；当前 App 抓包未见 | 不能确认；不作为实现依据 | 留作后续研究，不进入首版 |

**建议的产品分层**（待您确认后再实施）：
1. **App 对齐层（默认展示）**：完整榜单（小说 11 + 出版 7，按需）→ 搜索（筛选 + 分类联想）→ 作者榜/作者作品 → 书荒榜/话题 → 分类页。
2. **扩展研究层（明确标注）**：保留现有 65 榜（含旧 cell/旧算法）、礼物 4、听书/知识/经典等；与 App 对齐层分开命名/分组，不混数据。
3. **不进主产品**：短剧、漫剧、听书、漫画、视频等非小说媒体；现有旧接口只做兼容保留，不新增入口。

---

## 5. 关键差异与未决项

| # | 问题 | 当前证据 | 处理建议 |
|---|---|---|---|
| 1 | 当前完整榜单小说 11 项，用户此前截图 14+ | 74932 在 pad=1 与 480dpi 手机密度下均 11 项；`is_android_pad_screen` 0/1 均 11；`cell_selector` 明确 11 | 需要用户截图对应版本/渠道；先按 11 实施并保留 selector 动态渲染，未来 App 增加会自动出现 |
| 2 | 巅峰榜男生榜/女生榜为空 | `algo_type=200` 返回 `月榜(30)/男生榜(0)/女生榜(0)`；UI 可见三子 Tab 和“往期” | 继续抓子 Tab 切换/往期参数；首版可先上月榜，或暂不展示空的子 Tab |
| 3 | 书荒广场混合流 | `forum/square` 只返回圈子；截图 07/08/09 是综合/书荒/讨论/创作流；候选 `forum/get_mixed`、`forum/square_cell` | 继续抓包/直连；先上“书荒榜+话题详情+帖子”，广场流单列 |
| 4 | “分类榜”的页面细节（如“268人在推荐好书”话题卡） | 已确认是搜索分类联想 + `search/tab` + `search_source_id`；未见独立榜路由；未复现该话题卡 | 以“标签书单”实现；若您截图有独立标题/话题卡，请提供截图或版本，再补映射 |
| 5 | 搜索筛选的真实 App 请求未直接抓到 | UI 筛选面板可选（截图 24）；JADX 字段 `selectedItems`；匿名直连确认 `selected_items` 生效与翻页 | 已足够实现；若需 100% 抓包证据，可在后续用 Frida/更稳定的输入再抓一次 |
| 6 | 小说/出版/书荒的女生频道 | 默认 `gender=2`、`cell_gender=2`、`list_gender=1`、`gender_list_type=1`；作者榜女频用另一组参数已验证 | 完整榜单是否有女生入口/参数待补；作者榜男女已确认 |
| 7 | 新榜与旧榜差异（101/100/111/200） | 新 101/100 首屏与旧 `app_rank` 不同；111 相同；200 新嵌套、旧平铺；101 抓包与直连首屏不同（疑似会话/推荐上下文） | 不强行合并；App 对齐层用新 cell，旧榜标“扩展/历史”；文档写清口径 |
| 8 | `ranklist/sequence` / `ranklist/random`、`search/rank_list` | 当前 App 抓包未出现；旧审计为候选/未验证 | 不实现为“已确认”；后续研究项 |
| 9 | 书荒榜评论数 602 vs 帖子列表 586 | `topic/content` 的 `comment_count=602`；`novel_comment/topic` 的 `comment_cnt=586` | 两个字段口径不同；展示时注明“话题评论数”与“当前帖子列表计数” |
| 10 | 旧 `app_rank` 65 项、默认 Web 巅峰/CLI 推荐等 | 旧盘点：65=61+4、10 组、Web 8 视图、MCP 15 工具；搜索无筛选；app_new 已有 | 保留兼容；新增能力走新模块，避免改旧默认行为/冻结测试 |

---

## 6. 下一步实施顺序（本轮不开始）

按用户既定顺序，建议拆成可验收的小步：

1. **完整榜单**：新增 `complete_rank` 适配（新 cell/参数、`cell_data`、selector 树、30 条分页、`cell_name=排行榜`）；先小说 11 项，再出版 7 项；保留旧 65 榜为扩展层；Web/MCP/CLI 统一走适配层；补匿名回归与“新/旧榜不混”测试。
2. **搜索筛选 + 作者作品 + 分类榜**：
   - `search_books(..., selected_items=...)`，返回 `selectors`，分页透传 `search_id/passback/selected_items`；
   - `category_board`（suggest 分类项 → search/tab + search_source_id）；
   - `author_works(author_id)`（`2_` 前缀、`offset/count`、`total/has_more`）；作者榜入口；
   - 现有 `search_books` 默认行为不变。
3. **分类页**：保留 `categories(source=app_new)`；仅补“分类榜/标签书单”的入口与命名区分。
4. **书荒广场**：书荒榜 14 话题 + 话题详情 + 热读榜 + 帖子分页；广场混合流待抓到后追加。
5. **扩展研究榜**：整理旧 65 榜与新增研究项，明确“App 对齐/扩展研究”标签，补文档。

---

## 7. 本轮边界与清理

- 未修改 `fanqie_api.py`、Web、MCP、CLI、测试、历史验收/探针/夹具；仅新增本盘点目录。
- 模拟器已恢复：Sogou IME、`http_proxy` 清空、`wm size/density` 复位、App 停止；mitmproxy 已停止。
- 截图与原始抓包含 UGC/用户资料，**未提交 Git**；仅本机 `shots/` 与 `.cache/app_capture/`。
- 复现：`python -B -X utf8 research/audit/app_inventory_20261231/probe_surfaces.py`（匿名只读；输出同目录 `probe_surfaces.json`）。
