# 番茄小说 · 当前交接

更新于 2026-12-31，上海时间。产品根为 `fanqie-api/`。此处只保留下一次行动所需的状态。

| 对象 | 最近核实情况 | 依据 |
|---|---|---|
| APK | com.dragon.read 7.4.9.32，versionCode 74932，原件在工作区根 | [工程记录](fanqie-api/docs/FANQIE_ENGINEERING_NOTES.md) |
| 最近正式签收基线 | P0 1.0.4 / MCP 0.3.4，12 工具；R03 的 1.2.2 / 0.5.2 为上一候选 | [签收单](fanqie-api/docs/FANQIE_AGENT_SIGNOFF_1.0.4.md) |
| 当前开发候选 | **1.3.0 / MCP 0.6.0，18 工具**：App 完整榜单（小说 11 + 出版 7，含巅峰月/男生/女生三子榜）+ 搜索筛选/分类书单 + 作者作品 + 书荒话题/热读榜/帖子；旧 65 榜保留为扩展层。离线、19 项联网自测、交付套件 23/23（17:47/20:04 关代理时）与其余 12 套回归均已过，个人安装指南已同步；**待独立第三方签收** | [R04 候选记录](fanqie-api/docs/FANQIE_AGENT_1.3.0_R04_CANDIDATE.md) · [R04 复验记录](fanqie-api/docs/FANQIE_AGENT_1.3.0_R04_ACCEPTANCE.md) · [候选摘要](fanqie-api/research/audit/independent_1.3.0_R04/candidate.json) |
| 上一候选（保留） | 1.2.2 / MCP 0.5.2，15 工具；R03 记录与历史证据未修改 | [R03 记录](fanqie-api/docs/FANQIE_AGENT_P1_P2_ACCEPTANCE_1.2.2_R03.md) |
| 未决 | 1.3.0 待独立第三方签收（维护方复验矩阵见 [R04 复验记录](fanqie-api/docs/FANQIE_AGENT_1.3.0_R04_ACCEPTANCE.md)，第三方复核提示词见 [R04 复核提示词](fanqie-api/docs/FANQIE_AGENT_1.3.0_R04_REVIEW_PROMPT.md)）；旧版书荒广场混合流如需补齐仍需旧 APK/真实页面抓包（当前 7.4.9.32 无入口）；14+ 榜差异已由原截图确认是旧版「番茄推荐榜」而非新版完整榜单缺失；交付套件在关代理时已两次 23/23，代理若重新开启会阻断 `log.snssdk.com` 注册；旧 65 榜与历史原件保留 | 独立方按合同复核后签收；未知留空 |

**恢复工作顺序**　先在产品根执行 `python -B -X utf8 tools/project_check.py` 核对当前版本、归档、文档和本轮证据。制品或被测代码有变化时再判断受影响范围。无变化时避免重跑整套测试。补验后另存带版本和轮次的记录，更新此表及根目录入口，不覆盖原始报告。

- [当前合同与第三方指令](fanqie-api/docs/SPEC.md) 汇总旧合同、补充判据、命令及交付格式。
- [版本升级与日常维护](fanqie-api/docs/MAINTENANCE.md) 给出新 APK 到手、返工和正式交付的操作顺序。
- [文档与证据索引](fanqie-api/docs/README.md) 说明哪些文件可清理、哪些属于测试输入或回滚材料。
- [通用工作流](engineering/apk-to-product/SKILL.md) 可整体复制到新工作区的同名目录。复制前核对目标是否已有本地改动。
