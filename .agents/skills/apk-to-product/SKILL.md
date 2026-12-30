---
name: apk-to-product
description: >-
  Android APK 全链路逆向交付：从用户提供的 APK 复原尽可能完整的匿名 API 能力，
  核对真实 App 请求通道/指标口径（避免标准匿名与原生签名两套数据混用），
  并实现和验证标准库 Python 客户端、CLI、本地 Web、stdio MCP、DSH Skill、配置包、
  自动化测试与审计文档。Use when asked to reverse/analyze an Android APK and rebuild
  its API, client, app, web UI, MCP server, CLI or DSH skill; or when product metrics
  disagree with the real App and the data channel/caliber must be audited; also for
  continuing, re-auditing or packaging such a project. Not for ordinary source-repo
  analysis or bypassing auth/paywall.
whenToUse: >-
  用户说“把这个 APK 尽可能逆向出完整能力并做成应用/Web/MCP/skills（CLI）/测试”，
  或要求全面审计已有 APK 逆向项目、补齐遗漏、修复分页/分类/字段、做交付集成时使用；
  也适用于“产品指标和 App 看到的不一致/统计口径不对/同一接口两套数据/返工复盘并更新经验”等场景。
  不用于普通源码仓库、合法站点的普通爬虫，或绕过登录、付费墙、风控。
disable-model-invocation: false
---

# APK → 完整产品套件：可复用的逆向交付流程

这份 skill 来自两个实际完成并返工过的项目：**fanqie-api**（番茄小说 APK 7.4.7.32，2026-12-15 至 12-22）
和 **kylin-read-api**（红果免费漫剧 APK 7.4.9.32，2026-12-22 至 12-23）。
具体案例与翻车复盘见 `references/fanqie-case-study.md` 和 `references/kylin-read-case-study.md`；
后者记录了**同一路由的原生签名通道与标准匿名通道返回两套指标、产品前几轮用错通道而自动化测试全绿**的最大返工。
DSH 注册/调试细节见 `references/dsh-integration.md`；最终验收表见 `references/delivery-checklist.md`。
**本 skill 只提供流程；新目标的接口、常量、字段和结论必须重新从它自己的 APK、真实 App 流量与在线响应用证据得出。**

## 0. 任务定义（先对齐，再动手）

用户要的通常不只是“抓到一个接口”，而是：

1. **尽可能完整地**逆向 APK 的可用能力（尤其匿名可用的数据、分类、榜单、搜索、详情、推荐、正文链）；
2. 把它做成可用的 **应用/API 客户端 + CLI + 本地 Web + MCP + DSH Skill**；
3. **测试**（离线、在线、Web API/UI、MCP、安装/注册）并写出 **证据充分、边界清楚** 的文档；
4. 能维护：新发现改变旧结论时，同步修客户端、CLI、Web、MCP、Skill、文档和测试。

**完成标准不是“全部路由都调用成功”**。完成的定义是：

- 所有已证实匿名可用的能力都进入能力表且至少走过一条端到端验证；
- 同族中遗漏的维度（性别/内容类型、cell、算法、分页会话、分类过滤、新旧版本、搜索翻页）被系统枚举过；
- 每个“可用”结论有请求参数或证据文件，“未接入/需登录/空结果/失败”有明确记录；
- 客户端、CLI、Web、MCP、Skill、测试、文档实际存在、可重跑，并且交付时状态如实；
- 动态数据和日期、遗留缺口在报告中写清楚。

**不要**停在“第一轮看起来能用”的 30 个结果上。历史教训：第一轮漏掉女频榜并把 App 榜单分页误判为“整体无效”，第二轮才发现 65 个榜单、可翻到上千本、主分类过滤和 715 新分类页。用户如果不追问很容易就此错过。

## 1. 工作约束与信任边界

- 工作区/项目路径以本次用户给的目标目录为准；**只读原 APK，不修改它**，不覆盖用户已有文件。
- **交付的工具与配置一律使用相对路径，不要写本机绝对路径**：Skill 包装器用 `Path(__file__).resolve().parent` 定位随包核心与数据；MCP server/bundle 自带运行依赖，配置写 `command: python`、相对 `args` 和相对 harness 的 `cwd`（或该 harness 的工作区根变量）；文档/示例命令相对项目根或 Skill 根。不要写盘符路径、用户目录、解释器绝对路径或本机安装目录。只有用户显式传入的输入/输出目录，或 harness 在运行时注入的工作区根变量，才在运行期解析为路径；源码、配置、Skill 文档里不要硬编码。把 Skill/bundle 复制到另一个目录或 harness 后要重新验证能运行。
- 本机执行器是 PowerShell，但**落盘脚本和自动化用 Python，自包含、只依赖标准库**（前端沿用原生 JS/CSS；Node 可用于 JS 生态检查）。不要写新的 `.ps1` 来替代 Python 工具；调用用 `python` 或 `py`，不要用 `python3`。
- 不启动/不重启 DSH GUI；本地 Web 默认只绑定 `127.0.0.1` 和明确端口；只有用户显式 `--host 0.0.0.0` 才对外，并写明信任边界。
- **只接入匿名公开或用户明确授权且合法的范围**。不绕过登录、付费墙、风控或验证码；需要登录态的接口只做静态定位并标注。DRM/加密/原生安全头等仅按用户明确授权与法律允许的边界处理（如 kylin 案例的用户授权原生安全头+CENC 解密），超出即只做静态定位。只用于个人学习、研究与备份，不批量转载/分发正文，遵守平台条款与版权。
- 对目标站点的请求要克制：超时、重试次数有限，保持默认延迟，不并发轰炸；先小 `limit`、少量候选探测，成功后再扩大。
- 不把“代码里存在路由”说成“接口可用”；不把“本次响应为空”说成“永远为空”；不把一次样本概括为全部。

## 1.1 铁律：数据通道与指标口径先对齐（kylin-read 返工后新增）

> 这一节的每一条都来自真实返工：产品接入了 HTTP 200、结构完整、测试也全绿的标准匿名响应，
> 但 App 实际用的是另一条原生签名通道，导致评分、热度、收藏、播放、累计点赞/评论与 App 不一致，
> 用户拿 App 截图对照后才发现，连带数轮返工。详见 `references/kylin-read-case-study.md`。

- **同一路由可能返回多套数据集**。签名/公共参数/安全头/host/版本参数不同的请求可能落到不同通道；
  “HTTP 200 + JSON 完整 + 字段名对得上”不等于 App 所见。**App 真值 = 真实 App 发出的请求 + 完整响应 + 同时刻界面文本**。
- **每个产品/指标先抓真实 App 流量**（Frida hook OkHttp、代理抓包或等价手段），保存请求 host/path/query/body/安全头通道与完整原始响应，
  再与同刻 App 截图/无障碍文本逐项核对。只在本机模拟器/真实 App 和你被授权且合法的范围内操作；不绕登录、付费、验证码、风控。
- **两通道都留证**：标准匿名响应与原生/签名响应各自落盘，标注抓取时间、参数与通道名；发现同名字段不一致时不要折中、不要凭“哪个大/哪个小”选。
  如果只验证了标准匿名接口，就在文档和 UI 明确写“标准匿名通道实测”，**不要写成“App 显示/App 真值”**。
- **按字段合并，不整包二选一**：App 指标可能来自原生响应，追更文案/原著关系可能只在标准 pack；原生 `record_info` 还可能是无关推荐书。
  每个字段/指标带 `source/channel`；合并规则写进核心模块并测试。缺失时留空/`null` + 说明，不跨通道借同名字段。
- **别用同源自证当交叉验证**：两个响应若都来自同一旧通道，彼此吻合只证明它们一致，不证明是 App 真值。独立证据是 App 界面/真实 App 流量/另一条经证实的通道。
- **聚合指标先核验单元与覆盖度**：评论是 per-episode 还是 per-series？点赞是单集还是作品？求和字段是否全 0/缺失/只返回部分？
  只有真实字段且覆盖完整才求和，并记录 `fetched/total/complete`、失败项、耗时与缓存 TTL。逐集接口返回的 `total` 比“作品级字段”更可信时，以逐集实测为准；
  传错 ID 类型（series_id 当 video_id/group_id）得到的空数组不是“没有数据”。首次长耗时（如 210 集约 15s）应异步/缓存/独立命令/opt-in，不阻塞首屏。
- **`0`、空、缺失、未知要分开**：`share_cnt=0`、`score_cnt=0`、`comment_count=0`、空数组可能是未下发、口径不对或该通道不返回；未取得可验证值时输出 `null` 并注明“未下发/未测得”，
  不用评论数冒充点评人数、不用收藏数冒充追更、不用旧缓存兜底。
- **静态存在 ≠ 匿名可用**：DEX 有模型/ViewModel/文案，只说明能力可能存在；匿名响应为 0、构造请求参数错误、当前 App 页面未实例化该面板时，保留未知，不编造，
  并在交付里写清还需要用户提供哪个入口截图/什么条件才能继续定向抓包。
- **动态数据与 AB**：同一作品不同时间/设备/账号可能出现不同值；报告给观测时间、参数、范围，不硬编码。用户看到的数与你的不同时，先抓当前 App 流量与截图，不断言用户看错，也不用“动态变化”草率结案。
- **用户报“和 App 不一致”是最高优先级数据缺陷**：立刻复现（同作品、近时间）、抓 App 实际请求、定位通道/字段/口径，再同步修核心、CLI、Web、MCP、Skill、文档、测试与所有派生卡片/榜单/分析/对比；不要只改用户举例的那一页。
- **测试必须有独立真值门禁**：内部一致性/字段结构/两页无交集只能证明逻辑自洽；另加“与 App 实测对齐”的断言（通道标记、来源字段、关键文案/数值方向、截图证据），
  并把每次用户指出的错误变成可复测回归。绿色测试不是数据正确的充分条件。

## 1.2 铁律：换 APK 版本先做“差异审计”，别拿旧结论代替新验证（fanqie 7.4.9.32 返工后新增）

> 真实返工：旧版得出“书评需登录”的结论后，新 APK 7.4.9.32 已换成 KMP `BookDetailCommentRepository` → RPC 包装 → `POST /novel/commentapi/comment/list/<book_id>/v1/`，匿名可返回具体书评、`extra.score_cnt`（点评人数）、`common_list_info.total`（书评条数）。上一轮只验证旧入口仍存在/仍可用，没有比较新旧调用链，用户追问“真有好接口为什么之前没用到”才发现。

- **新 APK 到手 ≠ 把旧接口再测一次**。每次换版本必须做三向 diff 并把结果落盘：
  1. **路由模板 diff**：新旧 service route/全部路由字符串的集合差，新增/消失/更名逐条列出来源类、方法与页面；
  2. **调用链 diff**：从页面 ViewModel / KMP Repository 追到真实 RPC（注解类 `$POST` → 接口方法 → 请求/响应 DTO）。同一个业务能力换包/换模块后，旧字符串常量在新 APK 里根本不会出现；只搜旧常量会得到“没有新接口”的假象（旧 `e77.n0` → 新 `l0.g`）；
  3. **请求模型 + 响应字段 diff**：新路由 body 字段与响应 DTO 新字段（如 `comment_source/server_channel/group_type/comment_type/sort/business_param`、`extra.score_cnt`、`common_list_info.total`、`create_time/last_publish_time`），用最小实测矩阵确认，不凭字段名猜。
- **旧失败结论必须带版本限定**：“X 需要登录/没有数据”只能写成“版本 A 的路径 P、参数 S 下匿名未取得”；升级后重验。失败可能来自换包/入口、请求模型缺字段、旧 host 不响应，而不是能力不存在。不能把一条失败路径泛化成“这个能力需要登录”。
- **主机/网关是版本差异的一部分**：新 APK 阅读主机可能是另一域名（fanqie：`api5-normal-sinfonlinea`，旧 `reading.snssdk.com` 约 4s 且易 SSL EOF）；下载/设备注册链可以是另一个 host（`sinfonlinec`）。同参数、近时间做 A/B（记日期/单次样本/错误率），写进常量并允许覆盖；别为“统一”破坏已验证的签名/下载链路。
- **新路由要有 live 门禁**：每个新路由至少一条“匿名 + 真实响应 + 字段断言”的 live 测试；每个被推翻的旧结论变成一个回归项并同步客户端/CLI/Web/MCP/Skill/文档/测试。升级时先跑旧 live tests，再做 route diff 的实网验证，两者都过才能说“检查过新 APK”。
- **用户要的新字段反查新 DTO**：用户问“点评人数/创建时间/书评”，就从这些词的模型名反查字段与调用链；别只在现有 API 里找同名字段。

## 2. 阶段地图与门禁

| 阶段 | 必须产物 | 过关条件 |
|---|---|---|
| 0 立项与档案 | APK 身份记录、目录、README/报告骨架、约束 | 记录 APK 绝对路径、大小、SHA-256；未改原文件 |
| 1 静态盘点 | 路由/类/方法/模型/枚举清单、H5 资源、原始证据目录 | 数量能复核；知道下一步要验证什么 |
| 2 匿名最小客户端 | 签名/公共参数/设备注册、原始请求与错误路径 | 能稳定拿到真实响应；签名来源合法且说明 |
| 3 全维度探测 | 参数矩阵、对照记录、负结果、复用脚本 | 逐轴枚举，不只扩大已有查询次数 |
| 4 客户端/数据模型 | API 模块、分页封装、归一化、下载链 | 校验榜名/返回身份；分页、去重、边界清楚 |
| 5 产品界面 | CLI、Web、MCP、DSH 配置包、Skill | 用户可见的每个入口能跑；语义与客户端一致 |
| 6 验证 | 四层测试、浏览器、SDK/DSH 实际调用 | 真联网通过；失败有回归用例；最终结果记录时间 |
| 7 文档与交付 | README、API_REFERENCE、AUDIT_REPORT、MCP_AND_SKILL 等 | 覆盖表、证据索引、缺口、复现命令齐全；临时大文件已清理 |

每完成一个阶段或改变一个早期结论，**立刻更新文档和测试**，不要留到最后凭记忆写。

## 3. Phase 0：立项与工作区

1. 找到目标 APK 的确切绝对路径；记录 `size` 和 SHA-256（Python `hashlib` 分块读取），在报告里写明。**不要凭文件名猜包名**。
2. 先读工作区自动加载的 `AGENTS.md` / `CLAUDE.md`（若存在）和本任务说明，再动手。
3. 为本次 APK 新建项目根（建议在新工作区内，先检查不覆盖旧文件），建议结构：
   ```
   README.md  API_REFERENCE.md  AUDIT_REPORT.md  MCP_AND_SKILL.md
   <app>_api.py  <app>_cli.py  web_server.py  <app>_mcp.py  official_api.py
   web/  tests/  research/  research/audit/  skill/<skill-name>/
   dsh-bundle/<name>/  docs/
   ```
4. 在 `research/NOTES.md` 记录探索日志和**已被推翻的旧假设**，方便后来者知道为什么改了。
5. 旧的成功项目只能当**结构与流程参考**，地址：
   `<旧 fanqie-api 项目根>`。不要复制其常量、ID、签名、书名或女频/出版物等业务结论到新目标。

## 4. Phase 1：静态 APK 全量盘点

**目标**：不是把 APK 解包看一眼，而是拿到可以按维度排查的路由/模型/枚举索引。自写最小解析通常比等待重型反编译器可靠。

### 4.1 APK 元数据与文件

- `zipfile` 列条目；解析二进制 `AndroidManifest.xml` 得到 package、versionName/versionCode、SDK、权限（可参考案例中的 `axml.py`）。
- 查看 `assets/custom_build.properties`、`plugins.json`、`lib/`、`assets/` 中 URL、版本、flavor、渠道、开关与内嵌 JS/H5 资源。
- 枚举 `classes*.dex` 和 assets 里的其它 dex/jar；文件缺失不假设没有代码，检查动态加载目录。

### 4.2 DEX 静态索引（无 JADX 也可做）

解析 `classes*.dex` 的字符串池、class_defs、字段、方法、code item；产出以下证据文件，全部落盘在 `research/audit/`：

- `all_routes_full.txt`：全部路径字面量（去重）；
- `service_routes.tsv`：`method path dex` 的服务定义字面量（如 Retrofit/TTNet 的 `$GET`/`$POST`）；
- `service_method_map.tsv` / `route_to_service_methods.txt`：路由 → 类/方法 → 请求/响应 DTO，尽量从真实 `const-string` 和 method bytecode 确认，不要只靠名字猜；
- `class_index.tsv`：类描述符索引（多 DEX 的重复类保留行号或来源）；
- `model_fields_1.txt`、`model_fields_2.txt`：关键模型的字段、注解、父类/内部类、构造器；
- `rank_algo_enum.tsv` 或对应枚举表：枚举字段/静态常量 → 数字；
- `hosts.txt`、`url_inventory.txt`、`keyword_strings.txt`、`asset_routes.txt`。

实用入手点：先搜 `bookmall`、`new_category`、`rank`、`detail`、`search`、`recommend`、`$GET`、`$POST`、`cell_id`、`algo_type`、`gender_list_type` 等关键词；找到 DTO 名称后反查字段、枚举和实际使用它的 service 方法。**枚举名是线索不是结论**：枚举中的算法/值可能属于其它 cell/页面，必须实测它是否在候选上下文中返回预期身份。

工具参考（fanqie 项目，可复制后改路径；不要直接对别的 APK 硬跑带硬编码路径的脚本）：
`research/axml.py`、`dex_inspect.py`、`extract_all_dex.py`、`audit_inventory.py`、`audit_services.py`、`service_method_map.py`、`dump_fields.py`、`enum_map.py`、`find_classes.py`、`inspect_class.py`、`dex_code.py`、`disasm_simple.py`。
如果 JADX/Ghidra 单类反编译超时，不要卡住：用自写 DEX 解析 + 字符串/字节码 + H5 bundle + 在线观测交叉验证；把失败原因写进报告限制。

### 4.3 H5 / JS / 配置线索（常藏着 App 端不明显的参数）

- 从响应（例如 `cell_url`）或 APK 字符串定位 WebView 页面，抓 `*.html`、`runtime*.js`、公共 bundle 与懒加载 chunk，保存到 `research/audit/h5/`。
- 用文本搜索（如 `client_req_type`、`session_id`、`category_id`、`selected_items`、`new_category_tab`）看真实请求封装和参数默认值/枚举。
- H5 可能揭示：刷新/加载更多的区分参数、动态分类列表、隐藏 Tab、筛选 token 语义、子算法列表、新老页面切换参数。前端注释/枚举可以直接还原数值，但以联网实测为准。
- 保存原页面/脚本；不要只留你总结的一句“看起来是这样”。

### 4.4 静态清单的产出边界

在报告里明确：**路由数**（例如 1177 条服务定义）、**全部路径数**、**有 DTO 映射的路由数**与**实际匿名验证可用的功能数**是四组不同的指标，不能混写。1177 条不等于 1177 个匿名接口。所有未测/登录态/需要额外 SDK 的路由单列“仅静态定位”。

## 5. Phase 2：最小匿名客户端与协议

- 从 DEX/H5/已有公开参考代码确认 host、公共 query、UA/设备参数、签名（如 X-Argus/X-Ladon、原生安全头等；只在用户授权与合法学习研究范围内按已知协议实现）和设备注册/缓存。
- **先抓真实 App 的同一操作**：用 Frida（如 hook OkHttp `RealInterceptorChain`）/代理抓 host、路径、query/body、安全头通道与响应，并与同一时刻界面核对；同一路由有多个通道/版本参数时全部登记，别用“标准匿名能通”替代“App 实际用的”。
- **主机以 App 实测延迟/连通性为准**：同接口不同域名可能相差数十倍甚至 SSL EOF；失败域名/过期缓存不能作为主路径，记录 App 实际主机与回退主机各自实测。
- **对象与路由别混**：单集播放、多季批量详情、作品评论、单集评论分别走哪条路由/哪个 ID 字段要实测（如 `video_model/v1` 单视频、`multi_video_detail/preload/v1` 多季、`comment/list/<video_id>/v1` 单集评论）；HTTP 200 空体或总数为 0 要当作失败/口径异常核查，不当作成功。
- 先实现能成功请求一次的最小客户端，保存原始 JSON（给每个关键响应留 evidence，注明通道），再封装高层方法。
- 匿名设备标识缓存到项目 `.cache/`；不要写死别人的 token/IID。
- 统一异常类含 `code`、`path`、服务端 message；网络/解析错误分层。不要把 HTML 错误页当 JSON；处理非 `code=0`、空响应、限流。
- 不同的祖先接口/平台（App 网关 vs Web `fanqienovel.com`，标准匿名 vs 原生签名）要分别封装，不能互推字段/签名。
- PUA/字体混淆等输出还原要有独立映射、验证无残留；不要把乱码当正常字段；兼容字形/康熙部首归一化要保留全角标点。

## 6. Phase 3：按“能力轴”系统探测（最核心）

**禁止只做“已有接口的更多页”。** 每一个家族至少逐轴检查。候选值来自 DEX 枚举、模型注释、H5 或响应字段；每次先小 `limit`。

### 6.1 必须逐轴探测的维度

1. **内容类型/性别/频道**：`gender_list_type`、`genre_type`、`rank_type`、`tab_type`、`category_type` 等。别把 `cell_gender` 之类看起来像性别的参数当作唯一开关——历史案例中真正生效的是 `gender_list_type`（0/2），同一 `cell_id` 返回男女频与不同内容类型。
2. **Cell × 算法**：从枚举取候选 `algo_type`，在候选 cell 上扫描。每条记录保存 `requested_algo`、实际 `cell_name`、`response_algo`、数量、首几个 book_id/title、`has_more`、`next_offset`。**未知算法可能静默回退到另一个榜**：必须校验响应自身身份（榜名），不一致则丢弃。
3. **分页/会话**：`offset` 之外还可能有 `limit`、`page_index`、`has_more`、`next_offset`、`session_id`、`client_req_type`/刷新类型、`search_id`、`passback`。从第 1 页、第 2 页、若干深层页计算新增 ID/交集；记录首屏与后续页的差异，不把 `has_more=false` 当唯一终止条件。也注意 `limit` 被服务端截断、`next_offset` 与服务端页大小关系。
4. **分类/主分类/筛选**：可用的分类 ID 列表常能从 `cell_url` 内层 H5 URL 的 `category_ids/category_names` 解析，不要凭空猜 ID。验证哪些算法真的响应 `category_id`（不是所有榜都生效），以及某分类为空的情况。记录默认值（例如某类子榜默认 37，显式 0 为空）。
5. **新旧页面/模式/隐藏 Tab**：同一路由的默认响应可能只是某个旧频道。尝试模型/H5 暴露的版本标志与参数名（如 `category_new_page_715=1`、`new_category_tab`、`category_tab_v2`）。先读配置结构确定映射；config 返回的 `new_category_type` 可能比深链里的 `category_type` 更可信。
6. **筛选器/原子/Token**：解析所有维度与原子字段（`category_id`、`selected_items`、`selected_item_from_front_page`、筛选 token），验证组合、分页和空结果；新分类 ID 与旧/Web ID 往往是不同体系，不能混传。
7. **搜索**：分别测联想和结果页；结果页的翻页 token（`search_id/passback`）可能是必需的。做“仅 offset”“offset+首页 ID”“offset+ID+passback”的对照矩阵；只有交集为 0 才称真实翻页。`book_data` 可能是数组也可能是对象；响应可能在顶层 `search_tabs` 而非 `data`，要适配真实形状。
8. **推荐/相关/其它列表**：从 DEX 路由和 H5 wrapper 枚举，逐组尝试参数和来源（首页/底部 tab/新书 plan/按书等）；记录成功、空对象、login-required、参数无效的分界。
9. **详情/字段**：关键详情响应常含 100–300 个原始字段；保存 raw，归一化常用字段，不要凭字段名推造值。
10. **下载/正文链**：只走已验证的官方匿名协议；确认章节元数据、加密/registerkey、缺失章节、输出格式与文件命名。遇到付费墙/登录要求即记录边界，不绕过。
11. **数据通道/指标口径矩阵（kylin-read 新增）**：对每个核心指标（评分、热度、收藏、追更、播放、累计点赞/评论/分享、点评人数等）分别取标准匿名、原生/签名、新旧版等通道的原始响应，与同时刻 App 界面/真实 App 流量逐项对照；记录 App 实际用哪条、每个字段的来源/口径/聚合单元/覆盖度/时间。派生入口（卡片、发现页、榜单页、分析、对比、推荐）必须用同一口径，不只改详情页。同名字段跨通道不一致、聚合字段为 0/空、DEX 有文案但匿名响应无值，均列入负结果/未知清单，不静默采用。

### 6.2 探测证据规范

- 每个重要结论/矩阵保存在 `research/audit/`（JSON/TSV/TXT），`research/probe_*.py` 可独立复跑。
- 每条结果至少带：日期、请求标识、参数、HTTP/业务 code、数量、`cell_name` 或其他身份校验、`has_more`/`next_offset`/session、首个 ID/标题、与基准页的交集。先写“输出到文件”，再分析。
- **指标类结果另带**：通道/来源、原始字段/算法、聚合单元（单集/作品/账号）、覆盖度（fetched/total/complete）、精确/近似/下限、抓取时间；两通道原始响应分别落盘，跨通道差异单独记录。只验证了单通道时在结论里写清限定，不泛化成“App 真值”。
- **对照与反证**：同一算法用不同性别/分类/offset 对照；同一参数用正/负值；对于“参数无效”的结论至少换一个值或页确认。区分“动态波动”与“确实支持”。
- **推翻早期结论要明示**：如最初只验证某几个榜就说“分页整体不生效”、只试部分 gender 就漏女频；后续把旧结论标为 `[superseded]` 并保留验证理由。
- 未验证路由要列成负清单（账号/书架/评论/作者后台/activity 等），不要硬接，也不要把它们从报告里删掉。

### 6.3 什么时候“足够全”（可停止的判据）

至少做到：DEX 中所有看起来属于目标业务的匿名 route/model/cell/enum 都被分类并尝试过；每个已接入家族的多数轴枚举过；任何不确定的点都记录为显式未知。不要为了无穷枚举所有无关业务（例如直播/商城）拖住主线；先按用户要的核心领域保深度，再扩展其它已证实能用的 cell/接口。

## 7. Phase 4：客户端与数据模型

- 将常量集中成可检查的目录（`APP_RANKS`/`groups`/`cell_id`/`genre_type`/`gender_list_type`/默认分类）；提供 `app_rank_catalog()` 供 CLI/Web/MCP/测试共用。
- 解析 `cell_url` 的嵌套 query，返回 `categories`、主/子算法等元数据，让 UI/工具能发现选项而不是写死。
- 给每条榜/枚举一个稳定 key 和显示 label；有重复 label 时支持 `group` 或要求精确 key。校验实际返回的榜名（不一致报错），扩展榜可使用 `expected_cell_name`。
- 封装高层分页 helper：
  - 首屏 `client_req_type=1`，后续 `=2` 并携带首次返回的 `session_id`（若该 API 需要）；
  - 以 `next_offset` 推进，按 book_id 去重；允许尾部若干重复/空页（连续多页无新书才停）；设置页数上限（如 100）和每页大小；
  - 不要把后续 `has_more=false` 当必然终点，也不要无限循环。
- 注意 `limit` 语义：服务端可能固定返回 30 本并给你 next_offset=30；客户端再截成 2 条会导致后续从 30 开始而丢掉中间。文档要提醒“无损翻页保持 30”，或按服务端页大小计算。
- 新分类：保持 `category_type`、`selected_items`、`selected_item_from_front_page`、`source`、`category_new_page_715` 等参数原样透传；名称解析只适用于旧/Web 分类树，新版数字 ID 不能按名字查。
- 归一化 schema 稳定（book_id/title/author/category/status/score/word_count_text/read_count_text 等）；保留 raw 供详情接口，列表字段可精简。明确哪些字段被丢弃，不要声称全字段透传。
- **指标模型带 provenance（kylin-read 新增）**：每个指标记录 `value/text/source/channel/as_of` 或等价字段；展示与派生计算只读经核对的指标策略（单一函数/表）。旧通道/旧榜单字段只进 `_legacy_*` 审计，不参与展示。精确整数、近似文案、原文分开存；未知返回 `None` 并带原因，不能用别的指标兜底。列表/卡片/发现/推荐/分析/对比/详情全部走同一策略。
- **缓存与相对标记**：缓存对象复用到不同请求对象时要重新计算“当前/是否本季/相对排名”等相对属性（kylin 曾因同专辑季列表缓存让浏览第 18 季时仍把第 16 季标为当前）；缓存命中也要保留来源与抓取时间，过期/签名侧车失败不能一直返回旧值冒充实时。
- **列表与详情分算**：发现/榜单页不要预抓每部详情，轻量字段直出 + 按需分页；耗时聚合（逐集评论等）独立异步入口/命令/opt-in 参数，返回覆盖度与 complete。
- 每次新增能力同步：目录/常量、高层方法、CLI、Web API、MCP schema、Skill 文档、测试计数。所有共享入口都从同一个高层方法调用，避免四份实现漂移。

## 8. Phase 5：产品化入口

### 8.1 CLI

- 子命令覆盖：榜单目录、榜单、分类/分类落地页、推荐流、详情、搜索、下载（可 `--download DIR --max-download N` 抓取顺手下载）。
- 同时支持人读的 table 与 `--format json/csv`；`--out` 的 `.json/.csv` 自动决定格式；出错走 stderr、退出码非 0。
- 分页参数明确（`--pages 0` 连续到边界最多 100、`--category-id` 默认策略、`--search-id/--passback`、`--pages` 自动搜索翻页）。
- 示例命令要在干净的 PowerShell 可复制执行；记得 PowerShell 续行是反引号 `` ` ``，不是 `^`。
- `--timeout/--retries/--delay/--verbose` 等排障参数要有文档。

### 8.2 本地 Web

- 纯标准库 `ThreadingHTTPServer` + 静态 `web/`；默认 127.0.0.1，端口可用 `--port`，`--open` 可选；默认下载目录 `downloads/`。
- API 覆盖已接入能力；角色：`GET /api/meta`（榜单/筛选选项）、榜单/分类/书库/推荐/搜索/书籍详情（含可选的完整 raw）/下载任务。
- 前端要处理：**安全转义**（所有服务端字段）、封面 URL 白名单/只允许 http(s)（兼容源站 `.heic`/模板参数转可显示缩略图）、加载更多并发/序列号防乱序、错误/重试提示、键盘可关闭的 modal、空状态。
- **性能反模式**：不要在全局锁内做慢网络、不要在启动/首屏预热中逐部预抓详情（kylin 曾因 `CLIENT_LOCK`+启动预抓 15 部详情约 40.86s 导致榜单/播放/发现一起卡）；发现/榜单用真实服务端分页（`offset/limit`）+ IntersectionObserver 自动加载，卡片标题固定在封面下方并有真实条数/去重断言；真实“刷新”只清缓存快速返回。
- **缓存/速度优化的正确顺序**：先选对真实 App 的主机/接口，再做进程内 TTL 缓存 + 同 key 并发 single-flight + 减少请求（聚合接口）+ 传输压缩（gzip/ETag/304）+ 前端增量渲染。缓存命中只是**重复访问**的毫秒级（key 要包含全部影响参数，TTL 短，`refresh=1` 绕过，命中返回深拷贝），首次仍走上游；报告必须冷/热分列、注明是否复用 keep-alive 连接（新建 TCP 在 Windows 回环可能多出十几毫秒），不能把“缓存命中 3–6ms”说成接口本身变快。fanqie 实测：冷 0.23–2.5s，keep-alive 热命中 0.5–1.6ms（`research/bench_web_cache.py` 可复跑）。
- **聚合 + single-flight**：弹窗首开可把 detail + comments + 本地状态合成一个 `/api/book/overview`，服务端并行加载、部分失败用 `*_error` 字段返回；同 key 并发未命中只放行一个 loader，其余等待复用（测试用多线程断言 loader 调用数=1）。别把慢网络放进全局锁。
- **UI 闪烁**：组件有入场 CSS 动画（如 `.modal-card { animation: modal-in .2s ease both; }`）且在异步回调里 `innerHTML = ...` 重建容器时，动画会重播，用户看到 2–4 次闪烁。复现：对容器加 MutationObserver + `animationstart` 计数并记录 `.modal-card` 节点 identity。修复：外壳只挂载一次，只 patch 变化的 slot（stats/times/extra/shelf/reviews），封面 `<img>` 不重建，保留滚动/输入状态；回归要断言打开、切换排序、加载更多、书架操作后动画起始次数保持 1、卡片节点不变。
- **“还有优化空间”要当轮落地**：不能只写进报告；下一轮把它变成代码变更 + 可复跑基准 + 测试门禁（如 ETag/gzip/304、聚合接口字段、single-flight 并发断言）。静态资源版本化 `?v=...` 时 bump `index.html` 三处引用，并返回 `immutable`；JSON ≥1KB 按 `Accept-Encoding` gzip。
- **降级要诚实**：签名/外部侧车失效时区分“模型未取到/签名失败/加密/编码不支持”，自动重试/重连并明示，不把“分镜预览”伪造为真实播放；长任务（逐集统计）异步显示“统计中”与失败原因。
- **改后重启自己的 Web 并核对新 PID/health**，浏览器用新资源版本 query（如 `?v=rich6`）实测；web_smoke 之外还要真实浏览器点击关键路径与截图。
- 新能力要有对应 UI（或明确写为“仅 CLI/API，未图形化”）；历史第二轮补了搜索页、App 新分类页、推荐来源、按分类过滤与 10 组 65 榜。
- 写 `web_smoke.py` 自动在临时端口起服务、测所有 API 与下载 TXT 取回；浏览器再用真实 UI 点关键路径（加载更多、切换、搜索、下载、console 无错误）。

### 8.3 MCP 服务（stdio）

- 只依赖标准库，写 `*_mcp.py`：逐行 JSON-RPC 2.0 在 stdin/stdout，日志只去 stderr（默认静默）。
- 必须实现：`initialize`（协议版本协商、tools 能力、instructions）、`notifications/initialized`（不回复）、`ping`、`tools/list`、`tools/call`；错误分层（JSON-RPC protocol error vs tool `isError`）；未知工具/参数不能崩服务。
- **如果 DSH 内置的官方 SDK 2.2.0 会先发 `server/discover`**：对未知方法返回 `-32601`，客户端会按规范回退到 legacy（实测 2025-11-25 等协商可行）；不要因为初次探测报错就以为失败。
- 工具设计：少量清晰工具 + 一个 `catalog` 发现入口；输入 schema 明确类型/边界/enum，`additionalProperties:false`；列表默认 `detail=brief`、原始字段 `include_raw` 显式 opt-in；返回分页 token 和下一步提示；不要返回无限大正文。
- 如果有下载：默认单本工具可能耗数分钟，设置 `toolCallTimeoutMs` 大值（如 600000），要求 `book_id` 数字校验，`output_dir` 默认项目/downloads 或说明相对解析规则，`overwrite` 显式；只返回 path/size/preview 不返回整本。
- **DSH 注册一定要用 MCP manager 的 server 行**（详见 `references/dsh-integration.md`）：bundle patch 插入 `@deepseek-ai/dsh-mcp-manager/server`，`id: mcp-server-<name>`，`config: {serverName, transport: stdio, command, args, cwd, startupTimeoutMs, toolCallTimeoutMs}`。直接插 `@deepseek-ai/dsh-mcp-client` 只有模型工具生效，**连接器页面自定义 MCP 列表不会显示**。这是实际踩过的坑。
- 安装与重载：DSH `plugin_manager install_bundle target=<bundle dir>`；改 patch 后用 `set_bundle enabled=false` 再 `true`（或重装）让新行生效。验证同时看：模型能调用 `mcp__<server>__*`，以及 **插件 → 连接器 → 自定义 MCP 服务器** 出现 `name`、command/URL、打开 switch。MCP 工具不会出现在技能目录里。
- 通用客户端配置（Claude Desktop 等）可用 `mcpServers.<name> = {command,args,cwd}`；复制到别的 harness/目录后要重新核对该 harness 的 cwd/变量解析，别把路径写死。

### 8.4 DSH Skill（CLI 包装）

- 本地项目 skill 的发现根：`<projectRoot>/.dsh/skills/<name>/SKILL.md` 或 `<projectRoot>/.agents/skills/<name>/SKILL.md`；用户级 `~/.dsh/skills/<name>/SKILL.md`。DSH 只发现一层：`<root>/<name>/SKILL.md` 或 `<root>/<name>.md`，不递归 `**/SKILL.md`。
- Frontmatter 必填 `name`、`description`；可选 `whenToUse`；要模型自动发现必须有 `disable-model-invocation: false`（或省略）。`description` 是目录里唯一常驻的成本，写清触发词与适用场景。
- skill 内配 `scripts/` 包装器；用随包相对定位（`Path(__file__).resolve().parent`）并允许环境变量覆盖（如 `FANQIE_API_HOME`）；**薄包装**复用项目 CLI，不要复制核心代码；在 SKILL.md 写相对路径的调用示例、常用 recipes、参数坑、边界、自检，不写本机绝对路径。
- 装到 profile 的副本和项目源文件要同步校验（逐字节）；**实测踩坑**：安装副本的 frontmatter 被面板/手工改成了 `disable-model-invocation: true` 后，模型技能目录里立即消失，而项目源仍是 false。看不到 skill 时先比较源/安装副本的这行，并确认 watcher 已刷新、可用 `skill` 工具按名加载。
- 不要将交付描述成“多个 skill”，除非你确实拆成了多个目录；一个 umbrella skill 也可以是一整套 CLI。

## 9. Phase 6：测试与真实验证矩阵

至少四层自动化 + 真 UI / 真 DSH：

1. **离线单测**（`tests/test_offline.py`）：解析器、枚举、PUA 解码、归一化、目录计数与默认值、文件名安全、去重逻辑；不联网秒过。
2. **在线烟雾测试**（`tests/live_smoke.py`）：每个已接入能力至少一条真请求；校验身份/数量/字段形状；特别验证“分页第二页与首页无交集”“分类过滤改变首本”“新分类落地页返回 20”“搜索带 token 第二页无交集”。允许动态数据变，但断言结构和不变量。
3. **Web 测试**（`tests/web_smoke.py`）：临时端口启动自己的 `web_server.py`，测静态文件、/api/meta、各 API 正常/错误输入、提交下载、等待完成、取回 TXT、附件响应头；结束时清理临时文件和进程。
4. **MCP 协议测试**（`tests/test_mcp.py`）：用 `subprocess.Popen` 起 stdio server，逐行发 initialize/tools/list/tools/call；测 catalog、联网 app_rank、search 两页无交集、未知方法错误、参数错误 `isError` 不崩；关闭所有管道，避免 ResourceWarning。
5. **官方 SDK 兼容**：如果环境有 `@modelcontextprotocol/client` 2.2.0（DSH 的 Electron Node 里），用 `StdioClientTransport` 连真实 server，`listTools` + `callTool`；这是发现 modern→legacy 探测差异的关键。DSH 当前会话真正调用 `mcp__<server>__catalog`/`app_rank` 也不能省略。
6. **浏览器验证**：真实打开本地 Web，点击所有关键视图/换页/分类/搜索/推荐/新分类/下载，检查 DOM 数量与 console 无错误。仅 curl API 不算 UI 验证。
7. **回归**：最终重跑 `py_compile`、`node --check` 和所有测试；曾失败的 bug（如搜索翻页、MCP connector 不可见、skill 被隐藏、指标用错通道、缓存当前季标错、精确数被缩写）必须变成可复测检查。
8. **App 对齐验证（kylin-read 返工新增，独立真值门禁）**：用真实 App 同一操作流量（Frida/抓包）+ 同时刻 App 截图/无障碍文本，对同一作品核对关键指标与关键入口；保存两通道原始响应、请求参数、通道身份和时间。测试要断言通道/source/口径、关键文案与数值方向/关系，并覆盖用户指出的每个不一致；只验证结构或同源自洽不算 App 对齐。若环境只能验证标准匿名通道，交付结论必须限定为该通道，不得宣称 App 真值。
9. **UI 闪烁/重渲染回归（fanqie 第二轮新增）**：对有入场动画的模态/面板，真实浏览器探针要统计 `animationstart` 次数并比较关键容器节点 identity（打开、切换排序、加载更多、加入书架前后应保持 1 次/同一节点）；异步加载不得重建外壳。另加静态标记断言（如 `modalShellHtml`、`updateModalRegions`、`/api/book/overview`）。
10. **版本升级回归（fanqie 7.4.9.32 新增）**：换 APK 后先做 route/call-chain/字段 diff 与 live 断言，保留旧结论的版本限定；每个被推翻的结论都变成测试与文档中的 superseded 条目。

测试证据保存到 `research/audit/`（如 probe 输出 TXT）；最终回复里给摘要和文件路径，不把自己说没跑过的说成通过。动态数据的数字注明观测日期；测试不要硬编码会天天变的 top 书名/总数（断言结构和下界/不变量）。

## 10. Phase 7：文档、清理、交付

- **README.md**：快速开始；CLI 示例；Web/MCP/Skill 启动与默认安全边界；已知限制。
- **API_REFERENCE.md**：每个 endpoint 的 method/path/参数/实测值/返回字段/枚举/分页说明；把旧错误结论标更正；不要把静态路由写进“实测可用”表。
- **AUDIT_REPORT.md**：方法→覆盖范围→能力矩阵（含已验证数、未接入清单）→纠正历史→证据索引→残余未知。计数/日期/动态声明写清楚；例子：65 项榜单、1177 条服务定义、1355 路径、223 个映射、217 raw 字段等。
- **MCP_AND_SKILL.md**：安装/注册位置、工具/命令速查、连接器与 Skill 看不到的排查、路径移动注意事项、实测记录。
- **指标口径/校正文档（kylin-read 新增）**：单独写清每个指标的通道/source、原始字段或算法、聚合单元、覆盖度、观测时间/设备、精确/近似/未知；被推翻的旧结论与旧值保留对照并标 superseded；仍未知的指标（如点评人数、分享总数）写清静态/动态尝试、证据、还缺什么条件（用户入口截图/登录态等），**绝不用替代指标补位**。发现旧文档与当前实现冲突时全链路同步，不只改 README 的一行。
- 清理：删除重新生成的重型 DEX 副本、临时 db、`__pycache__` 测试临时目录；保留 `research/` 源码脚本与小型 TSV/JSON/TXT 证据；告诉读者怎么重新生成（`extract_all_dex.py` 等）。
- 交付答复：说明“做了什么/如何验证/现在怎么用/已知缺口/需用户下一步”。若服务还在运行，给 URL/端口与重启命令；若不确认为活着，先说核实状态。别在还没重跑时声称全部通过。

## 11. 本次案例的硬教训清单（详见案例）

- 女频并非没有榜：同一个 `cell_id`，`gender_list_type=0` 才是女频；之前只试 1/2 得男频和出版物。
- 同一 cell 上 `BookAlbumAlgoType` 可用的远不止 11 个；全量枚举 + 校验响应 `cell_name` 才能从 28→65。
- App 榜单分页不是整体失效：H5 的 `client_req_type` + `session_id` + `next_offset` 让推荐/完本等到 1000+；`has_more` 第二页后常误报 false；尾部可能重复/稀疏，必须去重并容忍连续空页。
- `category_id` 可过滤主分类，且列表来自 `cell_url` 的 `category_ids/category_names`；不是所有榜都支持；分类子榜默认 37。
- App 715 新分类页另有一套 ID/维度/原子/token；旧版 `category_tab_v2` 与新版 `new_category_tab` 是两套参数，别互相硬套；以 config 的 `new_category_type` 覆盖不可靠的深链值。
- 搜索只传 offset 会重复第一页；必须带首页 `search_id` + `passback`；结果形状 `search_tabs[].data[].book_data` 可能是数组。
- 不确定何时停止时，要先用小样本对每个候选跑矩阵，再跑大页数；不要把“一页 30 本”当全部。
- MCP 用 `dsh-mcp-manager/server` 行才能在 Connectors 看到；直接 `dsh-mcp-client` 行只有模型工具。
- Skill 安装副本的 `disable-model-invocation: true` 会隐藏技能；源/安装同步、检查 frontmatter。
- Web 的 PUA 解码/字段归一化/动态数据/双域名不能混。
- DSH 自动读取的工作区指令文件是 `AGENTS.md` / `CLAUDE.md`；新工作区说明放在 `AGENTS.md`。
- 不依赖 JADX：自写 DEX + H5 + live 观测在超时环境照样能还原；重型 DEX 副本最终清掉。
- 文档和代码同步更新；每次补新能力都重跑四层测试与浏览器/DSH 真调用。

### 11.1 kylin-read-api 追加的硬教训（2026-12-22→23，短剧/漫剧；详见案例）

- **最大的坑是数据源选错而非接口不通**：同一 `video_detail/v1` 的原生签名通道（App 实际，`detail_page_version=1, source=5`）与标准匿名旧响应返回两套数据集；评分 9.8 vs 8.2、热度 8055 万 vs 6000 万、收藏约 147 万 vs 9 万、播放约 960 万 vs 56 万、点赞约 436 万 vs 28 万、评论约 25.6 万 vs 2.78 万。旧产品/测试/文档连续数轮全用旧通道。
- **同源自证≠验证**：旧榜单“9 万收藏”与标准 pack 的约 9 万吻合，曾让团队否定原生约 147 万；两者同属旧通道。必须用真实 App 流量/截图作为独立真值。
- **用户说与 App 不一致，先抓 App 实际请求**（Frida OkHttp 全响应）+ 同刻截图对照；不要先归因“动态数据”，也不要只改用户截图那一项。
- **按字段合并通道**：原生负责评分/热度/播放/收藏/分集列表；标准 pack 负责 `rec_tags` 追更原文、`video_origin_book` 原著关系（原生 `record_info` 可能返回无关推荐书）。每字段带 source。
- **指标语义以 App 文案为准**：“追更”只认 `rec_tags`“共XX万人在追”，任何 `followed_cnt` 都不能冒充追更；`series_play_cnt`（累计播放）与 `hot_score`（热度）分开；评分在 `detail_rec_tags` 文本里。
- **聚合先核单元与真值**：累计点赞用原生每集 `video_list[].digged_count` 求和；累计评论要逐集调用真实 App 评论接口 `comment/list/<video_id>/v1` 取 `common_list_info.total` 求和（210 集约 25.6 万，首次约 15s，缓存 600s，Web 异步/CLI 子命令/MCP opt-in，带 fetched/total/complete）；用 series_id 得到的空值、详情 `comment_count=0`、旧聚合 2.78 万都不是总数。
- **未知不补位**：`share_info.share_cnt=0` → 累计分享 `null`“未下发”；DEX 有 `CommentListExtra.scoreCnt`、KMP 点评 ViewModel、“人点评/不足50人点评”文案，但匿名 `extra.score_cnt=0`、系列级构造请求 `103001 参数错误`、当前页面未实例化该面板 → `rating_count=null` 并要用户提供入口截图；不拿评论数/收藏数/粉丝数冒充。
- **缺失≠0**：`video_list[].comment_count` 全 0 但真实评论很多；先换单元/端点验证。
- **同系列全部季**：`book_pack_fields.album_series_ids`（实测 17 个 series_id）+ 原生 `multi_video_detail/preload/v1` 批量详情；实际 17 季（序号 1–16、18），序号 17 未下发不补造；`album_detail` 传 `related_album_id` 会 `101001 合集已下架`。缓存共享时按请求对象重标 `is_current`（曾有标错当前季的 bug）。
- **播放按真实 App 流量走单视频 `video_model/v1`**：原生签名下 `multi_video_model/preload/v1` 曾返回 HTTP 200 空体；签名侧车 `_FAILED` 曾永久锁死直到重启 → 改 2s 重试/会话重连；模型缓存不得超过 `expire_time`；真实可播要验证 `<video>` readyState/duration/Range。
- **性能翻车**：全局 `CLIENT_LOCK` + 启动预抓 15 部详情（约 40.86s）阻塞全部接口；排行错用慢主机（`reading.snssdk.com` 本机 4.22s vs App API5 0.11s）→ 去阻塞锁、API5 主机、120s 缓存、发现按 `offset/limit` 20 条轻量卡片 + IntersectionObserver 下滑、标题在封面下；刷新只清缓存返回。
- **数据清洗真实坑**：康熙部首 `⼋/⼭`→`八/山`（保留全角标点）；`.heic`/`:400:0` 封面转可显示 CDN `.image`；`category_schema` 字符串化 JSON；评论 `Common/common` 大小写差异与 `sub_reply`；`sub_title_list` 用 `·` 拆完整标签（旧代码只取第一段丢演员/角色词）；精确人数用千分位整数（曾被“万”缩写显示成“精确 9.1 万”）。
- **动态/AB 与多别名**：同一 book_id 两个长名、同一指标不同时刻不同值；测试接受真实候选/断言范围关系，不硬编码单一长名/数值，不把“动态”当解释一切却不给当前抓包。
- **绿色测试不等于对**：六轮中自动化多次全绿仍错用旧通道；必须补 App 对齐门禁和每个用户反馈的回归断言（最终 151/151 并不替代该门禁）。
- **诚实挂账 + 同步全链路**：每轮修改同步核心/CLI/Web/MCP/Skill/文档/测试/安装副本并重启验证 Web（新 PID/health + 新版本 query）；未取得的点评人数/分享/字幕在交付时单列未知与下一步所需用户输入；旧结论标 superseded。

### 11.2 fanqie 7.4.9.32 + 第二轮优化追加的硬教训（2026-12-24）

- **“旧接口还能用”不等于“用了新 APK 的新增/最优接口”**：新 APK 的书评 KMP 路由 `POST /novel/commentapi/comment/list/<book_id>/v1/` 匿名可取正文、`score_cnt`、`total`；旧版本的失败入口（e77.n0）导致“评论需登录”的旧结论，外推到新 APK 就是返工。换 APK 先做路由/调用链/字段三向 diff（见 §1.2）。用户追问“为什么之前没用到”本身就是漏审信号。
- **读主机换新、下载链保留旧**：阅读/榜单/详情/搜索/书评 `api5-normal-sinfonlinea`；下载链 `official_api.HOST` 继续 `sinfonlinec`。同参数 A/B 有数据再切；旧 `reading.snssdk.com` 约 4s/SSL EOF 是早期卡顿根源之一。
- **缓存只解释热命中**：`Discovery.cached` 进程内 TTL（30–600s、`refresh=1` 绕过、命中深拷贝）+ 同 key single-flight；冷 0.23–2.6s、keep-alive 热 0.5–1.6ms。第一轮之前只有分类树/书评等局部缓存，榜单/详情/搜索/推荐每次都回源。报告冷/热分列并写测量方法，别报成“接口变快 300 倍”。
- **第二轮优化落地**：`/api/book/overview` 聚合 detail+首屏评论+书架状态（服务端 2 线程并行）；静态资源 gzip+ETag+304+版本化 `immutable`；JSON ≥1KB gzip；`/api/health` 带缓存统计。弹窗冷路径 0.573s→0.392s；热路径同量级，主要收益是少一次请求与少一次 DOM 重建。
- **弹窗闪烁根因**：`renderModal()` 全量 innerHTML + `.modal-card` 的 `modal-in` 入场动画在 open/detail loading/detail done/comments done 被重播，浏览器探针 650ms 内 3 次 `animationstart`。修复 `modalShellHtml()` 一次挂载 + `updateModalRegions()` 增量 patch（封面 `<img>` 不重建）；恢复后 `modal-in` 1 次、同一 `.modal-card` 节点，切排序/加载更多仍 1 次。泛化做法见 §8.2 与 §9 第 9 条。
- **验证与证据**：fanqie 第二轮 离线 14 + live 29 + Web 62 + MCP 6 = **111 项通过**；证据 `research/audit/new_apk/web_smoke_run_round2.txt`、`live_smoke_run_round2.txt`、`mcp_test_run_round2.txt`、`web_cache_bench_round2.json`；`research/bench_web_cache.py` 可复跑冷/热与聚合对比。

## 12. 参考

- `references/fanqie-case-study.md`：fanqie-api（小说，2026-12-15→24）完整案例、数字、时间线、证据索引与复用点；第 8 节含 7.4.9.32 新接口/主机/缓存真相/弹窗闪烁/第二轮优化。
- `references/kylin-read-case-study.md`：kylin-read-api（红果免费漫剧，2026-12-22→23）六轮返工：通道错用、指标口径、同系列/原著、性能与验证复盘。
- `references/dsh-integration.md`：DSH skill 发现、MCP bundle/manager line、Connectors 页面与常见“看不到”的诊断。
- `references/delivery-checklist.md`：交付勾选清单（含 G 节“数据通道与 App 对齐”门禁）。
- 已完成案例（外部门径，只作模板/证据参考，不属于新目标）：
  `<旧 fanqie-api 项目根>\README.md`、`API_REFERENCE.md`、`AUDIT_REPORT.md`、`MCP_AND_SKILL.md`、`fanqie_api.py`、`fanqie_cli.py`、`web_server.py`、`fanqie_mcp.py`、`tests/`、`skill/`、`dsh-bundle/`。
