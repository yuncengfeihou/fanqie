独立第三方复核

# 番茄小说 1.3.0 / MCP 0.6.0 · R04 独立验收报告

- 复核身份：独立第三方复核（非本候选开发者/维护方）。
- 复核时间：2026-12-31（Asia/Shanghai），主要执行时段约 20:00–20:40。
- 工作区根：`D:\开发目录\番茄小说`；产品根：`fanqie-api`。
- `git rev-parse HEAD`：`40d026a682fe09c78150f5003a06714dafa77576`。
- 起始 `git status --short`：干净（无输出）。复核后仅新增本报告与 `research/audit/independent_1.3.0_R04/independent/` 证据目录；未改产品源码、`dist/`、既有测试/夹具、既有报告或交接文件。
- 未修改 Clash/TUN/hosts/DNS 或全局网络配置；未登录/购买/绕过验证码/风控/加密/版权；未批量下载或传播正文。

## 一、结论

**建议签收。**

A1–A5、B（13 套）、C1–C8、D 必测项均由本次独立执行通过。附带 1 项低风险、非功能阻断的文档/测试动态计数修正建议（F1）和 1 项上游单页行为说明（O1），详见第六节。

## 二、候选五件哈希（与 `candidate.json`、`dist/SHA256SUMS.txt` 一致）

| 文件 | 字节 | SHA-256 |
|---|---:|---|
| `fanqie-agent.zip` | 144132 | `a2b11385da3ae7ffa91d86aa99b11b9ac37d641a79be020a8342a5cf3b3a0239` |
| `fanqie-cli-skill.zip` | 110255 | `54d4635d9aeb8882c3685e6e039c3e2cd0754b1d08cc2ee50187c8665339af12` |
| `fanqie-agent.manifest.json` | 2382 | `f2a3091628fd5d3976a4c0a2c4af976743a41accdb3717286b7fd0913584f418` |
| `fanqie-cli-skill.manifest.json` | 2195 | `26069baeb6674062ff0ef24f519a65752e31b871b23603fd4687334f6c6e988f` |
| `SHA256SUMS.txt` | 360 | `416981bd887ce6802c5dc63cbe7e82fc11616a13db5e94a52b3c89907158645c` |

- `SHA256SUMS.txt` 四行与四件哈希逐项一致；`candidate.json` 的 `hashes` 与上述一致，`byte_equal=true`。
- 复核时 `git status` 仅新增本报告与 `independent/` 证据目录，未触及候选五件。

## 三、逐项结果

### A. 制品与冻结一致性

| ID | 操作 | 预期 / 实际 | 状态 | 证据 |
|---|---|---|---|---|
| A1 | 记录 HEAD/status；核对五件哈希 | 五件与 `candidate.json`/`SHA256SUMS.txt` 一致 | 通过 | 本报告第二节 |
| A2 | 解压两个 ZIP，核对 manifest/成员/运行数据/私有路径/Skill 结构 | 标准包 `release_version=1.3.0`、`mcp_version=0.6.0`；兼容包 `release_version=1.3.0`；标准 15 个成员（含 manifest）、兼容 13 个成员；无 `__pycache__`/`.pyc`/`.cache`/`device.json`/`downloads`/`jobs`/`exports`；未发现盘符/`/Users/`/`/home/`/`AppData` 私有路径；标准 Skill 仅 `skills/fanqie-novel/SKILL.md` 1 个文件，无 CLI/脚本 | 通过 | 报告第二节；ZIP 成员清单见 `independent/summary.json` 及本报告 A2 说明 |
| A3 | 隔离副本运行 `python -B -X utf8 tools/build_agent_packages.py` | 退出 0；重建五件与原 `dist/` 五件逐字节/逐哈希一致（上表五个哈希完全相同）；未直接改原 `dist/` | 通过 | `independent/summary.json` |
| A4 | 隔离副本运行 `python -B -X utf8 tools/project_check.py --quick` | 退出 0；输出：`OK 1.3.0 / MCP 0.6.0 \| 5 artifacts match R04 candidate \| read-only --check`、`OK ZIP gift_export 5`、`OK ZIP resume_optional 6`、`OK isolated source RankExportRegressionTests` | 通过 | `independent/summary.json` |
| A5 | 复核 `candidate.json` 与文档数字/哈希 | 哈希、字节数一致；`suite_results.json` 明确把 18:37 的 delivery 失败标为 Clash 重开导致“受阻、未计入”，20:04 复跑 23/23；无互相矛盾 | 通过 | `research/audit/independent_1.3.0_R04/suite_results.json` |

### B. 合同回归（隔离副本）

| ID | 套件 | 预期 / 实际 | 状态 | 证据 |
|---|---|---|---|---|
| B1 | `test_agent_delivery.py` | 23/23；退出 0；51.06s | 通过 | `independent/raw/test_agent_delivery.py.txt` |
| B2 | `test_agent_p1.py` | 77 项；退出 0；1.34s | 通过 | `independent/raw/test_agent_p1.py.txt` |
| B3 | `test_agent_p2.py` | 31 项；退出 0；0.48s | 通过 | `independent/raw/test_agent_p2.py.txt` |
| B4 | `test_agent_exports_unit.py` | 20 项；退出 0；0.85s | 通过 | `independent/raw/test_agent_exports_unit.py.txt` |
| B5 | `test_download_jobs_unit.py` | 30 项；退出 0；4.73s | 通过 | `independent/raw/test_download_jobs_unit.py.txt` |
| B6 | `test_detail_projection_unit.py` | 35 项；退出 0；0.33s | 通过 | `independent/raw/test_detail_projection_unit.py.txt` |
| B7 | `test_offline.py` | 14 项；退出 0；0.63s | 通过 | `independent/raw/test_offline.py.txt` |
| B8 | `test_mcp.py` | 6 项；退出 0；6.68s | 通过 | `independent/raw/test_mcp.py.txt` |
| B9 | `test_antigravity_plugin.py` | 4 项；退出 0；1.86s | 通过 | `independent/raw/test_antigravity_plugin.py.txt` |
| B10 | `test_complete_rank.py` | 11 项；退出 0；0.22s | 通过 | `independent/raw/test_complete_rank.py.txt` |
| B11 | `web_smoke.py` | 62 项 PASS、0 FAIL；退出 0；23.10s | 通过 | `independent/raw/web_smoke.py.txt` |
| B12 | `live_smoke.py` | 29 项 PASS、0 FAIL；退出 0；17.72s | 通过 | `independent/raw/live_smoke.py.txt` |
| B13 | `live_complete_rank.py` | 首跑 18/19（唯一失败：书荒榜 14 话题 count=18，退出 1）；紧接 3 次复跑均 19/19、退出 0（20:21:35/46/57） | 通过（附 F1） | `independent/live_complete_rank_reruns.txt`、`independent/raw/live_complete_rank.py.txt` |

### C. 1.3.0 新能力与旧层隔离（实网 + 真机）

| ID | 操作 | 预期 / 实际 | 状态 | 证据 |
|---|---|---|---|---|
| C1 | 从解压标准包启动 MCP stdio；`tools/list`；实测新工具/新参数；旧 `app_rank` | `initialize` 返回 `fanqie-api 0.6.0`；`tools/list` 18 工具；`complete_rank`/`author_works`/`book_topics`/`search` 新参数均实测成功；旧 `app_rank` 65 key/10 组不变 | 通过 | `independent/live_mcp.txt`、`independent/layer_isolation.json` |
| C2 | 完整榜单 cell `7098235271900037133`，小说 11 + 出版 7；catalog 18 key；推荐/出版分页；新旧层隔离 | 18 key（小说 11/出版 7）；推荐两页 `p1=30 p2=20 overlap=0`，翻页位置 30→50；出版 7 项均为上游单页（`has_more=false`、`next_offset=0`，offset=30 返回同一页，见 O1）；旧 65 key 与新 18 key 交集为空，旧前缀/新 `complete_` 前缀不混 | 通过（附 O1） | `independent/live_mcp.txt`、`independent/layer_isolation.json` |
| C3 | 巅峰榜 `sub_cell=月榜/男生榜/女生榜`；未选子榜 count；单页行为 | 三子榜均取到书且互不相同（月/男/女 约 30/30/29）；单次响应只填被选子榜，未选子榜 `count=null`；男生榜 offset=30 单页且 `has_more=false` | 通过 | `independent/live_mcp.txt`、`independent/layer_isolation.json` |
| C4 | 作者作品 `author_id` 两种形式与 `user_id` 前缀 | 数字 `AuthorId` 与 `2_AuthorId` 均可取到作品且 total 一致；`user_id=2_<AuthorId>` | 通过 | `independent/live_mcp.txt` |
| C5 | 搜索 `selected_items`；联想→`category_suggestions[].search_source_id`→标签书单；翻页令牌 | `selected_items` 生效（本次独立调用返回 10 本、count=10）；`suggest` 返回带 `search_source_id` 的分类项，随后 `search_source_id` 书单返回 10 本；`offset+search_id+passback` 第二页 9 本、无交集 | 通过 | `independent/live_mcp.txt` |
| C6 | 书荒榜/话题详情+10 本热读/帖子分页与计数；未冒充旧书荒广场混合流 | 设备为 14 话题；实网调用观察到 14/15/18 波动（见 F1）；话题详情 `hot_books=10`；帖子分页无交集、`comment_count` 独立于话题评论数；Web/指南明确“书荒广场完整混合流尚未接入” | 通过（附 F1） | `independent/live_mcp.txt`、`independent/emulator_independent_20261231.md`、`independent/host_install.txt` |
| C7 | MuMu 12 真机对照 | App `7.4.9.32`（versionCode 74932）；完整榜单顶部 6 分类 + 小说 11 项；巅峰 `月榜/男生榜/女生榜/往期` 三子榜均有数据；书荒榜 14 话题；结束后已恢复模拟器状态 | 通过 | `independent/emulator_independent_20261231.md` |
| C8 | 用户原截图结论抽查 | 图1 标题「番茄推荐榜」，顶部主分类与旧 `app_rank` 的 `rank_page.categories` 逐项吻合（全部0/穿越37/系统19/都市1/现代言情3/玄幻7/古代言情5…），是旧版页面而非新版完整榜单；图2 为 `女强` 分类联想+筛选+标签书单 | 通过 | `independent/screenshots_check.md` |

### D. 安装、宿主与边界

| ID | 操作 | 预期 / 实际 | 状态 | 证据 |
|---|---|---|---|---|
| D1 | 中文+空格路径解压；干净环境启动；标准/兼容包独立运行 | 标准包解压至含中文/空格临时路径，清空 `FANQIE_*`/`PYTHONPATH` 后 MCP stdio 正常；兼容包在另一含中文/空格路径、无关 cwd 下 `--help`/`ranks`/JSON/CSV/搜索筛选/书荒均退出 0 | 通过 | `independent/live_mcp.txt`、`independent/host_install.txt` |
| D2 | MCP stdio、CLI、Web 临时回环、浏览器 smoke | MCP stdio 18 工具正常；CLI 正常；Web 于 `127.0.0.1:8791`（未占 8765/8766）`/api/health` 200、`/api/meta` 200；浏览器首页/完整榜单/巅峰子榜/书荒/话题详情可操作，控制台无日志/异常 | 通过 | `independent/host_install.txt` |
| D3 | 书架/下载/导出副作用在隔离目录 | delivery 套件 A11/A12 在隔离目录通过（显式>环境>默认、跨端共享、失败不覆盖、只读命令不写）；本次 CLI/Web/MCP 均使用 `%TEMP%` 隔离目录 | 通过 | `independent/raw/test_agent_delivery.py.txt` |
| D4 | 错误脱敏无私有路径 | 4 个非法输入均 `isError=true`；响应文本无盘符/`/Users/`/`/home/`/`AppData`/`%TEMP%`，未回显 `../../etc/passwd` | 通过 | `independent/host_install.txt` |
| D5 | 安装/升级/回滚保留旧数据（A14/R1/R2） | delivery 套件 A14/R1/R2 通过：旧书架/TXT 字节不变且可读、失败不覆盖旧 TXT、自定义目录不泄露 `_path`、旧 CLI 可回滚 | 通过 | `independent/raw/test_agent_delivery.py.txt` |
| D6 | 报告/指南声明与证据一致性 | 19/19（3 次复跑）、23/23、18 工具、巅峰 30/30/29、旧 65 不变、非小说媒体不进主产品、14+ 结论、书荒广场边界均有本次证据；书荒话题数硬编码 14 与实网 14/15/18 波动不一致，见 F1 | 通过（附 F1） | 本报告、`independent/` 各证据 |

## 四、套件明细（通过/失败/受阻/未执行）

- 通过：13 套中的 12 套一次通过；`live_complete_rank.py` 首跑 18/19（失败 1 项，上游话题数 18），复跑 3 次均 19/19。
- 失败：0（复跑后无持续失败）。
- 受阻：0。
- 未执行：0。
- 具体退出码、耗时、通过数见 `independent/suite_run.json`、`independent/summary.json` 与各 `raw/*.txt`。

## 五、1.3.0 测试改动审查（与旧合同/历史基线比对）

基线：`c739276`（R03 导入）。具体 diff（`git diff c739276 HEAD -- fanqie-api/tests`）：

1. **`test_agent_delivery.py`（+36/-21）**
   - A03/A04：版本断言 `0.5.2→0.6.0`，工具数 `15→18`；`new_tool_names` 增加 `complete_rank`、`author_works`、`book_topics`。
   - A04 `search` schema 变化键白名单由 `{pages, prepare_export}` 扩为 `{pages, prepare_export, selected_items, search_source_id, clicked_content}`；其余工具契约与完整 catalog 相等断言保留。
   - A04 hints：`old_hints`（0.2.0 基线 11 条）→ 15 条；在 old[4] 后插入 3 条（complete_rank / selected_items / author_works+book_topics），随后逐项断言 old[5..10] 仍在且顺序正确，包含 `指定 fields`、`batch_book_detail`、`local_bookshelf`/`last_success`。
   - A07：仅在首次 `app_recommend` 前增加一次预热调用；旧断言（65 唯一 key/10 组、`count==len(ids)`、`next_offset` 存在、两页交集为空）全部保留。
   - **判断：新合同要求的合理同步，未削弱旧断言、未掩盖回归。**

2. **`test_agent_p1.py`（+23/-8）**
   - 工具数 `15→18` 并加入三个新工具名。
   - `SEARCH_LEGACY_KEYS` 增加 `selected_items`、`search_source_id`、`clicked_content`、`selector_rows`、`selectors`；`SEARCH_CALL_OPTIONAL` 把前三者以默认 `None` 加入既有调用字典的**精确相等**断言；`suggest` payload 精确集合增加 `category_suggestions`、`hint`，旧键 `source/query/suggestions/count` 仍在。
   - **判断：合理同步；旧键/旧调用默认值仍被精确断言。**

3. **`test_agent_p2.py`（+4/-2）**：工具数 `15→18`，集合断言 `ORIGINAL_TOOLS | {batch_book_detail, complete_rank, author_works, book_topics}`；原集合精确相等保留。**合理同步。**

4. **`test_antigravity_plugin.py`（+3/-2）**：`toolCount` 与 `tools` 长度 `15→18`，名单加三个新工具。**合理同步。**

5. **`test_mcp.py`（+1/-0）**：预期工具名单加三个新工具。**合理同步。**

6. **`test_complete_rank.py`（+255 新增）** 与 **`live_complete_rank.py`（+111 新增）**：新增离线/实网验证，不替代旧测试。`pages>1` 自动去重仍由 `live_smoke.py` 的 `app_rank_pages(pages=2)`（unique>30、pages_fetched=2）与 p1 的合成分页去重测试覆盖，本次 `live_smoke` 29 项全过。

## 六、发现与观察

### F1（低风险，非功能阻断）书荒话题数 14/15/18 动态波动，产品/指南/测试硬编码 14

- **现象**：`live_complete_rank.py` 首跑（20:20:39）`[FAIL] 书荒榜 14 话题 count=18`，18/19；紧接 3 次复跑均 19/19（14）。同一时段独立 MCP 驱动读到 15 个话题；20:33 兼容包 `fanqie.py topics rank` 输出“本页/全部 18 个话题”，但同一行仍写“书荒榜（14 个话题）”。真机与 Web 当时显示 14 话题。
- **定位**：产品 `book_topics_rank()` 如实返回上游全部 `topic_data`（15/18 时不丢数据）；`fanqie_api.py` 的 warning 文案、CLI 文案、`skills/fanqie-novel/SKILL.md` 与 `live_complete_rank.py` 断言硬编码 14。上游话题数会随服务端动态变化（本次观察到 14/15/18 交替）。
- **期望/实际**：期望“14 话题榜”固定；实际上游可返回 14/15/18，产品返回全部，但文案仍称 14。
- **最小复现**：`python -B -X utf8 tests/live_complete_rank.py`（隔离副本；首跑偶发 18/19）；或 `python -B -X utf8 skills/fanqie-novel-api/scripts/fanqie.py topics rank`（看到“18 个话题”与“14 个话题”同现）。
- **证据**：`independent/live_complete_rank_reruns.txt`、`independent/raw/live_complete_rank.py.txt`、`independent/host_install.txt`。
- **归类**：第三方动态数据 + 文档/测试硬编码；**非产品功能缺陷，不阻断签收**。建议：文案/指南/测试改为动态计数或 `>=14` 并容忍 15/18，避免实网套件偶发失败。

### O1（信息）出版榜 7 项为上游单页，无法验证“出版分页 overlap=0”

- **现象**：`complete_pub_hot`、`complete_pub_hotsearch`、`complete_pub_film`、`complete_pub_classic`、`complete_pub_knowledge`、`complete_pub_master`、`complete_pub_rising` 全部 `p1_has_more=false`、`next_offset=0`；传 `offset=30` 仍返回同一页（overlap=30）。
- **归类**：上游服务端行为，不是产品缺陷。产品如实返回 `has_more=false`，没有伪造第二页；推荐榜（`complete_recommend`）两页 overlap=0 已通过。
- **证据**：`independent/layer_isolation.json`。

## 七、真机/网络/宿主范围与局限

- 网络：复核时 `log.snssdk.com` 解析到真实公网 IP（非 `198.18.x.x`），匿名注册可用；未改任何全局网络/安全配置。
- 真机：MuMu 12（`127.0.0.1:7555`）可用，已按提示完成只读对照并恢复（停止 App、代理 `:0`、Sogou 输入法、无 `adb reverse`、回 Launcher）。未做 mitmproxy 抓包改写；未登录/购买。
- 宿主：活动 DSH profile `desktop` 链接 `dsh-bundle/fanqie-mcp`，其 `fanqie_mcp.py` 与源文件哈希一致（0.6.0/18 工具）；已安装 Skill 与源 Skill 哈希一致。
- 局限：真机未逐项点开作者榜与搜索筛选（以实网 MCP/CLI 结果为准）；截图/抓包未入库；首个隔离副本在全部套件跑完后发现部分文件被外部清理（原因未定，未影响源码与已采集结果），Web/浏览器 smoke 改用第二个全新隔离副本完成，源码 `git status` 仅新增本报告证据目录。
- 未发现需要返工的产品功能缺陷。

## 八、未决项与补验条件

- 无必须补验的功能项。
- 建议后续（非阻断）修正 F1：把“14 话题”改为动态计数/`>=14`，同步 `fanqie_api.py` warning、CLI 文案、标准 Skill 指南与 `tests/live_complete_rank.py` 断言；修正后重跑 `live_complete_rank.py` 与 `test_complete_rank.py` 即可。
- 若维护方决定把“出版榜分页”纳入验收，需先取得 App/上游支持分页的真实证据；当前上游 `has_more=false`，不宜要求产品伪造第二页。
