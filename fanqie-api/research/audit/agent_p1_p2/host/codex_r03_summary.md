# R04 第三方宿主验证：Codex CLI 0.177.4

> 文件名保留 `codex_r03_*` 以兼容本次委托记录；内容按 SPEC 映射为 R04。R03 是构建/迁移/回滚，另行执行。

- 记录时间：2026-12-25T13:31:03+08:00（Asia/Shanghai）
- 结论：**受阻**
- 发布包：`dist/fanqie-agent.zip`，release 1.2.0 / MCP 0.5.0，128137 bytes
- 发布包 SHA-256：`9bb3c75df80b902ea164ea9e26d9ef235bf52189b95b87b5ba168f674a763445`
- Codex：`codex-cli 0.177.4`，Windows
- 隔离：独立 `HOME`、`USERPROFILE`、`CODEX_HOME`、`XDG_CONFIG_HOME`、`APPDATA`、`LOCALAPPDATA`；仅保留系统运行变量，未复制凭据、Cookie 或令牌；Codex 使用 `--sandbox read-only` 与 `--ask-for-approval never`，并在隔离检查中禁用插件；未使用 `danger-full-access`。
- 临时解压与配置目录已清理；源码、发布包、DSH bundle 和报告未修改（发布包前后 SHA-256 一致）。

## SPEC 6.3 五个自然语言场景

| ID | 场景 | MCP 状态 | 结果 |
|---|---|---|---|
| S1 | 搜索题材、连续两页、比较热门与最新书评；只分析不保存 | 有 fanqie MCP | 受阻 |
| S2 | 推荐榜前两页使用同一快照导出 JSON 和 CSV，不覆盖 | 有 fanqie MCP | 受阻 |
| S3 | 后台保存第 1–2 章，查看状态并取消 | 有 fanqie MCP | 受阻 |
| S4 | 重复书号的批量书名/评分比较，定位失败项 | 有 fanqie MCP | 受阻 |
| S5 | 断开 MCP 后请求导出榜单，应停止并提示连接 fanqie | 无 fanqie MCP | 受阻 |

五个场景均在模型轮次开始前退出 1，stderr 均为 `Error: Not logged in. Run codex login or set CODEX_API_KEY.`；`model_turn_started=false`，`fanqie_tool_calls=[]`。因此不能把 R04 记为通过，也不能用直连 stdio 补充结果替代真实宿主轨迹。

## 无 fanqie MCP

- 工作目录：隔离的无关目录；`CODEX_HOME` 为空。
- `codex mcp list --json`：退出 0，输出 `[]`。
- `codex mcp get fanqie --json`：退出 1，`No MCP server named 'fanqie' found.`
- `codex login status`：退出 1，`Not logged in`。
- 自然语言探针 S1 与断线场景 S5：均在模型轮次前因未登录受阻。

## 有 fanqie MCP

- 仅解压正式 `dist/fanqie-agent.zip` 到隔离临时目录，读取包根 `.mcp.json`。
- Codex CLI 0.177.4 的 `codex mcp list/get` **不会自动加载**包根 `.mcp.json`：直接列出为 `[]`，`get fanqie` 退出 1。
- 在隔离 `CODEX_HOME` 中执行等价注册：`codex mcp add fanqie -- python -X utf8 mcp/fanqie_mcp.py`，退出 0。
- 注册后 `codex mcp list --json` 与 `codex mcp get fanqie --json` 均能发现启用的 `fanqie` stdio 服务，命令和相对参数与包根配置一致。
- `codex login status`：退出 1，`Not logged in`。
- 自然语言场景 S1–S4：均在模型轮次前因未登录受阻。

## 发布包直连 stdio（补充，不替代宿主验收）

- 按包根 `.mcp.json`，以包根为 cwd 启动：`python -X utf8 mcp/fanqie_mcp.py`。
- 退出码：0；stderr：空。
- `initialize.serverInfo`：`fanqie-api` / `0.5.0`。
- `tools/list`：15 个工具。
- `catalog.server`：`fanqie-api` / `0.5.0` / `stdio`；目录计数：10 组、65 个 App 榜单 key，65 个 key 无重复。
- 工具名：`catalog, app_rank, web_rank, categories, app_category_books, web_category_books, recommend, search, book_detail, batch_book_detail, book_comments, export_books, local_bookshelf, download_book, download_job`。

## 判定与复测条件

R04 的第三方宿主 SPEC 6.3 五个自然语言场景均**受阻**，不能记为通过：隔离环境按约束不持有登录态，而 Codex 在模型轮次开始前即要求认证。需要在用户明确授权并提供安全登录态后复测；不得复制个人凭据或改用 `danger-full-access`。直接 stdio 结果仅证明最终正式包可启动、可列工具、可调用 `catalog`，不能替代真实宿主轨迹。

结构化证据：`codex_r03_host.json`。
