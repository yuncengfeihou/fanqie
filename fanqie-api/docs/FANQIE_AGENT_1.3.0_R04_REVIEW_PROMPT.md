# 1.3.0 / MCP 0.6.0 · R04 第三方复核提示词

> 历史记录：本提示词已于 2026-12-31 由独立第三方执行，结论为**建议签收**，报告见 [R04 独立验收报告](FANQIE_AGENT_1.3.0_R04_INDEPENDENT_ACCEPTANCE.md)。下文保留原提示词；其中“R04 尚未独立签收/基线 1.0.4”是复核前状态，当前基线以 [交接单](../../FANQIE_ACCEPTANCE_HANDOFF.md) 为准。

> 把下面整段交给独立复核 Agent。它是验收方，不是开发者；只写复核报告和证据，不改产品代码、不替开发者修复失败。

你是独立验收方（第三方），不是本候选的开发者或维护方。请对 **fanqie-api 1.3.0 / MCP 0.6.0（R04 候选）** 做独立复核，并给出是否建议签收的结论。不要相信候选记录、复验报告或任何自测结论，只采信你亲自执行、亲自复算或亲自检查得到的证据。

## 一、基本事实与路径

- 工作区根：`D:\开发目录\番茄小说`
- 产品根：`D:\开发目录\番茄小说\fanqie-api`
- 候选版本：`1.3.0`（发布物）/ `MCP 0.6.0`
- 当前正式签收基线：`1.0.4 / MCP 0.3.4`；R03（1.2.2）仍是“待补验”。R04 尚未独立签收。
- 候选五件在 `fanqie-api/dist/`，以 `fanqie-api/research/audit/independent_1.3.0_R04/candidate.json` 的 SHA-256 为准：
  - `fanqie-agent.zip`：`a2b11385da3ae7ffa91d86aa99b11b9ac37d641a79be020a8342a5cf3b3a0239`（144132 字节）
  - `fanqie-cli-skill.zip`：`54d4635d9aeb8882c3685e6e039c3e2cd0754b1d08cc2ee50187c8665339af12`（110255 字节）
  - 三个清单/摘要文件的哈希见 `candidate.json`
- 原始 APK：`D:\开发目录\番茄小说\novelapp_43536163a_v1327_74932_74932_8f2b_1797335994.apk`（只读，不要修改）。
- 当前网络：Clash 透明代理已由用户关闭（2026-12-31 20:00 后）；`log.snssdk.com` 能解析真实公网 IP、TLS 正常，匿名注册可用。**不要改 Clash/TUN/hosts/DNS 等全局网络或安全配置**；若复核时发现代理又被开启（`log.snssdk.com` 解析到 `198.18.x.x` 或 TLS EOF），把联网项记为“受阻”，不要归因代码，也不要自行改全局配置。

## 二、先读这些材料

按顺序读，不要只读摘要：

1. `FANQIE_ACCEPTANCE_HANDOFF.md`
2. `fanqie-api/docs/SPEC.md`
3. `fanqie-api/docs/FANQIE_AGENT_1.3.0_R04_CANDIDATE.md`
4. `fanqie-api/docs/FANQIE_AGENT_1.3.0_R04_ACCEPTANCE.md`（维护方复验矩阵，不是你的结论）
5. `fanqie-api/docs/FANQIE_AGENT_DELIVERY_SPEC.md` 与 `fanqie-api/docs/FANQIE_AGENT_P1_P2_SPEC.md`（旧合同原件，用于判断是否破坏旧行为）
6. 证据目录 `fanqie-api/research/audit/independent_1.3.0_R04/`：`candidate.json`、`baseline.json`、`live_complete_rank.txt`、`agent_delivery.txt`、`suite_results.json`、`emulator_20261231.md`、`screenshots_20261230.md`
7. 参考历史：`fanqie-api/docs/FANQIE_AGENT_P1_P2_ACCEPTANCE_1.2.2_R03.md`、`fanqie-api/docs/FANQIE_AGENT_SIGNOFF_1.0.4.md`

## 三、权限边界与禁止事项

- 只处理 `fanqie-api/`；不改其他工作区、服务、账户或全局配置；不重启共享 DSH GUI。
- 仅匿名公开、用户授权范围。**禁止**登录/购买/绕过验证码/风控/加密/版权；**禁止**批量下载或传播正文；证据中不要保留令牌、设备标识、私有路径、正文或 UGC。原始抓包/截图不入库。
- **不要修改**：产品源码、`dist/`、既有测试或夹具、既有候选/历史验收报告、`FANQIE_ACCEPTANCE_HANDOFF.md`。发现缺陷只报告，不要替开发者修复。
- 会写文件的测试只在**隔离临时副本**里跑，或用测试自带的临时目录；不要写用户的真实书架、下载目录或配置。
- 复核者只新增自己的独立报告和证据：
  - 报告：`fanqie-api/docs/FANQIE_AGENT_1.3.0_R04_INDEPENDENT_ACCEPTANCE.md`
  - 证据：`fanqie-api/research/audit/independent_1.3.0_R04/independent/`（相对证据根引用）
  - 不要覆盖本提示词或候选记录；如果你改了产品/测试文件，你的独立性即失效。
- Python 用 `python -B -X utf8`；人工 Web 仅 `127.0.0.1:8766`，自动化仅临时回环端口，禁止占 8765。
- 如使用 MuMu 12 模拟器（`127.0.0.1:7555`，已装 `com.dragon.read` 7.4.9.32）做真机对照，结束后恢复：清空 `http_proxy`、移除 `adb reverse`、还原输入法、停止 App、停止抓包；截图/抓包只放 `%TEMP%`，不入库。

## 四、必须亲自执行的复核

### A. 制品与冻结一致性

1. 记录当前 `git rev-parse HEAD`、`git status --short`；确认候选五件的 SHA-256 与 `candidate.json`、`dist/SHA256SUMS.txt` 一致。
2. 解压两个 ZIP，核对 manifest 版本（1.3.0 / 0.6.0）、文件列表、没有 `__pycache__`/运行数据/私有路径；确认标准 Skill 只有 1 个文件且无 CLI/脚本。
3. **隔离重建**：把工作区复制到独立临时目录（排除 `.cache`、`downloads`、`dist` 或按构建脚本要求保留权威源），在该副本运行 `python -B -X utf8 tools/build_agent_packages.py`；将重建出的五件与 `dist/` 五件逐字节/逐哈希比对。不得直接改原 `dist/` 来“对齐”。
4. 在副本运行 `python -B -X utf8 tools/project_check.py --quick`（或完整 `project_check.py`），确认候选五件一致、ZIP 回归和隔离源码检查通过。
5. 复核 `candidate.json` 与文档中的数字/哈希没有互相矛盾。

### B. 合同回归（隔离副本）

逐套运行并记录退出码、耗时、通过/失败数：

```text
python -B -X utf8 tests/test_agent_delivery.py
python -B -X utf8 tests/test_agent_p1.py
python -B -X utf8 tests/test_agent_p2.py
python -B -X utf8 tests/test_agent_exports_unit.py
python -B -X utf8 tests/test_download_jobs_unit.py
python -B -X utf8 tests/test_detail_projection_unit.py
python -B -X utf8 tests/test_offline.py
python -B -X utf8 tests/test_mcp.py
python -B -X utf8 tests/test_antigravity_plugin.py
python -B -X utf8 tests/test_complete_rank.py
python -B -X utf8 tests/web_smoke.py
python -B -X utf8 tests/live_smoke.py
python -B -X utf8 tests/live_complete_rank.py
```

期望（由维护方自测；你必须复算）：delivery 23/23；p1 77；p2 31；exports 20；jobs 30；detail 35；offline 14；mcp 6；antigravity 4；complete_rank 11；web_smoke 62 项全过；live_smoke 29 项全过；live_complete_rank 19/19。交付套件在前几次关代理时 23/23，若你复核时网络受阻，按“受阻”记录，不要算通过。

**重点审查 1.3.0 的测试改动**（与旧合同/历史基线比对，不要只看通过）：

- `A04`：catalog hints 从 0.2.0 基线 11 条变为 15 条；新增 `complete_rank`、搜索筛选、`author_works`+`book_topics` 三条，旧的 app_new、字段投影、batch、书评、下载、书架、动态说明应全部保留且顺序正确。
- `A07`：全新匿名设备首次 `app_recommend` 会初始化动态推荐，紧随 `offset=30` 可能重放冷启动列表；测试加一次预热后再量两页 30+30、交集 0；`pages>1` 是否仍自动去重。
- `test_agent_p1/p2` 与 `test_antigravity_plugin`：15 → 18 工具；`search` 新增 `selected_items`、`search_source_id`、`clicked_content`、`selector_rows`、`selectors` 键；`suggest` 新增 `category_suggestions`、`hint`；插件状态 18 工具。
- 判断这些改动是**新合同要求的合理同步**，还是**削弱旧断言/掩盖回归**。结论写入报告，并列出你检查的具体 diff。

### C. 1.3.0 新能力与旧层隔离（实网 + 真机对照）

1. 从解压的标准包启动 MCP stdio，确认 `tools/list` 为 18 工具；至少实测 `complete_rank`、`author_works`、`book_topics`、`search` 新参数；确认旧 `app_rank` 的 65 key/10 组不变。
2. 完整榜单：新 cell `7098235271900037133`，小说 11 项 + 出版 7 项；`complete_rank(mode='catalog')` 18 key；验证推荐/出版分页 `overlap=0`；确认没有把旧 65 榜混入新层或反之。
3. 巅峰榜：`sub_cell=月榜|男生榜|女生榜` 三子榜都取到书并互不相同；检查服务端是否只填被选子榜，未选子榜 `count` 是否为 `null`（不能误报 0 本）；男生/女生单页行为。
4. 作者作品：`author_id` 支持 `AuthorId` 与 `2_AuthorId`，`user_id` 前缀正确。
5. 搜索筛选/分类书单：`selected_items` 生效；`search` 联想→`category_suggestions[].search_source_id`→标签书单；翻页令牌。
6. 书荒：14 话题榜、话题详情 + 10 本热读榜、帖子分页与计数；**确认没有把旧 H5 书荒广场混合流冒充成已实现**。
7. 真机对照（如 MuMu 12 可用，建议做）：7.4.9.32 实机完整榜单为顶部 6 分类 + 小说 11 项；巅峰 `月榜/男生榜/女生榜/往期` 三子榜均有数据；书荒榜 14 话题。若现场抓包，可用 mitmproxy/ADB 只做只读核验；结束后完整恢复模拟器状态。若模拟器不可用，明确写“未真机复核”，不要编造。
8. 对照用户原截图结论：图1 是旧版「番茄推荐榜」（旧主分类），不是新版完整榜单；图2 是 `女强` 分类联想+筛选书签书单。抽查该结论是否与旧 `app_rank` 的 `rank_page.categories`、`screenshots_20261230.md` 一致。

### D. 安装、宿主与边界

- 中文+空格路径解压、干净环境启动、标准包/兼容包独立运行；MCP stdio、CLI、Web 临时回环、浏览器 smoke；书架/下载/导出副作用在隔离目录；错误脱敏无私有路径。
- 检查安装/升级/回滚是否保留旧数据（可参考 delivery 的 A14/R1/R2）。
- 检查候选/复验报告和指南中的声明与证据一致：19/19、23/23、18 工具、巅峰 30/30/29、旧 65 不变、非小说媒体不进主产品、14+ 结论、书荒广场边界。发现无证据的结论或数字不一致，列入缺陷。

## 五、判定与输出

- 你只能使用：**通过 / 失败 / 受阻 / 未执行**。不要用“应该没问题”“开发者说已通过”。
- A03/A04/A07–A10 若因网络不能实跑：记“受阻”，不要记“通过”，也不要直接退回代码；说明具体端点/证据，并给出补验条件。
- 发现产品缺陷：列出最小复现、期望/实际、命令、退出码、证据；不要自行修复。若属于环境/第三方网络，单独归类。
- 不要把以下已知边界误判为缺陷（也不要用它们掩盖真实问题）：
  - 非小说媒体（短剧/漫剧/听书/短篇/漫画）不进入小说主产品；旧 65 榜是扩展层。
  - 旧版书荒广场混合流未纳入本次 1.3.0 范围；当前 7.4.9.32 无该入口，产品只提供书荒榜/话题/热读/帖子。
  - 14+ 截图是旧版推荐榜页面，不是新版完整榜单缺项。
  - 动态推荐在全新设备首个请求的初始化现象及其测试预热处理。
  - `sub_cells` 未选子榜 `count=null` 是诚实表示，不应要求填 0。
- 报告结构（建议）：
  1. 复核身份、时间/时区、`git rev-parse HEAD`、`git status`、五件哈希；
  2. 结论（“建议签收”/“暂不建议签收”/“受阻，待补验”）；
  3. 逐项结果表（ID、操作、预期/实际、状态、证据相对路径）；
  4. 套件明细（通过/失败/受阻/未执行、退出码、耗时）；
  5. 1.3.0 测试改动审查结论；
  6. 真机/网络/宿主范围与局限；
  7. 未决项与补验条件；若失败，给最小复现。
- 证据文件放在 `research/audit/independent_1.3.0_R04/independent/`，报告里用相对路径引用；报告首行标身份（“独立第三方复核”）。**只有所有必测项亲自通过，才写“建议签收”**；否则写“暂不建议签收”或“受阻，待补验”。不要修改历史签收/候选/交接文件，由用户或维护方根据你的报告决定最终签收。
