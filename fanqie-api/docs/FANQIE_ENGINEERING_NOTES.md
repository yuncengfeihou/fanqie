# 番茄小说 fanqie-api · 追加教训（2026-12-24）

> 历史实测。保留原参数、数值和脚本位置用于复现，历史数字不代表当前版本。文中路径相对产品根。

> 触发：用户追问“真有好接口为什么之前没用到”“缓存和速度真这么好？”并报“打开作品时会闪烁”，要求把逆向/返工中发现的更好接口与优化经验沉淀下来。项目根是 `fanqie-api/`；本地 Web 用 **8766**（8765 被红果漫剧占用，不要动）。原 APK 未修改：`com.dragon.read` 7.4.9.32/74932，154,062,607 字节，SHA-256 `9d201cb3315a529069b9b04572567bc9467b3789b7587c1c4458e6b6e6db57a5`。

## 0. 一句话总结

上一轮“接口都核对过”只核对了**旧路径仍存在**，没有对**新 APK 的调用链做 diff**；旧失败结论（“书评需要登录”）被外推到了新版本。缓存/速度的真实来源是「新主机 + Web 进程内 TTL 缓存」，不是“接口本身变快”。第二轮落实了聚合接口、single-flight、gzip/ETag，修掉了弹窗闪烁。

## 1. 换 APK 版本必须做“三向 diff”，不能只重测旧接口

- **路由模板 diff**：新旧 APK 的服务定义/字符串路由做集合 diff（新增/消失/更名逐条列出来源类、方法、页面）。
- **调用链 diff**：从新版本页面/ViewModel/KMP Repository 出发追到真实 RPC。番茄实例：新 APK 的 `BookDetailCommentRepository` → RPC 包装 `l0.g` → `POST /novel/commentapi/comment/list/<book_id>/v1/`，**匿名可返回书评正文、`extra.score_cnt`（点评人数）、`common_list_info.total`（书评条数）**；旧版本的 `e77.n0` 入口曾失败，之前据此把“评论”整体标成需要登录。只搜旧常量/只测旧入口会得出“没有新接口”的假象。
- **请求模型 + 响应字段 diff**：新路由 body（`comment_source=1`、`server_channel=6`、`group_id`、`group_type=1`、`comment_type=2`、`sort`、`business_param`、`count`、`cursor`、`aid=1967`）与新增响应字段（`common_list_info.total`、`extra.score_cnt`/`score_text`、`create_time`/`last_publish_time`/`update_time`）。用最小实测矩阵确认，不凭字段名猜。
- **旧结论必须带版本限定**：“X 需登录/没有数据”只能写成“在版本 A 的路径 P、参数 S 下匿名未取得”；新版本必须重验。失败可能来自换了包/入口、请求模型缺字段、旧 host 不响应，而不是能力不存在。
- **用户要的新字段要反查新 DTO**：问“点评人数/书评/创建时间”就从字符串与模型名找 `score_cnt`、`comment/list`、`create_time` 等，再追调用链；别只在旧 API 里找同名字段。

## 2. 主机/网关也是版本差异的一部分

- 阅读/榜单/详情/搜索/书评使用新 APK 的 `api5-normal-sinfonlinea.fqnovel.com`（`fanqie_api.APP_HOST`）；旧 `reading.snssdk.com` 本机约 4 秒且易 SSL EOF。
- 下载链（设备注册/官方阅读链）继续用 `api5-normal-sinfonlinec.fqnovel.com`（`official_api.HOST`）；**不同链条可以不同 host**，别为“统一”破坏已验证的签名/下载链路。
- 切换前做同接口、同参数、近时间的 A/B（结果落盘并在报告标注日期/环境/单次样本）；“新 APK 里有这个字符串”是线索，不是性能结论。实测 a/c 都能用，a 在详情/书评上更快才切。

## 3. 缓存与速度：说清“冷/热”，别把命中报成接口变快

- 第一轮之后才把通用 TTL 缓存加进 `web_server.Discovery`（之前只有分类树/书评等局部缓存）。key 包含全部影响响应的参数（rank/分组/offset/limit/pageIndex/category/session/reqType、book_id/includeComments、search 的 offset/searchId/passback、推荐 source 等）；TTL 30–600 秒；`refresh=1` 绕过；命中深拷贝防共享状态被改。
- **数字**（2026-12-24 本机回环；冷=refresh=1 强制回源，热=同进程 TTL 命中；`research/bench_web_cache.py`，复用 HTTP/1.1 keep-alive）：App 推荐榜 1.084s→0.6ms、详情 0.231s→0.6ms、书评 0.360s→0.5ms、搜索 1.472s→0.6ms、首页推荐 2.090s→1.4ms、弹窗聚合 0.393s→1.6ms。第一轮曾报 3–6ms（另一时段、每次新建连接）；新建 TCP 回环偶发约 14ms 连接开销，与缓存无关。**冷请求仍是 0.2–2.5 秒走上游；缓存只在当前 Web 进程内，CLI/MCP 不共享，不落盘。**
- 并发防击穿：`Discovery.cached` 同 key 的并发未命中只放行一个 loader（single-flight），其余等待并复用；`refresh=1` 直连上游、不加入旧的在途请求。`tests/test_offline.py` 用 4 线程断言 loader 只被调 1 次、waiters=3。`/api/health` 的 `cache` 暴露 `hits/misses/waiters/errors/refresh/entries/inflight`。
- 复现：`python -X utf8 research/bench_web_cache.py`，结果写 `research/audit/new_apk/web_cache_bench_round2.json`。报告必须冷/热分列，并说明是否复用连接。

## 4. 打开作品闪烁：根因是“全量重建 + CSS 入场动画重播”

- **复现**：给 `#modal-root` 挂 MutationObserver + `animationstart` 捕获，点击第一张书卡。修复前 650ms 内 `modal-in` 动画启动 **3 次**（open→detail loading→detail done→comments done 各调用 `renderModal()`），每次都 `modalRoot.innerHTML = ...` 新建 `.modal-card`；而 `.modal-card { animation: modal-in .2s ease both; }` 因此反复从 opacity 0 入场 → 闪。
- **修法**（`web/app.js`）：`modalShellHtml()` 只在打开时挂载一次外壳（含 `#modal-cover`、`#modal-reviews` 等 slot）；`updateModalRegions()` 只 innerHTML 更新变化区域（stats/times/extra/shelf/reviews），标题/作者/简介用 textContent；封面 `<img>` 只有 URL 变了才重建；`modalMountedSeq` 防旧回调写到新书。下载输入框与滚动位置随同一卡片自然保留。
- **修复后同一探针**：`modal-in` 仅 1 次；`.modal-card` 引用前后同一节点；切到最新书评、加载更多后 `animCount` 仍 1、评论 10→20 条。手动浏览器验证：详情/点评人数/书评条数/章节数/10 条书评加载正常。探针记录：`fanqie-api/research/audit/new_apk/modal_flicker_probe_round2.json`。
- **泛化规则**：异步回调里对含 CSS 入场动画的容器做全量 `innerHTML` 重建，一定会重播动画。先查 `animation` 名，用 `animationstart`/MutationObserver 计时复现；改成“壳一次挂载 + slot 增量 patch”。回归要断言动画次数=1 与节点 identity 不变。

## 5. 第二轮落实的优化清单（上一轮只写在报告里的“还有空间”）

- `GET /api/book/overview?bookId=...&sort=smart&count=10&cursor=0[&refresh=1]`：一次请求返回 `detail + comments + shelf_entry`；服务端 `ThreadPoolExecutor(2)` 并行取详情/书评；单边失败只在 `detail_error/comments_error` 返回，部分成功仍然 200；都失败才 502。Web 弹窗首开只走这一个请求。冷路径旧（先 `/api/book` 再 `/api/book/comments`）0.573s → 新 0.392s；热路径 1.0ms vs 1.6ms（同量级，收益是少一次请求与一次 DOM 重建）。
- 静态资源：版本化 `/static/...?v=...` 有 `ETag`（gzip 变体另算）、`If-None-Match`→304、gzip（app.js 128,760→30,166 字节，−76.6%）、`Cache-Control: public, max-age=31536000, immutable`；HTML 入口/未版本化资源 `no-cache`；`/api/*` JSON ≥1KB 按 `Accept-Encoding` gzip（`/api/meta` 7,506→1,467 字节，−80.5%）。`/api/health` version 2.1 带缓存统计。
- 每次发布要同时 bump `web/index.html` 里三处 `?v=...` 资源版本（当前 `20261224studio5`）。
- 原则：先选对主机/接口，再 TTL 缓存与 single-flight，再减少请求（聚合），再传输压缩与前端增量渲染；“还有优化空间”必须落到代码+复测，不能只写报告。

## 6. 验证与同步（本轮实测）

- `python -X utf8 tests/test_offline.py` → 14 项通过（含 single-flight 并发测试，14 是 testcase 数，扩展断言后仍是 14）。
- `python -X utf8 tests/live_smoke.py` → 29 项通过（新主机）。
- `python -X utf8 tests/web_smoke.py` → **62 项通过**（新增 overview、gzip/ETag/304/immutable、前端聚合标记等；临时端口/目录）。
- `python -X utf8 tests/test_mcp.py` → 6 项通过（12 工具）。
- 合计 **111 项**；证据日志：`research/audit/new_apk/web_smoke_run_round2.txt`、`live_smoke_run_round2.txt`、`mcp_test_run_round2.txt`、`web_cache_bench_round2.json`。
- 改 Web 后重启 8766，用新 `?v=studio5` 真浏览器复验；复杂度高的回归（闪烁）至少用浏览器探针或动画计数证明，不要只 `node --check`。
- 每轮同步：代码、测试、README、API_REFERENCE、AUDIT_REPORT、docs 专项审计（`docs/SHELF_AND_PERFORMANCE_AUDIT.md` 第 7 节）；本次只改 Web/文档，未改 CLI/MCP/Skill 核心，故 `skill/` 与 `dsh-bundle/` 无需复制核心。若改了核心模块必须重新同步安装副本并验证。
- 本轮经验同时写入 `apk-to-product` skill（`SKILL.md` §1.2、§8.2、§11.2，`references/fanqie-case-study.md` 第 8 节，`references/delivery-checklist.md`），以后逆向其他 App 换版本时照此执行。
