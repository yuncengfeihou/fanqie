# FQ-AGENT-002 · P1、P2 第二轮独立验收

**2026-12-25，上海时间。1.2.1 / MCP 0.5.1，15 工具。暂不签收，退回 B06。** 按 FQ-AGENT-002 v1.0 第 7、8 节，21 项通过、1 项失败、0 项受阻、0 项未执行。上一轮三处缺陷已关闭。本轮另有一项可选参数建议。最终签收基线仍为 1.0.4。

| 正式制品 | 字节 | SHA-256 |
|---|---:|---|
| fanqie-agent.zip | 131352 | 81cc8b39c641d23252af4e2a14b289278325055e249338b85ac0e596444f1359 |
| fanqie-cli-skill.zip | 100387 | 4a98724a949eb306b015a2aecbc595a21680ee2a2cb7293389923623bb5f8b60 |

18:36:50 先封存摘要，核对归档成员、CRC 及清单，再在隔离目录只读校验、两次构建及复核。五件摘要均一致。核对 P1 中间版 1.1.0 / 0.4.0 的归档五件与其清单，以及留存 1.2.0 五件与 R01 维护方哈希。P1 旧包仅用于溯源。原件、业务代码、测试和原报告未改。独立证据目录为 `research/audit/independent_1.2.1_R02/`，下文 JSON 均相对该目录。实施方宿主目录为 `research/audit/agent_p1_p2/rework_1.2.1/host/`。

## 一、退回依据及复验条件

**B06 · 正常单页礼物榜被误判为异常部分结果。** 规格 §3.1 允许按页导出本次查询，正常截取与异常中断须区分。同一版本推荐榜正常，礼物榜即使正常取完用户要求的一页也不能按默认权限导出。B07 的文件内容与真正部分结果授权独立判定，同一缺陷仅计一次。

- 正式包 18:43:26 起匿名实测，`gift_male` 第 0 页取得 16 本，有后页，指定第 1 页取得不同的 17 本。第 0 页快照为 partial=true，原因 missing_state，默认 JSON 导出被拒。对照 `app_recommend` 30 本，page_limit 且非部分。实网数量仅为当次观测。
- `gift_export.py` 仅替换网络层，保留正式解析、处理器及落盘逻辑。省略 pages、显式 1、从 page_index=1 取一页，均收到有效书目且只发一次请求，JSON、CSV 都提示需显式允许部分结果，未写文件。单页尾页和连续两页两个对照通过。脚本退出 1，原始结果见 gift_export.json。既有 36 组合覆盖来源、裁剪及格式，未覆盖不同榜单的翻页方式。
- `fanqie_mcp.py` 中 tool_app_rank 的单页分支只检查 next_offset。对照 `fanqie_api.py`，app_gift_rank_books 返回 page_index，多页分支按该值递增。应让有效非尾页按 page_limit 返回，快照非部分，下一页可直接重放。不得通过默认允许部分结果规避。
- 关闭以未改动的 gift_export.py 五项通过、正式包实网复核和原有回归保持为准。具体操作见同目录文档 FANQIE_AGENT_P1_P2_REWORK_REQUEST_1.2.1_R02.md。

**非阻断建议。** 独立夹具 resume_optional.py 对普通 App 榜、App 分类和按书推荐返回有效下一偏移、未提供会话参数。三者给出的 resume 均含 session_id=null，直接重放在发请求前被拒。有会话参数的对照均能调用。另有 group、category_id 等可选空值与输入 Schema 不符。建议省略未提供的可选项。该场景未在实网上证明普遍出现，§2 的强制连续翻页限定搜索和书评，故不扩大 B04 范围。

## 二、22 项验收矩阵

版本列的 1.2.1 均对应页首哈希和同源隔离副本。P1、P2 在操作列指对应回归套件。

| 编号 | 版本 | 命令或操作 | 预期与实测 | 状态 | 证据 | 遗留与复测 |
|---|---|---|---|---|---|---|
| B01 | 1.2.1 | P1、原 sources.py | 默认及显式单页联想各 1 次，pages=2 拒绝且零请求。非法类型、raw、恢复通过 | 通过 | sources.json、test_agent_p1.json | — |
| B02 | 1.2.1 | P1、正式包搜索两页 | 三元组随页更新。合成实收 4、重复 1、唯一 3。实网 Tab 3、20 本唯一 | 通过 | probe.json、compare_live.json | — |
| B03 | 1.2.1 | P1、热门和最新实网各两页 | 各 20 条唯一，热门书评条数 2966、点评人数 12749，最新统计为空 | 通过 | compare_live.json、probe.json | — |
| B04 | 1.2.1 | P1、原 probe.py | 两页上限遇 0→A→0 只取两页，stalled、partial=true、无续查。正常尾页和 10 页等边界通过 | 通过 | probe.json、test_agent_p1.json | — |
| B05 | 1.2.1 | P1、错 Tab 与超时 | 拒收错页。第二页超时保留前两条，重试偏移 2，身份及首错分层通过 | 通过 | probe.json、test_agent_p1.json | — |
| B06 | 1.2.1 | 六来源快照、实网及合成礼物榜 | 固定 36 组合、过期淘汰及跨进程通过。额外发现礼物榜有后页的正常单页误标部分，默认双格式均无法导出 | 失败 | rank_live.json、gift_export.json、sources.json | 见第一节 |
| B07 | 1.2.1 | P1、exports、原 sources.py | 实际写出的两格式列序、字节、空值与零、长 ID、转义及部分授权通过。brief 未恢复隐藏值。礼物榜写入前被拒归 B06 | 通过 | test_agent_exports_unit.json、sources.json、probe.json | — |
| B08 | 1.2.1 | 文件竞争、链接及失败注入 | 目录约束、默认不覆盖、竞争单胜、提交失败保护旧文件通过 | 通过 | test_agent_exports_unit.json、test_agent_p1.json | — |
| B09 | 1.2.1 | 阻塞任务与五种前台操作 | 满队列拒绝、重复去重。提交、查询、列表、目录、取消分别为 4.796、0.043、0.116、0.622、2.250 毫秒 | 通过 | probe.json、test_download_jobs_unit.json | — |
| B10 | 1.2.1 | 排队、运行及提交前后取消 | 排队未下载，重复取消和提交边界终态与文件一致 | 通过 | test_download_jobs_unit.json、probe.json | — |
| B11 | 1.2.1 | 受控成功、缺章、写入与上游失败 | 状态摘要与文件匹配，未自动入架，特殊目录和正文未泄漏 | 通过 | test_download_jobs_unit.json、test_agent_p1.json | — |
| B12 | 1.2.1 | 多进程、强制中断与重启 | 共享目录互斥、活任务保护、终态可查、中断不重跑通过 | 通过 | test_download_jobs_unit.json | — |
| C01 | 1.2.1 | 单本投影及批量边界 | 0、1、20、21 项及错误字段、书号符合约定，非法整批零请求 | 通过 | test_agent_p2.json、test_detail_projection_unit.json | — |
| C02 | 1.2.1 | 重复书号、错书、超时与预算 | 成功项索引 [0,2]，部分项 [1]，失败项 [3]。全失败逐项保留原因 | 通过 | probe.json、test_agent_p2.json | — |
| C03 | 1.2.1 | 评分、统计与实网逐本核对 | 统计失败保留详情，按字段控制请求。两本书名、评分与单查一致 | 通过 | compare_live.json、test_detail_projection_unit.json | — |
| C04 | 1.2.1 | 固定夹具三组成本 | 逐本、默认批量、精简批量的 MCP 调用 12/1/1，详情 12/10/10，统计 12/10/0，传输 24/20/10，字节 4452/3548/2148，共同字段一致 | 通过 | test_agent_p2.json | — |
| C05 | 1.2.1 | 投影、部分与全失败快照 | 未选作者不恢复，零值保留。部分授权及错误计数通过，全失败无可写快照 | 通过 | probe.json、test_agent_p2.json | — |
| R01 | 1.2.1 | 十套回归与旧附录 | 按最终各套运行合计 324 项，旧附录 72 次通过。交付套件有复跑，见下表 | 通过 | delivery_clean.json、paths.json、integrity.json | — |
| R02 | 1.2.1 | 私有标记、回执、历史与安装材料 | 目录标记未外泄，合法斜线等保留，核对脱敏宿主材料 | 通过 | sources.json、probe.json、paths.json、host_review.json | — |
| R03 | 1.2.1 | 双构建、篡改、解压及迁移 | 五件一致、7 类篡改拒绝、中文空格目录和独立 CLI 启动、1.0.4 往返及数据保留通过 | 通过 | received.json、build1.json、build2.json、migration_checks.json | — |
| R04 | 1.2.1 | 核验本版真实宿主记录，另直连四个入口 | Codex 五场景与 DSH 新会话证据对应本版。安装 9/9、工具定义和指南摘要一致。证据来源见下文 | 通过 | host_review.json、identity.json、实施方 host/ | — |
| R05 | 1.2.1 | 真实浏览器、隔离 Web 队列 | 榜单 30 卡、详情、热门 10、最新 10→20，动画一次、节点未换，入架成功。合成两章完成，取回 20 字节 HTTP 200 | 通过 | browser.json、web_smoke.json | — |

## 三、回归与复现

Windows、Python 3.14.0。隔离副本清除开发覆盖变量，业务数据使用临时目录。按 R01 的 adapt.py 只适配 Windows 临时目录创建，不改断言。构建采用 `python -B -X utf8 tools/build_agent_packages.py --check`，隔离副本去掉 --check 构建两次再校验。套件按表中脚本名执行，如 `python -B -X utf8 adapt.py tests/test_agent_p1.py`。各套记录为同名 JSON，交付套件最终运行见 delivery_clean.json。

| tests 下脚本 | 通过 | 失败 | 跳过 | 退出码 | 秒 |
|---|---:|---:|---:|---:|---:|
| test_agent_p1.py | 74 | 0 | 0 | 0 | 1.155 |
| test_agent_delivery.py | 23 | 0 | 0 | 0 | 78.926 |
| test_agent_p2.py | 31 | 0 | 0 | 0 | 0.653 |
| test_agent_exports_unit.py | 20 | 0 | 0 | 0 | 0.727 |
| test_download_jobs_unit.py | 30 | 0 | 0 | 0 | 4.600 |
| test_detail_projection_unit.py | 35 | 0 | 0 | 0 | 0.328 |
| test_offline.py | 14 | 0 | 0 | 0 | 1.092 |
| live_smoke.py | 29 | 0 | 0 | 0 | 19.545 |
| web_smoke.py | 62 | 0 | 0 | 0 | 26.164 |
| test_mcp.py | 6 | 0 | 0 | 0 | 9.657 |

十套首次合计 323/324，经完整重跑交付套件，按各套最终运行合计 324/324。独立新增探针、附录或重试均不加总。首次交付套件 62.923 秒、原副本再次 75.358 秒，均为 22/23、跳过 0、退出 1。A11 在 CLI 入架阶段收到详情接口空响应，CLI 退出 2。单测原副本 5.063 秒仍失败，干净副本单测 11.632 秒通过，再换干净副本完整 23/23。根因未确定，不能由此断言网络或测试顺序。详见 failure.json、retry_A11.json、delivery_again.json、clean_A11.json。各副本测试和产品 Python 文件与来源一致。

- 在正式 ZIP 解压根原样运行 R01 的 probe.py、sources.py，并复核旧探针哈希。新脚本均在本轮证据目录，以解压根为 cwd 执行 `python -B -X utf8 <探针相对路径>`。真实查询 compare_live.py 搜索“悬疑”两页、首本热门与最新各两页、前两本加一重复项再逐本对照。rank_live.py 取礼物榜及普通榜。其余新增探针使用合成数据。
- 另在隔离副本运行实施方 run_formal_zip_live.py，18:37:33–18:37:46 共 22/22 检查通过，见 live_checks.json。此数与正式 22 项矩阵口径不同。迁移复用既有脚本，仅对齐本次版本号。旧附录 8 组 × 9 次，见 paths.json。
- R04 复核同一正式包对应的 codex_S1 至 S5、dsh_new_session、dsh_extra、两份 summary、连接器与指南截图。Codex CLI 0.177.4 的查询无写入、一次查询同快照双导出、同一任务提交查询取消、重复项单次批量、断开服务停止均有轨迹。S3 用 MCP 层慢速下载替身。DSH 0.4.0-alpha.1 独立 headless 新会话先加载指南，再调用 catalog、app_rank、batch_book_detail。另有精简导出和联想验证。共享 GUI 截图显示唯一启用的 fanqie 行与启用的指南。未把共享窗口当成新会话。
- 以上真实模型会话与截图由实施方取得，维护方本轮审核对应版本的记录，未重新发起模型会话。维护方另独立在源码副本、ZIP、bundle、安装入口执行 initialize、tools/list、catalog，15 个工具定义一致，9 个核心文件逐一匹配。指南 16669 字节，SHA-256 为 7e24f8ceb0bf8f66cdae2f0480d3187cf29950a74e4e97e37196b39dd9fd60a7。直连与宿主记录分开。
- R05 维护方本轮使用真实浏览器和临时回环端口，匿名取榜单、详情与书评，隔离书架。仅替换下载执行器为合成两章，原页面、队列、状态及文件取回实测。未声称整书实下载。JS 语法检查退出 0。临时副本已清理，见 cleanup.json。

## 四、A01–A16 原合同回归索引

| 编号 | 本轮操作与证据 | 状态 |
|---|---|---|
| A01–A03 | 重建、篡改、中文空格目录解压，migration_checks.json | 通过 |
| A04–A05 | 工具合同、协议错误与恢复，identity.json、delivery_clean.json | 通过 |
| A06 | 纯指南及有无服务分支，delivery_clean.json、host_review.json | 通过 |
| A07–A09 | 原榜单、分类、搜索、详情与书评，delivery_clean.json、compare_live.json | 通过 |
| A10 | CLI 兼容包独立运行、JSON、CSV，delivery_clean.json | 通过 |
| A11 | 三端共享书架，干净副本完整复跑，delivery_clean.json | 通过 |
| A12 | 目录优先、原子写入、失败保护，delivery_clean.json | 通过 |
| A13 | 安装一致性、连接器与指南，identity.json、host_review.json | 通过 |
| A14 | 1.0.4 升级至 1.2.1 再回滚，migration_checks.json | 通过 |
| A15 | JS、浏览器与旧套件，identity.json、browser.json、web_smoke.json | 通过 |
| A16 | 文档、目录脱敏与附录，paths.json、delivery_clean.json | 通过 |
