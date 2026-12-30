# FQ-AGENT-002 · 1.2.2 / MCP 0.5.2 · R03 复验

**待补验。** 2026-12-25 上海时间。维护方按用户委托直接修复并自验，未取得独立第三方对新版本的签收。当前 21 项通过、1 项受阻，无已确认的功能失败。旧签收基线仍为 1.0.4。本报告按本轮留存文件和补核结果整理，未重跑全部套件。

证据根为 `research/audit/independent_1.2.2_R03/`。原始 1.2.1 五件及修改前的文件已备份，见 original_1.2.1_dist、original_1.2.1_files。先记录旧包，隔离副本复现 B06 和双构建，正式候选同步后再只读 --check。版本依据为 candidate.json、published.json 和 official_check.json。

| 文件 | 字节 | SHA-256 |
|---|---:|---|
| fanqie-agent.zip | 131777 | f1d087817d5ff3ca9b876856a106d109fbb07e93c09088aaae71bb5cf2cb4591 |
| fanqie-cli-skill.zip | 100467 | e9b55aa525f340f98338de50ed2179db85a4638082de9942e7a453b16a49a45d |

## 本次改动与证据边界

- 旧礼物榜单页依赖 next_offset，默认导出被拒。现按解析后的 group 与 page_index 生成下一请求。保留普通榜偏移方式，省略未下发的可选标量。实网首屏 16 本，双格式各 16 行，重放下一页 17 本。数字仅对应本次。原反例分别来自 R01 的 probe.py、sources.py 及 R02 的 gift_export.py、resume_optional.py。
- 实际联网脚本最初两次分别在联想显式 false 和显式 1 的响应全等比较处中止。四次对照的请求参数相同，各返回 10 条，未稳定复现差异，原因未证实。结构检查与原全等脚本分开执行，原脚本最后 22/22。见 run_formal_zip_live.json、formal_again.json、suggest_live.json、live_contract_checks.json、formal_final.json、live_checks.json。该数字与验收矩阵分开。
- 直连源码、解压包、bundle 和安装入口，工具定义相同，9 个核心文件一致。个人指南仍匹配 1.2.1，未同步 1.2.2。Codex CLI 在初始化时 os error 5，未产生模型事件。DSH 新会话出现 spawn EPERM 和网络连接拒绝，未进入业务调用。未把旧轨迹或协议直连记为本次真实宿主通过。
- 首次浏览器复验在工作区断开时中断。连接恢复后用本版真实浏览器、独立临时书架和临时回环端口完成补验。榜单与详情、书评真实联网，仅替换 download_book 执行器返回合成两章，使用原 Web 队列与下载链接。未实测整书下载。
- 为历史原件保留原断言。此轮测试与工作目录均隔离，Windows 使用 R01 的 adapt.py 适配临时目录。不计重试、附录或独立探针为额外测试。

## 验收矩阵

<!-- results -->
| ID | 候选版本 | 操作与输入 | 预期与实际 | 状态 | 证据相对路径 | 关闭条件 |
|---|---|---|---|---|---|---|
| B01 | 1.2.2 | P1、原 sources.py | 默认及显式单页联想各 1 次，pages=2 拒绝且零请求。非法类型、raw、恢复通过 | 通过 | sources.json、test_agent_p1.json | — |
| B02 | 1.2.2 | P1、正式包搜索两页 | 三元组随页更新。合成实收 4、重复 1、唯一 3。实网 Tab 3、20 本唯一 | 通过 | probe.json、compare_live.json | — |
| B03 | 1.2.2 | P1、热门和最新实网各两页 | 各 20 条唯一，热门书评条数 2966、点评人数 12749，最新统计为空 | 通过 | compare_live.json、probe.json | — |
| B04 | 1.2.2 | P1、原 probe.py | 两页上限遇 0→A→0 只取两页，stalled、partial=true、无续查。正常尾页和 10 页等边界通过 | 通过 | probe.json、test_agent_p1.json | — |
| B05 | 1.2.2 | P1、错 Tab 与超时 | 拒收错页。第二页超时保留前两条，重试偏移 2，身份及首错分层通过 | 通过 | probe.json、test_agent_p1.json | — |
| B06 | 1.2.2 | 六来源快照、实网及合成礼物榜 | 旧包五种情况三种失败。新包 5/5，实网双格式成功，六种可选参数组合可重放 | 通过 | gift_export.json、gift_live.json、resume_optional.json、test_agent_p1.json | — |
| B07 | 1.2.2 | P1、exports、原 sources.py | 36 组合、长书号、空值、零、转义和部分授权通过。礼物榜另有实网双格式回读 | 通过 | test_agent_exports_unit.json、sources.json、probe.json | — |
| B08 | 1.2.2 | 文件竞争、链接及失败注入 | 目录约束、默认不覆盖、竞争单胜、提交失败保护旧文件通过 | 通过 | test_agent_exports_unit.json、test_agent_p1.json | — |
| B09 | 1.2.2 | 阻塞任务与五种前台操作 | 满队列拒绝、重复去重。提交、查询、列表、目录、取消分别为 4.730、0.064、0.209、0.709、3.229 毫秒 | 通过 | probe.json、test_download_jobs_unit.json | — |
| B10 | 1.2.2 | 排队、运行及提交前后取消 | 排队未下载，重复取消和提交边界终态与文件一致 | 通过 | test_download_jobs_unit.json、probe.json | — |
| B11 | 1.2.2 | 受控成功、缺章、写入与上游失败 | 状态摘要与文件匹配，未自动入架，特殊目录和正文未泄漏 | 通过 | test_download_jobs_unit.json、test_agent_p1.json | — |
| B12 | 1.2.2 | 多进程、强制中断与重启 | 共享目录互斥、活任务保护、终态可查、中断不重跑通过 | 通过 | test_download_jobs_unit.json | — |
| C01 | 1.2.2 | 单本投影及批量边界 | 0、1、20、21 项及错误字段、书号符合约定，非法整批零请求 | 通过 | test_agent_p2.json、test_detail_projection_unit.json | — |
| C02 | 1.2.2 | 重复书号、错书、超时与预算 | 成功项索引 [0,2]，部分项 [1]，失败项 [3]。全失败逐项保留原因 | 通过 | probe.json、test_agent_p2.json | — |
| C03 | 1.2.2 | 评分、统计与实网逐本核对 | 统计失败保留详情，按字段控制请求。两本书名、评分与单查一致 | 通过 | compare_live.json、test_detail_projection_unit.json | — |
| C04 | 1.2.2 | 固定夹具三组成本 | 逐本、默认批量、精简批量的 MCP 调用 12/1/1，详情 12/10/10，统计 12/10/0，传输 24/20/10，字节 4452/3548/2148，共同字段一致 | 通过 | test_agent_p2.json | — |
| C05 | 1.2.2 | 投影、部分与全失败快照 | 未选作者不恢复，零值保留。部分授权及错误计数通过，全失败无可写快照 | 通过 | probe.json、test_agent_p2.json | — |
| R01 | 1.2.2 | 十套回归与旧附录 | 十套 327 项，旧附录 72 次通过。A06、A13 的实际宿主与 A15 的真实 UI 分别列入 R04、R05 | 通过 | test_agent_delivery.json、paths.json | — |
| R02 | 1.2.2 | 私有标记、回执、历史与安装材料 | 合成目录标记未残留，保留合法斜线，安装摘要仅记录文件标识 | 通过 | sources.json、probe.json、paths.json、identity.json | — |
| R03 | 1.2.2 | 双构建、篡改、解压及迁移 | 五件一致、7 类篡改拒绝、中文空格目录和独立 CLI 启动、1.0.4 往返及数据保留通过 | 通过 | received.json、build1.json、build2.json、migration_checks.json | — |
| R04 | 1.2.2 | 安装副本比对、直连及宿主启动 | 核心与工具一致。个人指南旧版，两宿主未完成真实任务 | 受阻 | identity.json、codex_S1.json、codex_retry_S1.json、dsh.json | 在可写安装环境对齐指南，核唯一连接，补本版两类宿主实测 |
| R05 | 1.2.2 | 真实浏览器、隔离 Web 队列 | 榜单 30 张卡片，热门 10、最新 10→20。动画一次、节点保持，书架保存。合成两章任务 100%，HTTP 200 取回 20 字节 | 通过 | browser.json、web_smoke.json | — |
<!-- /results -->

## 套件明细

在隔离副本执行 `python -B -X utf8 adapt.py tests/<名称>.py`。各套件单独保存同名 JSON，时间取运行记录。

| 名称 | 通过 | 失败 | 跳过 | 退出码 | 秒 |
|---|---:|---:|---:|---:|---:|
| test_agent_delivery | 23 | 0 | 0 | 0 | 154.260 |
| test_agent_p1 | 77 | 0 | 0 | 0 | 2.883 |
| test_agent_p2 | 31 | 0 | 0 | 0 | 1.636 |
| test_agent_exports_unit | 20 | 0 | 0 | 0 | 1.740 |
| test_download_jobs_unit | 30 | 0 | 0 | 0 | 10.895 |
| test_detail_projection_unit | 35 | 0 | 0 | 0 | 1.093 |
| test_offline | 14 | 0 | 0 | 0 | 1.925 |
| test_mcp | 6 | 0 | 0 | 0 | 12.574 |
| web_smoke | 62 | 0 | 0 | 0 | 31.143 |
| live_smoke | 29 | 0 | 0 | 0 | 21.835 |

## P0 索引

| 范围 | 复核位置 |
|---|---|
| A01–A05 | test_agent_delivery.json、migration_checks.json、identity.json，构建、篡改、独立启动、工具与错误分层 |
| A06 | 标准指南静态合同通过，真实有无服务行为随 R04 补验 |
| A07–A10 | test_agent_delivery.json、compare_live.json，榜单、分类、搜索、统计及兼容 CLI |
| A11–A12 | test_agent_delivery.json，书架互读与原子写入 |
| A13 | 安装入口直连通过，指南与真实连接器随 R04 补验 |
| A14 | migration_checks.json，1.0.4 升级至 1.2.2 再回滚 |
| A15 | web_smoke.json 与 identity.json，Web 接口和 JS 语法通过，UI 已按 R05 补验通过 |
| A16 | paths.json 与 test_agent_delivery.json，8 组 × 9 次与文档回归 |
