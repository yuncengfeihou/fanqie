# 番茄小说 · 当前交接

更新于 2026-12-31，上海时间。产品根为 `fanqie-api/`。此处只保留下一次行动所需的状态。

| 对象 | 最近核实情况 | 依据 |
|---|---|---|
| APK | com.dragon.read 7.4.9.32，versionCode 74932，原件在工作区根 | [工程记录](fanqie-api/docs/FANQIE_ENGINEERING_NOTES.md) |
| 最近正式签收基线 | P0 1.0.4 / MCP 0.3.4，12 工具；R03 的 1.2.2 / 0.5.2 为上一候选 | [签收单](fanqie-api/docs/FANQIE_AGENT_SIGNOFF_1.0.4.md) |
| 当前开发候选 | **1.3.0 / MCP 0.6.0，18 工具**：App 完整榜单（小说 11 + 出版 7）+ 搜索筛选/分类书单 + 作者作品 + 书荒话题/热读榜/帖子；旧 65 榜保留为扩展层。离线与 17 项联网自测已过，个人安装指南已同步；**未独立签收** | [R04 候选记录](fanqie-api/docs/FANQIE_AGENT_1.3.0_R04_CANDIDATE.md) · [候选摘要](fanqie-api/research/audit/independent_1.3.0_R04/candidate.json) |
| 上一候选（保留） | 1.2.2 / MCP 0.5.2，15 工具；R03 记录与历史证据未修改 | [R03 记录](fanqie-api/docs/FANQIE_AGENT_P1_P2_ACCEPTANCE_1.2.2_R03.md) |
| 未决 | 1.3.0 独立签收；交付测试 A03/A04/A07–A10 待 `log.snssdk.com` TLS 恢复后复跑（`curl` 同样握手失败，非代码）；用户截图的 14+ 榜待原图/版本；书荒广场混合流需真实页面抓包（`get_mixed` 裸匿名调用 101003/101015，`square*` 只返回圈子）；巅峰男生/女生子榜多参数探测仍为服务端 0 本；个人安装指南已同步 | 未核实时不签收；未知留空 |

**恢复工作顺序**　先在产品根执行 `python -B -X utf8 tools/project_check.py` 核对当前版本、归档、文档和本轮证据。制品或被测代码有变化时再判断受影响范围。无变化时避免重跑整套测试。补验后另存带版本和轮次的记录，更新此表及根目录入口，不覆盖原始报告。

- [当前合同与第三方指令](fanqie-api/docs/SPEC.md) 汇总旧合同、补充判据、命令及交付格式。
- [版本升级与日常维护](fanqie-api/docs/MAINTENANCE.md) 给出新 APK 到手、返工和正式交付的操作顺序。
- [文档与证据索引](fanqie-api/docs/README.md) 说明哪些文件可清理、哪些属于测试输入或回滚材料。
- [通用工作流](engineering/apk-to-product/SKILL.md) 可整体复制到新工作区的同名目录。复制前核对目标是否已有本地改动。
