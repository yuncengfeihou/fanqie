# FQ-AGENT-002 · 1.3.0 / MCP 0.6.0 · R04 复验记录

**维护方复验；2026-12-31 独立第三方复核结论：建议签收。** 上海时间。候选五件与候选记录：[R04 候选记录](FANQIE_AGENT_1.3.0_R04_CANDIDATE.md)、`research/audit/independent_1.3.0_R04/candidate.json`；独立报告：[R04 独立验收报告](FANQIE_AGENT_1.3.0_R04_INDEPENDENT_ACCEPTANCE.md)（复核时 HEAD `40d026a`，五件哈希不变）。正式签收基线已更新为 1.3.0 / MCP 0.6.0；本记录与独立报告分开保留。

证据根：`research/audit/independent_1.3.0_R04/`。下表证据路径相对本文件。

| 文件 | 字节 | SHA-256 |
|---|---:|---|
| fanqie-agent.zip | 144132 | a2b11385da3ae7ffa91d86aa99b11b9ac37d641a79be020a8342a5cf3b3a0239 |
| fanqie-cli-skill.zip | 110255 | 54d4635d9aeb8882c3685e6e039c3e2cd0754b1d08cc2ee50187c8665339af12 |

构建环境、联网/替身范围：匿名公开只读接口；未登录、未绕风控、未批量取正文。原始抓包和用户截图仅在本机临时目录，未入库。证据中的指纹、设备号、令牌、正文和 UGC 已去除。

## 本次候选范围

1. App 7.4.9.32「完整榜单」新 cell `7098235271900037133`：小说 11 项 + 出版 7 项；旧 65 榜保留为扩展/研究层，两层不混。
2. 巅峰榜嵌套子榜：`sub_cell=月榜|男生榜|女生榜`，三子榜均有书；单次响应只填充被选子榜。
3. 作者榜与作者作品 `author_book/get`（`user_id=2_<AuthorId>`）；书荒榜 14 话题、话题详情 + 10 本热读榜、帖子分页。
4. 搜索筛选 `selected_items`、分类联想 `search_source_id` + `clicked_content=auto` 标签书单、翻页令牌。
5. MCP 18 工具（新增 `complete_rank`、`author_works`、`book_topics`）；Web/CLI/插件状态/指南同步；旧能力兼容。

## 验收矩阵

<!-- results -->
| ID | 候选版本 | 操作与输入 | 预期与实际 | 状态 | 证据相对路径 | 关闭条件 |
|---|---|---|---|---|---|---|
| D01 | 1.3.0 | 完整榜单 18 个 key、实网分页与选择器 | 小说 11 + 出版 7，cell 名称/操作校验通过；推荐两页 overlap=0；选择器 6 个顶部分类 | 通过 | ../research/audit/independent_1.3.0_R04/live_complete_rank.txt | — |
| D02 | 1.3.0 | 巅峰榜月/男生/女生与 MuMu 12 实机 | 30/30/29 本且三份书单不同；抓包 `specific_sub_tab_type=5/4`、`client_req_type=4`；未选子榜 `count=null`，Web/CLI 显示 `—` | 通过 | ../research/audit/independent_1.3.0_R04/emulator_20261231.md、../research/audit/independent_1.3.0_R04/live_complete_rank.txt | — |
| D03 | 1.3.0 | 作者榜与 `author_works` | 作者榜 50 位；`user_id=2_<AuthorId>` 可取作品，`三九音域 total=3` | 通过 | ../research/audit/independent_1.3.0_R04/live_complete_rank.txt | — |
| D04 | 1.3.0 | 书荒榜、话题详情、热读榜、帖子 | 14 话题；话题详情 + 10 本热读榜；帖子分页 10 条、计数保留 | 通过 | ../research/audit/independent_1.3.0_R04/live_complete_rank.txt | — |
| D05 | 1.3.0 | 搜索 `selected_items`、分类联想与标签书单 | 筛选生效；`女强` 分类联想 → `search_source_id` → 10 本标签书单；两页无交集 | 通过 | ../research/audit/independent_1.3.0_R04/live_complete_rank.txt、../research/audit/independent_1.3.0_R04/screenshots_20261230.md | — |
| D06 | 1.3.0 | 旧 65 榜与旧接口默认行为 | 65 key/10 组不变；旧 `app_peak` 仍走旧 cell；旧 65 入口与默认参数未改 | 通过 | ../research/audit/independent_1.3.0_R04/live_complete_rank.txt、../research/audit/independent_1.3.0_R04/suite_results.json | — |
| D07 | 1.3.0 | MCP 工具合同、三入口一致、插件状态 | 18 工具；catalog hints 15 条；source/标准包/DSH 干净副本一致；插件状态 18 工具 | 通过 | ../research/audit/independent_1.3.0_R04/agent_delivery.txt、../research/audit/independent_1.3.0_R04/suite_results.json | — |
| D08 | 1.3.0 | 交付套件 A01–A16/R1/R2 | 23/23 通过，exit=0（2026-12-31 17:47 与 20:04 两次关闭 Clash 后复跑；18:37 代理重新开启时曾阻断，未计为通过） | 通过 | ../research/audit/independent_1.3.0_R04/agent_delivery.txt、../research/audit/independent_1.3.0_R04/suite_results.json | — |
| D09 | 1.3.0 | 其余 12 套回归与实网自测 | p1 77、p2 31、exports 20、jobs 30、detail 35、offline 14、mcp 6、antigravity 4、complete_rank 11、web_smoke 62、live_smoke 29、live_complete_rank 19 全过 | 通过 | ../research/audit/independent_1.3.0_R04/suite_results.json、../research/audit/independent_1.3.0_R04/live_complete_rank.txt | — |
| D10 | 1.3.0 | 用户 2026-12-30 两张截图对照 | 图1 是旧版「番茄推荐榜」（旧主分类 + 混合旧榜），不是新版完整榜单 11 项；图2 是 `女强` 搜索分类联想 + 筛选 + 标签书单，不是独立名次接口 | 通过 | ../research/audit/independent_1.3.0_R04/screenshots_20261230.md | — |
| D11 | 1.3.0 | 当前 App 书荒广场入口 | 7.4.9.32 无入口；社区搜索结果中用户也在问“没了/找不到”；原生无 `forum/get_mixed`，旧 H5 裸匿名 101003；产品以书荒榜+话题+热读+帖子覆盖，不冒充广场混合流 | 通过 | ../research/audit/independent_1.3.0_R04/emulator_20261231.md | — |
| D12 | 1.3.0 | 隔离构建、候选五件、指南同步、离线检查 | 双构建一致；`project_check --quick` 五件与 R04 候选一致、ZIP 回归通过；个人安装指南与源码逐字节一致 | 通过 | ../research/audit/independent_1.3.0_R04/candidate.json、../research/audit/independent_1.3.0_R04/suite_results.json | — |
| D13 | 1.3.0 | 独立第三方签收 | 2026-12-31 独立第三方复核：A1–A5、B 13 套、C1–C8、D 必测均通过，结论**建议签收**；附 F1/O1 非阻断项 | 通过 | FANQIE_AGENT_1.3.0_R04_INDEPENDENT_ACCEPTANCE.md、../research/audit/independent_1.3.0_R04/independent/summary.json | — |
<!-- /results -->

## 套件明细

2026-12-31 18:37 全量运行（当时 Clash 被重新开启，仅注册端点受阻）；交付套件另外在 17:47 与 20:04 关代理时两次通过，分开记录：

| 套件 | 通过/总数 | 失败 | 退出码 | 秒 | 说明 |
|---|---:|---:|---:|---:|---|
| test_agent_delivery | 23/23 | 0 | 0 | 57.072 | 20:04 关代理复跑；17:47 曾 23/23；18:37 被阻断未计 |
| test_agent_p1 | 77/77 | 0 | 0 | 1.37 | 1.3.0 新增搜索键/18 工具适配 |
| test_agent_p2 | 31/31 | 0 | 0 | 0.64 | 18 工具适配 |
| test_agent_exports_unit | 20/20 | 0 | 0 | 0.88 | — |
| test_download_jobs_unit | 30/30 | 0 | 0 | 5.19 | — |
| test_detail_projection_unit | 35/35 | 0 | 0 | 0.49 | — |
| test_offline | 14/14 | 0 | 0 | 0.92 | — |
| test_mcp | 6/6 | 0 | 0 | 8.45 | — |
| test_antigravity_plugin | 4/4 | 0 | 0 | 2.29 | 状态 18 工具 |
| test_complete_rank | 11/11 | 0 | 0 | 0.30 | 新增峰值三子榜与 `count=null` |
| web_smoke | 62/62 | 0 | 0 | 25.63 | 浏览器 API/JS 回归 |
| live_smoke | 29/29 | 0 | 0 | 19.09 | 实网只读 |
| live_complete_rank | 19/19 | 0 | 0 | 12.15 | 实网完整榜 |

## 测试适配说明

- A04：catalog hints 由 0.2.0 基线 11 条变为 15 条（新增 complete_rank、搜索筛选、author+topics 三条；旧 hint 与字段/batch 提示保留并逐条核对）。
- A07：全新匿名设备首次 `app_recommend` 会初始化动态推荐；紧接 `offset=30` 可能重放冷启动列表。测试在首次前预热一次；预热后两页 30+30、交集 0；`pages>1` 仍自动去重。
- test_agent_p1/p2：18 工具；search 新增键（`selected_items`、`search_source_id`、`clicked_content`、`selector_rows`、`selectors`）与调用形状；suggest 新增 `category_suggestions`、`hint`。旧键、旧顺序和旧请求参数仍逐项核对。
- test_antigravity_plugin 与插件状态侧栏：15 → 18 工具；补 `complete_rank`/`author_works`/`book_topics` 展示。

## 未决与边界

- **独立签收已完成**：2026-12-31 独立第三方复核结论为“建议签收”，报告见 [R04 独立验收报告](FANQIE_AGENT_1.3.0_R04_INDEPENDENT_ACCEPTANCE.md)，证据在 `research/audit/independent_1.3.0_R04/independent/`；旧正式基线 1.0.4 保留为历史。
- **F1（低风险、非阻断）**：书荒话题数上游实测 14/15/18 波动，产品如实返回全部，但 `fanqie_api.py` 提示、CLI、Skill 指南与 `live_complete_rank.py` 断言硬编码 14，实网套件偶发 18/19；建议下一候选改为动态计数或 `>=14`，改后需重建并复核。
- **O1（上游行为）**：出版 7 项上游均为单页（`has_more=false`、`next_offset=0`），产品如实返回，不伪造第二页；若未来要求“出版分页”，需先取得上游分页证据。
- **网络前提**：2026-12-31 17:47、20:04 关闭 Clash 后交付套件均 23/23；18:37 曾再次检测到 Clash fake-IP 与 `log.snssdk.com` TLS EOF。若代理被重新开启，重跑交付套件会卡在匿名注册；请保持关闭或放行该端点。
- **书荒广场旧混合流**：当前 7.4.9.32 已无入口；如需按旧版截图补齐，需旧版 APK 或真实页面会话抓包。
- **14+ 榜**：已由原截图确认是旧版「番茄推荐榜」，不是新版完整榜单缺失；不再需要等待版本。
