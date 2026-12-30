# 新 APK 7.4.9.32 深度逆向增补：书评、点评人数、评论条数与作品时间

> 观测时间：2026-12-23 23:22 – 2026-12-24 00:20（Asia/Shanghai）。所有数字均为当时匿名请求的真实响应；书评/点评人数会随新评论实时变化，文档中的数字只用于说明口径、量级与字段来源，**不能当固定值写进代码或测试**。

## 0. 目标与结论摘要

- 本轮目标 APK：`novelapp_43536163a_v1327_74932_74932_8f2b_1797335994.apk`
  - 大小 154,062,607 字节；SHA-256 `9d201cb3315a529069b9b04572567bc9467b3789b7587c1c4458e6b6e6db57a5`
  - `AndroidManifest.xml`：`com.dragon.read`，`versionName=7.4.9.32`，`versionCode=74932`，`compileSdkVersion=35`
  - APK 内含 26 个 DEX（`classes.dex`–`classes26.dex`，解包后约 270 MB）、`assets/plugins.json` 15 个插件声明、`flavor=fanqie`。
- 旧项目文档中“评论/书评必须登录、未接入”的结论**只对旧 APK 的旧调用路径成立，对 7.4.9.32 不再成立**：新 APK 的 KMP 书评模块通过 `POST /novel/commentapi/comment/list/<book_id>/v1/` 匿名返回完整书评列表、点评人数 `score_cnt` 与书评条数 `total`。
- 新 APK 详情接口的原始字段 `create_time`、`last_publish_time`、`last_chapter_update_time`、`creation_latest_finish_time`、`first_online_time` 均可匿名取得；App 详情“最近更新”对应 `last_publish_time`，并非此前 CLI 只展示的末章更新时间。
- 已同步到核心客户端、CLI、Web、MCP、Skill 与 DSH bundle 源；本轮所有测试通过。

## 1. 静态逆向证据

静态扫描脚本（纯标准库，可重复运行）：

- `research/extract_new_dex.py`：从目标 APK 重新解包 26 个 DEX 到 `research/audit/dex_new/`（临时目录，分析后已清理；不会修改原 APK）。
- `research/audit_new_strings.py`：扫描新 APK 的 26 个 DEX 字符串池，输出到 `research/audit/new_apk/`（`comment_related_routes.tsv`、`comment_time_fields.tsv`、`comment_time_chinese.tsv`、`routes_all.tsv`）。
- `research/find_new_classes.py`：按类名/方法字符串/字段名检索新 DEX（`classes` / `strings` / `fields` 模式）。
- `research/find_new_method_refs.py`：按 `const-string` 正则定位方法。
- `research/probe_book_comment_live.py`：匿名调用书评接口并落盘原始 JSON 到 `research/audit/new_apk/raw/`。
- `research/audit/dex_new/` 是临时解包的 DEX 工作区（分析结束已清理）；需要复现时从 APK 重新解包即可，不改变原 APK。

### 1.1 新书评调用链（smali/dexdump 与字符串交叉验证）

1. 新书评页面数据仓库：`Lcom/dragon/read/kmp/community/bookcomment/BookDetailCommentRepository;`（`classes6.dex`）。
2. `BookDetailCommentRepository.b(...)` 构造 `Lcom/dragon/read/saas/ugc/model/GetCommentListRequest;`，调用 `Lcom/dragon/read/saas/ugc/rpc/l0;.g(GetCommentListRequest, Continuation)`（`classes11.dex`）。
3. `l0.g` 的方法体含路由字符串 `/novel/commentapi/comment/list/%s/v1`，HTTP 方法为 `POST`。
4. 请求模型 `GetCommentListRequest` 的 KMP 序列化字段名（`GetCommentListRequest$a.<clinit>`）：
   `comment_source`、`server_channel`、`group_id`、`group_type`、`comment_type`、`sort`、`business_param`、`count`、`cursor`、`aid`、`compliance_status`、`novel_common_param`（可选）。
5. 旧实现 `Le77/n0;`（`classes11.dex`）也保留 `/novel/commentapi/comment/list/%s/v1` 模板；旧 KMP 模型 `Lcom/dragon/read/rpc/model/BookComment;` 由 `Lmg7/r0;.b(CommentListData)` 从新 SaaS 响应转换而来。新 APK 同时保留 `BookComment` 旧模型和 `GetCommentListRequest` 新模型，说明接口处于迁移期。

### 1.2 请求枚举与实测取值

使用 `dexdump -d` 对 `classes11.dex` 中枚举 `<clinit>` 做寄存器常量还原（临时脚本 `D:\temp\parse_enum.py`，结果如下）：

| 请求字段 | APK 枚举/常量 | 数值 | 说明 |
|---|---|---:|---|
| `comment_source` | `UgcCommentSourceEnum.NovelBookComment` | `1` | 旧枚举 `None=0`；`NovelParaComment=2` 等为其它业务 |
| `server_channel` | `UgcCommentChannelEnum.NovelBookExposedBookDetail` | `6` | 新 APK 书评模块在未取到具体渠道时的回退值；实测 `6`/`9` 均返回相同数据，客户端固定用 6 |
| `group_type` | `UgcRelativeType.Book` | `1` | 书评对象类型 |
| `comment_type` | `UgcCommentGroupTypeOutter.Book` | `2` | 实测 `3` 返回 `comment_type invalid` |
| `sort` | `UgcSortEnum.SmartHot=1`、`TimeDesc=3` | `1` / `3` | `TimeAsc=2` 返回 `103001 sort is not time_desc` |
| `aid` | App ID | `1967` | 番茄小说 |
| `compliance_status` | 合规状态 | `0` | 匿名默认 |
| `count` | 每页条数 | `1..50` | 客户端限制 1..50；服务端实际页大小可能更小 |
| `cursor` | 翻页游标 | 字符串 | 首页 `"0"`；下一页传上一页 `next_cursor` |

确定的请求 JSON（`fanqie_api.py` 中 `book_comments` 生成）：

```json
{
  "comment_source": 1,
  "server_channel": 6,
  "group_id": "<book_id>",
  "group_type": 1,
  "comment_type": 2,
  "sort": 1,
  "business_param": {"book_id": "<book_id>"},
  "count": 10,
  "cursor": "0",
  "aid": 1967,
  "compliance_status": 0
}
```

URL：`POST https://api5-normal-sinfonlinec.fqnovel.com/novel/commentapi/comment/list/<book_id>/v1/?<官方匿名公共参数>`

> 注：以上 `c` 主机是最初探测时的记录；后续主机对照后客户端改用 `api5-normal-sinfonlinea.fqnovel.com`（`fanqie_api.APP_HOST`），同路径在新主机复测可用。原始证据保留不改写。

签名：与现有 App 匿名 GET 相同，`X-Argus/X-Ladon/X-Gorgon` 等 header 由 `official_api.sign_headers(query, b"", did, iid)` 生成；从新 APK 与实测看，该 POST 只签 query + 空 body，JSON body 不参与签名。请求需带 `Content-Type: application/json; charset=utf-8`；`Content-Length` 由 HTTP 库加一次即可（重复 header 会得到 nginx `400 Bad Request`）。

### 1.3 响应结构与字段

成功响应（HTTP 200，`code=0`）顶层：`data`、`BaseResp`、`code`、`message`、`msg`、`log_id`、`debug_info`。

`data` 字段：

| 路径 | 含义 | 证据 |
|---|---|---|
| `common_list_info.total` | **书评总条数**（`comment_count` 来源；不是去重用户数） | 《丹经，丹道，丹圣！》11,508；《十日终焉》445,400+（实测会随新增评论变化） |
| `common_list_info.has_more` / `cursor` | 是否有下一页、下一页游标 | smart 游标形如 `{"session_id":"...","offset":10}`；latest 游标为偏移字符串 `"2"` |
| `extra.score_cnt` | **点评人数**精确值 | 《丹经》81,062→81,063（实时+1）；《十日终焉》1,919,767→1,919,803 |
| `extra.score_text` | 上游给点评人数的展示文案 | `"8.1万人点评"`、`"192万人点评"`；另有“不足50人点评”“万人点评”等字符串 |
| `extra.book_info` | 该书的简版信息（含 `book_name`、`author`、`score`、`book_short_name`、`read_count_text` 等） | `extra.book_info.score=9.3/9.9` 与详情一致 |
| `extra.filter_tag` | 书评筛选标签（样本为空数组 `[]`） | 未用于统计；不把它当“好评率” |
| `data_list[]` | 书评项列表；`data_list[].data_type=4` 表示书评 | 每个 5 字段：`comment`/`data_type` 或 `comment`+内层 |

`data_list[].comment` 内部：

- `comment_id`（字符串）
- `common.comment_type`、`common.content_type`、`common.group_id`、`common.service_id=2`、`common.status=1`
- `common.content.text`（书评正文，保留原始 emoji/换行）
- `common.content.image_data_list`（样本均为 `{}`；图片书评的图片结构未在样本中观察到，客户端暂不归一化图片，`include_raw=true` 保留原文）
- `common.create_timestamp`（Unix 秒；客户端另给 `created_at` 东八区 ISO）
- `common.user_info.base_info`：`user_id`、`user_name`、`user_avatar`（HTTPS 链接）、`description`
- `expand.score`（样本为 `"10"`，原样保留为 `score` 与 `score_value`）
- `expand.score_suffix_text`（如 `"阅读80小时后点评"`、`"阅读208小时后点评"`，非固定字段组合）
- `expand.reply_show_count`、`expand.reply_show_row`、`expand.book_id`、`expand.book_info`（大对象）、`expand.book_info_list`、`expand.creator_id`、`expand.extra`、`expand.log_extra`、`expand.relate_info_list`、`expand.common_stat`、`expand.show_boost`
- `stat.digg_count`、`stat.reply_count`、`stat.forwarded_count`、`stat.show_pv`、`stat.read_duration`（毫秒；客户端字段 `read_duration_ms`）、`stat.read_book_count`、`stat.listen_duration`
- `user_action.author`、`user_action.author_digg_time`、`user_action.is_author_stick`、`user_action.stick_position`、`user_action.user_digg`、`user_action.user_disagree`（匿名请求下 `user_digg/user_disagree=false`，仅反映当前匿名状态）

### 1.4 作品时间字段（详情原始响应）

`GET /reading/bookapi/detail/v1/?book_id=...` 原始字段（样本《丹经，丹道，丹圣！》与《十日终焉》）：

| 原始字段 | 含义/处理 | 样本《丹经》 | 样本《十日终焉》 |
|---|---|---|---|
| `create_time` | 创建时间，ISO 8601 带 +08:00；客户端 `created_at` / `created_at_ts` | `2023-11-04T03:15:58+08:00` | `2022-09-14T09:18:16+08:00` |
| `last_publish_time` | 最新发布/最近更新时间；App 详情“最近更新”使用该字段（`BookDetailHelper.g` 日志 `lastPublishTime`；`BookUtils.getLastChapterUpdateTime` 读取并受“更新时间超过一年，不显示”逻辑约束） | `1757960708` → `2025-09-16T02:25:08+08:00` | `1761919827` → `2025-10-31T22:10:27+08:00` |
| `last_chapter_update_time` | 末章更新时间；客户端 `last_chapter_update_at` | `1757960699` → `2025-09-16T02:24:59+08:00` | `1761902833` → `2025-10-31T17:27:13+08:00` |
| `creation_latest_finish_time` | 完结时间（秒）；客户端 `finished_at` | `1736562503` → `2025-01-11T10:28:23+08:00` | `1731048626` → `2024-11-08T14:50:26+08:00` |
| `first_online_time` | **不是单个时间**：JSON 字符串 `{渠道ID: Unix 秒}`；客户端 `first_online_at` 取所有渠道最小值，并保留原字段 | 最早 `2023-11-04T03:40:51+08:00` | 最早 `2022-09-14T09:20:44+08:00` |

规则：`updated_at` 取 `last_publish_time`；若其缺失/0，回退 `last_chapter_update_time`，并在 `updated_at_source` 写明来源，二者都没有则返回空值/`None`，不拿创建时间或其他时间冒充。时区统一东八区；原字段保留在 `raw` 与归一化字段中。

其它值得取用的详情字段（本轮一并归一化）：`book_short_name`（短名/别名）、`author_id`、`read_count_all`（累计阅读，样本《十日终焉》111,765,845，与 `read_count` 1,633,777 不是同一指标）、`all_bookshelf_count`、`listen_count`、`publisher`、`isbn`、`chapter_count`、`first_chapter_title`、`last_chapter_title`、`related_bookids`、`related_audio_bookids`、`rank_list_award_array`。这些扩展统计仅按接口字段名展示，未逐项与 App 界面文案对照。

## 2. 匿名实测记录（均为 2026-12-23/24）

### 2.1 正常请求

- 《丹经，丹道，丹圣！》`book_id=7297316760233970688`：
  - `book_detail` 返回 `score=9.3`；`book_comments(count=5, sort=smart)` 返回 `score_cnt=81062`、`score_text="8.1万人点评"`、`total=11513`（稍后 `81063`/`11508`；同书统计实时变化），`data_list` 5 条。
  - 首条书评：`comment_id=7357159338589651737`，用户“爱吃酥红豆的姜雨泽”，`score=10`，`score_suffix_text="阅读80小时后点评"`，`create_timestamp=1712975429`，`digg_count=326`，`reply_count=15`，正文为真实长评（已落盘 `research/audit/new_apk/raw/book_comments_book1_page1.json`）。
  - smart 第二页（cursor 来自上一页）与第一页无重叠（`first=5 second=5 overlap=0`）。
  - `sort=latest` 返回 3 条最新书评，时间戳 `[1798023979, 1797977492, 1797932428]` 严格降序；`stats_available=false`、`score_count/comment_count=null`；latest 第二页（cursor `"2"`）无重叠。
- 《十日终焉》`book_id=7143038691944959011`：
  - 详情 `score=9.9`；书评 `score_cnt=1919767`、`score_text="192万人点评"`、`total=445400`；后续 Web 实测 `1919799` / `445403`（实时）。
  - 首条样本含 `阅读208小时后点评`，正文/头像/用户名均为真实匿名响应；落盘 `research/audit/new_apk/raw/book_comments_book2_page1.json`。
  - 详情原始字段：创建 `2022-09-14T09:18:16+08:00`、最近更新 `2025-10-31T22:10:27+08:00`（`last_publish_time`）、末章更新 `2025-10-31T17:27:13+08:00`、完结 `2024-11-08T14:50:26+08:00`（落盘 `detail_7143038691944959011.json`）。

### 2.2 负例与边界（保留对照）

| 实验 | 请求变化 | 响应 | 结论 |
|---|---|---|---|
| 空 body | `{}` | `code=103001`，`debug_info="source:0 channel:0 aid:1967 cannot found handler key:0:0:1967:SmartHot"` | 必须带 source/channel 等业务参数 |
| 错误 sort 类型 | `sort:"SmartHot"` | HTTP 400 `InvalidRequest`：`Sort: invalid request value, expected int, actual value: SmartHot (string)` | sort 必须是整数枚举值 |
| source/channel 未匹配 | 保留 `{}` 或 `comment_source=0/server_channel=0` | handler not found | 不是“接口不存在”，而是业务枚举不匹配 |
| `comment_type=3` | 其余正确 | `code=103001`，`debug_info="comment_type invalid"` | Book 类型为 2 |
| `comment_type=2` 但缺 `business_param.book_id` | 无 book_id | `code=103001`，`debug_info="lack book_id"` | `business_param` 必须含 `book_id` |
| `sort=2`（TimeAsc） | smart 同参数改 2 | `code=103001`，`debug_info="sort is not time_desc"` | 服务端只接受 SmartHot/TimeDesc 交给书评模块 |
| latest 统计 | `sort=3` | `total=0, score_cnt=0`，无 `score_text`、`filter_tag=[]`，但 11k 书评的书仍返回 3 条 | **0 是“该排序未计算统计”，绝不能展示为真实 0 人或 0 条** |
| `need_count` | 去掉 `need_count` 只留 `{"book_id":..., "need_count":true}` 对比 `{"book_id":...}` | 两种都返回 `score_cnt` 与 `total` | `need_count` 非必需；客户端传最小 `business_param` |
| 重复 `Content-Length` | 手工再加一个 Content-Length | nginx `400 Bad Request`（kngx/1.10.2） | 交给 `http.client` 自动加一次即可 |

原始探测数据：`research/audit/new_apk/raw/comment_list_probe_empty.json`、`comment_matrix_0..3.json`、`book_comments_book1_page1.json`、`book_comments_book2_page1.json`、`detail_7143038691944959011.json`。

## 3. 对现有应用/CLI/MCP 的改动与“还有哪些字段值得获取”

### 3.1 已接入（app + CLI + Web + MCP + Skill）

- 核心 `fanqie_api.py`：
  - 新增 `_app_request` 支持 GET/POST JSON，`_app_post_json`；统一签名与错误处理，不破坏原 GET 行为。
  - 新增 `parse_timestamp`、`format_timestamp`、`book_time_fields`、`normalize_comment`。
  - `book_detail(book_id, include_comment_summary=False)`：归一化创建/最近更新/末章更新/最早上线/完结时间、短名、累计阅读/书架/听书；`include_comment_summary=True` 时附带 `score_count`、`score_text`、`comment_count`（一次轻量书评请求；失败写入 `comments_error`，不阻塞详情）。
  - 新增 `book_comments`（smart/latest、游标翻页、`include_raw`）与 `book_comment_summary`。
- CLI：
  - `info BOOK_ID` 默认显示创建/最近更新/末章更新/最早上线/完结时间、点评人数、书评条数、累计阅读等；`--no-comments` 可关闭额外统计请求。
  - 新增 `comments BOOK_ID`（别名 `reviews`、`book-comments`）：`--sort smart|latest`、`--limit 1..50`、`--cursor`、`--pages 1|N|0`、`--format table/json/csv`、`--out`；表格显示用户/评分/时间/赞回复/正文；CSV 每行书评。
- Web：
  - 详情弹窗异步加载 `/api/book` 与 `/api/book/comments`（不阻塞榜单首屏）；展示 6 项统计、创建/最近更新/末章更新/最早上线/完结时间、累计阅读/书架/听书、可切换“智能热门/最新书评”的读者书评列表、加载更多、失败重试；保留下载表单与滚动位置/输入值。
  - 新 API `/api/book/comments`；`/api/book` 支持 `bookId` 别名与 `includeComments=1`；`/api/meta` 版本改为 `7.4.9.32 (74932)` 并返回 `comment_sorts`；Discovery 对书评页做 60 秒短缓存（`refresh=1` 可绕过；只锁内存读写，不锁网络）。
- MCP（`fanqie_mcp.py` 0.2.0，11 个工具）：
  - 新工具 `book_comments`（book_id/sort/count/cursor/include_raw），返回统计+具体书评，支持游标翻页。
  - `book_detail` 新增 `include_comments`（默认 true）、`created_at`、`updated_at`、`updated_at_source`、`last_chapter_update_at`、`first_online_at`、`finished_at`、`score_count`、`score_text`、`comment_count`、`read_count_all`、`all_bookshelf_count`、`listen_count`、`book_short_name` 等；`catalog` 提示与字段清单同步。
- Skill：`skill/fanqie-novel-api/SKILL.md` 与 `scripts/` 同步；DSH bundle 源 `dsh-bundle/fanqie-mcp/` 同步核心与 MCP。
- 字段语义/口径在 `README.md`、`API_REFERENCE.md`、`AUDIT_REPORT.md`、`MCP_AND_SKILL.md` 同步纠正。

### 3.2 仍值得取但暂未归一化的字段

- 书评：`content.image_data_list`（图片书评结构；样本为空，未验证真实图片 URL 形态，`include_raw` 可取原文）；`expand.book_info_list`/`relate_info_list`（推荐关联书，疑似营销/跟读信息）；`expand.log_extra`（埋点/展示理由）；`extra.filter_tag`（样本空）；回复列表（`stat.reply_count` 已取，具体回复需要另找 `/novel/commentapi/reply/list/...` 请求模型并验证匿名可用）。
- 详情：`first_online_time`/`first_visible_time` 各渠道完整映射（已保留原始 `raw.first_online_time` 并给最早值，未做全渠道展开）；`rank_list_award_array`（奖项标签，已保留归一化）、`related_audio_bookids`、`update_status`/`creation_status` 枚举的完整 App 文案、`read_count_all` 等扩展统计的 UI 对照。
- 榜单/推荐/搜索旧链路字段已较完整；本轮没有改动原 65 个榜单/分类/搜索/推荐路径，避免回归。

## 4. 发现/纠正的“错误接口”与优化点

1. **旧文档把评论整体标为“需登录/未接入”是错误结论**：旧 APK 的失败路径不能外推到新 APK；新 APK 的 KMP 书评模块匿名可用，已全链路纠正。仍只有“发表/点赞/回复”等写操作和登录态能力未接入。
2. **“评论人数”与“点评人数”不可混用**：`common_list_info.total` 是书评条数（`comment_count`），`extra.score_cnt` 是点评人数（`score_count`）；旧模型字段名 `comment_cnt` 会诱导误标为“评论人数”，文档与 UI 已明确区分，且未做用户去重不称“独立评论人数”。
3. **`first_online_time` 被旧 CLI 当作“首发时间”单值展示是错误呈现**：它是渠道→时间戳 JSON 映射；已改为解析最早值 `first_online_at`，原始映射仍在 `raw`，不再把整段 JSON 当时间。
4. **`latest` 排序的 0 统计是缺省占位，不是真实 0**：已在核心置 `None` + `stats_available=false`，CLI/MCP/Web 明示，避免“0 人点评”误报。
5. **`publish_time` 在样本中为空/常缺**：旧代码已用 `published_date` 回退，但未暴露 `last_publish_time`；本轮按 App 逻辑以 `last_publish_time` 为最近更新，旧 `publish_time` 字段仅为兼容保留。
6. **端口/版本元数据**：`/api/meta` 仍写 `7.4.7.32 (74732)`，已改为目标 `7.4.9.32 (74932)`；`official_api.py` 的请求公共参数仍沿用已验证的 `version_code=74332`（签名材料），未盲改以免破坏下载/签名链路；两者用途已在代码/文档注明。
7. **Web 详情弹窗原先只用列表摘要，不展示完整详情/时间/书评**：现已异步补齐详情与书评（并发请求、错误不阻塞、排序/翻页/滚动保留、60 秒短缓存），首屏榜单仍不预热详情。
8. **网络/健壮性**：`_app_request` 统一处理非 200、空响应、非 JSON、业务 code 异常；POST 重复 `Content-Length` 的 nginx 400 问题已避免；`count`/`sort`/`cursor` 校验，防止非法参数直接打上游。
9. **可继续优化（2026-12-24 第二轮已落实聚合/缓存项）**：Web 弹窗现在只发一个 `GET /api/book/overview`（详情 + 首屏书评 + 本地书架状态；服务端并行，见 [docs/SHELF_AND_PERFORMANCE_AUDIT.md](SHELF_AND_PERFORMANCE_AUDIT.md) 第 7 节）；`Detail` DOM 改为外壳一次挂载 + slot 增量更新，修复闪烁。书评页缓存仍只在 Web Discovery 内存（TTL 60s，多进程/重启失效，是设计边界）；若需要回复正文或图片书评，仍需继续逆向 reply/image 请求模型并补负例测试。

## 5. 验证记录

- 离线：`tests/test_offline.py` **11 项通过**（新增时间解析/回退、书评归一化、排序与常量校验）。
- 真实联网：`tests/live_smoke.py` 输出 `research/audit/new_apk/live_smoke_run.txt`，**29 项全部通过**（新增创建/更新时间、点评人数+书评条数、匿名书评、翻页无重叠、最新排序统计为空、关闭统计请求）。
- Web API：`tests/web_smoke.py` 输出 `research/audit/new_apk/web_smoke_run.txt`，**37 项全部通过**（新增 meta 版本与排序、时间字段、详情附带统计、书评列表/翻页/最新/参数校验/前端标记）。
- MCP：`tests/test_mcp.py` **5 项通过**（11 个工具、catalog 书评提示、非法 sort/book_id 错误、匿名书评+详情字段/翻页/latest 空统计/可关闭统计）；`research/probe_mcp_tools.py` 全部 11 个工具联网探测通过，日志 `research/audit/new_apk/mcp_tools_probe_74932.txt`。合计 **82 项测试通过**。
- 真实浏览器（内置 Chrome，1440×900，`http://127.0.0.1:8766/?v=20261224reviews`）：打开《十日终焉》详情，实测显示评分 9.9、点评人数 1,919,799（192万人点评）、书评 445,403 条、创建 2022-09-14 09:18、最近更新 2025-10-31 22:10、末章更新 2025-10-31 17:27、完结 2024-11-08 14:50；智能热门加载 10 条后“加载更多书评”→20 条；切“最新书评”→10 条（无错误）→加载更多→20 条；再切回智能热门正常；截图证据 `docs/web-ui-reviews.png`。
- 本地 Web 服务：`http://127.0.0.1:8766/`，`/api/health` 返回 `{"ok":true,"service":"fanqie-web","version":"2.0",...}`。

> 数据与指标口径：以上实测值均为 2026-12-23/24 的匿名响应快照；书评条数/点评人数动态变化。不要用本机缓存旧值或把 `latest` 的 0 当作真实统计。
