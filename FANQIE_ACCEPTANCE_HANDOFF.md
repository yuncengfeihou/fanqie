# 番茄小说 · 当前交接

更新于 2026-12-25，上海时间。产品根为 `fanqie-api/`。此处只保留下一次行动所需的状态。

| 对象 | 最近核实情况 | 依据 |
|---|---|---|
| APK | com.dragon.read 7.4.9.32，versionCode 74932，原件在工作区根 | [工程记录](fanqie-api/docs/FANQIE_ENGINEERING_NOTES.md) |
| 正式签收基线 | P0 1.0.4 / MCP 0.3.4，12 工具 | [签收单](fanqie-api/docs/FANQIE_AGENT_SIGNOFF_1.0.4.md) |
| 当前待签收候选 | 1.2.2 / MCP 0.5.2，15 工具。维护方经用户委托直接修复并测试 | [R03 记录](fanqie-api/docs/FANQIE_AGENT_P1_P2_ACCEPTANCE_1.2.2_R03.md) |
| 已关闭 | R01 三项及 R02 礼物榜单页导出、可选参数续查。最后一次十套 327/327，原联网脚本两次中断后复跑 22/22 | [候选摘要](fanqie-api/research/audit/independent_1.2.2_R03/candidate.json) |
| 未决 | R05 本版真实浏览器已补验通过。仅 R04 待对齐安装指南并验证本版真实宿主，签收矩阵 21 项通过、1 项受阻。 | 只补缺失证据，未核实时不签收 |

**恢复工作顺序**　先在产品根执行 `python -B -X utf8 tools/project_check.py` 核对当前版本、归档、文档和本轮证据。制品或被测代码有变化时再判断受影响范围。无变化时避免重跑整套测试。补验后另存带版本和轮次的记录，更新此表及根目录入口，不覆盖原始报告。

- [当前合同与第三方指令](fanqie-api/docs/SPEC.md) 汇总旧合同、补充判据、命令及交付格式。
- [版本升级与日常维护](fanqie-api/docs/MAINTENANCE.md) 给出新 APK 到手、返工和正式交付的操作顺序。
- [文档与证据索引](fanqie-api/docs/README.md) 说明哪些文件可清理、哪些属于测试输入或回滚材料。
- [通用工作流](engineering/apk-to-product/SKILL.md) 可整体复制到新工作区的同名目录。复制前核对目标是否已有本地改动。
