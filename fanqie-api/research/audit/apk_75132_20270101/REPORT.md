# 番茄小说 7.5.1.32 逆向记录（榜单 / 分类 / 广场 / 书圈）

- 目标：`fanqie_ver_7.5.1.32.apk`
- 身份：`com.dragon.read`，`versionName=7.5.1.32`，`versionCode=75132`，`compileSdk=35`
- 大小：160,113,170 字节
- SHA-256：`716e932226fe2c8c70464a9b78512f42fe850013e3ee202f015e5a1d8687794e`
- 对比对象：`novelapp_43536163a_v1327_74932_74932_8f2b_1797335994.apk`（7.4.9.32 / 74932）
- 本次只做逆向、真机抓包和记录，未修改产品代码；新增文件均在 `fanqie-api/research/audit/apk_75132_20270101/`。
- 真机抓包原始日志在 `.cache/app_capture_75132/requests.jsonl`（本地缓存，不入库；已脱敏 query 中的设备标识）。

## 1. 榜单

### 1.1 仍是同一套榜单页

- 路由未变：`$GET /reading/bookapi/bookmall/cell/change/v:version/`
- cell id 未变：`7098235271900037133`。在 7.5.1.32 的 DEX 代码常量扫描中，该值仍出现在
  `BookMallRankLandingDelegate$2.b`、`bookmall.tab.delegate.c.invoke`、
  `BookMallChannelFragment.Xi`、`bookmall.fragments.b.onClick`、`bookmall.fragments.g.accept`。
- 旧榜单 cell `7012498777642631182` 在 19 位常量扫描中**未出现**；新包不再引用旧 65 榜那一层。
- 榜单页标题仍是“完整榜单”（`bookmall.tab.novel.holder.rank.h0.a` 中引用）。
- 因此新 App 的“榜单”就是 7.4.9.32 的“完整榜单”cell，不是旧 65 榜。用户看到的“少了高分榜、人气榜、口碑榜、热评榜、热搜榜”，与这一点一致：这些只在旧 65 层里。

### 1.2 请求模型（`GetBookMallCellChangeRequest`，145 字段）

关键字段：

- `cellId`（long）、`cellSubId`
- `algoType`、`genderListType`、`genreTab`
- `rankListPeriod`、`rankListStyleType`、`rankListSubTabType`、`rankListSubTabTypeList`
- `rankSubInfoId`、`rankSubInfoType`、`rankVersion`、`specificSubTabType`
- `tabType`、`webPageKey`、`webPageVersionCode`
- `offset`、`limit`、`page`
- `clientReqType`、`clickedContent` 等

榜单名与 selector 由服务端 `cell_selector` 下发，客户端不写死榜名。7.5.1.32 真机抓包已确认：

- 页面顶部 tab：小说、出版、短剧、漫剧、听书、短篇
- 小说 11 项：推荐榜、完本榜、新书榜、书友榜、追更榜、黑马榜、巅峰榜、书荒榜、礼物榜、阅读榜、作者榜
- 请求：`GET /reading/bookapi/bookmall/cell/change/v1/`，cell_id=7098235271900037133，返回 `cell_selector`、`cell_data`

### 1.3 旧 65 榜的定位

旧 65 榜（旧 cell + `algo_type` 枚举）仍存在于产品代码，但**不再是 7.5.1.32 当前榜单页**。其中的高分、人气、口碑、热评、热搜、听书、知识、经典、分类子榜、特色、出版旧榜等，新 App 当前页没有。按本次“只做网络小说、以新 App 为准”的范围，它们属于历史/研究层。

## 2. 分类

- 路由未变：
  - `$GET /reading/bookapi/new_category/front/v:version/`
  - `$GET /reading/bookapi/new_category/landing/v:version/`
- 请求模型 `GetNewCategoryFrontPageRequest`：
  - `categoryTab`（`CategoryTabType`）
  - `categoryTabV2`、`lastChoseTab`、`lastChooseTabV2`
  - `newCategoryTab`（`NewCategoryTabType`）
  - `newCategoryType`（`NewCategoryFilterTabType`）
  - `subCategoryTab`（`NewCategoryTabType`）
  - `categoryNewPage715`、`distinctStyle`、`needHot`、`reqScene`、`source`
- 响应 `NewCategoryFrontPageData`（JSON 为 snake_case）：`rule`、`down_category`、`hot_category`、`category_tab_config`、`category_tab_data`、`cell_data`
- `NewCategoryTabType`：`Unknown, Female, Male, Publish, Audio, Video, Comic, ShortSeries, Novel, All, Classic, Knowledge, DynamicComic`
- `NewCategoryFilterTabType`：`Unknown, Novel, Classic, Knowledge, Voice, Video, Comic, Novel_Male, Novel_Female, DynamicComic`

**7.5.1.32 真机结果（男生默认 tab）**：

- `category_tab_config.tab_name_list`：**男生、女生、听书、出版、短剧、漫画**（6 个；`default_tab=1`；`tab_type_list=[1,0,3,2,6,5]`）
- `category_tab_data`（男生）只有 **4 个维度**：
  - 热门 21 个标签
  - 主题 41 个标签
  - 角色 23 个标签
  - 情节 82 个标签
- 没有 7.4.9.32 的“口碑 / 口味 / 状态 / 篇幅 / 时间”维度；新 App 分类页比旧版更简洁。
- 标签 URL 形如 `dragon1967://categorySearch?categoryId=7&categoryName=玄幻&genreType=0&gender=1&source=front_category&noForum=1`。
- `new_category/front` 请求：`need_hot=0`、`category_tab_v2=0`、`last_choose_tab_v2=0`、`source=''`、`distinct_style=1`、`new_category_tab=-1`、`category_new_page_715=0`、`gender=2`。

结论：分类页仍是 7.1.5+ 的新分类页接口，tab 与标签由服务端配置下发；但 7.5.1.32 当前配置是 6 个频道 tab、4 个维度。Web 分类树（男 155 / 女 182）与它仍是两套体系。

## 3. 广场（CommunitySquare）

### 3.1 位置

- 页面/ViewModel：`com.dragon.read.kmp.community.square.CommunitySquarePageKt`、`CommunitySquareViewModel`
- 入口 Activity：`com.dragon.read.social.square.kmp.KmpCommunitySquareActivity`
- 这是独立的“社区广场”模块；不要和 `com.dragon.read.kmp.community.forum.square`（书圈广场，路由 `/reading/ugc/forum/square/v`，`HForumTabType=AllForum/SubScribeForum/RecentlyView`）混为一谈。

### 3.2 顶部 tab（静态 vs 真机）

静态 `BookstoreTabType`：`community_common=41`、`community_topic=42`、`community_talk=43`、`community_creation=44`；`z1.<clinit>` 里静态标签为 综合、书荒、讨论、**二创**。

**7.5.1.32 真机**：页面顶部实际为 **综合、书荒、讨论、创作**；服务端 `tab_item.title` 把静态的“二创”覆盖为“创作”。`bookmall/tab` 响应中的 `tab_type` 是 **40/41/42/43**（比静态枚举 41–44 小 1）：

| 顺序 | 服务端 tab_type | 标签 | bookstore_id |
|---|---|---|---|
| 1 | 40 | 综合 | 7654541261755383870 |
| 2 | 41 | 书荒 | 7654550672733388862 |
| 3 | 42 | 讨论 | 7655600127691735102 |
| 4 | 43 | 创作 | 7655600263234863166 |

“讨论”下的子 tab（静态 `m5`）：推书求书(1)、剧情讨论(2)、图片视频(3)。

### 3.3 内容接口（真机确认）

- 本次抓包中，广场首屏和切 tab 都走 `bookmall/tab`（`from=community_square`），没有出现 `feed/cell_view` 或 `forum/get_mixed` 请求；此前静态推断的“广场走 feed/cell_view”需要修正。
- 广场走书城 tab 体系：
  - `GET /reading/bookapi/bookmall/tab/v:version/`
  - 关键 query：`from=community_square`、`tab_type=0`（首屏拉 tab 列表）/`tab_type=41..43`（切书荒/讨论/创作）、`tab_index=0`、`offset=0`
  - 响应 `data.tab_item` 是 4 个 tab，每项含 `tab_type`、`client_tab_type`、`title`、`bookstore_id`、`cell_data`、`has_more`、`next_offset`
  - 首屏“综合”的 `bookstore_id=7654541261755383870`，`has_more=false`、`next_offset=2`（该响应只含首屏；后续翻页需继续验证）
- 切 tab 时仍是同一个 `bookmall/tab` 接口，传对应 `tab_type`（书荒 41、讨论 42、创作 43 已抓到；综合的 40 来自 `tab_type=0` 的响应，未单独抓 40 的请求）；`cell_data` 里是卡片数据。
- 书荒话题页的独立路由（不是广场本身）：`/reading/ugc/topic/content/v`、`/reading/ugc/topic/desc/v`、`/reading/ugc/topic/get_by_recommend/v`、`/reading/ugc/topic/get_recommend_by_tags/v`、`/reading/ugc/topic/get_read_history/v`、`/reading/ugc/topic_tag/get/v`。
- 广场后续翻页是否改用 `bookmall/cell/change`（用 bookstore_id 作为 cell_id）尚未抓到；目前只确认首屏和切 tab。

## 4. 书圈（书圈 / 书圈广场）

### 4.1 入口与页面

- 单本书的书圈入口：书详情页右上角“...”菜单 → **书圈**。
- 页面：`com.dragon.read.social.forum.kmp.ForumActivity`。
- 书圈页是 Lynx 模板：`drlynx_community_p0/forum/template.js`（`skeletonScene=book_forum_page`）；模板 JS 已缓存到 `.cache/app_capture_75132/forum_template.js`（本地，不入库）。
- 书圈广场入口：`com.dragon.read.social.forum.square.ForumSquareActivity`（页面“全部圈子 / 我订阅的”，左侧分类）。

### 4.2 单本书的书圈（真机抓包）

**样例书**：`毕业第一年，怀了千亿大佬的崽`，book_id=`7706157431046294553`，forum_id=`7706162991812776728`。书圈标题为“毕业第一年，怀了千亿大佬的崽圈”，头部显示“5.1万浏览 · 1491讨论 · 3小时前更新”，按钮“粉丝榜 / 热门角色 / 运营官”，列表 tab“综合 / 最热 / 最新”。

1. `GET /reading/ugc/forum/desc/v:version/`

   query（真机）：

   ```
   relative_id=7706157431046294553
   relative_type=1        # UgcRelativeType.Book
   source_type=1
   count=0
   query_gender=0
   last_enter_time=0
   ```

   响应 `data`：`forum`、`topic`、`post_data`、`scroll_bar`、`enter_msg`、`basic_style`。
   `forum` 字段：`title`、`cover`、`join_count`、`post_count`、`topic_count`、`forum_id`、`relative_id`、`relative_type`、`topic`、`schema`、`deleted`、`not_allowed_add_book`、`total_count`、`last2_update_count`、`enter_msg`、`user_relation_type`、`genre`、`last_update_time`、`color`、`forum_name`、`author_name`、`title_suffix`、`DiscussionCount`、`ShowPV`。

2. `GET /reading/ugc/forum/detail/v:version/`

   query（真机）：

   ```
   forum_id=7706162991812776728
   source_type=1
   query_gender=0
   last_enter_time=0
   ```

   响应 `data`：`forum`、`other_forum`、`fan_ranklist_schema`、`has_wiki`、`is_book_completed`、`fans_club_data`、`book_user_info`、`author`、`book_info`、`character_module`、`fan_rank_avatars`。
   `forum` 还包含 `topic`（3 条公告：写本小说赚稿费、推书活动、书圈运营官报名）。

3. 帖子流（**真机修正**）：`GET /reading/bookapi/bookmall/cell/change/v:version/`，不是 `forum/get_mixed`。

   真机样例（`forum_id=7623738292332204825`，书名“罪名不朽”）：

   ```
   cell_id=7011478717935386631
   from=forum_double_col
   algo_type=710
   tab_type=54
   selected_items=recommend_common
   source_tab_type=0
   forum_id=7623738292332204825
   offset=0
   limit=10
   change_type=1
   client_template=12
   ```

   顶部 tab 与二级 tab 的 `tab_type` / `selected_items`（真机）：

   | 位置 | 标签 | tab_type | selected_items |
   |---|---|---|---|
   | 顶部 | 推荐（默认） | 54 | 二级 tab 决定 |
   | 顶部 | 创作 | 50 | 无 |
   | 顶部 | 作者下场 | 51 | 无 |
   | 推荐下二级 | 综合 | 54 | `recommend_common` |
   | 推荐下二级 | 最热 | 54 | `recommend_hot` |
   | 推荐下二级 | 最新 | 54 | `recommend_create_time` |

   - 请求里**没有单独的 `sort` 字段**；排序/筛选由 `selected_items` 表达。
   - 二级 tab 的 `tab_type` 都是 54；顶部“创作/作者下场”改用 50/51，`selected_items` 为空。
   - 首屏“推荐/综合”可能直接由 `forum/detail` 或缓存给出；下拉刷新/切换后重新请求时使用 `tab_type=54&selected_items=recommend_common`。
   - 模板 JS 的 `Mu` 表与 `tabs_fallback_hierarchy_hot` 也写有 `recommend_common`/`recommend_hot`/`recommend_create_time`，与真机一致。
   - **静态模型保留**：`GetForumMixedDataRequest`（`forum/get_mixed`）的字段仍可用于旧/其他页面：`forumId`、`forumBookId`、`count`、`dataType`（`UgcRelativeType`）、`forumMixedFilter`、`itemId`、`needStoryContent`、`offset`（`CompatiableOffset`）、`sessionId`、`sort`（`CommentSortType`）、`sourceType`（`SourcePageType`）、`subTabType`/`tabType`（`TabType`）、`tabValue`、`topIds`。但 7.5.1.32 当前单本书书圈帖子流**没有**走这个接口；不要把它当作当前书圈取数。
   - **抓包方式**：Frida 对 Java 层 `XRequestMethod`/`XBridge`/`UgcApiService`/`LynxHttpService` 的 hook 未命中（书圈是 Lynx 原生网络栈）；最终用 mitmproxy reverse + 系统 CA + iptables DNAT 捕获到上述真实请求。日志在 `.cache/app_capture_75132/requests_forum.jsonl`（本地，不入库）。

### 4.3 书圈广场（真机抓包）

- 页面：`com.dragon.read.social.forum.square.ForumSquareActivity`
- `GET /reading/ugc/forum/square/v:version/`（请求只带公共 query，无显式业务参数）
  - 响应 `data`：`tab_type`（1）、`tab_info`、`cell_data`
  - `tab_info`：`全部圈子(1)`、`最近浏览(3)`、`我订阅的(2)`
  - `cell_data["1"]` 有 18 个 cell：`推荐(1)` + 17 个分类（`动漫衍生(2)`、`双男主(3)`、`豪门总裁(4)`、`宫斗宅斗(5)`、`年代(6)`、`都市脑洞(7)`、`玄幻脑洞(8)`、`都市日常(9)`、`现言脑洞(10)`、`男频衍生(11)`、`都市高武(12)`、`种田(13)`、`女频衍生(14)`、`快穿(15)`、`玄幻言情(16)`、`历史古代(17)`、`其他(18)`）
  - 每个 cell：`cell_name: {name, cell_id}`，`data` 为圈子列表或 `null`（`has_more=true` 时需再取）
  - 圈子项：`data_type=5`，`forum` 含 `title`、`cover`、`join_count`、`post_count`、`forum_id`、`relative_id`、`relative_type`、`schema` 等
- `POST /reading/ugc/forum/square_cell/v:version/`
  - 真机 body：`{"tab_type":1,"cell_name":{"name":"动漫衍生","cell_id":2},"offset":0,"limit":20}`
  - 用于左侧分类切换后的圈子列表分页。
- 其他书圈路由（`KmpUgcApiService`）：`forum/top_list`、`forum/banner`、`forum/get_mixed`、`forum/square_cell`、`fan_rank/list`、`fan_rank/tab`、`postdata/detail`、`reply/topic`、`item/mix_data/get`、`feed/inside_content` 等。

### 4.4 三个“广场/书圈”的区分

| 名称 | 页面/Activity | 取数 | tab |
|---|---|---|---|
| 广场（社区广场） | `KmpCommunitySquareActivity` | `bookmall/tab`（`from=community_square`） | 综合 / 书荒 / 讨论 / 创作 |
| 书圈广场 | `ForumSquareActivity` | `forum/square`、`forum/square_cell` | 全部圈子 / 我订阅的 / 最近浏览 |
| 单本书的书圈 | `ForumActivity` | `forum/desc`、`forum/detail`、`bookmall/cell/change`（`from=forum_double_col`） | 推荐（综合/最热/最新）/ 创作 / 作者下场 |

## 5. 7.5.1.32 真机抓包确认

- 设备：MuMu 12 模拟器 `127.0.0.1:16448`，Android 12；安装 `com.dragon.read` 7.5.1.32（versionCode 75132）。另一台 `127.0.0.1:7555` 保持 7.4.9.32。
- 抓包：mitmproxy 12.3.2，端口 18080；`adb reverse tcp:18080 tcp:18080` + `http_proxy=127.0.0.1:18080`；测试机用 bind mount 把 mitmproxy CA 临时装进系统 CA 存储（新 APK 只信任系统 CA，不信任用户 CA）。
- 二次补抓（书圈帖子流）：系统 HTTP 代理抓不到 Lynx 原生网络栈；改用 `adb reverse tcp:18081 tcp:18081` + 临时系统 CA（bind mount）+ iptables DNAT（`api5-normal-sinfonlinea.fqnovel.com` → `127.0.0.1:18081`）+ mitmproxy reverse。
- 原始日志：`.cache/app_capture_75132/requests.jsonl`（首轮，本地，不入库）；`.cache/app_capture_75132/requests_forum.jsonl`（二次补抓，本地，不入库）。
- 已确认的关键请求：
  - `GET /reading/bookapi/bookmall/cell/change/v1/`：榜单，cell_id=7098235271900037133，小说 11 项
  - `GET /reading/bookapi/new_category/front/v:version/`：分类，6 个 tab、男生 4 维度
  - `GET /reading/bookapi/bookmall/tab/v:version/`（`from=community_square`）：广场 4 tab 与 bookstore_id
  - `GET /reading/ugc/forum/desc/v:version/`、`GET /reading/ugc/forum/detail/v:version/`：书圈头部
  - `GET /reading/bookapi/bookmall/cell/change/v:version/`（`from=forum_double_col`，`cell_id=7011478717935386631`）：书圈帖子流，`tab_type` 54/50/51 + `selected_items`
  - `GET /reading/ugc/forum/square/v:version/`、`POST /reading/ugc/forum/square_cell/v:version/`：书圈广场
  - 7.5.1.32 当前书圈帖子流未出现 `forum/get_mixed`；该路由仅保留为旧/其他页面模型。
- 请求带 `version_code=75132`、`version_name=7.5.1.32`；UA 为 `com.dragon.read/75132 (Linux; U; Android 12; zh_CN_#Hans; 23127PN0CC; Build/V417IR;tt-ok/3.12.13.20)`。抓包 addon 只保留了 UA/Content-Type，未记录签名头（`x-argus` 等），因此这里不对签名头作断言。

## 6. 对产品设计的直接含义

1. 网络小说榜单的当前权威来源就是“完整榜单”cell `7098235271900037133` 的**小说**部分（11 项）；不需要听书、出版、名著、漫剧、影视。
2. 新 App 当前榜单不含高分/人气/口碑/热评/热搜；这些属于旧 65 层，不应再作为“新 App 榜单”的默认项。
3. 分类用 `new_category/front`；7.5.1.32 当前是 6 个频道 tab，男生已确认只有 热门/主题/角色/情节 4 个维度（女生 tab 未单独抓包，预计同结构，待确认），不要沿用 7.4.9.32 的 9 维度或 Web 分类树作为默认。
4. 广场单独作为“社区”模块：综合 / 书荒 / 讨论 / 创作；讨论下有推书求书 / 剧情讨论 / 图片视频；本次抓包确认取数是 `bookmall/tab`（`from=community_square`），未见 `feed/cell_view`。
5. 书圈是独立的“书圈”体系：单本书 `forum/desc` + `forum/detail` + `bookmall/cell/change`（`from=forum_double_col`，`tab_type` 54/50/51，`selected_items` = `recommend_common`/`recommend_hot`/`recommend_create_time`）；书圈广场 `forum/square` + `forum/square_cell`。7.5.1.32 当前书圈帖子流未使用 `forum/get_mixed`；它仅保留为旧/其他页面模型。书圈和“广场”不是同一个模块，但都值得保留。
6. 下一步改接口/前端时，按本报告的真机参数实现；书圈不要再按 `forum/get_mixed` 的 `tabType=0/1/2` 写死，改为 `bookmall/cell/change` 的 `tab_type` + `selected_items`；保留现有字段。

## 7. 本次产出文件

- `scan.py`：全 APK DEX 字符串/路由/URL/关键词扫描
- `scan_labels.py`：全 APK 中文标签定位
- `inspect_new.py`：字段/枚举/64 位常量扫描
- `find_label_methods.py`：按字符串定位方法
- `mitm_addon.py`：7.5.1.32 抓包 addon
- `ui.py`：ADB 截图/点击辅助
- `analyze_capture.py`、`inspect_cat_resp.py`、`inspect_cat_cells.py`、`inspect_square_tab*.py`、`inspect_forum_capture.py`、`inspect_forum_detail.py`、`inspect_forum_square*.py`：抓包摘要脚本
- `fields_core.txt`、`fields_forum.txt`、`fields_forum_mixed.txt`、`const_19digit.txt`、`label_methods.txt`、`labels_by_entry.txt`
- `src/KmpUgcApiService.java`：JADX 单类反编译（含 UGC 全部路由）
- 截图：`shot_rank.png`（完整榜单）、`shot_category2.png`（分类）、`shot_square5.png`（广场）、`shot_bookcircle.png`（书圈）、`shot_forum_square.png`（书圈广场）等

**本地证据（不随仓库提交）**：`decoded/`、`src/`、`shot_*.png`、`hits_forum.txt`、`keyword_hits.txt`、`summary.json` 体积较大或含 UGC/反编译源码，已由本目录 `.gitignore` 排除；原始抓包在 `.cache/app_capture_75132/`（根 `.gitignore` 已忽略）。
