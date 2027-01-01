---
name: fanqie-novel-api
description: >-
  兼容版番茄小说匿名 CLI Skill，仅在**没有 fanqie MCP 服务或用户明确选择 CLI/批处理**时使用：
  7.5.1.32 小说 11 榜基线、旧 65 个 App 扩展榜、Web 榜单/书库、7.5.1.32 新分类页、广场四 tab、书圈、
  搜索真实翻页、推荐、详情/时间/点评人数/书评、本地书架与 TXT 下载（含 JSON/CSV 落盘与 --input-json 批量）。
  Use ONLY when fanqie MCP tools are unavailable/unconnected OR the user explicitly asks for the CLI;
  if a fanqie MCP service is connected, do not use this skill. 番茄排行榜/搜索/详情/书评/书号导出/下载 TXT。
whenToUse: >-
  无 fanqie MCP 工具可用，或用户明确要用命令行/批处理/JSON-CSV 导出/整本 TXT 下载时使用；
  若会话已有归属于 fanqie 的 MCP 工具（如 mcp__fanqie__*），不要使用本兼容 Skill，改用 fanqie MCP 工具或
  标准指南 fanqie-novel。只下载整本也可用 tomato-novel-download。
disable-model-invocation: false
---

# 番茄小说数据与下载 CLI

本技能封装一个已在 2027-01-01 对番茄小说新 APK 7.5.1.32 (75132) 深度逆向并联网实测的纯 Python 工具（继承 2026-12-24 的 7.4.9.32 与 2026-12-16 的榜单/分类/搜索/推荐/下载能力）。**不需要账号、Cookie 或浏览器**；只访问匿名 App/Web 接口。当前基线：**小说 11 榜为唯一权威小说榜**，旧 65 榜与 Web 榜保留为扩展研究层；新分类页默认；广场四 tab 与书圈为新增模块。

- 本 skill 自带完整运行代码：`scripts/fanqie.py`（入口）与同目录的 `fanqie_api.py`、`official_api.py`、`fanqie_cli.py`、`bookshelf_store.py`、`fanqie_paths.py`、`pua_tables.json`。**全部使用相对本 skill 根目录的路径**，整个 `fanqie-novel-api` 文件夹可以复制到其它 harness 的 skills 目录直接使用。
- 下面的 `scripts/fanqie.py` 均相对于本 skill 根目录；若当前目录不同，请用 skill 根目录拼出相对路径或先进入该目录。需要改用外部源码开发时，可把环境变量 `FANQIE_API_HOME` 指向含 `fanqie_cli.py` 的目录（不设置则用随包副本）。
- 接口细节参考（若与原项目一起分发）：`README.md`、`API_REFERENCE.md`、`AUDIT_REPORT.md`；Skill 自身的使用说明以本文件为准。
- 下面命令都在 PowerShell 中可用；用 `python -X utf8 ...`，不要用 `python3`。
- **版本 1.3.0（开发候选）**：适配 APK 7.5.1.32；新增广场四 tab、书圈 CLI；新分类页设为默认，保留 `--legacy` 旧 8 tab/9 维与 `--app-mode legacy` 旧 194 卡；`rank` 默认改用 `--source complete`（小说 11 榜），旧 65 榜用 `--source app`。
- **版本 1.2.2**　兼容版 CLI 行为不变，礼物榜导出修复只涉及标准版 MCP。
- **版本 1.2.1**：本轮修复 MCP 书评游标循环边界、快照/导出一致性与联想显式单页参数，并同步共享 `fanqie_api.app_rank_pages` 的停止/resume 一致性修复与导出快照淘汰保护；CLI 命令、参数与输出合同未变，兼容包随 1.2.1 重建并以本随包副本为准。

> 输出建议：给人看用默认 table；给程序或后续命令用 `--format json --out file.json`。`--out` 的 `.json/.csv` 后缀也会自动决定格式。中文/CSV 输出已做好 UTF-8 配置。

## 适用边界与 10 秒自检

- **本技能是兼容版 CLI**：仅在没有 fanqie MCP 服务（未安装、未连接或工具被停用）或用户明确要求 CLI/批处理时使用。若当前会话已有归属于 fanqie 的 MCP 工具（通常形如 `mcp__fanqie__catalog`），**不要运行本 CLI 自检，也不要用它做业务**；改用 MCP 工具（标准指南为 `fanqie-novel`）。不要同时启用两个番茄 Skill。
- 只有确认处于“无 MCP 或用户明确选择 CLI”的场景后，才做下面自检并继续：

```powershell
python -X utf8 scripts/fanqie.py --help
python -X utf8 scripts/fanqie.py ranks
```

---

## 1. 查目录与榜单

```powershell
# 目录：7.5.1.32 小说 11 榜（complete_*）、旧 65 个 App 扩展榜 key、分组、Web 用法、tab 类型
python -X utf8 scripts/fanqie.py ranks

# 7.5.1.32 小说 11 榜（默认 --source complete；不传 --rank 时取 complete_recommend）
python -X utf8 scripts/fanqie.py rank --rank complete_completed --limit 30
python -X utf8 scripts/fanqie.py rank --rank complete_reading --pages 2 --limit 30

# 旧 65 榜（扩展研究层，显式 --source app）
python -X utf8 scripts/fanqie.py rank --source app --rank app_recommend --limit 10

# 有歧义时直接用精确 key；--group 也可用：male female pub gift audio_male audio_female knowledge classic special category
python -X utf8 scripts/fanqie.py rank --source app --rank audio_male_recommend --limit 10

# 常用内置 key
#   男/女频：app_recommend / female_reading / female_completed / app_completed / app_peak ...
#   出版物：pub_recommend pub_reading pub_classics pub_film pub_highscore pub_rising ...
#   听书：audio_male_recommend / audio_female_recommend / audio_male_popular ...
#   知识：knowledge_recommend knowledge_reading knowledge_rising knowledge_hotsearch ...
#   经典：classic_recommend classic_classics classic_film classic_highscore ...
#   分类子榜（默认 category_id=37 穿越）：category_new_108 / category_completed_116 / category_recommend_135
python -X utf8 scripts/fanqie.py rank --source app --rank classic_classics --limit 10
```

**分页**：App 榜单首屏通常 30 本；推荐、完本、出版物推荐等可继续翻页，追更/巅峰等只有首屏，人气/分类子榜后页可能重复。`--limit` 小于 30 只会截断服务端按 30 本切好的当页，`next_offset` 仍按服务端页前进；**要无损连续翻页请保持 `--limit 30`（默认）**，或直接用 `--pages N`。

```powershell
# 连续 3 页（每页约 30 本，去重）后导出 JSON
python -X utf8 scripts/fanqie.py rank --source app --rank app_recommend --pages 3 --limit 30 --format json --out app_rec_p3.json

# 0 = 翻到无新书/无下一页（最多 100 页保护）；只对确实可翻页的榜用
python -X utf8 scripts/fanqie.py rank --source app --rank app_completed --pages 0 --format json --out completed_all.json
```

**主分类过滤**：App 榜单可传 `--category-id`；`--format json` 输出的 `categories` 字段带当前榜单 cell 的 16 个主分类 ID/名称。支持情况因算法而异，实测阅读/推荐/完本/口碑/高分/黑马/人气/热评等生效，追更/巅峰忽略，热搜某些分类可能为空。分类子榜不传时默认 37，显式传 0 可能是空榜。

```powershell
python -X utf8 scripts/fanqie.py rank --source app --rank app_reading --category-id 37 --limit 10
```

**Web 榜单**（必须先有分类 ID 或名称）：

```powershell
python -X utf8 scripts/fanqie.py rank --source web --gender female --type reading --category 古风世情 --limit 20
python -X utf8 scripts/fanqie.py rank --source web --gender male --type new --category 1140 --offset 20 --limit 20
```

## 2. 分类与按分类取书

```powershell
# Web 完整分类树：男 155 / 女 182 个标签；默认只显示主分类；--all 显示全部
python -X utf8 scripts/fanqie.py categories --source web --gender female --label 主分类
python -X utf8 scripts/fanqie.py categories --source web --gender male --all --format json --out web_cats.json

# 旧 App 分类卡（194 张卡；--dim 按维度名/dim 过滤）
python -X utf8 scripts/fanqie.py categories --source app --app-mode legacy
```

**App 7.5.1.32 新分类页（默认）**（6 个频道 Tab：男生/女生/听书/出版/短剧/漫画；男生 4 个筛选维度：热门标签/主题/角色/情节）：

```powershell
# 默认即 7.5.1.32 新分类页（6 tab / 4 维）
python -X utf8 scripts/fanqie.py categories --tab 女生
# 取一个维度的分类/过滤原子（JSON 含 category_id、genre_type、gender、selected_items 等）
python -X utf8 scripts/fanqie.py categories --tab 女生 --dim 热门标签 --format json --out new_female_hot.json
# 旧 7.1.5+ 8 tab / 9 维配置（仅历史/对照）
python -X utf8 scripts/fanqie.py categories --legacy --tab 女生 --dim 口碑 --format json --out old_female_kb.json
```

**旧/Web ID 的 App 分类落地页**（`--category` 接受数字 ID 或 Web 分类中文名）：

```powershell
python -X utf8 scripts/fanqie.py category-books --category 1140 --gender male --limit 20
python -X utf8 scripts/fanqie.py category-books --category 1140 --gender male --sort 12 --status 0 --word-number 1 --limit 20
```

筛选映射：`--sort` 0/综合、24/热门、76/最新、12/评分；`--status` 2/全部、0/完结、1/连载、3/今日更新；`--word-number` 0/全部、1/100万字以下、2/100万–300万、3/300万以上。分页用 `--offset` 传上一页的 `next_offset`。

**7.5.1.32 新分类页落地页**（`category_id` 必须是 `categories` 返回的 7.5.1.32 新数字 ID；`category_type` 在 7.5.1.32 响应中可能不下发，可省略）：

```powershell
python -X utf8 scripts/fanqie.py category-books --category 7 `
  --selected-items 7 --selected-item-from-front-page 7 `
  --genre-type 0 --gender neutral --limit 5

# 过滤 token：例如“完结”；把 selected_items 与 selected_item_from_front_page 一起设成 token 或按页面返回的组合
python -X utf8 scripts/fanqie.py category-books --category 7 `
  --selected-items "7,creation_status_end" `
  --selected-item-from-front-page "7,creation_status_end" --genre-type 0 --gender neutral --limit 5
```

- App 的 `category_id` 有三套：旧 App 分类卡 ID、Web 分类树 ID、新分类页 ID；新分类页 ID 只能与 7.5.1.32 新分类页搭配。`--legacy-page` 显式回到旧分类落地页。
- 新分类页 7.5.1.32 的 `tab_list` 不返回 `new_category_type`，原子可能没有 `category_type`；用原子自带的 `category_id`、`genre_type`、`gender`、`selected_items` 即可，不要硬套旧 7.1.5+ 的男生=7/女生=8 映射。旧 `--legacy` 8 tab 配置的原子才会带 `new_category_type`。
- 新分类 `category_id` 常比原子深链里的参数更可靠；以工具返回的原子字段为准。

**广场与书圈（7.5.1.32）**：

```powershell
# 广场四 tab：综合/书荒/讨论/创作（tab_type 40-43）
python -X utf8 scripts/fanqie.py square --tab 综合 --limit 20
python -X utf8 scripts/fanqie.py square --tab 创作 --format json --out square_creation.json

# 书圈广场、圈子分页、单本书书圈与帖子流
python -X utf8 scripts/fanqie.py forum square --tab 全部圈子
python -X utf8 scripts/fanqie.py forum square-cell --tab-type 1 --cell-id 2 --cell-name 动漫衍生
python -X utf8 scripts/fanqie.py forum desc --book-id 7623686597409508376
python -X utf8 scripts/fanqie.py forum detail --forum-id 7623738292332204825
python -X utf8 scripts/fanqie.py forum feed --book-id 7623686597409508376 --tab recommend --sort hot
```

- 书圈帖子流实际走 `bookmall/cell/change?from=forum_double_col`（cell_id 7011478717935386631）；`tab` 推荐/创作/作者下场对应 tab_type 54/50/51；推荐下 `--sort` 综合/最热/最新映射 selected_items `recommend_common`/`recommend_hot`/`recommend_create_time`，不是独立 sort 字段。
- 匿名状态下「最近浏览」「我订阅的」可能为空；不绕登录。UGC 只按任务最小引用，不批量传播。

**Web 书库**：

```powershell
python -X utf8 scripts/fanqie.py category-books --source web --category 1140 --gender male --page-index 0 --page-size 18 --web-sort hot
python -X utf8 scripts/fanqie.py category-books --source web --category 东方仙侠 --gender male --web-sort new --creation-status -1 --word-count -1
```

## 3. 搜索（注意真实翻页）

```powershell
python -X utf8 scripts/fanqie.py search 斗破 --suggest --limit 10
python -X utf8 scripts/fanqie.py search 斗破 --limit 10 --format json --out search_p0.json
```

**只传 `--offset 10` 会重复第一页！** 搜索真实翻页必须带上一页的 `search_id` 和 `passback`，或直接用 `--pages` 自动处理：

```powershell
# 自动连续 2 页（推荐）
python -X utf8 scripts/fanqie.py search 斗破 --pages 2 --limit 20 --format json --out search_p2.json

# 手动从 JSON 读取后翻页（值来自 search_p0.json）
python -X utf8 scripts/fanqie.py search 斗破 --offset 10 --search-id "<search_id>" --passback "<passback>" --limit 10
```

- App 搜索 `tab_type=3` 是书籍，一次约 10 本；`search --limit N` 只截断本次显示，不会让接口返回更多，也不会自动翻页。
- `--suggest` 返回联想词；点击/再次查询时用联想的 `name`（例如 斗破苍穹）作为 `query`。

## 4. 推荐流

```powershell
python -X utf8 scripts/fanqie.py recommend --source home --format json --out home.json
python -X utf8 scripts/fanqie.py recommend --source tab --tab-type 小说 --format json --out tab_novel.json
python -X utf8 scripts/fanqie.py recommend --source plan --format json --out new_book_show.json
python -X utf8 scripts/fanqie.py recommend --source book --book-id 7297316760233970688 --offset 0 --limit 10 --format json --out book_rec.json
```

`--source home`: 书城首页模块（排行榜/高分佳作/猜你喜欢；模块大小动态）；`tab`: 底部 Tab（推荐/小说/经典/知识/听书/看剧/视频/短篇/漫画/新书/商城，名称或数字）；`plan`: 新书首秀（动态条数，常见 30）；`book`: 按书推荐，分页传 `--offset` 为上一页 `next_offset`。

## 5. 书籍详情、书评与作品时间（2026-12-24 新 APK）

```powershell
# 详情默认附带点评人数/书评条数（多一次匿名书评统计请求）
python -X utf8 scripts/fanqie.py info 7297316760233970688
python -X utf8 scripts/fanqie.py info 7297316760233970688 --no-comments
python -X utf8 scripts/fanqie.py info 7297316760233970688 --format json --out book_detail.json
```

JSON 含书名、作者、分类、状态、评分、字数、章节数、首末章、简介、相关书号等，并保留 `raw` 原始详情（217+ 字段）。新增归一化字段：
- 时间：`created_at/created_at_ts`（`create_time`，创建时间）；`updated_at/updated_at_ts/updated_at_source`（App “最近更新”=`last_publish_time`，缺失回退 `last_chapter_update_time` 并标明来源）；`last_chapter_update_at`（末章更新）；`first_online_at`（`first_online_time` 是渠道→时间戳映射，取最早值）；`finished_at`（`creation_latest_finish_time`，完结时间）。均为东八区 ISO 8601。
- 统计：`score_count`（**点评人数** `extra.score_cnt`）、`score_text`（如“8.1万人点评”）、`comment_count`（**书评条数** `common_list_info.total`，未按用户去重），以及 `read_count_all`（累计阅读）、`all_bookshelf_count`、`listen_count`、`book_short_name`。`info` 不下载正文。

### 5.1 书评（点评人数、评论条数、具体书评）

```powershell
# 智能热门（默认）：含统计 + 书评列表；--limit 是每页条数 1..50
python -X utf8 scripts/fanqie.py comments 7143038691944959011 --limit 10
python -X utf8 scripts/fanqie.py comments 7143038691944959011 --limit 10 --format json --out reviews.json

# 最新书评：上游不返回统计（total/score_count=null），可继续翻页
python -X utf8 scripts/fanqie.py comments 7143038691944959011 --sort latest --limit 10

# 游标续页 / 连续抓 2 页去重合并 / 一直翻到无更多（最多 100 页）
python -X utf8 scripts/fanqie.py comments 7143038691944959011 --cursor '{"session_id":"...","offset":10}'
python -X utf8 scripts/fanqie.py comments 7143038691944959011 --pages 2 --limit 20 --format json
python -X utf8 scripts/fanqie.py comments 7143038691944959011 --pages 0 --limit 20 --format json --out all_reviews.json

# CSV：每行一条书评
python -X utf8 scripts/fanqie.py comments 7143038691944959011 --limit 50 --format csv --out reviews.csv
```

- **口径别混**：`score_count` 是点评人数（如 1,919,8xx 人，对应“192万人点评”）；`comment_count`/`total` 是书评条数（如 445,4xx 条，未去重用户，不能叫独立评论人数）；`score` 是作品 10 分制评分；书评项里的 `score`（样本常见 10）是单条书评的评分原值。
- JSON 的 `comments[]` 字段：`comment_id`、`text`、`score/score_value`、`score_suffix_text`（例如“阅读80小时后点评”）、`created_at/created_ts`、`user_id/user_name/user_avatar/user_description`、`digg_count`、`reply_count`、`reply_show_count`、`read_duration_ms`、`read_book_count`、`show_pv`、`forwarded_count`、`is_author_stick`、`user_digg`、`user_disagree`；缺失为 `null`/空串，不补造。
- 翻页：`next_cursor` 原样传给 `--cursor`；`--pages N` 自动处理并去重。`smart` 游标是含 `session_id/offset` 的 JSON 字符串，`latest` 是偏移数字字符串。
- `latest` 排序统计为 `null` 且 `stats_available=false`（上游返回 0 是未计算，不是真实 0 人/0 条）；`TimeAsc` 服务端拒绝未接入。需要统计时用 `smart`。
- MCP：`book_comments(book_id, sort="smart"|"latest", count, cursor, pages, include_raw)`；`book_detail` 默认 `include_comments=true`，可设 false。标准 MCP 另有字段投影、批量详情、查询快照导出与后台任务，共 15 工具；这些不是本 CLI 的子命令，本 Skill 只用于无 MCP 或明确选择 CLI 的场景。
- 动态性：点评人数、书评条数、书评列表随时变化；报告时带查询时间/书号。只读匿名公开书评，不发表/点赞/回复；图片书评结构与回复正文未归一化（`include_raw=true` 保留原文）。

### 5.2 本地持久化书架（2026-12-24 续作）

```powershell
# 默认目录：当前工作目录 bookshelf/；优先级 --shelf-dir > FANQIE_BOOKSHELF_DIR > cwd 下 bookshelf/（Web 对应 --bookshelf）
python -X utf8 scripts/fanqie.py shelf add 7350599113370520638
python -X utf8 scripts/fanqie.py shelf list
python -X utf8 scripts/fanqie.py shelf list --query 日记 --json
python -X utf8 scripts/fanqie.py shelf get 7350599113370520638
python -X utf8 scripts/fanqie.py shelf remove 7350599113370520638
```

- `shelf add` 匿名拉取详情并写 `snapshots/<id>.json`（book 归一化 + raw 原文）；`get` 只读本地快照，不联网；`remove` 删除索引与元数据快照，保留已下载 TXT（提示只说原位置保留）。
- 本 Skill 只提供 CLI 书架；Web 额外提供图形书架/离线全文保存（默认 `shelf.json`、`snapshots/`、TXT 在默认 `downloads/`，实际位置由 `--bookshelf`/`--downloads` 或环境变量决定）；MCP 使用 `local_bookshelf` 工具。多个入口要顺序共享同一份数据时，由宿主给它们注入同一个绝对路径：`FANQIE_BOOKSHELF_DIR`（相对环境变量值按进程工作目录解析）或各入口显式参数（优先于环境变量）。未设置时各入口保留原默认，不承诺自动共享；不要把档案目录当通用书库或并发写入保证。
- **1.2.0 离线重试状态**：CLI/共享书架中 `offline.status`/`attempt` 表示本次尝试，`last_success` 独立保留上次已验证成功 TXT 的元数据（私有 `_path` 不进入公开结果）。若已有成功文件，之后同名冲突或上游异常使本次 `save_offline` 失败，`shelf list` 会显示“本次重存失败 · 旧 TXT 可用”：应如实报告本次失败，同时说明原 TXT 关联仍保留、文件未被覆盖且仍可由 Web 书架下载；显式 `overwrite=true` 且成功才替换并显示 `ready`。
- **第二至四轮 A12/A16**：TXT 先写目标同目录唯一临时文件，完成写入/刷新/关闭后原子提交；写入中断、磁盘不足或提交失败会清理临时片段并完整保留旧文件。仅公开书架的错误、异常与历史诊断字段处理本地路径：新系统异常按类型/错误码转译为安全原因与重试提示，历史诊断无法可靠判断边界时整条降级为安全提示，不再逐个补特殊字符正则；书名、分类、简介、标签等业务数据保持原文。CLI 显式下载成功时仍按原合同输出结果路径。
- 上游失效/下架后的本地快照仍可读；但不能凭空获取从未保存过的下架内容；不要尝试绕过登录读取他人书架或“小黑屋”。
- 续作性能：阅读 API 主机为 `api5-normal-sinfonlinea.fqnovel.com`；Web 有短 TTL 缓存，CLI 每次直连上游；详见项目 `docs/SHELF_AND_PERFORMANCE_AUDIT.md`。

## 6. 下载 TXT（整本/章节范围/批量）

```powershell
# 单本整本到指定目录（可能耗时数分钟；文件名 <书名>__<book_id>.txt，UTF-8 无 BOM）
python -X utf8 scripts/fanqie.py download 7297316760233970688 --out downloads

# 只取 1–2 章验证链路（章节序号从 1 起，含两端）
python -X utf8 scripts/fanqie.py download 7297316760233970688 --out downloads --start 1 --end 2

# 从之前导出的 JSON 批量下载前 5 本；已有文件需要 --overwrite 才会覆盖
python -X utf8 scripts/fanqie.py download --input-json app_rec_p3.json --out downloads --limit 5

# 抓取时顺手下载（rank/category-books/recommend/search 都支持）
python -X utf8 scripts/fanqie.py rank --source app --rank app_completed --limit 10 --download downloads --max-download 3
```

下载目录优先级：`download --out DIR` / 列表附带 `--download DIR`（显式，优先） > `FANQIE_DOWNLOAD_DIR`（相对值按进程 cwd） > cwd 下 `downloads/`。`--out` 在该子命令是 TXT 输出目录，不是其它子命令的 JSON/CSV `--out` 文件。

下载参数：`--delay` 章节批取间隔秒数（默认 0.4，别随意压到 0）、`--start/--end` 范围、`--no-indent` 不缩进、`--overwrite` 覆盖、`--timeout/--retries/--verbose` 排查。下载会创建目录并写文件；整本网文可能几十/几百章，先告知用户耗时，不要无上限批量分发。仅在用户明确要求保存/下载时执行；已有同名 TXT 时不加 `--overwrite` 会失败且保留原文件。

---

## 数据流与命令组合

- **JSON 链式**：`... --format json --out X.json` → 用 `read`/`python` 查看 → `download --input-json X.json ...`（支持排行榜、分类、推荐、搜索的 JSON）。
- 也可直接让抓取命令带 `--download DIR --max-download N`。
- **典型任务**：
  1. “女频有哪些榜/找一本女频书” → `ranks` → `rank --source app --rank female_recommend`，或 `categories --source web --gender female` → `category-books --source web --category <ID/名> --gender female`。
  2. “App 榜单太少，多拿点” → 先确认榜；`rank --pages N`，或 `--category-id` 切主分类；分类子榜用 `category_new_108` 并保持默认 37。
  3. “查某本书的详细信息/评分/简介” → `search <关键词>` 拿 `book_id` → `info <book_id>`。
  4. “把这本/这几本保存为 TXT” → `download <book_id> --out <目录>` 或从导出 JSON 批量。
  5. “按某个分类/新分类条件找书” → `categories` 拿 ID/原子 → `category-books`（新分类页加 `--app-new-page` 及参数）。

## 规则与边界

- **动态数据**：榜单排名、书目、推荐、搜索第一页都会随时间、匿名设备和活动变化；不要承诺固定名次/固定总数。报告结果时给出查询时间、榜单 key/分类 ID、偏移量和是否去重。
- **只做匿名能力**：不要求用户给账号/Cookie；匿名书评列表/点评人数/书评条数已接入可查；未接入的登录态能力（发表/点赞/回复书评、段评、书架、阅读进度、作者后台、礼物活动等）不要编造能查；需要时说明限制。
- **指标口径**：`score_count`=点评人数，`comment_count/total`=书评条数（非去重用户数）；`updated_at` 取 `last_publish_time`（缺失回退末章并看 `updated_at_source`）；`latest` 的统计字段是 `null`，不要显示成 0。
- **本地内容与下架边界**：“小黑屋”不是匿名接口能力；未发现下架书库。App 的“小黑屋”字符串是任务惩罚文案，书籍侧是“已下架/BookStatus.OFFLINE”；个人书架接口为登录态，离线下载记录只标记“已下架 · 已下载 N 章”，不能据此声称可获取下架全文。只保存已匿名获得的公开内容；本地书架移出条目不清除已下载 TXT，注意个人数据与版权。
- **版权与用途**：仅用于个人学习、研究与备份；遵守平台条款，不转载/商用/批量分发正文。
- **来源可靠性**：以工具返回的真实响应为准；API 错误会显示 `FanqieError`/HTTP/校验失败信息。可先加 `--timeout 30 --retries 4 --verbose` 定位。
- **不要改 Web/DSH 服务**：本 CLI 不占用或启动本地 Web / DSH GUI 端口（本工作区 Web 显式用 8766，源码历史默认 8765，8765 留给红果服务）；本地 Web 服务是独立项目，本技能不启动/停止它。
- **MCP 与技能二选一**：若会话已有归属于 fanqie 的 MCP 工具（如 `mcp__fanqie__*`），用 MCP 工具和标准指南 `fanqie-novel`，不要运行本 CLI 技能；只有无 MCP 或用户明确选择 CLI 时本技能才生效。MCP 的翻页/指标提示与本文原则相同。

## 常见踩坑

| 症状 | 原因/处理 |
|---|---|
| 搜索第二页和第一页相同 | 没带上一页 `search_id` + `passback`；直接用 `search --pages 2` 或从 JSON 抄参数。 |
| App 榜单 `pages 3` 却不到 90 本 | 该榜只有首屏/后页重复（追更、巅峰等），或已到末尾；客户端已去重，换榜或 `--category-id`。 |
| 分类子榜为空 | `category_new_108/116/135` 默认 `category_id=37`；显式 `0` 可能空。 |
| 新分类页报错或返回空 | `category_id` 必须是新分类页原子里的数字 ID，并同时带 `--app-new-page --category-type ... --selected-items ... --selected-item-from-front-page ...`。 |
| 下载说文件已存在 | 用新 `--out` 目录、换书号，或显式 `--overwrite`。 |
| 大量抓取很慢/超时 | 网络请求有重试与超时；减小 `--pages/--limit`，先单页验证；下载支持 `--start/--end` 分段。 |
| 文字乱码 | 用 `python -X utf8` 调用；文件已是 UTF-8 无 BOM，PowerShell 查看可 `Get-Content -Encoding UTF8`。 |
