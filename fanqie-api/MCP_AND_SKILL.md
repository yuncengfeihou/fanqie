# 把番茄小说 API 当作 MCP 或 Skill（CLI）使用

首次使用可先看[工作区快速入门与第三方 Agent 接入](../README.md)。下文命令以产品目录 `fanqie-api/` 为起点，另有说明时以所在章节为准。

本项目的接口能力可接入 DSH/其它 harness，**使用同一套后端代码**：项目根是权威源，skill 与 MCP bundle 的随包副本由 `tools/build_agent_packages.py` 同步生成；匿名后端语义一致，不需要启动 Web 服务。**2026-12-25 P0 签收后扩展（FQ-AGENT-002；P1/P2 已完成并 R02 修复为 1.2.2 / MCP 0.5.2）：在既有 12 个工具基础上新增 `export_books`、`download_job` 与 `batch_book_detail`，共 15 个工具；交付标准版 `fanqie-agent.zip`（MCP + 纯指南 Skill `fanqie-novel`）和兼容版 `fanqie-cli-skill.zip`（自包含 CLI Skill `fanqie-novel-api`，仅无 MCP/明确 CLI 时使用）；两个 Skill 不同时启用。** R02 修复礼物榜单页导出及可选续页参数，详见 [1.2.2 验收记录](docs/FANQIE_AGENT_P1_P2_ACCEPTANCE_1.2.2_R03.md)。历史详情见后续章节与 [P0 交付报告](docs/AGENT_DELIVERY_REPORT.md)（历史记录，已由 FQ-AGENT-002 取代）。

| 形态 | 入口 | 当前状态（2026-12-25 更新） |
|---|---|---|
| **MCP（stdio）** | `fanqie_mcp.py`、`.mcp.json` | 仅 Python 标准库的 MCP 服务 **0.5.2**；P1/P2 共 **15 个工具**；所有路径可相对 |
| **Agent 标准版（推荐）** | `dist/fanqie-agent.zip`、`skills/fanqie-novel/SKILL.md` | MCP 0.5.2 + 唯一纯指南 Skill（无 CLI/Web）；通用 `.mcp.json` 以解压根为 cwd |
| **Agent 兼容版（按需）** | `dist/fanqie-cli-skill.zip`、`skills/fanqie-novel-api/` | 自带完整运行核心的 CLI Skill；**仅在无 MCP 或用户明确选择 CLI/批处理时**使用 |
| **DSH 配置包** | `dsh-bundle/fanqie-mcp/` | bundle 源已同步 0.5.2 核心与 **15 个工具**；`serverName=fanqie`，即 `mcp__fanqie__*`；使用相对命令/参数/cwd |

> 重要：MCP/Skill 只改变“调用封装方式”，数据范围仍是匿名 App/Web 接口。登录态写操作、发表/回复书评、作者后台、他人书架/“小黑屋”等限制见 [AUDIT_REPORT.md](AUDIT_REPORT.md)、[docs/APK_74932_REVERSE_AUDIT.md](docs/APK_74932_REVERSE_AUDIT.md) 与 [docs/SHELF_AND_PERFORMANCE_AUDIT.md](docs/SHELF_AND_PERFORMANCE_AUDIT.md)。

---

## 一、MCP 服务

### 直接运行

MCP 客户端按 stdio 启动它（不是给人直接执行的交互式程序）。在项目根目录用相对路径即可：

```powershell
python -X utf8 fanqie_mcp.py
```

- 传输：`stdio`，逐行 JSON-RPC 2.0；不绑定端口、不发网络监听。
- 依赖：Python 3.10+，仅标准库；需要访问与 CLI 相同的番茄域名。`command` 用 PATH 中的 `python`（或按环境改为等价命令），不要在配置里写用户/项目绝对路径。
- 协议：支持 `2025-11-25`、`2025-06-18`、`2025-03-26`、`2024-11-05`、`2024-10-07` legacy 协商。新 SDK 先发 `server/discover` 探测时，服务返回 `-32601`，SDK 按规范回退到 legacy 并正常工作（已用 DSH 的 `@modelcontextprotocol/client` 2.2.0 实测）。
- 环境变量：`FANQIE_MCP_DEBUG=1` 可把调试日志写到 stderr；正常模式 stdout 只有协议消息。匿名设备缓存仍在项目的 `.cache/device.json`。
- **读写边界与目录（准确版）**：`local_bookshelf` 的 `list/get` 不写入（只读本地索引/快照）；`add` 会写索引与元数据快照；`remove` 会删除索引/元数据快照，**不会删除已下载 TXT**（提示只说“保留在原位置”）；`save_offline` 会下载并写入 TXT、更新索引/离线关联；`download_book` 也写 TXT；查询工具上的 `prepare_export=true` 只创建内存快照，`export_books` 只负责导出并写 JSON/CSV；`download_job` 的 submit/cancel 写任务状态并可能触发后台 TXT 下载，get/list 只读；其余工具是只读网络调用（缓存/匿名设备状态按各自实现处理）。
- **目录解析（P0/P1/P2）**：TXT 为 `output_dir`（显式） > `FANQIE_DOWNLOAD_DIR` > 脚本旁 `downloads/`；书架用 `FANQIE_BOOKSHELF_DIR` > 脚本旁 `bookshelf/`（MCP 无显式书架参数）；导出用 `FANQIE_EXPORT_DIR` > 脚本旁 `exports/`（`export_books` 无目录参数）；任务状态用 `FANQIE_JOB_DIR` > 脚本旁 `jobs/`（`download_job.output_dir` 只决定 TXT 输出）。环境相对值按进程 cwd 解析；MCP 显式相对 `output_dir` 仍相对服务器目录。未设置环境变量时保留原默认，不承诺自动共享。**提示字段**：`local_bookshelf.list`/Web `/api/bookshelf` **列表**的 `storage`/`store` 是按实际配置得到的相对显示名（在 cwd 内为相对路径，外部目录只显示末级名，不回显用户绝对目录），并附 `storage_id=local_bookshelf.index`/`local_bookshelf.snapshot` 作为稳定逻辑标识；默认无环境变量才展示 `bookshelf/shelf.json`，自定义目录不再误报默认位置；移除/卸载只提示“原 TXT 仍保留在原位置”。
- **离线保存与失败（R1）**：协议默认 `download_book overwrite=false`、`local_bookshelf(save_offline) overwrite=true` 保持不变；标准 Skill 要求两者都显式传 `overwrite:false`。`offline.status` 与 `attempt` 只表示本次尝试，`last_success` 保存上次已成功验证的 TXT 元数据（私有 `_path` 仅在书架索引，公开结果一律剥离）。首次失败不伪造成功字段；已成功后同名冲突（overwrite=false）或上游异常失败时显示 `status=failed` 且**仍保留并可取回上次可用 TXT**，显式 `overwrite=true` 且成功才更新关联为 `ready`。
- **原子写入与公开错误脱敏（第二至四轮 A12/A16）**：TXT 先写目标同目录的唯一临时文件，完成写入、刷新、关闭后才原子提交；写入中断、磁盘空间不足或提交失败都会清理临时片段，旧成功文件逐字节保留，只有提交成功后才更新成功元数据。`overwrite=false` 仍原子防覆盖。仅公开书架的错误、异常与历史诊断字段（含嵌套 `attempt.error`/历史消息）处理本地路径：新系统异常按类型/错误码转译为安全原因与重试提示，历史诊断无法可靠判断边界时整条降级为安全提示，不再逐个补标点正则；书名、分类、简介、标签等业务数据保持原文。显式 `download_book` 成功结果的 `download.path` 合同不变。

### 已安装的 DSH 配置包

当前 profile 中已有 `@local/fanqie-mcp` 配置包（源文件在 `dsh-bundle/fanqie-mcp/`）：

- `cordis.patch.yml` 插入一条 `@deepseek-ai/dsh-mcp-manager/server` 服务器行（行 id `mcp-server-fanqie`），由 DSH 内置 MCP 管理器托管：`serverName: fanqie`、`transport: stdio`、`command: python`、`args: ['-X','utf8','fanqie_mcp.py']`、`cwd: node_modules/@local/fanqie-mcp`。**全部相对**：bundle 随包携带 `fanqie_mcp.py`、`fanqie_api.py`、`official_api.py`、`pua_tables.json` 等核心依赖；`plugin_manager install_bundle` 会把 bundle 链接到 profile 根 `node_modules/@local/fanqie-mcp`，Host 的 cwd 是 profile 根，所以相对 cwd 可定位。
- 这样它不仅作为模型工具生效，还会出现在 **插件 → 连接器 → 自定义 MCP 服务器** 中，可查看、开关、编辑（设置超时等）和测试连接。之前用直接 `@deepseek-ai/dsh-mcp-client` 行的版本虽然模型能调用，但不会被连接器页面的“自定义 MCP 服务器”列出；现已改用 manager/server 行。
- `toolCallTimeoutMs: 600000`，给整本下载留时间。`locale/en.json`、`locale/zh.json`、`docs/DETAIL.md`、`icon.svg`、`licenses/GPL-3.0.txt` 为 DSH 包展示/许可信息。
- 在 DSH 中工具名形如 `mcp__fanqie__catalog`。2026-12-21/22 曾实测调用 `mcp__fanqie__catalog` 与 `mcp__fanqie__app_rank`；profile 的 `cordis.patch.yml` 若通过连接器开关写入了 `disabled: true`，需要在 Connectors 里把 `fanqie` 开关打开（或清除该覆盖）后才会重新连接。**2026-12-24 P0 版本/连接器/真实调用实测见交付报告（P0 历史记录，已由 FQ-AGENT-002 取代）。**
- 包里的 `files` 列表必须包含随包 Python/数据文件（含 `fanqie_paths.py`、`licenses/GPL-3.0.txt`）；否则打包分发时只带 JS/metadata 会缺核心依赖或漏许可。

重新/手动安装（新 profile 或移动项目后）：

1. 先在项目根运行 `python -X utf8 tools/build_agent_packages.py`，自动把项目根核心与许可同步进 bundle 并同步 `package.json` 版本/文件列表（**不要手工只改生成副本**）。
2. 在项目根使用 DSH 的 `plugin_manager action=install_bundle target="<项目根>/dsh-bundle/fanqie-mcp"`（target 按该 harness 要求传项目根的相对或绝对目录）。`@local/fanqie-mcp` 被安装/链接后，`:path` 中的 `cwd: node_modules/@local/fanqie-mcp` 就相对 profile 根成立；**不需要按机器改脚本路径**。如果换了项目目录，重新安装/更新链接即可。
3. 新会话里确认出现 `mcp__fanqie__*` 工具；先调 `catalog`，再调其他工具。若只改动了 source 文件，用 `set_bundle enabled=false` 再 `enabled=true` 重载；若连接器里存在 `mcp-server-fanqie: disabled: true` 的覆盖，先在 Connectors 把开关打开。

> 注意：已连接的 MCP 进程在修改 `fanqie_mcp.py` 后不会自动重启；如遇代码更新，可在 DSH 里重连/重启会话，或让 plugin manager 重新加载包。普通用户只使用当前版本无需操作。

通用的其他 MCP 客户端配置（采用 `mcpServers` 格式的 harness，可参考/复制项目根的 `.mcp.json`）：

```json
{
  "mcpServers": {
    "fanqie": {
      "type": "stdio",
      "command": "python",
      "args": ["-X", "utf8", "fanqie_mcp.py"]
    }
  }
}
```

这是一份**相对路径**配置：客户端需要在项目根为工作目录启动 MCP（服务器脚本自己用 `Path(__file__)` 找同目录的 `fanqie_api.py` 等）；不要写死本机路径。若某 harness 不支持 `cwd` 或从别的位置启动，请把它的工作区/项目根变量填到 args 前，或先进入项目根；`fanqie_mcp.py` 只用标准库，依赖在项目根/`dsh-bundle/fanqie-mcp/` 均齐备。`python` 需在 PATH 中（命令名按环境替换为 `py` 等）。

### Antigravity 插件（本机已安装）

项目源码 `antigravity-plugin/fanqie-novel/` 是 Antigravity 原生插件包：`plugin.json`、`mcp_config.json`、`skills/fanqie-novel/SKILL.md` 及随包 MCP 核心（由 `tools/build_agent_packages.py` 同步）。本机已复制到 `~/.gemini/config/plugins/fanqie-novel/`，Antigravity 会自动发现并启用；不需要修改全局 `mcp_config.json`。

- `mcp_config.json` 只声明 `fanqie` 一个 stdio 服务：`command: python`，`args: ["-B","-X","utf8","${PLUGIN_ROOT}/fanqie_mcp.py"]`；运行数据目录通过 `${PLUGIN_DATA}` 注入到 `FANQIE_BOOKSHELF_DIR`、`FANQIE_DOWNLOAD_DIR`、`FANQIE_EXPORT_DIR`、`FANQIE_JOB_DIR` 与 `FANQIE_DEVICE_CACHE`，不写入插件目录。
- 侧边栏面板位于 `sidecars/status/`（`sidecar.json` + `main.mjs` + 原生 JS/CSS）：只读显示 MCP/插件状态、本地书架、后台下载任务、下载 TXT、数据目录与本地 Web 状态；快捷入口把指令发送到当前/新对话，由 Agent 调用 MCP 工具，不直接修改数据。
- 更新：在 `fanqie-api/` 根运行 `python -B -X utf8 tools/build_agent_packages.py --sync-bundles` 同步生成副本（不改 `dist/`），再复制 `antigravity-plugin/fanqie-novel/` 到 `~/.gemini/config/plugins/fanqie-novel/`；`--check` 会校验插件副本与权威源一致。
- 同一宿主只启用 `skills/fanqie-novel/SKILL.md` 这份标准 Skill，不要同时安装兼容版 `fanqie-novel-api`。新会话或重载后在 Antigravity 的 **Additional Options (...) > MCP Servers** 确认 `fanqie` 已连接并列出 20 个工具。

### MCP 工具表（当前候选 20 个，2027-01-01；1.3.0 签收时 18 个）

| 工具（DSH 前缀 `mcp__fanqie__`） | 参数要点 | 返回/用途 |
|---|---|---|
| `catalog` | 无 | 7.5.1.32 小说 11 榜（`complete_*`）、旧 65 榜、广场/书圈 tab、Tab/来源映射与翻页提示。**建议首先调用** |
| `app_rank` | `rank`、可选 `group/offset/limit/pages(1–10)/page_index/category_id/session_id/detail/include_categories/prepare_export` | App 榜单（含分类子榜、听书/知识/经典/特色/礼物）；`pages>1` 自动连续翻页并去重；`detail=brief` 默认只回核心字段，`full` 保留全部归一化字段；`prepare_export=true` 生成快照 |
| `web_rank` | `category`（数字或中文名）、`gender`、`rank_type(reading/new)`、`offset/limit/rank_version/detail/prepare_export` | Web 阅读榜/新书榜 + 总数；支持单页快照 |
| `categories` | `source(web/app_legacy/app_new)`、`gender/label`、`tab/dimension/include_atoms/include_urls/need_hot/include_descriptions`、`legacy` | 默认 `source=app_new`（7.5.1.32 新分类页，6 tab/4 维）；`legacy=true` 取旧 8 tab/9 维；Web 分类树与旧 194 卡保留。新分类页先返回维度摘要，传 `dimension`（或 `include_atoms=true`）才回原子，控制返回体积 |
| `app_category_books` | `category`（数字 ID；旧模式可中文名）、`gender`、`new_page`（默认 true）、`category_type`（7.5.1.32 可省略）、`selected_items`、`selected_item_from_front_page`、`front_source`、`genre_type`、`offset/limit/sort/status/word_number/sub_category/algo_type/session_id/detail/prepare_export` | App 分类落地页，默认 7.5.1.32 新分类页；旧/Web ID 用 `new_page=false`；新分类页请从 `categories(app_new)` 原子复制参数；支持单页快照 |
| `web_category_books` | `category`、`gender`、`page_index/limit`、`sort`、`creation_status/word_count/book_type/detail/prepare_export` | Web 书库分页/筛选；支持单页快照 |
| `recommend` | `source(home/tab/plan/book)`；`tab` 用 `tab_type`，`book` 用 `book_id/offset/limit/session_id/detail/prepare_export` | 首页模块、底部 Tab、新书首秀、按书推荐；**仅 `source="book"` 支持 `prepare_export`**，按书推荐可用返回的 `next_offset` 继续 |
| `search` | `query`、`mode(books/suggest)`、`tab_type`、`offset`、`search_id`、`passback`、`detail`、`pages(1..10)`、`prepare_export` | 搜索联想或书籍；`pages=1` 且未准备快照时保持旧结构，多页或准备快照时返回顶层 `books`、`count`、身份/续页字段与 `page_summary`；停止原因在 `page_summary.stop_reason`，续查原样带 `resume` 中的 offset/search_id/passback。`mode="suggest"` 仅单页：省略 `pages` 或显式 `pages=1` 等价（显式 `prepare_export=false` 也可），`pages=2..10`、`0/11`、布尔/小数/null 与 `prepare_export=true` 拒绝且零上游请求 |
| `book_detail` | `book_id`、`fields`、`include_raw`、`include_comments`（默认 true）、`include_recommendations`、`rec_limit/rec_offset`、`detail` | 归一化单书详情；默认附带 `score_count/score_text/comment_count`。指定 `fields` 时仅允许 `book_id/fields/include_comments`，按白名单投影并按字段推导统计请求；省略 fields 时旧行为不变 |
| `batch_book_detail` | `book_ids`、`fields`、`include_comments`、`prepare_export` | 1–20 个字符串书号，按首次出现顺序去重，返回 `requested_count/unique_count/ok_count/partial_count/failed_count/partial/items`，每项含 `book_id/input_indices/status/book/error`；支持按需统计和已选字段快照，全批失败仍返回可解析 JSON |
| `book_comments` | `book_id`、`sort(smart/latest)`、`count(1..50)`、`cursor`、`include_raw`、`pages(1..10)` | 匿名 App 书评。`pages=1` 保持旧结构；多页返回顶层 `comments`、`count`、身份/统计/续页字段与 `page_summary`，停止原因在 `page_summary.stop_reason`。`score_count` 是点评人数，`comment_count/total` 是书评条数；`smart` 默认带统计，`latest` 统计为 `null`；续查原样带 `resume.cursor`。**不支持 `prepare_export`** |
| `local_bookshelf` | `action(list/add/get/remove/save_offline)`、`book_id`、`query`、`output_dir`、`overwrite` | 本地持久化书架（默认 `bookshelf/shelf.json` + `snapshots/`；`FANQIE_BOOKSHELF_DIR` 可改，返回的 `storage` 为按实际配置计算的显示名 + 稳定 `storage_id`）。`list/get` 不写入，`add` 保存完整匿名详情快照，`remove` 移出并清索引/快照但不删已下载 TXT，`save_offline` 下载整本 TXT 到 `output_dir`/`FANQIE_DOWNLOAD_DIR`/`downloads/` 并关联（协议默认 `overwrite=true`，调用时须显式选值）。`status`/`attempt` 表示本次尝试，`last_success` 独立保留上次成功 TXT；失败标 `failed` 不冒充成功，原已验证 TXT 仍可下载；显式 `overwrite=true` 成功才替换。仅本机个人书架，不访问登录态/他人书架/“小黑屋”下架内容。 |
| `download_book` | `book_id`、`output_dir`、`start_chapter/end_chapter`、`indent/overwrite`、`preview_chars` | 下载整本或章节范围 TXT，返回 `path/bytes/chapters/chars/missing` 等；默认 `overwrite=false`；可选返回开头预览。本地写入工具 |
| `export_books` | `snapshot_id`、`format(json/csv)`、`filename`、`overwrite=false`、`allow_partial=false` | 将查询返回的 `export_snapshot.snapshot_id` 导出为 JSON 或 CSV；不联网、不重新查书。快照限 **1000 行 / 4 MiB / 8 份 / 10 分钟**，正常空结果可导出；默认不覆盖，部分结果须显式 `allow_partial=true` |
| `download_job` | `action(submit/get/list/cancel)`、`book_id`、`job_id`、`start_chapter/end_chapter`、`indent`、`output_dir`、`overwrite`、`limit` | 后台单书 TXT 任务；提交非阻塞，状态/进度/结果/错误为稳定字段，取消幂等，重启遗留任务不自动续跑；状态目录用 `FANQIE_JOB_DIR`，TXT 目录仍用 `output_dir`/`FANQIE_DOWNLOAD_DIR` |
| `complete_rank` | `mode(catalog/rank)`、`rank`、`section`、`offset/limit/pages/sub_cell/session_id/detail/prepare_export` | 7.5.1.32 完整榜单：小说 11（唯一权威）+ 出版 7；作者榜返回 `authors`、书荒榜返回 `topics`；巅峰子榜用 `sub_cell` |
| `author_works` | `author_id`、`offset/limit` | 作者作品；`author_id` 可传作者榜的 AuthorId 或 `2_<AuthorId>` |
| `book_topics` | `action(rank/detail/posts)`、`topic_id`、`offset/limit/count/sort/session_id` | 旧书荒榜/话题/帖子（历史/兼容入口）；新广场用 `community_square` |
| `community_square` | `tab(综合/书荒/讨论/创作 或 40–43)`、`offset/limit` | 7.5.1.32 广场四 tab；返回 posts/topics/book_groups/modules/tabs；续页用返回的 next_offset/resume |
| `book_circle` | `action(square/square_cell/desc/detail/feed)`、`tab`、`tab_type`、`sort`、`book_id`、`forum_id`、`cell_id`、`cell_name`、`offset/limit` | 7.5.1.32 书圈：广场、圈子分页、单本书 desc/detail、帖子流（推荐/创作/作者下场；综合/最热/最新） |

设计约束：

- **工具描述短，参数 schema 完整**；`catalog` 负责发现 7.5.1.32 小说 11 榜、旧 65 榜与广场/书圈 key，避免 65 个工具或把榜单清单堆进每个描述。
- **输出有界**：列表默认 `detail=brief`（只保留 book_id/书名/作者/分类/状态/评分/字数/在读/名次）；`full` 才返回全部归一化字段；`categories(app_new)` 默认只给维度摘要；`book_detail` 默认不含 `raw`。长列表仍建议用 `limit` 或 `pages` 控制。
- **状态型翻页显式返回，三类来源不可混用**：App 榜单/推荐按返回的 `pagination.next_offset` + `pagination.session_id` 续页（MCP `pages` 可自动接续；推荐、完本等已支持多页，部分榜只有首屏或后页重复）；搜索必须整体传回 `search_id` + `passback` + `offset=next_offset`（MCP `search` 同理，只给 offset 会重复首页；CLI `--pages` / MCP `pages` 可自动接续）；书评 `smart/latest` 用 `next_cursor` 传给 `cursor`/MCP `cursor`，不能套用前两者。不要假装无状态分页，也不要以一页样本声称完整列表。
- **错误分层**：参数错误通过工具结果 `isError=true` 返回中文原因；协议层未知方法按 JSON-RPC 返回错误；服务本身不会因一轮坏参数退出。
- **权限/版权**：只用于个人学习、研究与备份；`download_book` 写文件前确认用户意图与目标目录；整本耗时可能从数秒到数分钟。不要在未授权下批量分发正文。

### P1/P2 合同要点（当前 0.5.2 / 1.2.2 R02 修复）

- **1.2.2**　礼物榜按 `page_index` 翻页。单页正常取到书目且还有后页时，`prepare_export=true` 返回可直接导出的快照，`page_summary.resume` 指向下一页。普通榜仍按 `offset` 翻页。可选参数缺失时省略该键，续查时不要传入 `null`。

- **连续分页形状**：`search` 多页顶层是 `books`，`book_comments` 多页顶层是 `comments`；两者都保留 `count` 与身份/统计/续页字段，并增加 `page_summary`。停止原因读 `page_summary.stop_reason`，不是顶层 `stopped_reason`；`page_summary.resume` 是下一次可直接使用的参数对象。
- **停止原因优先级（R01/B04）**：每页成功合并后，先判 `has_more=false`（`exhausted`）、空页（`empty_page`）、整页无新增（`no_new_items`）、缺续页令牌（`missing_state`），再判当前游标停滞/下一游标已访问（`stalled`），最后才在页数预算耗尽时返回 `page_limit`。`book_comments` 对每次返回的下一游标立即查已访问集合，0→A→0 在 `pages=2` 与多节点循环在最后一页都返回 `stop_reason="stalled"`、`partial=true`、`resume=null`，保留已成功页且不多请求一页确认；正常 `page_limit` 的 `resume` 只指向未访问的下一页状态；`exhausted` 的 `resume=null`。搜索同样以严格 offset 前进 + 已访问状态检查先于上限判定。
- **快照来源**：`prepare_export=true` 支持 `app_rank`、`web_rank`、`app_category_books`、`web_category_books`、`search(mode="books")`、`recommend(source="book")`、`batch_book_detail`；不支持 `book_comments`、联想、其它推荐模式或本地书架。prepare 只创建内存快照，不写文件。
- **同类审计一并修复（1.2.1）**：① 单页导出 `web_rank`/`web_category_books`/`app_category_books`/`recommend(source="book")` 的顶层 `resume` 与 `page_summary.resume` 完全一致；`has_more=false` 为 `null`；`has_more=true` 但无下一 offset 时判 `missing_state`、`partial=true`、`resume=null`。`web_rank` 接受显式 `rank_version=""`（默认值可显式回传）；`app_category_books` 的 `resume` 携带 sort/status/word_number/sub_category/genre_type/algo_type/front_source/selected_items/category_type/selected_front 等全部过滤参数，原样回传不分页丢过滤。② 真实 `fanqie_api.app_rank_pages`（含多页 App 榜/礼物榜）采用同一优先级：`exhausted`（即使上游仍带 next_offset）→ 空页 → 缺 next_offset → 非前进/已见 → 无新增 → `page_limit`；异常/终止状态 `resume=null` 且顶层 `has_more=false`，仅 `page_limit`/页失败保留可安全重试的 `resume`。③ 导出在途若快照被第 9 份淘汰，`export_books` 复查成员关系并返回 `unknown_snapshot`、不写文件。④ 后台任务：Windows 上只读第二实例轮询与 owner `os.replace` 并发时，对共享冲突做有限重试（读写两侧），读取不再瞬时漏任务，进度持久化失败不再被误判为用户取消、不永久毒化 `_storage_error`，终态成功写盘不再被瞬时冲突吞掉。
- **快照字段与响应一致（R01/B06、B07）**：六个列表来源（含多页与单页准备快照）的快照基于本次**实际返回给调用者的已裁剪 `books`** 建立；省略 `detail` 与显式 `brief` 一样不包含 `word_count`/`read_count`，导出 JSON 中对应值为 `null`、CSV 为空单元格，绝不从内部完整对象补回；`full` 保持完整已返回字段进入白名单列；合法零值（0 分、0 字/0 阅读等）保留；固定导出列序、书号原样（长书号字符串、前导零）、返回顺序与重复情况保持（搜索按 `book_id` 去重后的返回行）；导出不联网、不重新查询、不补详情。`batch_book_detail` 继续只对已选 `fields` 投影与建快照。
- **导出调用**：先读取查询结果中的 `export_snapshot.snapshot_id`，再调用 `export_books(snapshot_id=<ID>, format="json"|"csv", filename=<单文件名>, overwrite=false, allow_partial=false)`。同一快照可分别导出两种格式；导出不联网、不补详情、不去重。回执是单个文件结果，含 `filename/format/rows_written/bytes/source/observed_at/partial/escaped_cells/location`，不是 `files` 列表。
- **快照上限**：当前 stdio 实例内有效，10 分钟过期，最多 8 份，超过淘汰最早一份；每份最多 1000 行、紧凑 UTF-8 JSON 最多 4 MiB。超限保留查询结果并返回 `export_snapshot_error`，不截断、不写文件。正常空结果允许导出空数组或仅表头；异常中断、失败页或批量失败/部分项默认拒绝导出，显式 `allow_partial=true` 才写已取得数据。
- **P2 字段白名单**：默认组 `book_id,title,author,category,status,score,score_count,comment_count`；规模组 `word_count,word_count_text,read_count,read_count_text,read_count_all,all_bookshelf_count,chapter_count`；时间组 `created_at,updated_at,updated_at_source,last_chapter_update_at,first_online_at,finished_at`。`book_id` 始终保留，未选字段不会从内部详情或导出快照补回。
- **目录**：`FANQIE_BOOKSHELF_DIR`、`FANQIE_DOWNLOAD_DIR`、`FANQIE_EXPORT_DIR`、`FANQIE_JOB_DIR` 的相对值都按进程 cwd 解析；默认分别是服务入口旁 `bookshelf/`、`downloads/`、`exports/`、`jobs/`。导出没有显式目录参数，任务状态目录与 TXT 输出目录相互独立。
- **宿主验证状态（2026-12-25 1.2.1）**：正式包直连 stdio 已验证 **0.5.1**、15 工具与 `catalog`；1.2.0 曾因隔离环境未登录导致真实第三方 Codex CLI 0.177.4 自然语言场景受阻（历史）。1.2.1 在默认 `CODEX_HOME` 可用登录态下重测（不复制凭据、不改全局配置），Codex 五场景、DSH 新会话/连接器、安装副本实况与任何受阻项以 [1.2.1 返工报告](docs/AGENT_P1_P2_REWORK_1.2.1.md) §8 和 `research/audit/agent_p1_p2/rework_1.2.1/host/` 为准；P0 的 DSH/第三方/浏览器记录是历史证据，已由 FQ-AGENT-002 取代。

### P0 Agent 交付包（标准版 / 兼容版）

```powershell
# 可复现构建（同步兼容 Skill scripts/ 与 DSH bundle，不改/不打包缓存与用户数据）
python -X utf8 tools\build_agent_packages.py
# 只读校验最终 ZIP：白名单、清单、哈希、版本、禁止缓存/源码一致性、DSH bundle 同步
python -X utf8 tools\build_agent_packages.py --check
```

| 发布物 | 内容 | 使用方式 |
|---|---|---|
| `dist/fanqie-agent.zip`（版本 1.2.2，MCP 0.5.2） | `fanqie-agent/` 顶层：`mcp/` 服务与依赖、`.mcp.json`（仅 `fanqie` stdio，命令 `python -X utf8 mcp/fanqie_mcp.py`）、`skills/fanqie-novel/SKILL.md`（唯一文件）、许可/说明/清单 | 解压到任意目录（支持中文+空格），宿主 cwd 指到 `fanqie-agent/`，导入 `.mcp.json`；把 `skills/fanqie-novel/` 复制到宿主 Skill 根。**包内无 CLI/Web/源码仓库** |
| `dist/fanqie-cli-skill.zip`（版本 1.2.2） | 顶层 `fanqie-novel-api/SKILL.md`、`scripts/fanqie.py` 与随包 CLI/依赖、来源/许可、`README.md` 安装说明、`manifest.json` | 仅无 MCP 或用户明确选 CLI 时安装；复制完整 `fanqie-novel-api/` 到宿主 Skill 根即可用 |

- 两份 ZIP 均为固定时间戳/排序/权限的字节级可复现归档；清单同时内嵌在 ZIP 且另存 `dist/*.manifest.json`，校验值在 `dist/SHA256SUMS.txt`。清单记录 artifact_type、release_version（标准版还含 mcp_version）、按路径排序的文件、字节数、SHA-256。**不要把开发目录整个压缩**：缓存、`device.json`、书架/TXT、测试日志/正文均不在发布包内。
- 标准 Skill 只有一个说明文件（无 CLI 命令/脚本/自检），未连接 MCP 时只提示启用服务并停止；兼容 Skill 已明确限定无 MCP/明确 CLI 场景。**同一宿主只安装/启用一个番茄 Skill**。
- **共享目录**：`FANQIE_BOOKSHELF_DIR`/`FANQIE_DOWNLOAD_DIR`（相对值按进程 cwd）；MCP 另有 `FANQIE_EXPORT_DIR`（快照导出）与 `FANQIE_JOB_DIR`（任务状态）。优先级 显式参数 > 环境变量 > 各入口旧默认；`export_books` 与任务状态没有显式目录参数。要让 CLI/MCP/Web 跨 cwd 共享同一书架/TXT，由宿主注入同一个绝对路径；未设置时保留各自原默认，不自动共享（顺序写入后可互读，非并发写保证）。P0 实测三端 `shelf.json/snapshots` 与 TXT 保留行为、显式参数优先、旧版最小索引可读；没有用户数据的开发环境可从零验证。
- 更新/回滚：先停连接并备份旧解压目录/旧 Skill 与共享数据；替换代码目录或 Skill，不要删除共享数据；回滚换回旧目录并保持同样环境变量指向。详细步骤/实测见 [docs/AGENT_DELIVERY_REPORT.md](docs/AGENT_DELIVERY_REPORT.md) 与包内 README。

### 自检 MCP

```powershell
# 标准库 JSON-RPC 自检：initialize / tools/list / catalog / 参数错误 / 联网 app_rank 与搜索翻页
python -X utf8 tests\test_mcp.py
# P0 交付专项（A01–A16 的自动化部分）
python -X utf8 tests\test_agent_delivery.py

# 逐个工具联网探测（含一章下载到临时目录并清理；历史 0.2.0 探测记录）
python -X utf8 research\probe_mcp_tools.py
```

`tests/test_mcp.py` 共 **6 个用例**（2026-12-24 续作实测通过：12 工具/协议/联网/书评/本地 `local_bookshelf` 隔离临时库 add-get-list-remove 与错误路径）；`research/probe_mcp_tools.py` 已对 0.2.0 全部工具联网探测通过（含书评与一章下载到临时目录后清理），输出 `research/audit/new_apk/mcp_tools_probe_74932.txt`。此前 2026-12-21 官方 DSH SDK 客户端连通性手工实测（当时 10 工具）；本轮以 stdio JSON-RPC 自检、安装 bundle 实测、`tests/test_agent_delivery.py` 与交付报告为准。

---

## 二、Skill（标准版 MCP 指南 / 兼容版 CLI 包装）

- **标准 Skill**：`skills/fanqie-novel/SKILL.md`（目录内只有这一个文件），只讲已连接 fanqie MCP 时的正确用法、指标口径、真实翻页、写入副作用与停止条件。**不包含 CLI/脚本**；未连接 MCP 时它只提示配置服务。推荐用标准版 `fanqie-agent.zip`，只安装这一份 Skill。
- **兼容 Skill（CLI）**：`skills/fanqie-novel-api/` 是自包含 CLI，保留给无 MCP 或用户明确要 CLI/批处理的场景；已改描述并强调有 fanqie MCP 时不要运行 CLI/自检。以下“已安装位置”与调用方式均指**兼容版**。

### 兼容版已安装位置
- DSH 安装位置：`~/.dsh/skills/fanqie-novel-api/`（默认即 `<USERPROFILE>/.dsh/skills/...`）
  - `SKILL.md`：触发描述、完整 CLI 速查、常见组合、规则和踩坑表。命令一律以相对 skill 根的 `scripts/fanqie.py` 形式书写。
  - `scripts/fanqie.py`：相对路径入口。**核心代码随 skill 一起分发**在同目录：`fanqie_api.py`、`fanqie_cli.py`、`official_api.py`、`pua_tables.json`；脚本用 `Path(__file__).resolve().parent` 找它们，不写本机路径。可把整个 `fanqie-novel-api` 文件夹复制到其它 harness 的 skills 根直接使用。
  - `FANQIE_API_HOME` 仅作为可选的开发覆盖（把核心目录指向另一份含 `fanqie_cli.py` 的目录；未设置时总是用随包副本，不依赖原项目路径）。
  - 同步提醒：项目根仍保留一份权威源码（`fanqie_api.py`、`fanqie_cli.py` 等）；修改核心后要把这些文件复制进 `skills/fanqie-novel-api/scripts/`（以及 MCP bundle 的同名文件），并重新同步安装副本。不要只改项目根。
- 当前会话的技能目录已刷新，`fanqie-novel-api` 已出现在可用 skills 列表（`disable-model-invocation: false`），可按描述自动/显式调用。
- **看不到 `fanqie-novel-api` 时先查这里**：安装副本 `~\.dsh\skills\fanqie-novel-api\SKILL.md` 的 frontmatter 必须是 `disable-model-invocation: false`。如果被技能面板开关改成了 `true`，该技能会从模型的自动技能目录中消失（只保留用户显式调用）。项目源文件保持 `false`；可把源文件复制回去，DSH 的文件监听会刷新目录。MCP 不在技能目录里，见上一节。

### 调用方式

创建或刷新会话后，技能可直接触发，例如“用番茄小说数据技能查一下女频阅读榜前 10 本”“把这本番茄小说下载为 TXT”。手动执行等价 CLI：

```powershell
# 在项目根目录：
$wrap = "skills/fanqie-novel-api/scripts/fanqie.py"
python -X utf8 $wrap ranks
python -X utf8 $wrap rank --source app --rank audio_male_recommend --limit 10
python -X utf8 $wrap search 斗破 --pages 2 --limit 20 --format json --out search_p2.json
python -X utf8 $wrap categories --source app --app-mode new --tab 女生 --dim 口碑 --format json
python -X utf8 $wrap info 7297316760233970688 --format json --out detail.json
python -X utf8 $wrap comments 7143038691944959011 --limit 10 --format json --out reviews.json
python -X utf8 $wrap comments 7143038691944959011 --sort latest --limit 10
python -X utf8 $wrap download 7297316760233970688 --out downloads --start 1 --end 2
```

安装副本用法相同：把 `scripts/fanqie.py` 解析为相对所在 skill 根目录的路径（例如在 skill 根目录运行 `python -X utf8 scripts/fanqie.py ranks`）；不要让命令依赖本机用户目录或项目盘的绝对路径。

完整命令详见技能内 `SKILL.md` 与项目 `README.md`。重点：

- `rank --pages N` 支持 App 可翻页榜；`--category-id` 仅部分榜生效；分类子榜默认 `37`。
- `search` 真实翻页必须带 `--search-id`、`--passback`、`--offset`，或直接 `--pages N`；只传 offset 会重复第一页。
- App 榜单无损翻页保持 `--limit 30`（MCP 的 `limit=30`）；更小的 `limit` 只会截断服务端已按 30 本切好的当页，`next_offset` 仍按 30 前进，未显示的书不会在下一页补齐。
- 新分类页必须把 `categories` 返回的数字 ID、`selected_items`、`selected_item_from_front_page` 搭配使用；7.5.1.32 响应可能不下发 `category_type`，此时省略，不要硬套旧 7.1.5+ 的男生=7/女生=8；旧 8 tab/9 维用 `legacy=true` 查看。
- CLI 输出可 `--format json --out X.json`，再用 `download --input-json X.json --out DIR --limit N` 批量下载；抓取时可加 `--download DIR --max-download N`。
- 已有 `tomato-novel-download` 技能仍可专门用于下载；**兼容版**技能与它可并存，但兼容版与标准 Skill `fanqie-novel` 不应同时启用。
- **共享目录/下载优先级（兼容版）**：`--shelf-dir` > `FANQIE_BOOKSHELF_DIR` > cwd `bookshelf/`；`download --out`/`--download` > `FANQIE_DOWNLOAD_DIR` > cwd `downloads/`。相对环境值按进程 cwd；未设置不自动共享；已有同名 TXT 不加 `--overwrite` 不写并保留原文件。

### 更新技能文件

P0 起用 `python -X utf8 tools/build_agent_packages.py` 把根核心同步进 `skills/fanqie-novel-api/scripts/`、`dsh-bundle/fanqie-mcp/` 并同步通知/许可/版本/文件清单，再发布 `dist`。若在真实宿主安装了 Skill，按宿主方式更新安装副本：标准版复制 `skills/fanqie-novel/`，兼容版复制完整 `fanqie-novel-api/`（含 `SKILL.md`、`scripts/`、`THIRD_PARTY_NOTICES.md`），并逐字节确认源/安装副本一致。当前 DSH 的 Skill 启用状态与迁移/回滚证据见交付报告。**不要同时启用两份番茄 Skill；更新/迁移不要删除旧书架/TXT**。

项目移动后：skill 文件夹可直接复制，无需改路径；DSH bundle 因 profile 中记录的是旧链接，需要用 `plugin_manager` 重新安装/链接 bundle，或让插件管理器重载；相对配置本身不用改。`FANQIE_MCP_DEBUG=1` 仅用于写 stderr 调试日志。

---

## 三、选 MCP 还是 Skill？

- **会话已经有归属于 fanqie 的 MCP 工具（如 `mcp__fanqie__*`）**：直接调工具并使用标准 Skill `fanqie-novel`。结构化参数/结果适合模型自动组合；`catalog` 可先发现榜单 key，`app_rank`/`search`/`book_detail`/`download_book` 都是清晰单步。**不要同时启用兼容 CLI Skill，也不要先跑 CLI 自检。**
- **没有 MCP，或用户明确要 CLI/批处理/离线留证**：用兼容版 `fanqie-novel-api` 的 CLI wrapper；`--format json/csv --out`、`--input-json` 和管道更适合批量与下载。技能描述已限定这种场景，不会在已连 MCP 时自动触发。
- **两个 Skill 是二选一**：标准版（MCP 指南）与兼容版（CLI）**不要同时安装/启用到同一宿主自动发现目录**。服务端 MCP、CLI、Web 共用 `fanqie_api.py` 的匿名实现与指标口径（开发版可共存运行，但同一宿主只启一份番茄 Skill）；它们不会占用或启动本地 Web 端口或 DSH GUI 端口（本工作区 Web 示例显式用 8766；源码历史默认 8765，不能占用红果服务）。并发请求仍受平台限流/风控约束，应礼貌控制 `--pages/--limit/--delay`。

## 四、验证记录（2026-12-21，历史；已由 FQ-AGENT-002 取代）

- `fanqie_mcp.py`：`py_compile` 通过；`tests/test_mcp.py` 4 项全部通过（协议初始化/工具清单/catalog、现代探测回退、错误不退出、联网 app_rank 与搜索两页无重叠），无 ResourceWarning。
- `research/probe_mcp_tools.py`：10 个工具本轮均返回成功（`OK`）且无错误；`download_book` 把一章写入临时目录、校验 `file exists True` 与预览后清理。输出已保存到 `research/audit/mcp_tools_probe.txt`（动态数量可能变化，例如 plan 本次 30 本、search 联想 10 条）。
- 官方 SDK（DSH 内的 `@modelcontextprotocol/client` 2.2.0）通过 `StdioClientTransport` 连接到本服务： `CONNECTED {"name":"fanqie-api","version":"0.1.0"}`、`TOOLS` 10 个、`CATALOG false text {...}`，验证了 modern→legacy 回退兼容。
- DSH 配置包 `plugin_manager install_bundle` 返回 `application=applied`；本会话实际工具调用 `mcp__fanqie__catalog` 与 `mcp__fanqie__app_rank`（`classic_classics`）均成功返回数据。
- 2026-12-22 修复：原配置包直接插入 `@deepseek-ai/dsh-mcp-client`，不在 **连接器 → 自定义 MCP 服务器** 的读取范围内。已改为 `@deepseek-ai/dsh-mcp-manager/server` 行（`mcp-server-fanqie`）并重载 bundle；连接器列表会列出所有 manager/server 行，因此该行应出现在自定义 MCP 服务器中。
- Skill 已复制到 profile skills 目录，技能目录刷新后出现 `fanqie-novel-api`；项目源与安装副本的 `SKILL.md`、`scripts/fanqie.py` 字节一致。`scripts/fanqie.py ranks`、`rank --rank audio_male_recommend`、`search 斗破 --pages 2`（20 本）、`categories --source app --app-mode new --tab 女生 --dim 口碑` 实测通过。
- 原有 `tests/test_offline.py`（8 项）、`tests/live_smoke.py`、`tests/web_smoke.py` 已在代码更新后通过；本轮 `tests/test_mcp.py` 最终复测 4 项通过。
- **2026-12-22 可移植性改造**：skill 改为自带运行核心（`scripts/` 含 `fanqie_api.py`、`fanqie_cli.py`、`official_api.py`、`pua_tables.json`），入口用 `Path(__file__).resolve().parent` 相对定位；MCP bundle 同样 vendored 核心，`cordis.patch.yml` 的 `command: python`、`args: ['-X','utf8','fanqie_mcp.py']`、`cwd: node_modules/@local/fanqie-mcp` 全部相对；新增项目根 `.mcp.json` 相对配置。已从系统临时目录（去掉 skill 相关环境变量）实测安装副本 `fanqie.py --help`、`ranks`，并在 DSH profile 根目录下用相对 cwd `node_modules/@local/fanqie-mcp` 以 `python` 启动 `fanqie_mcp.py` 完成 initialize/tools/list（10 工具）；`tests/test_offline.py` 8 项与 `tests/test_mcp.py` 4 项复测通过。**本机 profile 的 `cordis.patch.yml` 目前有 `mcp-server-fanqie: disabled: true` 覆盖（连接器开关被关闭），所以本次没有重新验证 DSH 自动拉起；在 插件→连接器→自定义 MCP 服务器 打开 `fanqie` 开关即可验证。**

## 五、2026-12-24 新 APK 7.4.9.32 同步记录（11 工具 / 书评 / 时间字段；历史，已由 FQ-AGENT-002 取代）

- **核心**：`fanqie_api.py` 新增 `_app_post_json`、`book_time_fields`、`normalize_comment`、`book_comments`、`book_comment_summary`；`book_detail(..., include_comment_summary=...)` 新增创建/最近更新/末章更新/最早上线/完结时间与累计阅读等字段；常量 `BOOK_COMMENT_SOURCE=1/CHANNEL=6/GROUP_TYPE=1/COMMENT_TYPE=2/AID=1967` 均来自新 APK 枚举与线上实测。
- **MCP**：`fanqie_mcp.py` `SERVER_VERSION="0.2.0"`，工具 11 个：新增 `book_comments`（`book_id/sort/count/cursor/include_raw`），`book_detail` 新增 `include_comments`（默认 true，可关闭避免额外请求）和新字段；`catalog` 增加 `book_comment_sorts`、`book_detail_fields` 与书评提示。`tests/test_mcp.py` 5 项全部通过（包含 `book_comments` smart 翻页无重叠、latest 统计为 null、`book_detail` 新字段/关闭统计、非法参数 isError）。
- **Skill（CLI）**：`skills/fanqie-novel-api/scripts/` 已同步 `fanqie_api.py/fanqie_cli.py/official_api.py/pua_tables.json`；`info` 展示新时间与统计并支持 `--no-comments`；新增 `comments`/`reviews`/`book-comments` 子命令（`--sort smart|latest`、`--limit 1..50`、`--cursor`、`--pages`、`--format table/json/csv`、`--out`）。`SKILL.md` 已同步。
- **DSH bundle 源**：`dsh-bundle/fanqie-mcp/` 内 `fanqie_mcp.py/fanqie_api.py/official_api.py/pua_tables.json` 已同步 0.2.0；`docs/DETAIL.md`、`package.json`、locale 描述更新。**本机实际安装**：此前 `~/.dsh/profiles/desktop/node_modules/@local/fanqie-mcp` 的 symlink 仍指向旧项目 `Downloads/临时目录/fanqie-api/dsh-bundle/fanqie-mcp`（0.1.0）；本轮按“不改旧项目”只解除当前 profile 的旧链接并用 `plugin_manager remove_bundle → install_bundle` 安装本项目 bundle（未改动旧项目文件），现 symlink 已指向 `<project>/fanqie-api/dsh-bundle/fanqie-mcp`、版本 `0.2.0`。在 `~/.dsh/profiles/desktop` 下用相对路径 `python -X utf8 node_modules/@local/fanqie-mcp/fanqie_mcp.py` 实测 `initialize` 返回 `fanqie-api 0.2.0`、`tools/list` 11 个工具（含 `book_comments`）、`tools/call book_comments` 成功返回《十日终焉》`score_count=1,919,821`、`score_text="192万人点评"`、`comment_count=445,405` 与 2 条书评。**当前 profile 的 `cordis.patch.yml` 仍有 `mcp-server-fanqie: disabled: true` 的连接器开关覆盖**（`plugin_manager set_plugin mcp-server-fanqie` 报 `unknown-plugin`，该覆盖由连接器 UI/管理器维护），所以在 DSH 中调用 `mcp__fanqie__book_comments` 前需在 **插件 → 连接器 → 自定义 MCP 服务器** 打开 `fanqie` 开关/重连；这不影响 `tests/test_mcp.py` 或直接 stdio 使用 0.2.0。
- **测试**：离线 **11**、live **29**、Web **37**、MCP **5**，合计 **82 项全部通过**；`research/probe_mcp_tools.py` 11 个工具联网探测通过。真实内置 Chrome 1440×900 打开 `http://127.0.0.1:8766/?v=20261224reviews` 实测详情弹窗时间/点评人数/书评条数/书评列表/加载更多/智能热门↔最新切换；截图 `docs/web-ui-reviews.png`。详见 `docs/APK_74932_REVERSE_AUDIT.md`。
- **口径**：`score_count`=点评人数（`extra.score_cnt`）；`comment_count/total`=书评条数（未去重用户）；`updated_at`=最近更新（`last_publish_time`，缺失回退 `last_chapter_update_time` 并标注 `updated_at_source`）；`latest` 排序不返回统计，客户端置 `null`，不可显示成 0。

## 六、2026-12-24 续作：12 工具（`local_bookshelf`）/ UI / 性能 / 小黑屋（历史，已由 FQ-AGENT-002 取代）

- **MCP**：新增第 12 个工具 `local_bookshelf`（actions: list/add/get/remove/save_offline）；本地目录 `bookshelf/`，可用 `FANQIE_BOOKSHELF_DIR` 隔离；`save_offline` 同步下载长书可能较久，Web 后台队列更适合长书。工具只操作本机个人书架，不读取他人/登录态内容。`tests/test_mcp.py` 6 项通过；安装 bundle 指向本项目（源码 symlink），已打开连接器的会话如仍列 11 个工具，新开会话/重连 MCP 即可看到 12 个。
- **CLI**：新增 `shelf list|add|get|remove`（与 Web 共用 BookshelfStore 格式）；`shelf` 默认使用 cwd 下 `bookshelf/` 或 `FANQIE_BOOKSHELF_DIR`，支持 `--shelf-dir`。
- **Web**：新主题 `web/theme.css`、折叠榜单选择器、本地书架页/弹窗操作条/收藏书签；Web API `/api/bookshelf...`；性能优化与截图见 [docs/SHELF_AND_PERFORMANCE_AUDIT.md](docs/SHELF_AND_PERFORMANCE_AUDIT.md)。
- **测试**：离线 14 + live 29 + Web 52 + MCP 6 = **101 项全部通过**；安装副本需同步（见下）。
- **“小黑屋”**：匿名不可获取下架书库；App 个人书架为登录态，离线条目只标记“已下架 · 已下载 N 章”；详见报告。安装/同步说明：`fanqie_mcp.py`、`fanqie_cli.py`、`fanqie_api.py`、`bookshelf_store.py`、`web/`、`skills/` 与 `dsh-bundle/fanqie-mcp/` 源码保持同步。

## 七、2026-12-24 P0 Agent 交付改造（FQ-AGENT-001 v1.0；历史，已由 FQ-AGENT-002 取代）

- **范围（P0 当时状态）**：按 `docs/FANQIE_AGENT_DELIVERY_SPEC.md` 只实施 P0、保留现有业务；当时未实施 P1/P2，现已在标准版提供结果 JSON/CSV 导出、后台任务、批量详情与字段选择，见本文“P1/P2 合同要点”。
- **发布**：`dist/fanqie-agent.zip`（标准版：MCP 0.5.2 + 纯 MCP 指南 Skill `fanqie-novel`）、`dist/fanqie-cli-skill.zip`（兼容版：自包含 CLI Skill `fanqie-novel-api`）、独立 manifest 与 `SHA256SUMS.txt`；DSH bundle 同步到 0.5.2（新增 `fanqie_paths.py`、`licenses/GPL-3.0.txt`、package.json files/version；`cordis.patch.yml` 不变）。构建校验用 `tools/build_agent_packages.py --check`（只读；拒绝缺失/篡改/白名单外文件/缓存或 CLI 混入标准包，并核对源一致）。
- **共享目录**：所有入口统一 `fanqie_paths.py`；优先级 显式参数 > `FANQIE_BOOKSHELF_DIR`/`FANQIE_DOWNLOAD_DIR` > 各入口旧默认；相对环境值按进程 cwd。MCP `output_dir` 显式相对值保持相对服务器目录。MCP 协议默认 `download_book overwrite=false`、`save_offline overwrite=true` 保留；标准 Skill 要求两者显式 `overwrite:false`；`save_offline` 失败标记 `failed`。CLI/Web 原有默认与旧格式书架兼容，三端可在注入同一绝对目录后顺序互读，移出不删 TXT。
- **宿主/测试**：标准包从带中文+空格解压目录、无关 cwd、清空 `FANQIE_*`/`PYTHONPATH` 后可独立 stdio 启动；契约与 0.2.0 基线逐工具一致；live A07–A10 实测、MCP/CLI/Web 共享目录实测、哨兵覆盖/失败分支实测、迁移/回滚隔离模拟均已执行；真实 DSH 连接器/Skill 状态、浏览器复验见 `docs/AGENT_DELIVERY_REPORT.md` 的 A01–A16 矩阵与 `research/audit/agent_delivery/` 证据索引。原四层回归结果以报告为准，未执行项不会标通过。
- **权威源/同步**：根 `fanqie_mcp.py`、`fanqie_cli.py`、`fanqie_api.py`、`official_api.py`、`bookshelf_store.py`、`fanqie_paths.py`、`pua_tables.json`、`THIRD_PARTY_NOTICES.md`、`licenses/GPL-3.0.txt` 由构建器同步到 `skills/fanqie-novel-api/scripts/` 与 `dsh-bundle/fanqie-mcp/`；Skill 指南/包 README/DSH 元数据各自保留可编辑源；不要只改生成副本。
