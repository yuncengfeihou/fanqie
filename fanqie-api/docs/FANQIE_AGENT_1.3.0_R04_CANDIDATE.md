# 1.3.0 / MCP 0.6.0 候选记录（R04，开发候选，未签收）

- 日期：2026-12-31（Asia/Shanghai）
- 性质：**开发候选**，不是正式签收。历史 R03 签收与 1.2.2 原件保留不动。
- 目标：在不砍现有能力的前提下，把 2026-12-31 只读盘点确认的 App 7.4.9.32 能力接入产品：
  - 完整榜单（App 对齐层，新 cell `7098235271900037133`）：小说 11 + 出版 7；旧 65 榜保留为扩展/历史研究层。
  - 搜索筛选 `selected_items`、分类联想标签书单 `search_source_id`。
  - 作者作品 `author_book/get`（`user_id=2_<AuthorId>`）。
  - 书荒：14 话题榜、话题详情 + 10 本热读榜、帖子分页。
- 取证与边界：[盘点报告](../research/audit/app_inventory_20261231/REPORT.md)。

## 新增工具与入口

- MCP 18 工具：新增 `complete_rank`、`author_works`、`book_topics`；`search` 增加 `selected_items`、`search_source_id`、`clicked_content`。旧 15 工具与原 `app_rank`/`catalog` 计数/65 榜不变。
- CLI：`ranks --source complete`、`rank --source complete [--section novel|pub] [--sub-cell 月榜|男生榜|女生榜]`、`author`、`topics rank|detail|posts`、`category-board`；`search --selected-items`。
- Web：默认「完整榜单」；「扩展研究榜」开关；作者作品页；书荒页；搜索筛选/分类书单。新增 `/api/ranks/complete`、`/api/author/works`、`/api/topics`、`/api/category-board`。

## 本轮已执行检查

- `python -B -X utf8 tests/test_complete_rank.py`：11/11 通过（离线；新 cell、嵌套巅峰、作者/话题、author `2_` 前缀、selected_items/search_source_id）。
- `python -B -X utf8 tests/test_offline.py`：14/14 通过。
- `python -B -X utf8 tests/test_mcp.py`：6/6 通过（含匿名实网 app_rank/search、本地 stdio 18 工具）。
- `python -B -X utf8 tools/build_agent_packages.py`：1.3.0 / MCP 0.6.0 重新构建；候选五件摘要见 `research/audit/independent_1.3.0_R04/candidate.json`。
- `python -B -X utf8 tools/project_check.py --quick`：候选五件一致；ZIP 的 gift_export 5 项、resume_optional 6 项与隔离 RankExportRegressionTests 通过。
- `python -B -X utf8 tests/web_smoke.py`：ALL WEB SMOKE TESTS PASSED（含旧能力回归）。
- `python -B -X utf8 tests/test_agent_delivery.py`：非联网契约项 A01/A02/A05/A06/A11/A12/A14/A16/R1/R2 通过；A03/A04 及 A07–A10 在本轮多次出现 `device_register ... SSL: UNEXPECTED_EOF_WHILE_READING`（匿名注册网络抖动），其中 A03/A04 的静态工具契约检查已通过，联网段待复验。**不计为通过，也不把网络错误归给新代码。**
- Web 临时回环端口人工/浏览器走查：完整榜单（推荐/出版/巅峰子榜/作者/书荒）、作者作品、书荒话题详情与帖子、搜索联想→分类书单→`selected_items` 筛选均可用；旧 65 层可切换。
- 说明：以上是开发自测，不等于独立验收。正式签收前仍需按 [SPEC](SPEC.md) 做发布物/宿主/回滚矩阵复验；安装的个人 fanqie-novel 指南与当前源不一致，需在独立验收时同步。

## 未决与边界

- 当前 7.4.9.32 在本机仅见小说 11 项，未复现用户截图 14+；需截图对应版本/渠道。
- 巅峰榜男生/女生子榜当前返回 0 本，参数待补；默认月榜已接入。
- 书荒广场混合流（`forum/get_mixed` / `square_cell`）尚未定位；当前提供书荒榜 + 话题详情/热读榜/帖子，不冒充完整广场。
- 非小说媒体（短剧/漫剧/听书/短篇/漫画）不进入小说主产品。
- 旧 65 榜保持原接口与默认行为；新层只在 `complete_rank` / `/api/ranks/complete` / Web「完整榜单」暴露。
- 未修改历史验收记录、探针、夹具；R03 历史原件保留。
