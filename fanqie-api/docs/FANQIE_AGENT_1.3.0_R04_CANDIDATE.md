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
- `python -B -X utf8 tests/live_complete_rank.py`：**17/17 通过**（匿名实网、只读；旧 65 仍在、完整榜 18、推荐两页 overlap=0、巅峰嵌套、作者作品 `2_`、书荒 14 话题/详情/帖子、搜索筛选/分类书单、旧 `app_peak` 未混层）。输出保存为 `research/audit/independent_1.3.0_R04/live_complete_rank.txt`。
- `python -B -X utf8 tests/web_smoke.py`：ALL WEB SMOKE TESTS PASSED（含旧能力回归）。
- `python -B -X utf8 tests/test_agent_delivery.py`：非联网契约项 A01/A02/A05/A06/A11/A12/A14/A16/R1/R2 通过；A03/A04/A07–A10 在联网段均卡在匿名设备注册。A03/A04 在注册前的 18 工具/新工具名/旧 65 不变/工具契约检查已通过。**不计为通过，也不把网络错误归给新代码。**
- 失败原因已定位为外部端点：`log.snssdk.com:443` 的 TLS 握手 `UNEXPECTED_EOF_WHILE_READING`（`curl` 同样 `schannel` 握手失败），而使用已有匿名设备缓存的 `test_mcp.py`、`web_smoke.py`、`live_complete_rank.py` 均正常。待网络恢复后只需复跑 A03/A04/A07–A10。
- 已同步个人安装指南 `~/.dsh/skills/fanqie-novel/SKILL.md`（旧 1.2.1 备份为同目录 `SKILL.md.bak-1.2.1`）；`project_check.py` 不再报安装指南警告。
- Web 临时回环端口人工/浏览器走查：完整榜单（推荐/出版/巅峰子榜/作者/书荒）、作者作品、书荒话题详情与帖子、搜索联想→分类书单→`selected_items` 筛选均可用；旧 65 层可切换。
- 说明：以上是开发自测，不等于独立验收。正式签收前仍需按 [SPEC](SPEC.md) 做发布物/宿主/回滚矩阵复验。

## 未决与边界

- 当前 7.4.9.32 在本机仅见小说 11 项，未复现用户截图 14+；工作区未找到那张原始截图，需要对应版本/渠道/截图才能继续，不能猜测。
- 巅峰榜男生/女生子榜：本轮对 `gender_list_type`（0/1/2）、`list_gender`（0/1/2）、`rank_sub_info_type`（0/1/2/3）、`rank_sub_info_id`（0/1/2）、`rank_list_sub_tab_type`（4/5）、`rank_list_sub_tab_type_list`（1,2 / 4,5 / 1,2,4,5 / 全量）、`list_type`（daily/monthly/male/female/week 等）做了组合探测，`cell_data` 仍固定返回 `月榜 30 / 男生榜 0 / 女生榜 0`，且空子 cell 的 `rank_list_sub_tab_type` 分别为 5（男生）/4（女生）。判断为服务端当前匿名返回/AB 结果，不再用伪造数据填充；默认月榜已接入，UI 如实显示 0 本。
- 书荒广场混合流：本轮核实 `forum/square` 只返回圈子（18 个圈子，`cell_data[1]` 为圈子卡片）；`forum/square_cell` 是圈子 cell 的 POST（`tab_type/cell_name{name,cell_id}/offset/limit/session_id`），返回的是圈子卡片而非帖子流；`forum/get_mixed` 只在 H5 脚本与旧路由表出现，原生 KMP RPC 无对应方法，APP POST（`v:version`/`v1`，空 body 及多种 tab 参数）返回 101015/101003，H5 `v1` 返回 101003（需要其页面会话/签名，非裸匿名调用）。因此当前提供书荒榜 + 话题详情/热读榜/帖子，**不冒充**完整广场混合流；待抓到真实页面请求后追加。
- 非小说媒体（短剧/漫剧/听书/短篇/漫画）不进入小说主产品。
- 旧 65 榜保持原接口与默认行为；新层只在 `complete_rank` / `/api/ranks/complete` / Web「完整榜单」暴露。
- 未修改历史验收记录、探针、夹具；R03 历史原件保留。
