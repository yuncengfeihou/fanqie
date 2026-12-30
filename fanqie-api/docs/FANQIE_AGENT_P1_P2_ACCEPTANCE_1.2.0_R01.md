# 番茄小说 1.2.0 独立验收 · R01

**结论为需返工，暂不签收。** 2026-12-25 上海时间，按 FQ-AGENT-002 v1.0 检查发布版 1.2.0、MCP 0.5.0、15 个工具。22 项中 17 项通过、4 项失败、1 项受阻。3 个独立缺陷中，导出问题同时影响 B06、B07。P2 的 5 项专项通过，整套交付仍需修正 P1 和补验宿主。本轮未修改产品源码、原测试、实施报告、正式包、共享服务或全局配置。

[正式规格](FANQIE_AGENT_P1_P2_SPEC.md) · [实施方报告](AGENT_P1_P2_DELIVERY_REPORT.md) · [旧基线](FANQIE_AGENT_SIGNOFF_1.0.4.md) · [独立证据目录](../research/audit/independent_1.2.0_R01/)

## 一、可直接转交的返工单

### 1. B04 书评游标在页数上限恰好形成循环

- **复现**　正式包内 `book_comments(book_id="100002", pages=2)`。传输层依次给出两页，每页一条不同 ID 的书评，均声明还有下一页。初始游标为字符串 0，第一页返回 A，第二页返回字符串 0。
- **实际**　两页都收到了，返回 `page_limit`、`partial=false` 并给出回到第一页的 resume。把请求上限改成 3，相同的两个响应就正确返回 `stalled`、`partial=true`、`resume=null`。这会让按指示续查的 Agent 重复读取已看过的书评。
- **定位**　`fanqie_mcp.py` 的 `_continuous_comments` 在约第 1158 行只与当前游标比较，其他已访问状态等到下一轮开始才检查。原测试只用 3 页额度检查两页回环。
- **关闭条件**　保留已收两页，在生成下一页参数前识别任何已访问游标。上限设为 2 和 3 均须仅发两次请求，返回 stalled、部分结果、无续查参数。增加最后一页恰好回环、非零起点和正常尾页对照。

### 2. B06、B07 简版列表导出补回了未展示的字段

- **复现**　合成客户端返回一本书，含字数 12345 和在读数 6789。分别对 `app_rank`、`web_rank`、`app_category_books`、`web_category_books`、`recommend(source="book")`、`search(mode="books")` 传 `detail="brief", prepare_export=true`。同一份快照分别导出 JSON 和 CSV，再回读文件。
- **实际**　6 个来源的简版响应都没有 `word_count`、`read_count` 两个键，12 份文件却都带有这两列的实际数值。完整模式下的 12 份对照文件无额外取值。批量详情字段选择的独立对照正常。未发现导出重查上游或书号失真。
- **定位**　`fanqie_mcp.py` 中约第 505、552、760、811、845、1209 行，列表经 `_shape_books` 精简后，建立快照仍使用精简前的书目。
- **关闭条件**　只把本次返回行中确实出现的白名单值带入快照。列序仍然固定，缺失项在 JSON 中为 null、CSV 中为空。对 6 个来源分别验证默认、brief、full，核对 ID 序列、重复、合法零值和两次导出零额外请求。不得通过给简版响应添加原来没有的字段来规避原合同。

### 3. B01 联想搜索显式单页被拒绝

- **复现**　`search(query="合成", mode="suggest")` 成功且调用一次上游。加 `pages=1` 返回工具错误，上游调用为零。加 `pages=2` 也被拒绝。
- **判据**　按规格第 2.1 节关于省略 pages 与传 1 的单页等价要求，以及联想只允许单页的限定，显式 1 应被接受。规格表将新增参数列在 books 模式，若产品决定对 suggest 禁止该键，需先明确修订合同。当前按单页等价判失败。
- **定位与关闭条件**　`fanqie_mcp.py` 约第 1190 行按参数是否存在拒绝。`tests/test_agent_p1.py` 中 `test_suggest_and_book_comments_reject_unsupported_export_controls` 还把拒绝 1 写成预期。补充省略和传 1 的键、类型及调用次数对照，继续拒绝多页与导出。保留无效输入零上游调用的断言。

### 复验方法

在独立临时目录解压正式标准 ZIP，把 [probe.py](../research/audit/independent_1.2.0_R01/probe.py) 和 [sources.py](../research/audit/independent_1.2.0_R01/sources.py) 复制到解压根的上一级。从解压后的 `fanqie-agent/` 执行。使用标准库及合成数据，结果目录随机生成，脚本会将实测值打印为 JSON，需逐项对照上述关闭条件。脚本退出 0 仅说明采集完成。

```powershell
python -B -X utf8 ../probe.py
python -B -X utf8 ../sources.py
```

独立脚本调用解压包的 MCP 处理函数，分页探针在 HTTP 传输层替换响应，六来源探针在客户端层提供固定书目。正式包真实 stdio 与联网结果另见 live.json。下轮先原样复跑两个脚本，再跑受影响套件、旧回归和完整矩阵。请递增版本、同步文档、两个 ZIP、DSH 和校验文件，保留旧报告及 P1 原归档。

## 二、制品和运行范围

| 正式原件 | 字节 | SHA-256 |
|---|---:|---|
| fanqie-agent.zip | 128137 | 9bb3c75df80b902ea164ea9e26d9ef235bf52189b95b87b5ba168f674a763445 |
| fanqie-cli-skill.zip | 100006 | 508a3403d049e1fb00631ccf22300c6d856bd0c930842dd1df544d9ebe5e5398 |

先记录原件及两个清单、SHA256SUMS.txt，检查 ZIP 成员唯一性、路径与 CRC，再对收到的副本运行 `python -B -X utf8 tools/build_agent_packages.py --check`。在另一副本无参数构建两次后再加 `--check`。四次退出码均为 0，两次全部五份文件逐项摘要一致。末次复核原件未变。P1 1.1.0 / MCP 0.4.0 的 14 工具归档可追溯，旧说明中的导出参数和上限失效，勿用作安装指南。

本报告中证据短名相对 `research/audit/independent_1.2.0_R01/`。original.json、suites.json 记录摘要和首次执行，identity.json 为结束时比对。标准包 9 个核心文件与项目源、DSH 发布目录完全一致。安装目录链接至项目 bundle，17 个静态文件对应一致，标准 Skill 一致。链接核对只能确认指向，不证明运行中的共享宿主重载。

## 三、回归复跑

Windows 下按 `python -B -X utf8 tests/<脚本>` 执行，清除子进程 FANQIE 系列变量及 PYTHONPATH。首轮默认临时目录在多套测试中出现 WinError 5。复跑只用同目录下的 adapt.py 在启动器内替换 tempfile.mkdtemp 的建目录方式，每次仍建独立目录，不改业务或断言。使用 `python -B -X utf8 adapt.py tests/<脚本>` 时将启动器置于隔离副本根。联网套件直接运行。前两次适配后的交付套件缺少旧 `research/audit/agent_delivery/baseline/mcp_baseline.json`，A04 报文件不存在。补入原夹具后 A04 单跑及整套重跑通过。下表只计最终成功轮次，耗时含进程启动。

| 脚本 | 通过 | 失败 | 跳过 | 退出码 | 秒 |
|---|---:|---:|---:|---:|---:|
| test_offline.py | 14 | 0 | 0 | 0 | 4.503 |
| live_smoke.py | 29 | 0 | 0 | 0 | 26.340 |
| web_smoke.py | 62 | 0 | 0 | 0 | 40.709 |
| test_mcp.py | 6 | 0 | 0 | 0 | 21.719 |
| test_agent_delivery.py | 23 | 0 | 0 | 0 | 109.067 |
| test_agent_p1.py | 59 | 0 | 0 | 0 | 4.068 |
| test_agent_p2.py | 31 | 0 | 0 | 0 | 3.412 |
| test_agent_exports_unit.py | 19 | 0 | 0 | 0 | 4.956 |
| test_download_jobs_unit.py | 29 | 0 | 0 | 0 | 17.543 |
| test_detail_projection_unit.py | 35 | 0 | 0 | 0 | 2.603 |
| **合计** | **307** | **0** | **0** | **全 0** | 各套分列 |

原有五套 134 项，新增合同套件 90 项，三个单元套件 83 项。另按 1.0.3 附录原样复跑，8 组路径 × 9 次均通过，未重复计入。前端 `node --check web/app.js` 退出 0。见 checklist.json、adapted.json、delivery.json、a04.json、delivery_final.json、appendix.json。独立反例在上述 307 项之外。

## 四、22 项强制矩阵

制品均为上列 1.2.0，除标注正式 ZIP、浏览器、安装副本和宿主外，套件在隔离源码运行。P1、P2 分别指 test_agent_p1.py、test_agent_p2.py，单测名称对应上表。每行列出的套件用例名见 checklist.json。失败关闭条件见第一节。

| 编号 | 操作及判据 | 独立观察 | 状态 | 证据 |
|---|---|---|---|---|
| B01 | P1 对照默认页、显式 1、非法值、联想和 raw | 联想显式 1 报错，见返工 3 | 失败 | sources.json |
| B02 | P1 变更三元组，正式包搜索两页 | 合成实收 4、重复 1、唯一 3，令牌跟随。实网命中 Tab 3、返回 19 本 | 通过 | probe.json、live.json |
| B03 | P1 书评去重、统计不累加，正式包两种排序各两页 | 各 20 条、各 20 个唯一 ID。热门书评 2966 条、点评 12749 人，最新两数为空 | 通过 | live.json、probe.json |
| B04 | P1 停止规则、10 页上限、末页回环 | 0→A→0 在上限 2 错给续查，见返工 1 | 失败 | probe.json |
| B05 | P1 首错、中途超时、错页与续查 | 错 Tab 被拒。第二页超时保留两条、断点偏移 2 | 通过 | probe.json、checklist.json |
| B06 | P1 和导出单测，逐来源固定快照及过期、超限、跨实例 | 导出未重查，简版快照却取了原查询未返回的字段，见返工 2 | 失败 | sources.json、checklist.json |
| B07 | 逐列回读、缺失值、长 ID、公式、空表、部分授权 | 书号、公式和部分授权对照正常，缺失列被回填，见返工 2 | 失败 | probe.json、sources.json |
| B08 | 导出单测覆盖链接、同名竞争、写满及提交失败 | 越界和竞争被拒，旧文件受保护 | 通过 | checklist.json、adapted.json |
| B09 | 正式包阻塞 worker，1 运行、5 等待 | 同参复用、超限拒绝。submit/get/list/catalog/cancel 各 14.548/0.053/0.145/1.712/8.346 毫秒，均小于 2 秒 | 通过 | probe.json |
| B10 | 任务单测覆盖排队、运行、提交前后和重复取消 | 终态及文件一致，独立排队取消返回 cancelled | 通过 | checklist.json、probe.json |
| B11 | 任务单测覆盖成功、缺章、空、冲突和写入失败 | 状态、错误及文件检查通过 | 通过 | checklist.json、adapted.json |
| B12 | 任务单测双进程、不可写、强杀再启动 | 目录互斥、终态保留、中断不自动续跑 | 通过 | checklist.json、adapted.json |
| C01 | P2 与投影单测测边界、旧调用及非法输入 | 0/21 拒绝，1/20 接受，未选项不返回 | 通过 | checklist.json |
| C02 | 重复、错书、超时、预算与全失败 | 独立合成四入三出，三种状态各一，索引为 [0,2]、[1]、[3] | 通过 | probe.json、checklist.json |
| C03 | P2 统计冲突、缺失、零值，正式包抽两本 | 单书与批量的书名、评分逐本一致，零值保留 | 通过 | live.json、probe.json |
| C04 | 10 唯一加 2 重复，单本、批量、精简三组 | MCP 12/1/1，详情 12/10/10，书评 12/10/0，传输 24/20/10，UTF-8 字节 4452/3548/2148。共同字段一致，无重试或错误 | 通过 | adapted.json |
| C05 | P2 投影、部分成功、全失败快照 | 投影导出没有恢复作者，部分需授权，全失败无成功快照 | 通过 | probe.json、checklist.json |
| R01 | 原回归、历轮附录、增量工具集合 | 10 套 307 项及附录 72 次通过，独立新增反例另判 | 通过 | checklist.json、appendix.json、delivery_final.json |
| R02 | 特殊目录、历史与即时错误、导出回执 | 合成私有标记无残留，书名及作者中的斜线保留 | 通过 | appendix.json、sources.json、probe.json |
| R03 | 只读校验、双构建、迁移脚本及 7 类篡改 | 中文空格目录启动成功，新旧切换后原书架与 TXT 字节保留 | 通过 | suites.json、migration_checks.json |
| R04 | Codex S1–S5 与 DSH 新会话 | 五次均在宿主初始化时被 Windows 拒绝。安装版 stdio 可用，未独立操作 DSH 新会话 | 受阻 | host.json、S1.json 至 S5.json、identity.json、live.json |
| R05 | 临时回环端口真浏览器，榜单、详情、书评、书架及原 Web 队列 | 30 卡片，热门 10、最新 10→20，动画 1 次、节点保持。隔离书架成功，合成两章队列完成，HTTP 200 取回 20 字节 | 通过 | browser_ui.json、checklist.json |

## 五、宿主及证据边界

- 正式 ZIP 从中文带空格目录启动，2026-12-25 16:33:56–16:34:12 +08:00 以“悬疑”搜索两页，取首本热门与最新书评各两页，前两本加一项重复做批量，再逐本核对。样本动态变化，未逐榜联网。安装入口单独直连 stdio，二者均返回 0.5.0、15 工具及 catalog。
- Codex CLI 0.177.4 本机登录状态退出 0。经授权沿用现有登录态，未复制凭据。只为本次调用设置独立工作、日志及状态目录，使用临时会话与只读沙箱。S1 分析不保存、S2 同样本双导出、S3 任务查询取消、S4 批量比较计划使用正式包处理器和合成客户端，S5 不注册 fanqie。五次均退出 1，报 `failed to initialize in-process app-server client` 和 `os error 5`，无模型事件、无工具调用。不能由此判断业务失败，也不能沿用实施方“未登录”的解释。需要在可成功初始化的授权环境复测五项，保留实际工具顺序与副作用。
- 现有第三方 DSH 新会话记录可供参考，本会话没有可直接调用的 fanqie 连接器。复验时还应在 DSH 新会话核对唯一启用行、指南、catalog、app_rank、批量只读调用并留存脱敏证据。无需重启共享 GUI。
- 独立 Chrome 进程启动受限，改在内置真实浏览器中运行临时回环页面。产品前端和 Web 队列未修改，仅在隔离进程替换下载客户端的 download_book，输出合成两章。实网回归与浏览器合成任务分别记录。
- 原归档、源码、测试和实施报告保留原样。隔离包、任务、浏览器副本和宿主测试状态已清理。首轮创建的 158 个临时目录项在清理时仍报 WinError 5，位于系统临时目录下的 `fq120_review_R01`，未更改权限，无法核实其内部内容。

## 六、A01–A16 旧合同回归索引

| 编号 | 本轮依据 |
|---|---|
| A01–A03 | delivery_final.json、migration_checks.json。构建、篡改、独立解压与启动 |
| A04–A05 | a04.json、delivery_final.json。源码、归档、DSH 副本合同及错误恢复 |
| A06 | 标准指南静态回归通过，真实有无 MCP 行为随 R04 补验 |
| A07–A09 | 交付套件及 live.json。榜单、分类、搜索、详情与书评 |
| A10 | 交付及迁移套件。兼容 CLI 独立启动和格式 |
| A11–A12 | 交付套件和历轮附录。三端互读、目录优先、原子写入与失败保护 |
| A13 | identity.json、live.json。安装与直接启动通过，DSH 真实会话随 R04 补验 |
| A14 | migration_checks.json。1.0.4 → 1.2.0 → 1.0.4 |
| A15 | browser_ui.json、10 套回归、JS 语法检查 |
| A16 | appendix.json、交付套件。8 组目录共 72 次检查及书目信息保真 |

下轮签收要求为三处缺陷关闭、R04 真实宿主补验完成、全部强制项在新制品上通过。实施方自测、旧截图和直连 stdio 均不能代替缺失的宿主证据。
