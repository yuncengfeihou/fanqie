# 开发与交付索引

首次接手先看 [当前状态](../../FANQIE_ACCEPTANCE_HANDOFF.md)，第三方执行只从 [现行 SPEC](SPEC.md) 进入。不要从历史报告中的“下一步”恢复工作。

| 需要做什么 | 入口 |
|---|---|
| 使用当前产品 | [用户说明](../README.md) · [API](../API_REFERENCE.md) · [MCP 与指南](../MCP_AND_SKILL.md) |
| 适配新版 APK | [操作顺序](MAINTENANCE.md) · [升级差异单](UPGRADE_TEMPLATE.md) · [历史工程经验](FANQIE_ENGINEERING_NOTES.md) |
| 判断能否签收 | [R04 1.3.0 独立验收](FANQIE_AGENT_1.3.0_R04_INDEPENDENT_ACCEPTANCE.md)（建议签收） · [R04 复验记录](FANQIE_AGENT_1.3.0_R04_ACCEPTANCE.md) · [R04 候选](FANQIE_AGENT_1.3.0_R04_CANDIDATE.md) · [R04 第三方复核提示词](FANQIE_AGENT_1.3.0_R04_REVIEW_PROMPT.md) · [R03 1.2.2](FANQIE_AGENT_P1_P2_ACCEPTANCE_1.2.2_R03.md) · [P0 签收](FANQIE_AGENT_SIGNOFF_1.0.4.md) |
| 检查旧合同 | [P0 原规格](FANQIE_AGENT_DELIVERY_SPEC.md) · [P1/P2 原规格](FANQIE_AGENT_P1_P2_SPEC.md) |
| 复现历史问题 | [R01](FANQIE_AGENT_P1_P2_ACCEPTANCE_1.2.0_R01.md) · [R02](FANQIE_AGENT_P1_P2_ACCEPTANCE_1.2.1_R02.md) · [R02 返工单](FANQIE_AGENT_P1_P2_REWORK_REQUEST_1.2.1_R02.md) |
| 查历史实施证据 | [P0 实施](AGENT_DELIVERY_REPORT.md) · [1.2.0 实施](AGENT_P1_P2_DELIVERY_REPORT.md) · [1.2.1 返工](AGENT_P1_P2_REWORK_1.2.1.md) |
| 查来源和性能 | [审计总览](../AUDIT_REPORT.md) · [7.5.1.32](../research/audit/apk_75132_20270101/REPORT.md) · [74932](APK_74932_REVERSE_AUDIT.md) · [书架与性能](SHELF_AND_PERFORMANCE_AUDIT.md) |
| 在另一个项目复用 | [通用工作流](../../engineering/apk-to-product/SKILL.md) · [示例](../../engineering/apk-to-product/references/acceptance-examples.md) |

## 目录与保留规则

| 相对产品根的目录 | 归属与管理 |
|---|---|
| 根目录 Python 模块、web、licenses、packaging | 权威实现、前端、许可和打包模板。改模板前查构建脚本。禁止单改生成副本 |
| skills、dsh-bundle | 业务接入与指南。与工作区 engineering 下的开发流程分开。服务与个人指南分开核对 |
| tools、tests、tests/fixtures | 发布与维护脚本、长期回归和固定输入。保留断言、原始夹具与相应附录 |
| dist | 仅两份正式 ZIP、两份 manifest 与 SHA256SUMS。旧候选按版本放审计目录 |
| docs | 当前索引、合同、专题、签收及历史报告。旧文件受引用，保留原位置。新任务只建一份规格和每个候选一份结果，后续按轮次增补 |
| research | 旧研究脚本和证据。旧脚本可能含旧路径或写死输出，禁止批量运行。新工作走 [研究目录说明](../research/README.md) |
| bookshelf、downloads、jobs、exports、.cache | 用户状态、文件、任务和匿名设备数据。不纳入打包、测试复制或清理 |
| 系统临时目录 | 仅存本轮创建的解压件、运行根、合成导出和缓存。保留必要摘要后移除本轮独占目录 |

## 证据和回滚

路径相对 `research/audit/`。实施方和维护方分别记录。原报告只作为当时的观察，不能替代本次验证。

- `agent_delivery/baseline/` 是旧工具合同测试输入。A12、A16 历史复验附录及 P0 签收文件保留。
- `agent_p1_p2/baseline_1.0.4/` 为原签收回滚包，`p1/` 为 1.1.0 阶段档案，`rework_1.2.1/original_1.2.0_dist/` 保留 1.2.0。
- `independent_1.2.0_R01/` 含 probe.py、sources.py、adapt.py。下轮直接从标准包根调用探针，参数使用探针的实际相对路径。
- `independent_1.2.1_R02/` 含 gift_export.py、resume_optional.py 和真实小样本脚本。前两者由快速检查自动调用，不要删除或就地修改。
- `independent_1.2.2_R03/` 保留本版结果、gift_live.py、1.2.1 原件和被替换文件。候选五件摘要参见 [candidate.json](../research/audit/independent_1.2.2_R03/candidate.json)。
- 验收报告与旧脚本仍引用原始路径。可删除已逐字节比对的解压副本，复现时从相应原 ZIP 解压到隔离目录。保留小型合成示例、原探针、首次失败与首次修复通过记录。归档本身、被测试引用的数据和无法再生的旧 APK 索引均不能当垃圾文件。

每轮结束检查本轮临时根、重复解压副本与字节码缓存。记录清理前后数量、字节、恢复方式与跳过项。碰到权限问题、链接、路径身份不明或用户数据，跳过并记账，不扩大范围。

## 2026-12-25 整理记录

共移除 621 个可再生文件，约 30.93 MiB。其中 560 个来自 R03 的系统临时目录。未删除用户书架、下载、设备状态、原 APK、正式归档和历史签收依据。详见 [逐目录记录](../research/audit/independent_1.2.2_R03/cleanup.json)。

| 清理项 | 文件数 | 恢复依据或用途 |
|---|---:|---|
| fanqie-api/research/audit/agent_p1_p2/rework_1.2.1/before/fanqie-agent | 15 | 与 research/audit/agent_p1_p2/rework_1.2.1/original_1.2.0_dist/fanqie-agent.zip 逐字节一致 |
| fanqie-api/research/audit/agent_p1_p2/rework_1.2.1/after/fanqie-agent | 15 | 与 research/audit/independent_1.2.2_R03/original_1.2.1_dist/fanqie-agent.zip 逐字节一致 |
| fanqie-api/research/audit/agent_p1_p2/baseline_1.0.4/package/fanqie-agent | 12 | 与 research/audit/agent_p1_p2/baseline_1.0.4/fanqie-agent.zip 逐字节一致 |
| fanqie-api/__pycache__ | 10 | Python 运行缓存 |
| fanqie-api/tools/__pycache__ | 1 | Python 运行缓存 |
| fanqie-api/tests/__pycache__ | 3 | Python 运行缓存 |
| fanqie-api/research/audit/agent_p1_p2/final/__pycache__ | 1 | Python 运行缓存 |
| fanqie-api/research/audit/agent_p1_p2/migration/__pycache__ | 1 | Python 运行缓存 |
| null | 2 | JADX 临时缓存和缓存位置清单 |
| PowerShell 7.6.6 | 1 | JADX 临时缓存和缓存位置清单 |
| research | 0 | 误建的空目录，产品 research 保留 |
| TEMP/fq122review_R03 | 560 | R03 独占的隔离副本、编译与宿主临时文件 |

保留旧 APK 的 class_index.tsv，现有脚本引用的是另一版 APK。未验证旧输入前不可删。research/audit/fq-ver-ks3vdcgu 在检查时拒绝访问，未读取其内部，也未更改权限。跨项目交接材料未动。

### 同日目录迁移

- 产品指南由 `skill/` 迁至 `skills/`。构建、自检、交付测试和使用说明均使用新路径。历史合同、报告和原始探针保留当时的写法，复现旧版本时使用对应归档。如需将旧脚本用于新目录，只改隔离副本。
- 从工作区移除跨项目交接目录 `kylin-handoff-20261225/`，共 2 份文档、61,100 字节。操作前已对系统临时目录中的 `kylin-handoff-20261225-abddcef8.zip` 逐文件校验。该临时副本可在系统清理前恢复。未操作其他项目。
- `research/audit/fq-ver-ks3vdcgu/` 仍拒绝访问，未清理。工作区 `.agents/` 受写入限制，开发流程沿用 `engineering/` 中的维护版。
- 本次目录调整复核了迁移前后 11 个文件的摘要。隔离重建两次，五件制品均与 R03 一致。交付测试 A01–A06 与 A16 文档版本检查共 7 项通过，临时目录创建沿用 R01 的 adapt.py。快速离线检查通过，安装指南差异仍待 R04 处理。标准包和源码分别完成 stdio 初始化、工具枚举与目录查询，兼容包与源码 CLI 均可列榜。未增加真实宿主或联网验收结论。
- 已移除本轮隔离测试根及其中 143 个临时文件，共 5,969,598 字节，可从源码及正式 ZIP 重新生成。跨项目临时备份单独保留。
