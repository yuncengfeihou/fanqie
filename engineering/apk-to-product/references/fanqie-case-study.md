# 案例：fanqie-api（2026-12-15 → 2026-12-24，含 7.4.9.32 续作）

> 这是**已完成目标和实际翻车点**的记录，供新项目借鉴方法。它不是新 APK 的接口资料。
> 新会话不要直接复用这里的 cell/algo/category 值或签名常量到其它 APK。
> 完整资料：`<旧 fanqie-api 项目根>`（只读参考项目）。

## 1. 目标与最终结果

- APK：`<旧 fanqie-api 工作区>/novelapp_43536163a_v1327_74732_74732_747e_1795763001.apk`
- 大小/哈希：150,523,119 字节；SHA-256 `75E73151217AAFBCAC18B7ADCF8BC2C5AA4821F64F8C054B8A314E7F2041ABAA`
- 解析身份：`com.dragon.read`，versionName `7.4.7.32`，versionCode `74732`，flavor `fanqie`
- 最终项目：`<旧 fanqie-api 项目根>`
  - `fanqie_api.py`（API 客户端）→ `fanqie_cli.py`（CLI）→ `web_server.py` + `web/`（本地 Web）
  - `fanqie_mcp.py`（纯标准库 MCP stdio）+ `dsh-bundle/fanqie-mcp/`（DSH 配置包）
  - `skill/fanqie-novel-api/`（DSH Skill 源）→ 安装副本 `~/.dsh/skills/fanqie-novel-api`
  - `tests/{test_offline.py, live_smoke.py, web_smoke.py, test_mcp.py}`
  - `README.md`、`API_REFERENCE.md`、`AUDIT_REPORT.md`、`MCP_AND_SKILL.md`
  - `research/` 探测脚本、`research/audit/` 证据、`research/audit/h5/` H5 原始 bundle

最终已实测可用的匿名能力：

| 家族 | 结果 |
|---|---|
| App 榜单 | **65 项 / 10 组**：男频 11、女频 11、出版物 9、礼物 4、听书男 5、听书女 5、知识 9、经典 7、特色 1、分类子榜 3；全部逐个校验返回榜名 |
| 榜单翻页 | 首屏 `has_more=true` 的某些榜可深翻：男频推荐~1000、完本~1400+、出版物推荐~799、女频推荐~435、女频完本~260；数字动态，随时间变化 |
| 榜单主分类 | `category_id=37/511` 等在阅读/推荐/完本/口碑/高分/黑马/人气/热评等生效；追更/巅峰忽略；来源 `cell_url` 的 `category_ids/category_names`（16 项） |
| 分类索引 | Web 树男 155 / 女 182 项；旧 App 卡片默认 194（`category_tab_v2`：2=213,3=55,4=39,6/7=111）；715 新分类页 8 个 config Tab、每 Tab 9 维度、原子/token |
| 书籍详情 | `/reading/bookapi/detail/v1/` 单书 217 个 raw 字段；示例 `7297316760233970688`（《丹经，丹道，丹圣！》，评分 9.3，约 188 万字，870 章） |
| 搜索 | `search/suggest` 10 条联想；`search/tab` 书籍 tab 每页 10 本，真实翻页需 `search_id+passback+offset`，两页交集 0 |
| 更多推荐 | `/reading/bookapi/plan/v1` 新书首秀 30 本；`/reading/reader/recommend/book/` 按书推荐（5 本/页，第二页不重叠） |
| 下载 | 官方匿名阅读链（目录 → registerkey → batch_full）整本/章节区间 TXT；示例一章 2037 字 |
| Web/CLI/MCP/Skill | 均已实现并多轮验证（见下） |

## 2. 初始结论 → 被纠错

### 2.1 只接入了 28 个榜，漏掉女频

第一轮只验证了 `gender_list_type=2`（男频）和 `gender_list_type=1`（出版物），看到 `cell_gender` 不灵就以为没有女频入口；对 Web 页则有男女频。用户问“为什么 App 榜没有女频”，重新枚举同一 `cell_id=7012498777642631182`：

- `gender_list_type=0` → 女频 11 个算法榜名全部正确；
- `gender_list_type=2` → 男频；
- 出版物独立 cell `6943473182519066661`，`genre_type=160`，`gender_list_type=1`。

**教训**：`cell_id` 相同不代表只有一种性别视图；枚举 `gender_list_type/genre_type/rank_type` 全部同族值。别用“这个参数改了没反应”否掉整个入口；可能是另一个参数才是开关。

### 2.2 把“少数榜翻页无效”泛化成“App 榜单没有可用分页”

早期只试了阅读/巅峰等几个首屏 `has_more=false` 的榜（它们确实只有首屏），便写成“App 榜单分页不可靠只取首页”。第二轮从**榜单响应的 H5 `cell_url`** 找到 `rank-list.html` 及 bundle：

- H5 请求封装真实使用 `client_req_type`（0 未知、1 刷新、2 加载更多、3 打开、4 其他）、`session_id`、`offset`、`limit`、`category_id`；
- 翻页用 `next_offset`，首屏带 `client_req_type=1`，后续带 `client_req_type=2` 与上一页 `session_id`；
- H5 自己用 `hasMore = 列表非空 && data.has_more`，第二页起 `has_more` 常为 false，但直接请求仍可按 `next_offset` 继续（页尾会有重复/稀疏）；
- 各算法能力不同：推荐/完本/出版物推荐等能翻到数百上千本；追更/巅峰等确实 30 本；人气榜/部分子榜后段重复很多。

**教训**：`has_more` 不是唯一终止条件；用 `next_offset`+去重+容忍连续空页。别把“首屏没有下一页”的算法结论套到所有算法。先看响应提供的 `cell_url`/H5/JS 实际请求，查真实参数。

## 3. 第二轮全面审计新增（2026-12-16）

- 全量 DEX 静态盘点：`service_routes.tsv` 1177 条；`all_routes_full.txt` 1355 个路径；`service_method_map.tsv` 245 行路由/方法/模型；`route_to_service_methods.txt` 223 个映射；`class_index.tsv` 约 34.5 万行；模型字段、算法枚举、H5 原始文件。
- 枚举 `BookAlbumAlgoType` 并在已有 cell 上测试候选，接入 65 项（从 28 项扩到 61+4）；扩展榜包括听书（105/132/133/134/201）、知识（123–128/185–187）、经典（179–184/202）、特色 156、出版物 165/166/197；分类子榜 108/116/135。
- 榜单返回身份校验：未知 algo 会静默回退到别的榜（例如强求某算法却回“推荐榜”），必须比对响应 `cell_name`；扩展显示名用 `expected_cell_name`。
- 主分类过滤：`category_id` 非 0；分类 IDs 从 `cell_url` 内层 query 解析得到（全部0、穿越37、系统19、都市1、现代言情3、玄幻7、古代言情5、重生36、架空452、东方玄幻511、打脸522、奇幻仙侠259、都市脑洞262、科幻末世8、玄幻脑洞257、衍生1079）。不是每个 algo 都响应；分类子榜默认 37，显式 0 对 `108` 返回空。
- 分类旧/新：
  - 默认旧首页：194 张；`category_tab_v2=2`→213 女生，`3`→55 音频/知识，`4`→39 出版，`6/7`→111 另一男频卡，`0/1/5`→194。不是 `category_tab`。
  - `category_new_page_715=1` + `new_category_tab`：默认 8 Tab 为 男生(1,type=7)、女生(0,type=8)、经典(9,type=2)、知识(10,type=3)、有声(3,type=4)、短剧(6,type=5)、漫剧(11,type=9)、漫画(5,type=6)；另有隐藏 2 出版、4 视频、8 全部能返回 front，但 config 未给其 `new_category_type`。
  - 每 Tab 9 个 cell（热门/主题/情节/角色/口碑/口味/状态/篇幅/时间）；原子有 `category_id` 或过滤 token（如 `creation_status_end`、`word_num_gte300`、`online_time_half_year`）。落地页需 `category_new_page_715=1`、`category_type`、`selected_items`、`selected_item_from_front_page`、`source=front_category`；返回 `book_info/has_more/offset/order/selector/RankListSchema`。
  - 深链里的 `category_type` 可能写错（女生 Tab 第一原子写 7），**以 Tab config 的 `new_category_type` 为准**。
- 书籍详情 `detail/v1`：217 raw 字段；接入 `book_detail()`/`info`，Web `/api/book`；未接 `multi-detail` 等。
- 搜索：`suggest` 与 `search/tab`；响应顶层 `search_tabs[]` → `data[]` → `book_data` 数组（也可能是对象）。**仅 offset 重复首页；必须带首页 `search_id` 与 `passback`**。两页 10+10、交集 0。接入 `--pages`、Web 搜索页。
- 推荐：`plan/v1?scene=10&from=pk_new_book` 新书首秀 30 本；`reader/recommend/book/` 按书推荐（`book_id/book_num/offset/enable_page=1`, `session_id` 可选，5 本/页，第二页 offset=5 无交集）。接入 CLI/Web/推荐流。
- 否定/未接入证据：`lastpage/recommend/v1` → `100201 fail`；`bookshelf/recommend/v1` 匿名 `recommend_data=null`；`recommend_info` 需登录；`recommend_data_plan` 空对象；`surl/recommend` 空；`detail/related_book` 示例 `show=false`；`ranklist/sequence|random` → `PARAM_INVALID`；`category/booklist|newbooklist` 猜参空数据；`category_daily_ranklist` 实测只回分类表。

## 4. 工具层需要特别记住的语义

- **`limit` 与分页**：API 固定按 30 切页，客户端可以把当页截成 `limit=2`，但 `next_offset` 仍按 30 前进。因此“小 limit 当分页”会跳过中间书；无损翻页保持 30 或用 `pages`。CLI/MCP 文档都提示了这一点。
- **`pages=0`**：CLI 里 0 表示翻到无新书/无下一页，最多 100 页；MCP 的 `app_rank.pages` 上限 10，更长用 next_offset。
- **`session_id` 不稳定/按会话**：不能跨请求乱复用；每次从响应拿。尾部重复/稀疏时去重，连续多页无新书才停。Web UI “加载更多”曾只按 has_more 误停，修成累计去重+容错。
- **原始字段**：详情接口有 raw；列表/推荐/搜索只保留归一化字段（书号/书名/作者/分类/状态/评分/字数/在读等），不是完整 raw 透传。这个限制在文档和回答里都说明了。
- **Web**：本地 8765 服务用标准库实现；默认仅 127.0.0.1；GET API 从 `/api/meta` 到 `/api/downloads/.../file/<i>`；`web_smoke.py` 自起临时服务（临时/空闲端口）跑全流程下载取回 TXT；真实浏览器也验证了所有关键视图。
- **下载**：文件名 `<书名>__<book_id>.txt`，UTF-8 no BOM，带元数据头；`--start/--end`（1 起、含）+ `--delay`（默认 0.4）；已有文件需 `--overwrite`；支持从导出 JSON `--input-json` 批量；抓取命令可 `--download DIR --max-download N`。

## 5. 测试与打包结果

- `test_offline.py`：8 项（目录 65/61+4、解析器、枚举、安全文件名、归一化、PUA、去重等），离线通过。
- `live_smoke.py`：真联网覆盖榜单、女性榜、翻页、扩展榜、分类过滤、新分类、详情、联想、搜索翻页、新书首秀、按书推荐；最后复测全部 PASS。
- `web_smoke.py`：临时 Web 服务、所有 API、搜索翻页、分类子榜、新书/按书推荐、提交下载、等待完成、取回 TXT、响应头；全 PASS。
- `test_mcp.py`：4 项（initialize+tools/list+catalog、server/discover→legacy 回退、坏参数/未知工具不崩、联网 app_rank+搜索两页无交集），全 PASS，无 ResourceWarning。
- 官方 SDK 兼容：用 DSH Electron Node 里的 `@modelcontextprotocol/client` 2.2.0 `StdioClientTransport` 连接 `fanqie_mcp.py`，成功 `listTools`（10 个）和 `callTool(catalog)`。
- 浏览器：65 chips/10 组、App 推荐加载更多 60 本、阅读榜切主分类（首本变化）、经典名著榜、搜索页 10 本+联想 10、App 新分类页 8 Tab/9 维、推荐新书首秀/按书推荐，console 无报错。
- MCP 10 工具：`catalog, app_rank, web_rank, categories, app_category_books, web_category_books, recommend, search, book_detail, download_book`；`tests/test_mcp.py` + `research/probe_mcp_tools.py`（全部工具试探，含下载 1 章到临时目录并清理）通过。
- 完整 DSH 端到端：`plugin_manager install_bundle` → 模型调用 `mcp__fanqie__catalog` 与 `mcp__fanqie__app_rank` → 连接器页面 **自定义 MCP 服务器** 看到 `fanqie` 行；Skill 当前运行目录可见（`fanqie-novel-api`）；`skill("fanqie-novel-api")` 成功加载。
- 清理：重 DEX 副本、临时工具、`__pycache__`、测试 TXT 已清；最终项目约 25MB；证据文件保留。

## 6. 证据与脚本索引（研究目录）

`research/audit/` 里可以查看：

- 路由/模型/类：`service_routes.tsv`、`all_routes_full.txt`、`service_method_map.tsv`、`route_to_service_methods.txt`、`model_fields_1.txt`、`model_fields_2.txt`、`class_index.tsv`
- 枚举/算法：`rank_algo_enum.tsv`、`extra_algo_probe.json`、`verify_all_ranks.txt`（65 项验证）、`rank_extra_probe.txt`
- 翻页/分类/搜索/推荐探测：`test_rank_pages.json`、`recommend_api_probe.txt`、`search_pagination_probe.txt`、`front_new_page_715.json`
- H5：`h5/rank-list.html`、`h5/script_0*.js`、`h5/chunk_*.js`
- MCP 全工具：`mcp_tools_probe.txt`
- 复现脚本（`research/`）：`axml.py`, `dex_inspect.py`, `extract_all_dex.py`, `audit_inventory.py`, `audit_services.py`, `service_method_map.py`, `dump_fields.py`, `enum_map.py`, `find_classes.py`, `inspect_class.py`, `dex_code.py`, `disasm_simple.py`；`probe_rank_boundary.py`, `probe_rank_pages_small.py`, `probe_extra_algos.py`, `probe_category_cell_urls.py`, `probe_rank_cat_filter.py`, `probe_front_params.py`, `probe_new_front_tabs.py`, `probe_new_landing.py`, `probe_search_pagination.py`, `probe_recommend_apis.py`, `verify_all_ranks.py`, `fetch_h5_rank.py`, `js_context.py` 等。
- 注意：部分研究脚本顶部硬编码了 fanqie APK/路径；新项目应复制后改参数，不要直接当作通用 CLI 运行。

## 7. 后来者在 DSH 集成上的两个真实坑（细节见 dsh-integration.md）

1. **MCP 在“连接器”不显示**：最初 bundle patch 直接 insert `@deepseek-ai/dsh-mcp-client`，模型能调 `mcp__fanqie__*`，但连接器自定义 MCP 列表只显示 `@deepseek-ai/dsh-mcp-manager/server` 行。改成 `id: mcp-server-fanqie`、`name: '@deepseek-ai/dsh-mcp-manager/server'` 的 server 行后显示出来。用 `plugin_manager set_bundle enabled=false → true` 重载。
2. **Skill 从模型目录消失**：安装副本 `~/.dsh/skills/fanqie-novel-api\SKILL.md` 的 frontmatter 在 12-22 16:53 被改成了 `disable-model-invocation: true`（源文件仍 false），所以模型端技能列表里没了。复制回 `false` 后 DSH watcher 刷新，列表立即重新出现。定期比较源/安装副本。

## 8. 2026-12-24 续作：7.4.9.32 新接口、缓存/速度真相、弹窗闪烁与第二轮优化

目标 APK：`novelapp_43536163a_v1327_74932_74932_8f2b_1797335994.apk`（`com.dragon.read` 7.4.9.32/74932，154,062,607 字节，SHA-256 `9d201cb3315a529069b9b04572567bc9467b3789b7587c1c4458e6b6e6db57a5`），未修改。项目仍在 `fanqie-api/`，Web 端口 8766。

### 8.1 旧结论为什么失准（用户追问“真有好接口为什么之前没用到”）

- 旧 7.4.7.x 审计把“书评/段评”归入需要登录或未接入。新 APK 的 KMP `BookDetailCommentRepository` 已经走 **`POST /novel/commentapi/comment/list/<book_id>/v1/`**（RPC 包装新包 `l0.g`；旧 `e77.n0` 是另一条旧路），匿名可返回具体书评、`extra.score_cnt`（点评人数）、`common_list_info.total`（书评条数）。**旧失败入口的结果被泛化成“评论需要登录”**，且上一轮核对“接口是否最新”只确认了旧模板仍存在。
- 新请求 body：`comment_source=1, server_channel=6, group_id=<book_id>, group_type=1, comment_type=2, sort(smart=1/latest=3), business_param={"book_id":...}, count, cursor, aid=1967, compliance_status=0`。新响应字段另有 `extra.score_text`、`create_time`、`last_publish_time` 等。
- 读主机：旧 `reading.snssdk.com` 本机约 4s 且易 SSL EOF → 新 APK 的 `api5-normal-sinfonlinea.fqnovel.com`；下载链 `official_api.HOST` 仍 `api5-normal-sinfonlinec.fqnovel.com`（设备注册/官方阅读链），不能为“统一”破坏已验证签名下载。
- 教训：换 APK 必做 **路由模板 diff + 调用链（Repository/RPC 包装/DTO）diff + 请求/字段 diff**；旧失败结论必须带版本限定；新路由要有 live 断言。详见 `SKILL.md` §1.2、§11.2。

### 8.2 缓存和速度的真相

- 第一轮后期才在 `web_server.Discovery` 增加通用 TTL 缓存（之前只有分类树/书评等局部缓存）；key 包含全部影响参数，TTL 30–600s，`refresh=1` 绕过，命中深拷贝。之后又加同 key single-flight（4 线程 → loader 只调一次，waiters=3）。
- 冷（`refresh=1`）仍 0.2–2.5s；热命中 keep-alive 本机回环 0.5–1.6ms（`research/bench_web_cache.py`，2026-12-24 17:14 左右）：推荐榜冷 1.084s/热 0.6ms、详情 0.231s/0.6ms、书评 0.360s/0.5ms、搜索 1.472s/0.6ms、首页推荐 2.090s/1.4ms。第一轮曾报 3–6ms（另一时段、每次新建连接）；新建 TCP 回环偶发约 14ms 连接开销，与缓存无关。**缓存只在当前 Web 进程内存，不跨进程/不落盘，CLI/MCP 不共享。**
- 第二轮落实：`GET /api/book/overview` 聚合 detail+comments+shelf_entry（服务端 2 线程并行，部分失败写 `*_error`，Web 首开单请求）；版本化静态资源 gzip+ETag+304+一年 `immutable`；JSON ≥1KB gzip；`/api/health` v2.1 带 cache 统计。冷弹窗路径 0.573s→0.392s；热路径 1.0ms→1.6ms（同量级，收益是少一次请求和一次 DOM 重建）。
- 证据/脚本：`research/bench_web_cache.py`、`research/audit/new_apk/web_cache_bench_round2.json`、`web_smoke_run_round2.txt`。

### 8.3 弹窗闪烁：全量 innerHTML + CSS 入场动画重播

- 现象/复现：给 `#modal-root` 挂 MutationObserver + `animationstart` 回调，点第一张书卡。修复前 650ms 内 `modal-in` 启动 3 次，`.modal-card` 被整体替换；`.modal-card { animation: modal-in .2s ease both; }` 每次重建从 opacity 0→1 重播 → 闪。
- 触发链：`openBookModal→renderModal()`、`loadModalDetail` 开始/结束、`loadModalComments` 开始/结束 都 `modalRoot.innerHTML = ...`（还带 detail/comments/排序/加载更多/书架操作）。
- 修复：`modalShellHtml()` 只在打开时挂载一次；`updateModalRegions()` 只 patch 变化区（stats/times/extra/shelf/reviews），标题/作者/简介用 textContent；`#modal-cover` 的 `<img>` 只在封面 URL 变时重建；`modalMountedSeq` 防旧回调写错书。之后探针 `modal-in` 仅 1 次、同一 `.modal-card` 节点，切“最新书评”/加载更多后仍 1 次（10→20 条）。
- 泛化：异步回调里重建带入场动画的容器 = 动画重播。回归用动画计数 + 节点 identity；`web_smoke.py` 同时断言前端含 `modalShellHtml/updateModalRegions//api/book/overview`。

### 8.4 本轮验证计数（2026-12-24）

离线 14（`test_offline.py`，含 single-flight 并发断言）、真联网 29（`live_smoke.py`，新主机）、Web 62（`web_smoke.py`，含 gzip/ETag/304/immutable/overview）、MCP 6（`test_mcp.py`，12 工具）→ **111 项通过**。改 Web 后重启 8766 并以 `?v=20261224studio5` 真浏览器复验；证据日志在 `research/audit/new_apk/*_run_round2.txt`。文档：`docs/SHELF_AND_PERFORMANCE_AUDIT.md` 第 7 节、`docs/APK_74932_REVERSE_AUDIT.md`、README/API_REFERENCE。经验已写入工作区 `AGENTS.md` 文末与 `apk-to-product` skill（§1.2/§8.2/§9/§11.2）。

## 9. 2026-12-25 · 为什么测试全过还会反复返工

| 轮次 | 暴露的问题 | 该增加的验证 |
|---|---|---|
| P0 1.0.1–1.0.4 | 原子替换、历史错误记录、特殊目录名先后暴露问题 | 在提交前后注入失败，检查旧文件、即时响应、保存记录、重新打开的记录。合法书名中的斜线必须保留 |
| P1/P2 1.2.0 | 联想显式单页被拒，书评上限碰到回环，精简导出恢复了隐藏字段 | 默认值与显式值对照，最后一页计算优先级，导出从返回给用户的行创建快照 |
| 1.2.1 | 324 项通过仍漏掉礼物榜。快照检查把页号当偏移 | 按分页机制补正常单页、非零起点、尾页、连续两页和直接续查，验证双格式且不重查 |
| 1.2.2 | 327 项通过，宿主启动受阻，个人指南落后于程序 | 分辨自测和签收，关联进程实际版本与安装文件，优先补宿主，避免重复旧套件 |

联想实网全等断言曾在不同位置中止，随后四次同参数对照返回相同，无法据此定位最初原因。记录首次失败，实网另核对请求参数、次数、类型和禁止副作用，保留确定性夹具的精确内容断言。

旧阶段测试数字、诊断和接口条件不能作为后续项目的默认要求。见 [行为分支示例](acceptance-examples.md)。
