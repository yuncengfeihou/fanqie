# 番茄小说 · 当前交接

更新于 2027-01-01（R04 独立签收后；新增工作区前端改动记录），上海时间。产品根为 `fanqie-api/`。此处只保留下一次行动所需的状态。

| 对象 | 最近核实情况 | 依据 |
|---|---|---|
| APK | com.dragon.read **7.5.1.32**，versionCode **75132**，原件 `fanqie_ver_7.5.1.32.apk`；历史 7.4.9.32 证据保留 | [7.5.1.32 逆向记录](fanqie-api/research/audit/apk_75132_20270101/REPORT.md) · [工程记录](fanqie-api/docs/FANQIE_ENGINEERING_NOTES.md) |
| 最近正式签收基线 | **1.3.0 / MCP 0.6.0，18 工具**：App 完整榜单（小说 11 + 出版 7，含巅峰月/男生/女生三子榜）+ 搜索筛选/分类书单 + 作者作品 + 书荒话题/热读榜/帖子；旧 65 榜保留为扩展层。独立第三方复核结论：**建议签收**（复核时 HEAD `40d026a`；五件哈希见报告） | [独立验收报告](fanqie-api/docs/FANQIE_AGENT_1.3.0_R04_INDEPENDENT_ACCEPTANCE.md) · [独立证据](fanqie-api/research/audit/independent_1.3.0_R04/independent) · [R04 候选记录](fanqie-api/docs/FANQIE_AGENT_1.3.0_R04_CANDIDATE.md) · [维护方复验](fanqie-api/docs/FANQIE_AGENT_1.3.0_R04_ACCEPTANCE.md) |
| 当前开发候选（7.5.1.32，未签收） | **20 工具**：新增 `community_square`、`book_circle`；`categories` 默认 7.5.1.32 新分类页（6 tab/4 维），`rank` 默认 `complete_rank`（小说 11 榜）；Web 新增广场/书圈并把新分类设为默认；旧 65/Web 榜与旧参数保留为扩展。已跑：`test_75132_baseline.py`、`test_mcp.py`、`test_complete_rank.py`、`test_offline.py`、`test_agent_p1.py`、`test_agent_p2.py`、`test_agent_exports_unit.py`、`test_detail_projection_unit.py`、`test_download_jobs_unit.py`、`test_antigravity_plugin.py`、`live_smoke.py`、`web_smoke.py`；`build_agent_packages.py --sync-bundles`、构建与 `--check` 通过（隔离副本同通过）。交付套件 A04 的 schema/catalog 断言通过，但其干净环境匿名设备注册被本机网络阻断（`log.snssdk.com` EOF），未完成实网部分。**未重新签收。** | [7.5.1.32 逆向记录](fanqie-api/research/audit/apk_75132_20270101/REPORT.md) · [R04 独立验收](fanqie-api/docs/FANQIE_AGENT_1.3.0_R04_INDEPENDENT_ACCEPTANCE.md) · [R04 候选](fanqie-api/docs/FANQIE_AGENT_1.3.0_R04_CANDIDATE.md) |
| 工作区前端改动（本候选，未重新签收） | 2027-01-01：`fanqie-api/web/` 资源版本 `20270101v44`；新增「广场」「书圈」导航与视图，分类默认 7.5.1.32 6 tab/4 维；Web 分类/书荒改为扩展入口；`node --check web/app.js`、`tests/web_smoke.py` 通过 | [index.html](fanqie-api/web/index.html) · [app.js](fanqie-api/web/app.js) · [theme.css](fanqie-api/web/theme.css) |
| 上一签收/历史（保留） | P0 1.0.4 / MCP 0.3.4，12 工具；R03 1.2.2 / 0.5.2 的“待补验”记录与历史证据保留 | [P0 签收](fanqie-api/docs/FANQIE_AGENT_SIGNOFF_1.0.4.md) · [R03 记录](fanqie-api/docs/FANQIE_AGENT_P1_P2_ACCEPTANCE_1.2.2_R03.md) |
| 未决 | 版本号暂沿用 1.3.0 / 0.6.0（20 工具候选），正式签收前应递增。7.5.1.32 候选待正式验收；女生分类未单独抓包、广场后续翻页未抓到；书圈 feed 已用真机请求参数，若坚持“Frida 字面证据”仍需补原生层 hook。交付套件 A03/A04/A07/A08/A09/A10 的干净环境匿名设备注册被本机网络阻断（`log.snssdk.com` SSL EOF），离线与 live_smoke 均通过。F1（旧书荒话题数上游 14/15/18 波动，产品如实返回全部，文案/断言写死 14 会偶发）；O1（出版 7 项上游均单页，`has_more=false`，不伪造第二页）；旧 `book_topics` 保留为历史入口。 | 未知留空；改发布物需重建并重新复核 |

**恢复工作顺序**　先在产品根执行 `python -B -X utf8 tools/project_check.py` 核对当前版本、归档、文档和本轮证据。制品或被测代码有变化时再判断受影响范围。无变化时避免重跑整套测试。补验后另存带版本和轮次的记录，更新此表及根目录入口，不覆盖原始报告。

- [当前合同与第三方指令](fanqie-api/docs/SPEC.md) 汇总旧合同、补充判据、命令及交付格式。
- [版本升级与日常维护](fanqie-api/docs/MAINTENANCE.md) 给出新 APK 到手、返工和正式交付的操作顺序。
- [文档与证据索引](fanqie-api/docs/README.md) 说明哪些文件可清理、哪些属于测试输入或回滚材料。
- [通用工作流](engineering/apk-to-product/SKILL.md) 可整体复制到新工作区的同名目录。复制前核对目标是否已有本地改动。
