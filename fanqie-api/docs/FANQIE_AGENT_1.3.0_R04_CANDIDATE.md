# 1.3.0 / MCP 0.6.0 候选记录（R04，开发候选，未签收）

- 日期：2026-12-31（Asia/Shanghai）
- 性质：**开发候选**，不是正式签收。历史 R03 签收与 1.2.2 原件保留不动。
- 目标：在不砍现有能力的前提下，把 2026-12-31 只读盘点确认的 App 7.4.9.32 能力接入产品：
  - 完整榜单（App 对齐层，新 cell `7098235271900037133`）：小说 11 + 出版 7；旧 65 榜保留为扩展/历史研究层。
  - 搜索筛选 `selected_items`、分类联想标签书单 `search_source_id`。
  - 作者作品 `author_book/get`（`user_id=2_<AuthorId>`）。
  - 书荒：14 话题榜、话题详情 + 10 本热读榜、帖子分页。
- 取证与边界：[盘点报告](../research/audit/app_inventory_20261231/REPORT.md) · [MuMu 实机与抓包复核](../research/audit/independent_1.3.0_R04/emulator_20261231.md)。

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
- `python -B -X utf8 tests/live_complete_rank.py`：**19/19 通过**（匿名实网、只读；旧 65 仍在、完整榜 18、推荐两页 overlap=0、巅峰月/男生/女生三子榜 30/30/29 且互不相同、作者作品 `2_`、书荒 14 话题/详情/帖子、搜索筛选/分类书单、旧 `app_peak` 未混层）。输出保存为 `research/audit/independent_1.3.0_R04/live_complete_rank.txt`。
- **MuMu 12 实机复核**（7.4.9.32）：完整榜单实机为顶部 6 分类 + 小说 11 项；巅峰榜 `月榜/男生榜/女生榜/往期` 三子榜都有书；抓包确认男生榜 `specific_sub_tab_type=5`、女生榜 `=4`、`client_req_type=4`，服务端一次只填被选子榜。记录见 `research/audit/independent_1.3.0_R04/emulator_20261231.md`（原始抓包仅在本机 `.cache`，未入库）。
- `python -B -X utf8 tests/web_smoke.py`：ALL WEB SMOKE TESTS PASSED（含旧能力回归）。
- `python -B -X utf8 tests/test_agent_delivery.py`：非联网契约项 A01/A02/A05/A06/A11/A12/A14/A16/R1/R2 通过；A03/A04/A07–A10 在联网段均卡在匿名设备注册。A03/A04 在注册前的 18 工具/新工具名/旧 65 不变/工具契约检查已通过。**不计为通过，也不把网络错误归给新代码。**
- 失败原因已定位为当前链路上的注册端点：本机 Clash 透明代理（fake-IP `198.18.0.0/15`）下 `log.snssdk.com:443` 握手 `UNEXPECTED_EOF_WHILE_READING`，`curl` 同样失败；用公共 DoH 取真实 IP 直连或走本地代理也失败，而 `api5-normal-sinfonlinea.fqnovel.com`、`fanqienovel.com` 正常。使用已有匿名设备缓存的 `test_mcp.py`、`web_smoke.py`、`live_complete_rank.py` 均正常；不是代码回归，也不是整个网络不可用。待该端点可达后复跑 A03/A04/A07–A10。
- 已同步个人安装指南 `~/.dsh/skills/fanqie-novel/SKILL.md`（旧 1.2.1 备份为同目录 `SKILL.md.bak-1.2.1`）；`project_check.py` 不再报安装指南警告。
- Web 临时回环端口人工/浏览器走查：完整榜单（推荐/出版/巅峰子榜/作者/书荒）、作者作品、书荒话题详情与帖子、搜索联想→分类书单→`selected_items` 筛选均可用；旧 65 层可切换。
- 说明：以上是开发自测，不等于独立验收。正式签收前仍需按 [SPEC](SPEC.md) 做发布物/宿主/回滚矩阵复验。

## 未决与边界

- 当前 7.4.9.32 在 MuMu 12 实机就是小说 11 项（顶部 6 分类 + 左栏 11 项）；未复现用户截图 14+；工作区未找到那张原始截图，需要对应版本/渠道/截图才能继续，不能猜测。
- **巅峰男生/女生子榜已修复**：真机抓包确认 `specific_sub_tab_type=5`（男生）/`4`（女生）与 `client_req_type=4`；月/男/女实测 30/30/29 本且互不相同。服务端一次只填充被选子榜，因此 `sub_cells` 仅被选子榜有 `count`，其余为 `null`；男/女子榜按单页处理（`offset=30` 返回同份书单，`has_more=false`）。
- 书荒广场混合流：当前 7.4.9.32 App 无该入口；App 内搜索“书荒广场”的社区结果里用户在问“为什么书荒广场没了/找不到”，说明该能力已从当前版本移除或仅旧版/旧 H5 有。`forum/square` 只返回 18 个圈子，`square_cell` 也是圈子卡片；`forum/get_mixed` 只在旧 H5 脚本/路由表出现，原生 KMP RPC 无对应方法，H5 `v1` 裸匿名返回 101003。当前提供书荒榜 + 话题详情/热读榜/帖子，**不冒充**完整广场混合流；如需按旧版截图补齐，需对应 APK/版本或真实页面会话抓包。
- 非小说媒体（短剧/漫剧/听书/短篇/漫画）不进入小说主产品。
- 旧 65 榜保持原接口与默认行为；新层只在 `complete_rank` / `/api/ranks/complete` / Web「完整榜单」暴露。
- 未修改历史验收记录、探针、夹具；R03 历史原件保留。
