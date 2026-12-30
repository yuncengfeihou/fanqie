# 书架、性能优化与“小黑屋”机制审计（2026-12-24）

本轮延续 7.4.9.32 新 APK 的静态/匿名分析：排查“小黑屋/下架书籍”与书架机制，优化请求路径和 Web 加载速度，重做 Web UI 并加入本地持久化书架。仅使用匿名公开接口与本地文件；没有登录、没有绕过任何账号/付费/风控/内容审核，也没有修改原 APK。

## 1. 结论速览

- **“小黑屋”书籍不能靠匿名接口获取**：新 APK 中“小黑屋”字样只出现在任务/激励的“关小黑屋中”文案，与小说下架无关；书籍下架相关实现叫“已下架/全面下架/BookStatus.OFFLINE/off-shelf”。未发现匿名的“小黑屋书库”或“下架书全文”接口。
- **用户书架接口是登录态接口**：新 APK 有 `/reading/bookapi/bookshelf/list/v1/`、`/info/v1/`、`/del/info/v1/`（最近删除）等路由与 `BookShelfInfoUpdate` 模型，但受账号登录态控制；匿名请求只会得到空/默认骨架，不会返回任何人的书架内容，更不能借别人的书架绕过下架。需要登录的个人书架动态行为没有验证，也不应绕过。
- **App 对已下载/已加书架的下架书有本地状态处理，但不是“抓取小黑屋”**：字符串显示下载列表会用“已下架 · 已下载%d章 · %s”标识；同时存在“下架内容不支持加入书架/收藏”“章节内容处于下架状态，删除本地缓存”等清理逻辑。**不能据此宣称下架书都能通过 API 重新获取或离线副本一定可读**；已保存快照/已下载文件是否可读取决于平台校验，只有登录态真机实测才能确认具体行为，本轮未做该验证。
- **正确的防线是提前保存在本地**：新增的书架会在“加入书架”时保存元数据快照，并可后台离线保存整本 TXT；即使详情接口后续报错/书下架，本地仍可查看已保存的详情快照与已下载文件。它不获取此前从未保存过的下架内容。
- **接口与速度**：核心阅读接口全部仍在新 APK 模板中存在，书评已是新 KMP 路由；阅读 API 网关切换到新 APK 使用的 `api5-normal-sinfonlinea.fqnovel.com`（下载链保持已验证的主机不变）。新增 TTL 响应缓存后，同一榜单/搜索/详情/推荐的**重复请求命中**为毫秒级（第一轮观测约 3–6ms；第二轮 keep-alive 复测 0.5–1.6ms），**冷请求仍 0.2–2.5 秒走上游**；第二轮又补了聚合接口、single-flight、gzip/ETag 与弹窗增量渲染（见第 7 节）。

## 2. “小黑屋”与下架书籍逆向证据

静态扫描（纯标准库脚本 `research/audit_new_strings.py`、`research/find_new_classes.py`、`research/find_new_method_refs.py`、`research/disasm_simple.py`；新 APK 解包的临时 DEX 已清理，可用 `research/extract_new_dex.py` 重建）输出位于 `research/audit/new_apk/`：

| 证据文件 | 发现 |
|---|---|
| `shelf_blackhouse_strings.tsv` | “小黑屋”仅 5 条：`[挑战任务]关小黑屋`、`关小黑屋中: %s.`、`小额打款增发任务关小黑屋中`、`小黑屋中`（激励/任务逻辑）；没有书籍域“小黑屋”接口或类 |
| `shelf_blackhouse_strings.tsv` | 下架/书架相关：`下架内容不支持加入书架`、`下架内容不支持加入收藏`、`书籍已下架，移除epub记录`、`已下架 · 已下载%d章 · %s`、`最近阅读书籍全面下架`、`书籍全面下架，跳过末章独立书末插入`、`章节内容处于下架状态，删除本地缓存，bookId:`、`登录后可加书架`、`登录后可查看收藏书单`、`isInBookshelf -> 用户未登录`、`同账号其他设备将同步删除，书籍删除后，可在书架-更多-最近删除中找回` |
| `bookstatus_clinit.txt` / `bookstatus_details.txt` | `com.dragon.read.origin.rpc.model.BookStatus`：`NONE=0, ONLINE=1, AUDIT=2, OFFLINE=3, FAILED=4`（`<clinit>` 字节码还原）；离线/下载代码用 `book.getBookStatus` 判断并输出“已下架”标签 |
| `methods_blackhouse_shelf.txt` | `HistoryViewModel.c3`/`HistoryFilterKmpPage.c` 含“下架内容不支持加入书架/收藏”；`DownloadedFragmentRootCpnVM.s` 含 `[已下架] book.getBookStatus:`；`ReaderBookEnd`/`BookEnd` 相关含“书籍全面下架”分支 |
| `download_item_helper_h.txt` | `com.dragon.read.component.download.impl.h.a` 构造下载列表文案：`已下架 · 已下载%d章 · %s`、`已完结共%s章 · 全本已下载 · %s` 等；说明下载记录仍可标记已下载章节数，而非服务端返回已下架全文 |
| `bookshelf_rpc_f1.txt`、`shelf_related_routes_full.tsv`、`shelf_classes.tsv` | 新 APK 的书架/收藏/历史相关路由与服务类（`NsBookshelfApi`、`BookshelfPageViewModel`、`BookshelfKmpBannerManager`、`BookshelfLoginGuide` 等） |
| `del_bookshelf_model.txt` | `/reading/bookapi/bookshelf/del/info/v1/` 对应 `GetUserDelBookshelfData.delBookshelfList`（`del_bookshelf_list`）；静态 UI 文案表明“最近删除”是用户主动移出书架后的找回列表，不等于“小黑屋” |
| `bookshelf_models_details.txt`、`local_db_book_entity.txt`、`saasbook_model.txt` | 本地 Room `Book` 实体、SaaS 阅读模型与 `BookShelfInfoUpdate` 均有状态/时间等字段；本地持久化是 App 能继续展示已保存条目的原因之一 |

匿名实测（`research/audit/new_apk/raw/bookshelf_anon_probe.json`）：

- `GET /reading/bookapi/bookshelf/list/v1/` → `code=0, SUCCESS`，`data={is_all:true, server_time, limit:10000, fold_except_recent_n_days:3}`，**没有 `bookShelfInfoAll` 列表**（无账号会话，仅默认空骨架）。
- `GET /reading/bookapi/bookshelf/info/v1/` → `data={book_list:null, book_list_info:null, book_shelf_info:[]}`。
- `GET /reading/bookapi/bookshelf/del/info/v1/` → `data={del_bookshelf_list:null}`。
- `GET /reading/bookapi/bookshelf/check/v1/`（缺 `book_id`）→ `code=100103, message=book_id 无效`。
- 未对 `add/delete/update` 等写接口发起匿名调用；未尝试构造他人会话或绕过登录。

**边界结论**：

1. 匿名 API 无法列举或读取“小黑屋/下架书库”；未发现这种接口。
2. 登录用户自己的书架可能保留已加入条目的状态/记录，App 也有“已下架”标记与离线下载列表；但需要登录态 Cookie/账号，本项目不接入，且具体哪些下架书仍可阅读、是否触发本地缓存删除**未验证**。
3. 不应把本地 `del_bookshelf_list`（最近删除）误当“小黑屋”；它是用户主动移除/同步删除的找回入口（静态文案证据）。
4. 本轮提供的本地书架只做合法的个人保存：保存已匿名获取的元数据/正文；上游失效后回退本地快照。对从未获取过的下架内容不会凭空生成。

## 3. 接口“最新原生/最优”与性能审计

### 3.1 新 APK 路线核对

在新 APK 全部 DEX 字符串里查到以下模板（`routes_all.tsv`、`legacy_route_audit.txt`；版本占位符 `v:version/` 对应客户端 `v1/`）：

- 榜单：`/reading/bookapi/bookmall/cell/change/v:version/`（含礼物榜 `/reading/ugc/praise/rank/v:version/`）
- 详情：`/reading/bookapi/detail/v:version/`
- 搜索：`/reading/bookapi/search/tab/v:version/`、`/reading/bookapi/search/suggest/v:version/`
- 书城：`/reading/bookapi/bookmall/homepage/v:version/`、`/reading/bookapi/bookmall/tab/v:version/`、`/reading/bookapi/plan/v:version/`
- 分类：`/reading/bookapi/new_category/front/v:version/`、`/reading/bookapi/new_category/landing/v:version/`
- 推荐：`/reading/reader/recommend/book/`
- 书评：KMP `BookDetailCommentRepository` → `l0.g` → `POST /novel/commentapi/comment/list/:group_id/v1/`（新原生匿名路由；旧 `e77.n0` 路径仍保留但未采用）
- 主机：新 APK 字符串使用 `api5-normal-sinfonlinea.fqnovel.com`（阅读/书城/激励等），本轮实测 `a` 与 `c` 的详情、榜单、书评均可用；详情 c 0.500s vs a 0.451s、书评 c 0.600s vs a 0.344s、榜单 c 1.470s vs a 1.343s（单次样本，仅说明方向）。`fanqie_api.APP_HOST` 改为 `api5-normal-sinfonlinea.fqnovel.com`；`official_api.HOST` 保持 `api5-normal-sinfonlinec.fqnovel.com` 专供设备注册/阅读链下载，避免破坏已验证签名链路。

结论：**核心路径没有停留在旧 7.4.7 写法**；书评使用新 KMP 路由，详情/榜单/搜索/推荐/分类仍在 7.4.9.32 中下发。没有证据支持存在更快但未公开的“内部最优”接口；未接入的登录态/内部实验接口未探测绕过。

### 3.2 缓存与实测速度（2026-12-24 12:25 左右，回环本机）

`web_server.Discovery` 增加通用 TTL 缓存（网络调用不持锁，命中返回深拷贝，`refresh=1` 强制绕过）：

| 数据 | TTL | 说明 |
|---|---:|---|
| App 榜单（按 rank/分组/offset/limit/pageIndex/category/session/reqType） | 45s | 重复切回同一榜单秒开 |
| Web 榜单（性别/类型/分类/offset/limit/版本） | 45s | 分类树已有 600s 缓存 |
| App/Web 分类落地页书目 | 45s | key 覆盖排序/筛选/分页/新版参数 |
| 书籍详情（book_id/includeComments） | 45s | 书架本地详情用本地快照，不影响缓存 |
| 搜索 | 30s | suggest 120s；key 含 offset/searchId/passback |
| 推荐（home/plan/tab/book） | 45–60s | 首页模块最重，缓存收益最大 |
| 书评页（原功能） | 60s | 已存在，保持 |
| App 分类前端 | 300–600s | 旧/新版前端结构 |

实测（`/api/...` 同一客户端顺序请求）：

| 请求 | 首次/冷缓存 | 二次/热缓存 | 说明 |
|---|---:|---:|---|
| `/api/ranks/app?rank=app_recommend&limit=20` | 1.544s | 0.004s | 之前重复约 1.38–1.47s |
| `/api/book?bookId=7297316760233970688` | 0.288s | 0.005s | 之前重复约 0.27–0.34s |
| `/api/search?q=斗破&tabType=3&limit=10` | 1.533s | 0.003s | 之前重复约 1.45–1.51s |
| `/api/recommend?source=home` | 2.424s | 0.006s | 之前约 2.50s，首页模块多 |
| `/api/book/comments?...smart` | 0.430s | 0.013s | 缓存已有 |
| `/api/categories?source=web...` | 0.335s | 0.003s | 分类树已有 |
| 显式刷新绕过缓存 `/api/book?...refresh=1` | 0.372s | — | 前端“刷新/重试”带 refresh=1 |
| 显式刷新绕过缓存 `/api/ranks/app?rank=app_peak&...refresh=1` | 0.526s | — | 同样绕过缓存拿新数据 |

说明：冷请求仍受上游网关耗时影响（榜单/推荐 1.5–2.5s），缓存主要消除切换页面、重复搜索、重开详情、重复查看书评的等待。`tests/web_smoke.py` 新日志 `research/audit/new_apk/web_smoke_run_optimized.txt`；`tests/live_smoke.py` 新日志 `live_smoke_run_optimized.txt`（切换主机后全部通过）。

第一轮未做的优化（**第二轮已完成，见第 7 节**）：弹窗合并聚合接口少一次回环；静态资源 ETag/gzip；`refresh=1` 已有；参数签名不可改成非官方“内部接口”。

## 4. Web UI 重做

- 新增 `web/theme.css`（在 `style.css` 后加载）：Obsidian 深色编辑工作室风格、暖橙强调色、背景光斑与细网格、玻璃面板、圆角/留白/层次统一的排版。
- 侧栏加入“我的书架”与数量徽标；下载徽标空时隐藏；榜单选择器改为可折叠 `<details>` 摘要（当前榜名+65 项；“展开选择/收起”），打开页面首屏直接看到书目。
- 书本卡片增加收藏书签按钮（实心=已在书架），封面/标题/元数据层级重排；按钮、筛选 chips、输入框、分页、下载任务、提示、空状态、弹窗、书评、表单、Toast 全部适配深色主题与移动端响应式。
- 详情弹窗新增本地书架操作条：加入/移出书架、下载离线 TXT、离线保存/重试、保存进度、更新快照、本地来源标识；保留原有时间、统计、书评排序/翻页/下载表单。
- 浏览器真实验证（内置 Chrome 1440×900）：`docs/web-ui-redesign-rank.png`（折叠榜单+卡片）、`docs/web-ui-bookshelf.png`（两本示例，其中《最后一篇日记》离线全文已保存 8 章/45.2KB）、`docs/web-ui-shelf-detail.png`（本地快照详情弹窗）。示例书已从正式书架移出并清理测试 TXT；截图是验证时状态。

## 5. 本地持久化书架

- 模块：`bookshelf_store.py`（标准库；`BookshelfStore`）
  - `bookshelf/shelf.json`：原子写入索引（tmp+fsync+os.replace）；目录/元数据损坏时备份 `.corrupt-<ts>` 后继续，不崩溃。
  - `bookshelf/snapshots/<book_id>.json`：加入/更新时的完整元数据快照（归一化 `book` + `raw` 原始详情）。
  - 离线全文：通过后台 `DownloadManager` 下载为 `downloads/<标题>__<book_id>.txt`；回调写入 `offline.status=ready/error/chapters/bytes/saved_at/_path`。
  - 删除书架条目只清理索引与元数据快照，**保留已下载 TXT**（个人备份）；`offline_path` 仅允许在 `downloads/` 或书架根目录内，拒绝路径越界。
  - 上游失效时：`GET /api/bookshelf/<id>?refresh=1` 尝试刷新；若上游报错则返回本地快照并标记 `stale/refresh_error`，不覆盖已有内容。`POST /api/bookshelf` 上游失效且已有快照则保留；只有首页已含元数据时可回退保存页面元数据，不编造正文。
- Web API：
  - `GET /api/bookshelf[?q=...]` 本地列表
  - `GET /api/bookshelf/<id>[?refresh=1]` 本地详情/刷新
  - `POST /api/bookshelf` `{book_id, book?}` 加入并保存快照
  - `DELETE /api/bookshelf/<id>` 移出书架
  - `POST /api/bookshelf/<id>/offline` `{force?}` 后台离线保存全文（`202`，返回任务；重复请求复用 ready 文件；`409` 进行中）
  - `GET /api/bookshelf/<id>/file` 取回离线 TXT（attachment）
- CLI：`python fanqie_cli.py shelf list [--query] [--json] [--shelf-dir]`、`shelf add|get|remove BOOK_ID ...`（与 Web 共用 BookshelfStore 格式；`FANQIE_BOOKSHELF_DIR` 可覆盖目录）。
- MCP：新增工具 **`local_bookshelf`**（`action=list/add/get/remove/save_offline`，可选 `book_id/query/output_dir/overwrite`），现共 **12 个工具**；只操作本机个人书架，不访问他人账号/登录态。`local_bookshelf` 已标注非只读、可能有本地写入/删除，默认目录 `bookshelf/`，`FANQIE_BOOKSHELF_DIR` 可隔离。
- 数据位置：默认 Web/CLI/MCP 均在项目根的 `bookshelf/`（已在 `.gitignore`）；`web_server.py --bookshelf DIR` / CLI `--shelf-dir` / 环境变量可改。

## 6. 验证汇总

- 离线单元：`python -X utf8 tests/test_offline.py` → **14 项通过**（新增快照持久化/失效回退/路径越界拒绝/离线回调/元数据回退/缓存刷新等）。
- 真联网：`tests/live_smoke.py` → **29 项通过**（切 `sinfonlinea` 后复测）。
- Web 端到端：`tests/web_smoke.py` → **52 项通过**（临时端口/目录；含新版 UI 静态标记、书架 add/list/search/get、8 章离线全文保存→取回、重复复用、刷新快照、remove、404/400、原有下载与全部旧接口）。
- MCP：`tests/test_mcp.py` → **6 项通过**（12 工具 + 隔离临时书架 add/get/list/remove/错误）。
- 合计 **101 项测试通过**（第一轮）；MCP 安装 bundle 现指向本项目，连接器已由用户打开；当前会话若仍看到旧工具列表，新开会话/重连 MCP 即可加载 12 工具版本。
- 浏览器截图见 `docs/web-ui-redesign-rank.png`、`docs/web-ui-bookshelf.png`、`docs/web-ui-shelf-detail.png`。
- 原 APK 哈希保持不变：`9d201cb3315a529069b9b04572567bc9467b3789b7587c1c4458e6b6e6db57a5`（154,062,607 字节）。

## 7. 第二轮优化（2026-12-24 17:00–17:40）：弹窗闪烁、聚合接口、single-flight、静态缓存

> 触发：用户追问“真有好接口为什么之前没用到”“缓存和速度真这么好？”并报告“打开作品时会闪烁”，同时要求继续落实上一轮列出的进一步优化项。

### 7.1 打开作品闪烁：根因、复现与修复

- **复现**：打开前给 `#modal-root` 挂 `MutationObserver` 与 `animationstart` 捕获，点击《请活到天明时分》。650 ms 内 `modal-in` 动画启动 **3 次**（t=16014、16463、16667），同时出现 `spin` 的 spinner 动画；`.modal-card` 节点被整体替换。探针原始记录：`research/audit/new_apk/modal_flicker_probe_round2.json`（修复前后 `modal-in` 次数 3→1、节点 identity、排序/加载更多/书架操作复测）。
- **根因**：`openBookModal → renderModal()`、`loadModalDetail` 开始与结束、`loadModalComments` 开始与结束都执行 `modalRoot.innerHTML = ...`，每次都新建 `.modal-card`；而 `web/style.css` 的 `.modal-card { animation: modal-in 0.2s ease both; }`（opacity 0→1 + translateY）随之重播。排序切换、加载更多、书架操作同样重建整个卡片。
- **修复**（`web/app.js`）：`modalShellHtml()` **只在打开时挂载一次**；`updateModalRegions()` 只更新发生变化的区域（`#modal-stats`、`#modal-times`、`#modal-extra`、`#modal-shelf`、`#modal-reviews` 等），标题/作者/简介用 `textContent`；`#modal-cover` 的 `<img>` 只在封面 URL 改变时重建，首次挂载后稳定不换；下载输入框与滚动位置随卡片自然保留。`modalMountedSeq` 记录当前打开的序号，旧回调不会写进新弹窗。
- **修复后同一探针**：`modal-in` **仅 1 次**；`window.__card === document.querySelector('.modal-card')` 为 `true`（同一 DOM 节点）；切到“最新书评”、加载更多后 `animCount` 仍为 1、评论 10→20 条、排序与统计正常；打开后 3.5 秒详情/点评人数/书评条数/章节数/10 条书评全部就绪。
- **回归门禁**：`tests/web_smoke.py` 断言前端包含 `modalShellHtml`、`updateModalRegions`、`/api/book/overview`；真实浏览器复验见上（该探针为本轮手工执行，未新增浏览器自动化依赖）。
- 教训：**异步回调里的全量 `innerHTML` 重建 + CSS 入场动画 = 闪烁**；应优先把“壳”和“变化区域”拆开，让 DOM 节点与图片保持稳定。

### 7.2 聚合接口、single-flight、静态缓存

- **`GET /api/book/overview`**：一次请求返回 `detail + comments + shelf_entry`；服务端用 `ThreadPoolExecutor(max_workers=2)` 并行取详情与书评（两者仍走各自 TTL 缓存）；某一部分失败只写入对应 `detail_error/comments_error`，两部分都失败才 502。Web 弹窗首开只用这一个请求。
- **single-flight**：`Discovery.cached` 对同 key 并发未命中只放行一个 loader，其余等待并复用结果；命中返回深拷贝；`refresh=1` 始终直连上游且不加入旧的在途请求。`tests/test_offline.py` 用 4 个并发线程验证 loader 只被调用 1 次、3 个等待者（`waiters=3`、`inflight=0`）。
- **静态资源**：版本化 `/static/...?v=...` 响应 `ETag`（含 gzip 变体）并支持 `If-None-Match → 304` 与 gzip（`app.js` 128,760 → 30,166 字节，约 −76.6%）；带 `v` 的 `Cache-Control: public, max-age=31536000, immutable`，HTML 入口与未版本化资源为 `no-cache`。`/api/*` JSON ≥1KB 时按 `Accept-Encoding: gzip` 压缩（`/api/meta` 7,506 → 1,467 字节，约 −80.5%）。`/api/health` 升为 version `2.1` 并带 `cache` 统计。
- **复测**（`python -X utf8 research/bench_web_cache.py`，2026-12-24 17:14 左右（JSON `observed_at` 17:13:52），本机回环，复用一条 HTTP/1.1 keep-alive 连接，与浏览器一致；读数为同一次脚本的观测，不是 SLA）：

| 请求 | 冷（`refresh=1` 绕过缓存） | 热（TTL 命中）中位数 |
|---|---:|---:|
| App 推荐榜（20 本） | 1.084s | 0.6ms |
| 书籍详情 | 0.231s | 0.6ms |
| 书评 smart | 0.360s | 0.5ms |
| 搜索“斗破” | 1.472s | 0.6ms |
| 书城首页推荐 | 2.090s | 1.4ms |
| 弹窗聚合 overview | 0.393s | 1.6ms |

- **弹窗两条路径对比**（同一脚本）：冷路径旧（`/api/book` 后串行 `/api/book/comments`）0.573s → 新（overview 服务端并行）0.392s；热路径旧 1.0ms、新 1.6ms（都在毫秒级，主要收益是少一次 HTTP 请求、首开冷路径更快与前端只 patch 一次，不是热耗时更短）。
- 第一轮的 3–6ms 是另一时段、每次新建连接的取样；本轮 keep-alive 复测为 0.5–1.6ms，且每次新建 TCP 连接时 Windows 回环会偶尔出现约 14ms 的连接开销，与缓存本身无关。**结论不变：这是同一服务进程内的内存命中，冷请求仍要 0.2–2.5 秒走上游，缓存不跨进程、不落盘。**
- 证据文件：`research/audit/new_apk/web_cache_bench_round2.json`、`research/audit/new_apk/web_smoke_run_round2.txt`；脚本 `research/bench_web_cache.py`。

### 7.3 为什么第一轮会漏、这一轮补上了什么

- **老结论只对老调用链成立**：旧 APK 的旧评论入口需要登录/参数不匹配，被写成“评论需登录”；新 APK 的 KMP `BookDetailCommentRepository` 换了 RPC 包装与路由（`l0.g` → `POST /novel/commentapi/comment/list/<book_id>/v1/`），匿名就返回数据。只验证旧路径“还能用”不会发现新路径。
- **主机不是无关常量**：旧主机 `reading.snssdk.com` 慢且易 SSL EOF；新 APK 使用的 `api5-normal-sinfonlinea` 是读接口更快的入口，下载链则继续用 `sinfonlinec`。要做同参数、近时间的 A/B，而不是沿用旧常量。
- **缓存不复杂但之前没统一做**：第一轮之前只有分类树/书评页的局部缓存；榜单、详情、搜索、推荐每次都回源。第二轮再补聚合、single-flight、gzip/ETag 与前端增量渲染。上述经验已沉淀到工作区 `AGENTS.md` 与 `apk-to-product` skill。
- **第二轮验证**：离线 14、Web 62、真实联网 29、MCP 6，合计 **111 项通过**；APK 未改动（哈希同上）。
