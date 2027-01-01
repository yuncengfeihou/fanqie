# 番茄小说 · 当前交接

更新于 2027-01-01（R04 独立签收后；新增工作区前端改动记录），上海时间。产品根为 `fanqie-api/`。此处只保留下一次行动所需的状态。

| 对象 | 最近核实情况 | 依据 |
|---|---|---|
| APK | com.dragon.read 7.4.9.32，versionCode 74932，原件在工作区根 | [工程记录](fanqie-api/docs/FANQIE_ENGINEERING_NOTES.md) |
| 最近正式签收基线 | **1.3.0 / MCP 0.6.0，18 工具**：App 完整榜单（小说 11 + 出版 7，含巅峰月/男生/女生三子榜）+ 搜索筛选/分类书单 + 作者作品 + 书荒话题/热读榜/帖子；旧 65 榜保留为扩展层。独立第三方复核结论：**建议签收**（复核时 HEAD `40d026a`；五件哈希见报告） | [独立验收报告](fanqie-api/docs/FANQIE_AGENT_1.3.0_R04_INDEPENDENT_ACCEPTANCE.md) · [独立证据](fanqie-api/research/audit/independent_1.3.0_R04/independent) · [R04 候选记录](fanqie-api/docs/FANQIE_AGENT_1.3.0_R04_CANDIDATE.md) · [维护方复验](fanqie-api/docs/FANQIE_AGENT_1.3.0_R04_ACCEPTANCE.md) |
| 当前开发候选 | 无；R04 已签收冻结。签收后仅新增独立报告、证据和索引/交接文档，候选五件未变。下一候选建议先处理 F1（书荒话题数动态计数），再按新候选重建并复核 | [R04 候选摘要](fanqie-api/research/audit/independent_1.3.0_R04/candidate.json) |
| 工作区前端改动（已提交，未重新签收） | 2027-01-01：继续优化 `fanqie-api/web/` 的展示与组织（资源版本 `20270101v41`）；书籍卡片与详情右上角改为书签/下载纯图标，详情移除独立书架块、书架离线操作收进下载区；只调整展示，字段/参数/入口/接口保留；`node --check`、`tests/web_smoke.py` 通过；已提交 `e738563` 并推送，未重新签收 | [index.html](fanqie-api/web/index.html) · [app.js](fanqie-api/web/app.js) · [theme.css](fanqie-api/web/theme.css) |
| 上一签收/历史（保留） | P0 1.0.4 / MCP 0.3.4，12 工具；R03 1.2.2 / 0.5.2 的“待补验”记录与历史证据保留 | [P0 签收](fanqie-api/docs/FANQIE_AGENT_SIGNOFF_1.0.4.md) · [R03 记录](fanqie-api/docs/FANQIE_AGENT_P1_P2_ACCEPTANCE_1.2.2_R03.md) |
| 未决 | F1（低风险、非功能阻断）：书荒话题数上游会在 14/15/18 间波动，产品如实返回全部，但 `fanqie_api.py`/CLI/Skill 文案与 `live_complete_rank.py` 断言仍写死 14，导致实网套件偶发 18/19；建议下一候选改为动态计数或 `>=14`。O1：出版 7 项上游均为单页，产品如实返回 `has_more=false`，不伪造第二页。旧版书荒广场混合流仍需旧 APK/真实页面抓包；14+ 榜差异已由原截图确认是旧版「番茄推荐榜」；关代理时交付套件 17:47/20:04 两次 23/23，代理若重开会阻断 `log.snssdk.com` 注册 | 未知留空；改发布物需重建并重新复核 |

**恢复工作顺序**　先在产品根执行 `python -B -X utf8 tools/project_check.py` 核对当前版本、归档、文档和本轮证据。制品或被测代码有变化时再判断受影响范围。无变化时避免重跑整套测试。补验后另存带版本和轮次的记录，更新此表及根目录入口，不覆盖原始报告。

- [当前合同与第三方指令](fanqie-api/docs/SPEC.md) 汇总旧合同、补充判据、命令及交付格式。
- [版本升级与日常维护](fanqie-api/docs/MAINTENANCE.md) 给出新 APK 到手、返工和正式交付的操作顺序。
- [文档与证据索引](fanqie-api/docs/README.md) 说明哪些文件可清理、哪些属于测试输入或回滚材料。
- [通用工作流](engineering/apk-to-product/SKILL.md) 可整体复制到新工作区的同名目录。复制前核对目标是否已有本地改动。
