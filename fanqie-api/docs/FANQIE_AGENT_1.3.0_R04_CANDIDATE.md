# 1.3.0 / MCP 0.6.0 候选记录（R04，已独立签收）

- 日期：2026-12-31（Asia/Shanghai）
- 签收结果：2026-12-31 独立第三方复核结论为**建议签收**（复核时 HEAD `40d026a`，五件哈希不变）；报告见 [R04 独立验收报告](FANQIE_AGENT_1.3.0_R04_INDEPENDENT_ACCEPTANCE.md)。本文件保留候选阶段记录；历史 R03 与 1.2.2 原件保留不动。
- 附注：独立报告提出 F1（书荒话题数 14/15/18 动态波动，文案/断言硬编码 14）与 O1（出版 7 项上游单页），均为非阻断项；未改动已签收制品，留待下一候选处理。
- 目标：在不砍现有能力的前提下，把 2026-12-31 只读盘点确认的 App 7.4.9.32 能力接入产品：
  - 完整榜单（App 对齐层，新 cell `7098235271900037133`）：小说 11 + 出版 7；旧 65 榜保留为扩展/历史研究层。
  - 搜索筛选 `selected_items`、分类联想标签书单 `search_source_id`。
  - 作者作品 `author_book/get`（`user_id=2_<AuthorId>`）。
  - 书荒：14 话题榜、话题详情 + 10 本热读榜、帖子分页。
- 取证与边界：[盘点报告](../research/audit/app_inventory_20261231/REPORT.md) · [MuMu 实机与抓包复核](../research/audit/independent_1.3.0_R04/emulator_20261231.md) · [用户截图对照](../research/audit/independent_1.3.0_R04/screenshots_20261230.md) · [R04 复验记录](FANQIE_AGENT_1.3.0_R04_ACCEPTANCE.md) · [第三方复核提示词](FANQIE_AGENT_1.3.0_R04_REVIEW_PROMPT.md)。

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
- `python -B -X utf8 tests/test_agent_delivery.py`：**23/23 通过**（2026-12-31 17:47 关闭 Clash 透明代理后复跑：`log.snssdk.com` 解析到真实公网 IP、TLS 正常、匿名设备注册成功）。输出保存为 `research/audit/independent_1.3.0_R04/agent_delivery.txt`。
- 为 1.3.0/当前上游动态行为同步了两处测试断言，均未放宽产品接口：
  - A04 目录 `hints` 由 0.2.0 基线 11 条变为 15 条：在旧 0–4 后新增 complete_rank / 搜索筛选 / author+topics 三条，旧的 app_new、字段投影、batch、书评、下载、书架、动态说明全部保留；测试逐条核对新增与旧顺序。
  - A07 在首次 `app_recommend` 前加一次预热调用：全新匿名设备的首请求会初始化动态推荐，紧接着 `offset=30` 可能重放冷启动列表；预热后两页 30+30、交集 0。这是上游动态流行为，未改旧 65 榜接口；`app_rank` 的 `pages>1` 仍自动去重。
  - 旧契约测试同步：p1/p2/antigravity 的 15 工具计数与精确键集合更新为 18 工具与新增 search/suggest 键；旧键、旧顺序和旧调用参数仍逐项断言。插件状态侧栏由 15 改为 18 工具。
- 全量 13 个套件已复跑：12 套通过（p1 77、p2 31、exports 20、jobs 30、detail 35、offline 14、mcp 6、antigravity 4、complete_rank 11、web_smoke 62、live_smoke 29、live_complete_rank 19）；交付套件在 2026-12-31 17:47 与 20:04 关闭 Clash 时两次 23/23（18:37 代理重新开启时联网段被 `log.snssdk.com` 阻断，未计）。结果在 `research/audit/independent_1.3.0_R04/agent_delivery.txt`；汇总见 [R04 复验记录](FANQIE_AGENT_1.3.0_R04_ACCEPTANCE.md) 与 `suite_results.json`。
- 已同步个人安装指南 `~/.dsh/skills/fanqie-novel/SKILL.md`（旧 1.2.1 备份为同目录 `SKILL.md.bak-1.2.1`）；`project_check.py` 不再报安装指南警告。
- Web 临时回环端口人工/浏览器走查：完整榜单（推荐/出版/巅峰子榜/作者/书荒）、作者作品、书荒话题详情与帖子、搜索联想→分类书单→`selected_items` 筛选均可用；旧 65 层可切换。
- 说明：以上是维护方复验，不等于独立第三方签收；正式签收前仍由独立方按 [SPEC](SPEC.md) 复核。

## 未决与边界

- **14+ 榜差异已解释（不是缺失/版本问题）**：从会话附件恢复用户 2026-12-30 原截图后确认，图1 是旧版「番茄推荐榜」（主分类 `全部/穿越/系统/都市/现代言情/玄幻/古代` 与旧 `app_rank` 的 `rank_page.categories` 完全对应；左栏混合了小说/听书/短篇/出版/作者等旧入口），不是新版「完整榜单」。当前 7.4.9.32 实机的新版完整榜单为顶部 6 分类 + 小说 11 项；旧 65 榜已保留为扩展层。详见 `research/audit/independent_1.3.0_R04/screenshots_20261230.md`。
- **巅峰男生/女生子榜已修复**：真机抓包确认 `specific_sub_tab_type=5`（男生）/`4`（女生）与 `client_req_type=4`；月/男/女实测 30/30/29 本且互不相同。服务端一次只填充被选子榜，因此 `sub_cells` 仅被选子榜有 `count`，其余为 `null`；男/女子榜按单页处理（`offset=30` 返回同份书单，`has_more=false`）。
- 书荒广场混合流：当前 7.4.9.32 App 无该入口；App 内搜索“书荒广场”的社区结果里用户在问“为什么书荒广场没了/找不到”，说明该能力已从当前版本移除或仅旧版/旧 H5 有。`forum/square` 只返回 18 个圈子，`square_cell` 也是圈子卡片；`forum/get_mixed` 只在旧 H5 脚本/路由表出现，原生 KMP RPC 无对应方法，H5 `v1` 裸匿名返回 101003。当前提供书荒榜 + 话题详情/热读榜/帖子，**不冒充**完整广场混合流；如需按旧版截图补齐，需对应 APK/版本或真实页面会话抓包。
- 非小说媒体（短剧/漫剧/听书/短篇/漫画）不进入小说主产品。
- 旧 65 榜保持原接口与默认行为；新层只在 `complete_rank` / `/api/ranks/complete` / Web「完整榜单」暴露。
- 未修改历史验收记录、探针、夹具；R03 历史原件保留。
