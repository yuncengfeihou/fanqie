# 番茄小说 Agent 标准版（MCP）

版本 **1.2.2** · MCP 服务 **fanqie-api 0.5.2** · 仅匿名公开数据 · 仅 Python 标准库

本包是给支持 MCP 的第三方 Agent 使用的**标准版**：一个 stdio MCP 服务（P1/P2 最终共 15 个工具）加一份只讲 MCP 用法的 Skill。
它**不包含 CLI、Web、运行源码仓库或备用执行脚本**；解压后的 `fanqie-agent/` 目录即可独立运行。

## 包内结构

| 路径 | 用途 |
|---|---|
| `mcp/fanqie_mcp.py` | MCP stdio 服务入口（随包依赖在此目录） |
| `.mcp.json` | 只声明一个名为 `fanqie` 的 stdio 服务；启动参数指向 `mcp/fanqie_mcp.py` |
| `skills/fanqie-novel/SKILL.md` | 唯一的 Skill 文件：只提供 fanqie MCP 使用指南 |
| `manifest.json` | 文件清单、字节数、SHA-256、版本 |
| `THIRD_PARTY_NOTICES.md`、`licenses/GPL-3.0.txt` | 来源说明与许可 |

## 安装（约 2 分钟）

1. 把 `fanqie-agent.zip` 解压到任意可写目录。路径可以含中文和空格。
2. **配置 MCP**：宿主支持 `.mcp.json`（`mcpServers` 格式）时导入包根这份配置；否则在宿主的 MCP 配置里添加同样的一项：

   ```json
   {
     "mcpServers": {
       "fanqie": {
         "type": "stdio",
         "command": "python",
         "args": ["-X", "utf8", "mcp/fanqie_mcp.py"]
       }
     }
   }
   ```

   - **工作目录必须是解压后的 `fanqie-agent/` 包根**（`.mcp.json` 中的相对参数基于它）。若宿主不会自动设置工作目录，请在宿主的服务器配置里把 cwd 设成包根，或使用宿主提供的运行期工作区根变量/完整路径指向该包根；不要把随包配置改成某台机器的绝对路径。
   - `python` 须在宿主的 PATH 中（Windows 用 `python -X utf8` 启动；也可按环境写成 `py` 等命令）。要求 Python 3.10+。
   - 不依赖 `PYTHONPATH`、`FANQIE_API_HOME` 或原项目源码。服务器用自身文件位置加载 `mcp/` 里的依赖。
3. **启用 Skill**：把 `skills/fanqie-novel/` 整个目录复制到宿主的 Skill 发现根（例如 DSH 的 `<profile 或用户技能根>/fanqie-novel/`）。本包只提供 `fanqie-novel` 这一份指南。若曾安装兼容 Skill `fanqie-novel-api`，请先停用它，**不要同时启用两份番茄 Skill**。
4. 新建会话/重连 MCP，确认工具列表中出现了归属于 `fanqie` 的工具（DSH 中显示为 `mcp__fanqie__catalog` 等 15 个）。

### 宿主配置与验证状态

- **DeepSeek Harness（DSH）**：桌面 profile 内通过 `@local/fanqie-mcp` 配置包（见项目 `dsh-bundle/fanqie-mcp/`）接入；这是本包服务的 DSH 模板，独立于本归档的通用 `.mcp.json`。DSH 同时只启用一个 `fanqie` 服务。P0 的 DSH 接入记录为历史，已由 FQ-AGENT-002 取代；1.2.1 的 DSH 新会话/连接器、共享 GUI 与安装副本补验状态以 [1.2.1 返工报告](docs/AGENT_P1_P2_REWORK_1.2.1.md) §8 及项目 `research/audit/agent_p1_p2/rework_1.2.1/host/` 的实况为准，受阻项如实标受阻、不记通过。
- **第三方宿主**：正式包直连 stdio 已验证 0.5.1、15 工具与 `catalog`；1.2.0 曾因隔离环境未登录导致真实 Codex CLI 0.177.4 自然语言场景受阻（历史记录保留）。1.2.1 在默认 `CODEX_HOME` 可用登录态下重测（不复制凭据、不改全局配置），五场景实际结果、命令与退出码以 [1.2.1 返工报告](docs/AGENT_P1_P2_REWORK_1.2.1.md) §8 为准。其它宿主未逐一实测，按各自文档以包根为 cwd 导入 `.mcp.json` 或等价配置。

## 自检

在能调用宿主工具的新会话里依次验证：

1. 列出 MCP 工具：应有 15 个（`catalog`、`app_rank`、`web_rank`、`categories`、`app_category_books`、`web_category_books`、`recommend`、`search`、`book_detail`、`batch_book_detail`、`book_comments`、`local_bookshelf`、`download_book`、`export_books`、`download_job`）。
2. 调 `catalog`：应返回 `server.version = "0.5.2"`、10 个分组、65 个 App 榜单 key（只是目录，不代表逐榜联网成功）。
3. 调一次 `app_rank(rank="app_recommend", limit=3, pages=1, detail="brief")`：返回 3 本书与 `pagination`。
4. 对不存在的工具/非法参数应得到 `isError` 或协议错误，随后 `catalog` 仍可调用；正常运行时 stdout 只应有 JSON-RPC 行，日志只在 stderr。

也可以用一个支持 stdio 的最小 MCP 客户端，按上面的 `.mcp.json` 以**包根为 cwd** 启动 `python -X utf8 mcp/fanqie_mcp.py`，发送 `initialize`、`tools/list`、`tools/call`。无需、也不应安装或运行本包之外的 CLI。

## P1 连续分页、快照导出与后台任务

- `search` / `book_comments` 支持 `pages=1..10`。`pages=1` 保持旧结构；多页分别返回顶层 `books` / `comments`，并带 `count` 与 `page_summary`，停止原因在 `page_summary.stop_reason`，续查参数在 `page_summary.resume`。非空 `resume` 必须连同原查询参数一起续查。**1.2.1 起**每页合并后先检查循环/停滞/空页/无新增/缺续页状态，再判断页数上限：`0→A→0` 在 `pages=2`、非零初始/多节点循环与原地停滞均返回 `stop_reason="stalled"`、`partial=true`、`resume=null`，保留已取得书评，且不额外请求确认页；正常 `page_limit` 的 `resume` 只指向未访问状态，`exhausted` 清空 `resume`。`search(mode="suggest")` 省略 `pages`、显式 `pages=1` 与 `prepare_export=false` 等价（一次上游请求），仅多页/导出被拒绝。
- `prepare_export=true` 支持 `app_rank`、`web_rank`、`app_category_books`、`web_category_books`、`search(mode="books")`、`recommend(source="book")` 与 `batch_book_detail`，不支持 `book_comments`。它只创建同进程内存快照；随后用 `export_books(snapshot_id, format="json"|"csv", filename, overwrite=false, allow_partial=false)` 导出。快照限 **1000 行 / 4 MiB / 8 份 / 10 分钟**，正常空结果可导出，部分结果须显式 `allow_partial=true`；超限不截断、不写文件。**1.2.1 起**六个列表来源的快照只由本次实际返回的、已按 `detail` 裁剪的 `books` 建立：省略/`brief` 未返回的 `word_count`/`read_count` 在 JSON 导出中为 `null`、CSV 中为空单元格，不从内部完整对象补回；合法零值、书号原样、顺序与重复关系保持，导出不联网、不补详情；导出在途若快照被淘汰则拒绝写文件。单页导出 `resume` 与 `page_summary.resume` 相同（尾页/缺下一状态为 `null`），`web_rank` 接受显式 `rank_version=""`，`app_category_books` 的 `resume` 保留全部过滤参数。

- **1.2.2**　礼物榜按 `page_index` 翻页。单页正常取到书目且还有后页时，`prepare_export=true` 返回可直接导出的快照，`page_summary.resume` 指向下一页。普通榜仍按 `offset` 翻页。可选参数缺失时省略该键，续查时不要传入 `null`。
- `download_job` 使用 `FANQIE_JOB_DIR` 或 `mcp/jobs/`，单工作线程、最多 5 个排队；同书同参数去重，冲突拒绝。任务状态与错误均为稳定代码，不保存正文、绝对路径或异常原文；重启后遗留非终态标记 `interrupted`，不自动续跑。

## P2 字段投影与批量详情

- `book_detail(fields=[...])` 仅允许 `book_id/fields/include_comments`，按白名单与调用方顺序投影；`book_id` 始终保留，缺失为 null、零值保留。
- `batch_book_detail` 接受 1–20 个字符串书号，按去重前长度限额、首次出现顺序去重，并返回 `input_indices` 与 `ok/partial/failed` 计数。统计字段按需请求，显式 `include_comments=false` 与已选统计冲突时在联网前拒绝。
- 默认字段组为 `book_id,title,author,category,status,score,score_count,comment_count`；规模字段组为 `word_count,word_count_text,read_count,read_count_text,read_count_all,all_bookshelf_count,chapter_count`；时间字段组为 `created_at,updated_at,updated_at_source,last_chapter_update_at,first_online_at,finished_at`。`prepare_export=true` 仅生成已选字段快照，部分结果需显式 `allow_partial=true` 才能导出，全批失败不生成快照。

## 数据目录、共享与写入副作用

- **只读网络工具**：`catalog`、`app_rank`、`web_rank`、`categories`（含 `app_category_books` / `web_category_books`）、`recommend`、`search`、`book_detail`、`batch_book_detail`、`book_comments` 只做网络读取，不写业务文件（运行期会创建匿名设备缓存 `.cache/device.json`）。
- **会写本机文件的工具**：
  - `download_book`：写一个独立 TXT（默认不覆盖已有文件，`overwrite=false`）。
  - `export_books`：把已授权的查询快照导出为 JSON/CSV；默认不覆盖，只有显式 `overwrite=true` 才替换。
  - `download_job`：提交/读取/列出/取消后台单书下载；提交成功只表示受理，文件以任务 `succeeded/partial` 状态为准。
  - `local_bookshelf`：`list/get` 只读；`add` 写本地书架索引与元数据快照；`save_offline` 下载 TXT 并关联到已有书架条目（协议默认 `overwrite=true`，执行前请按用户意图显式传 `overwrite=false`；仅用户明确允许覆盖时传 `true`）；`remove` 删除索引与元数据快照，**保留已下载的 TXT**。
  - 本地书架不是平台账号书架；`add` 只是元数据快照，和下载 TXT 是两次独立保存。只要求分析时不要调用任何写入工具。
- **默认位置**（均相对 `mcp/` 目录，即服务脚本旁）：书架 `mcp/bookshelf/`（`shelf.json` + `snapshots/`），TXT `mcp/downloads/`，查询快照导出 `mcp/exports/`，后台任务状态 `mcp/jobs/`。运行后生成的 `.cache/`、`bookshelf/`、`downloads/`、`exports/`、`jobs/` 不属于发布包。
- **共享配置**（跨入口、跨工作目录共享同一份数据时推荐）：由宿主在运行期注入**同一个绝对路径**
  - `FANQIE_BOOKSHELF_DIR`：本地书架目录；
  - `FANQIE_DOWNLOAD_DIR`：TXT 下载目录（`download_book` 与 `local_bookshelf(save_offline)` 都生效）；
  - `FANQIE_EXPORT_DIR`：查询快照 JSON/CSV 导出目录（`export_books` 没有显式目录参数）；
  - `FANQIE_JOB_DIR`：后台任务状态目录（`download_job.output_dir` 只决定 TXT 输出，不改变状态目录）。
  
  优先级：工具显式参数（`output_dir`） > 共享环境变量 > 上述默认。**相对环境变量值按 MCP 进程的当前工作目录解析**；MCP 的显式相对 `output_dir` 沿用历史语义，相对服务器目录（`mcp/`）解析。不设置共享变量时不承诺跨安装/跨工作目录自动共享。
- 同一目录的多进程访问只保证**顺序写入后可互读**，不是并发写保证；不要让两个进程同时改同一书架。
- **离线状态与旧文件保留（R1/1.2.0 修复）**：`offline.status`/`offline.attempt` 是本次尝试，`offline.last_success` 独立保存上次成功保存的 TXT 元数据；私有路径 `_path` 只存在本地私有 `shelf.json`，工具/API 返回从不暴露。首次失败没有成功文件；已成功后再次 `save_offline(overwrite:false)` 因同名冲突或上游异常失败时状态为 `failed`（不冒充成功），但上次成功 TXT 和书架关联保留，原文件字节不变且仍可下载。只有显式 `overwrite:true` 且成功写入才替换并回到 `ready`。默认值未改变。
- **原子写入与错误脱敏（第二至四轮 A12/A16）**：TXT 先写目标同目录的唯一临时文件，写入、刷新、关闭成功后才原子提交；写入中断、磁盘不足或提交失败会清理临时片段并完整保留旧文件，`overwrite=false` 仍原子防覆盖。仅公开书架的错误、异常与历史诊断字段处理本地路径：新系统异常按类型/错误码转译为安全原因与重试提示，历史诊断无法可靠判断边界时整条降级为安全提示；书名、分类、简介、标签等业务数据保持原文。显式下载成功结果仍返回 `download.path`。
- **目录提示边界**：`local_bookshelf.list` 返回的 `storage` 与 add 的 snapshot `storage` 按实际配置计算（通常为相对显示/目录末级名，不回显用户绝对路径），`storage_id` 是稳定逻辑标识；自定义目录时不会再说文件位于默认 `bookshelf/`。`remove` 只说已下载 TXT 保留在原位置，不声称位于 `downloads/`。

## 更新与回滚

- 先停用宿主里的 MCP 连接，备份上一份解压目录与共享数据目录（若使用默认 `mcp/bookshelf`、`mcp/downloads`、`mcp/exports`、`mcp/jobs`，覆盖/删除前先单独备份），再解压新版本；不要删除或覆盖用户数据。
- 更新后重连 MCP，用 `catalog` 的 `server.version` 核对版本；Skill 有新内容时同步替换 `skills/fanqie-novel/SKILL.md`。
- 回滚：停用当前连接，换回上一份解压目录/旧版 Skill，保持 `FANQIE_BOOKSHELF_DIR`、`FANQIE_DOWNLOAD_DIR`、`FANQIE_EXPORT_DIR`、`FANQIE_JOB_DIR` 指向同一数据目录，重连后验证 `catalog`、`app_rank`/`book_detail` 与书架读取。更新只切目录指向，不自动复制、搬运、清空旧数据。
- 若使用 DSH bundle：用宿主支持的插件方式安装/重载；同一宿主不要同时启用独立 `.mcp.json` 注册和 DSH bundle 里的同名 `fanqie` 服务。

## 故障排查

| 现象 | 处理 |
|---|---|
| `ModuleNotFoundError` / 找不到 `fanqie_paths` 等 | cwd 不是包根，或包不完整；核验 `manifest.json` 的哈希后重新解压。不要从原源码目录补文件。 |
| 工具列表为空或还是旧版本 | 在宿主里启用/重连 `fanqie` 服务并新建会话；核对 `initialize`/`catalog` 的 `0.5.2`。 |
| Skill 不可见或与另一份同时触发 | 确认只安装 `skills/fanqie-novel/SKILL.md`（frontmatter `disable-model-invocation: false`），停用 `fanqie-novel-api` 兼容 Skill。 |
| `isError: true` | 参数错误按文本修正后重试；上游失败/空结果/部分结果如实向用户报告，不要切换到其他数据源或脚本。 |
| 工具写到了意料之外的目录 | 检查宿主注入的 `FANQIE_BOOKSHELF_DIR`/`FANQIE_DOWNLOAD_DIR`/`FANQIE_EXPORT_DIR`/`FANQIE_JOB_DIR` 和本次 `output_dir`；相对环境变量以进程 cwd 为基准，任务状态目录与 TXT 输出目录相互独立。 |

## 真实限制与未完成验收

- 查询快照只在当前 stdio 实例内有效：最多 8 份、10 分钟过期，每份最多 1000 行且紧凑 UTF-8 JSON 不超过 4 MiB；超限不截断、不写文件。正常空结果可导出空数组或仅表头；部分结果默认拒绝，须显式 `allow_partial=true`。
- 后台任务不跨进程继续执行：重启后未结束任务记为 `interrupted`，不会自动续跑；任务状态目录只允许一个活跃调度者，TXT 输出目录由 `output_dir`/`FANQIE_DOWNLOAD_DIR` 单独决定。
- 仅匿名公开能力；不包含登录/付费/验证码绕过或登录后写操作。动态数据可能随时间变化；仅用于个人学习、研究与备份，遵守版权。
- 1.2.0 曾因隔离环境未登录导致真实 Codex CLI 自然语言两场景受阻（历史）；1.2.1 的 Codex、DSH 新会话/连接器与真实浏览器最终状态以 [1.2.1 返工报告](docs/AGENT_P1_P2_REWORK_1.2.1.md) 与 `research/audit/agent_p1_p2/rework_1.2.1/host/` 为准，受阻项不记通过，P0 历史记录已由 FQ-AGENT-002 取代。

许可与来源见 `THIRD_PARTY_NOTICES.md` 和 `licenses/GPL-3.0.txt`。
