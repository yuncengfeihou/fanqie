# DSH 集成：Skill、MCP、配置包与“为什么我看不到”

本文汇总当前桌面版 DSH（2026-12-22 实测）的注册路径。DSH 版本会更新，具体以 `dsh-doc` 和运行时结果为准；这里列出的名字是实际踩通/踩坑过的。

## 0. 硬规则：工具、脚本、配置一律相对路径

**不要在任何 Skill、MCP server/bundle、配置、示例命令里写本机绝对路径**（盘符路径、用户主目录、用户目录、解释器绝对路径如 `D:\Python\python.exe`、安装目录等）。这样 skills/MCP 才能被复制到别的 harness/机器/目录直接用。

- Skill 包装器：用 `Path(__file__).resolve().parent` 找同目录随包分发的核心模块/数据；不要写默认项目根常量。可选的开发覆盖用环境变量（如 `FANQIE_API_HOME` / `KYLIN_READ_API_HOME`），但默认必须走相对路径的随包副本。
- Skill/MCP 包里要**带上运行所需的 Python 模块、数据文件和许可说明**（项目根为权威源，更新后同步到 skill 与 bundle）；只写一个指向项目文件的相对路径在别处会缺依赖。
- MCP：`command: python`（依赖 PATH；其它平台按环境用 `py`/`python3`），相对 `args` 如 `['-X','utf8','fanqie_mcp.py']`，`cwd` 相对 harness 分辨率：
  - DSH 的 bundle 用 `cwd: node_modules/@local/<bundle>`（相对 DSH Host 的 profile 根；bundle 安装后位于此处）；
  - 通用 harness 用项目根 `.mcp.json` 的相对参数，并确保它的工作目录是项目根；若该 harness 不按项目根解析，使用它自身的 workspace 根变量（如 `${workspaceFolder}`），不要退回硬编码绝对路径。
- 用户显式传入的输入/输出目录或 harness 注入的 workspace 根变量可以在运行时转成绝对路径；禁止的是源码/配置/文档中写死本机路径。
- 修改完后至少做一次“换目录/清空相关环境变量后的相对路径启动”测试（或从临时目录调用安装副本），并把结果写入验证记录。

## 1. Skills（本地技能发现）

- 项目级 skill 根：
  - `<projectRoot>/.dsh/skills/<name>/SKILL.md`（优先级 100）
  - `<projectRoot>/.agents/skills/<name>/SKILL.md`（优先级 200）
- 用户级：`~/.dsh/skills/<name>/SKILL.md`、`~/.agents/skills/<name>/SKILL.md`
- 扫描**只一层**：`<root>/<name>/SKILL.md` 或 `<root>/<name>.md`。嵌套 `**/SKILL.md` 不会被自动发现。每个根里必须是亲儿子目录。
- DSH 会监听根目录；新建/改名/删除/编辑 frontmatter 会在下一次目录刷新反映。
- Frontmatter 必填 `name`、`description`；可选 `whenToUse`、`metadata`、`disable-model-invocation`、`user-invocable`。
  - `disable-model-invocation: true` ⇒ 从模型的自动技能目录消失（打印的 available skills 不再列它），只能由用户显式 `/name` 调用。
  - 要自动/描述触发就保持 `false` 或不写。
- 目录描述是模型每轮的常驻成本；正文只在加载时进上下文，所以可以把长流程放正文与 `references/`。
- 安装示例：把 `<project>/skill/<name>/` 复制到 `<DSH_HOME>/skills/<name>/`（默认 `~/.dsh/skills/<name>/`），确认 `SKILL.md`、包装脚本、核心依赖和参考资料一起复制。
- 源与安装副本必须同步。可用 Python 比较：
  ```python
  from pathlib import Path
  src = Path("<project>/skill/<name>")
  dst = Path.home() / ".dsh" / "skills" / "<name>"
  print((src / "SKILL.md").read_bytes() == (dst / "SKILL.md").read_bytes())
  ```
  可移植的 skill 应把运行所需的 Python 模块/数据一并放在 `scripts/`，包装器用 `Path(__file__).resolve().parent` 相对定位，不写本机绝对路径；这样复制整个 skill 目录到别的 harness 也能直接用。
- **实际故障**：2026-12-22 安装副本 `SKILL.md` 的 `disable-model-invocation` 被改成了 `true`，项目源仍为 `false`；模型侧目录立即少了 `fanqie-novel-api`。复制回项目源后 DSH 的 watcher 刷新，可用技能目录里重新出现。看不到 skill 时先检查这一行和安装位置。
- 本地 skill 的脚本引用：在 `SKILL.md` 写**相对路径**（相对技能根/项目根）的调用示例，并保留 `FANQIE_API_HOME` 这类环境变量覆盖；包装器用 `Path(__file__).resolve().parent` 定位随包核心，只做 `resolve_project_home()` + 调 CLI，不复制核心代码。不要写本机绝对路径。
- 当前会话 tools 中可直接 `skill(name="fanqie-novel-api")`；用户显式输入 `/fanqie-novel-api` 也会加载它。

## 2. DSH 自动读取的工作区指令文件

DSH 的 `dsh-agent-instructions` 默认候选名是 **`AGENTS.md` / `CLAUDE.md`**（还有 `AGENTS.local.md`/`CLAUDE.local.md` 叠加）。新工作区的启动说明放在 `AGENTS.md` 才会被自动加载。

## 3. MCP：模型工具 vs 连接器页面

### 3.1 两种注册形态（关键区别）

| 方式 | 模型工具 | 连接器页面“自定义 MCP 服务器” |
|---|---|---|
| 直接插入 `@deepseek-ai/dsh-mcp-client` 行 | 能用 `mcp__<server>__*` | **不显示**（该页面只读 MCP manager 的 server 行） |
| 插入 `@deepseek-ai/dsh-mcp-manager/server` 行 | 能用；由已挂载的 MCP manager 托管 | **显示**，可以开关/设置/测试连接 |

DSH web/desktop profile 已经挂载了 `mcp-manager`；要出现在用户截图所在的 **插件 → 连接器 → 自定义 MCP 服务器**，用 server 行。

### 3.2 配置型 bundle 的结构

`dsh-bundle/fanqie-mcp/`：

- `package.json`（目录链接包）：
  ```json
  {
    "name": "@local/fanqie-mcp",
    "version": "0.1.0",
    "private": true,
    "type": "module",
    "exports": {"./locale/*.json": "./locale/*.json", "./icon": "./icon.svg"},
    "files": ["cordis.patch.yml", "locale/*.json", "docs", "icon.svg"],
    "dsh": {"bundle": {"patch": "./cordis.patch.yml"}}
  }
  ```
- `cordis.patch.yml`（**可移植版本，全部相对路径**）：
  ```yaml
  - insert:
      - id: mcp-server-fanqie
        name: '@deepseek-ai/dsh-mcp-manager/server'
        config:
          serverName: fanqie
          transport: stdio
          command: python
          args:
            - '-X'
            - 'utf8'
            - 'fanqie_mcp.py'
          cwd: 'node_modules/@local/fanqie-mcp'
          startupTimeoutMs: 30000
          toolCallTimeoutMs: 600000
  ```
  要点：`name` 必须是 `@deepseek-ai/dsh-mcp-manager/server`；`id` 建议 `mcp-server-<serverName>`；`serverName` 即工具前缀；manager/server 的 config 是一个 server entry **不含 `enabled`**（行级用 `disabled: true` 关闭；不要在 config 里放 `enabled`/`failOnStartupError` 等未列字段）。
  **把运行代码一起放进 bundle**（`fanqie_mcp.py` 及它 import 的 API 模块、数据文件），并在 `package.json` 的 `files` 中列出；`plugin_manager install_bundle` 会把 bundle 安装/链接到 profile 根的 `node_modules/@local/fanqie-mcp`。DSH Host 的 cwd 是 profile 根（用 `psutil.Process(pid).cwd()` 可核实），因此上述 `cwd` 相对 Host 即可找到包内脚本。**不要在 bundle 配置里写解释器绝对路径 / 用户目录 / 项目盘的绝对路径**——换机器、换盘、复制到别的 harness 后会失效。`python` 假设在 PATH 中；若目标环境命令名不同（如 `py`/`python3`）只改 `command` 即可。
  给通用 MCP harness 的 `.mcp.json`（项目根，stdio）可用：
  ```json
  {"mcpServers":{"fanqie":{"type":"stdio","command":"python","args":["-X","utf8","fanqie_mcp.py"]}}}
  ```
  前提是 harness 以项目根为工作目录并使用相对路径；项目根的 `fanqie_mcp.py` 自身用 `Path(__file__).resolve().parent` 找同目录依赖。不要在这份配置里写绝对路径。
- `locale/en.json`、`locale/zh.json`：`meta.title/description/detail`（连接器/插件卡片显示）；`docs/DETAIL.md`、`icon.svg` 可选但建议有。
- 若某 harness 不把你给的 cwd 当项目根，或路径解析规则不同：在它自己的配置格式里使用该 harness 提供的“项目根/工作区”变量（如 `${workspaceFolder}`），或者文档说明从项目根目录启动；不要退回硬编码绝对路径。
- `toolCallTimeoutMs`：下载等长工具给 600000（10 分钟）；默认 60000 可能不够。`toolLoading` 可选 `on-demand`，但直接工具易发现可保持默认 eager。

### 3.3 安装、重载、验证

1. 从项目根目录的 DSH 工具：
   `plugin_manager action=install_bundle target="<project>/dsh-bundle/<bundle>"`（target 用该 harness 要求的目录形式；本机可以传相对项目根的目录）  
   返回 `application: "applied"` 即已生效；当前 profile 的 `package.json` 会出现 `"@local/<bundle>"` 并加入 `dsh.profile.bundles`。
2. 修改了 linked bundle 源的 `cordis.patch.yml` 后：
   - `plugin_manager action=set_bundle target="@local/fanqie-mcp" enabled=false`
   - `plugin_manager action=set_bundle target="@local/fanqie-mcp" enabled=true`
   使其重新装载 patch。只保存文件并不保证正在运行的 Host 重新读取 bundle patch。
3. 验证两层：
   - 模型侧：当前工具能调 `mcp__fanqie__catalog` / `app_rank` 等（不是只 `ping`）。
   - UI：**插件 → 连接器 → 自定义 MCP 服务器**（页面标题可能因版本略异；英文 Connectors）应看到 `fanqie` 一行，命令 `python`，开关打开。连接器是 `@deepseek-ai/dsh-client-ui-connectors` 的 Tab；其 custom section 由 `mcp-manager` 的 `server` 行列表生成。
4. 更改 `fanqie_mcp.py` 后，已经连上的 MCP 子进程不会自动重启；重开会话或让 bundle 重新加载/重启即可。
5. DSH 里所有 MCP 工具不会显示在“技能”里；Skills 与 MCP 是两套入口。看不到 MCP 时先确认用户是在看“连接器”而不是技能目录。

### 3.4 MCP stdio 服务兼容（纯标准库实现时）

- 传输：stdin/stdout 逐行 JSON-RPC 2.0（每条一行紧凑 JSON），stdout 绝不能被 print 混入日志；日志开 `FANQIE_MCP_DEBUG` 才写 stderr。
- 实现：initialize（回 `protocolVersion/capabilities.tools/serverInfo/instructions`）、notifications/initialized（不回复）、ping、tools/list、tools/call；未知请求方法返回 JSON-RPC `-32601`；工具参数错误以 `result.isError=true` 的 content 返回（不要发协议级错误，除非未知工具/params 形状错）。
- **2026-12 的 DSH 内置 SDK `@modelcontextprotocol/client` 2.2.0**：连接时会先用子进程发带 per-request envelope 的 `server/discover` 探测（modern era）。我们的 legacy 服务不认识该方法，于是回 `-32601`；客户端 classify 为 legacy，自动回退到普通 initialize（可协商 `2025-11-25`、`2025-06-18`、`2025-03-26`、`2024-11-05`、`2024-10-07`），成功。我们曾用 DSH Electron Node 直接 `import` 该 SDK 的 `Client` + `StdioClientTransport` 验证这一流程，接入真实 DSH 后 `mcp__fanqie__catalog` 也成功。
- 建议工具：数量小、语义清楚；一个 `catalog` 发现入口；输入 schema `additionalProperties:false`，参数校验友好错误；列表默认 brief，raw 显式 opt-in；结果返回 pagination token + 下一步提示。
- 工具名在 DSH 中是 `mcp__<serverName>__<toolName>`。`serverName` 只允许字母数字 `_ -` 且 ≤32 字符。
- 正式上线前至少手工 JSON-RPC 测试 + 可选官方 SDK 测试；把测试放 `tests/test_mcp.py`。

## 4. 常见症状 → 检查顺序

| 症状 | 很可能原因 | 处理 |
|---|---|---|
| 技能目录里没有自定义 skill | 装错根；flag true；名字/frontmatter 无效 | 确认 `~/.dsh/skills/<name>/SKILL.md`；比较源与安装副本 `disable-model-invocation`；确认 watcher 刷新，或直接 `skill(<name>)` 测试加载 |
| MCP 模型能调用，但“连接器”看不到 | bundle 直接插的是 `dsh-mcp-client` 而非 `mcp-manager/server` 行 | 改 bundle patch 为 manager/server row，`set_bundle` false→true 重载；刷新连接器页 |
| 安装 bundle 后全部 MCP 消失 | patch 写错、旧 row 未卸载、server 名冲突 | 看 plugin_manager 输出/日志；先禁用 bundle，改好再启用；`serverName` 在 manager 命名空间唯一 |
| 修改 MCP server 代码不生效 | 运行的子进程还是旧代码 | 切断/重启用 bundle 或重新开会话 |
| MCP 可见但工具调用参数校验报错 | inputSchema 与实现的 argparse/校验不一致 | 打开 `mcp-client` 的 tools/list 输出或直接 JSON-RPC 测；schema 与校验函数同步修 |
| 换目录后工具/技能失效 | bundle 与 skill wrapper 的绝对路径；未随包携带核心代码 | 全部改为相对：skill 用 `Path(__file__).parent` 并 vendored 核心依赖；bundle 使用包内相对 `cwd`（`node_modules/@local/fanqie-mcp`）；其它 harness 用项目根相对 `.mcp.json` |
| 连接器自定义区域整体不显示 | profile 缺少 mcp-manager / config-editor / plugin-manager / credentials 或 connectors 插件未启用 | 本项目 profile 已具备；用 dsh-doc 查对应能力 |
| 不知道用户所说“注册”是哪里 | 技能目录 vs 插件/Connectors vs 模型工具列表 | 三者分开核对，别只说“已装”；实际 UI 截图/页面验证 |
| 本地 Web 改完但浏览器还是旧 UI/旧数据 | 旧 `web_server` 进程没重启、浏览器静态缓存、签名侧车 `_FAILED` 永久熔断 | 重启自己的本地 Web（不要动 DSH 61567）并核对新 PID/`/api/health`；用新版本 query（如 `?v=rich6`）真实浏览器复验；外部 App/侧车失效要重试/重连并明示降级，不伪造数据 |

## 5. 日志与检查

- `<DSH_HOME>/profiles/<profile>/package.json`（默认 `~/.dsh/profiles/desktop/package.json`）：dependencies 里的 `"@local/<bundle>"`、`dsh.profile.bundles`。
- `<DSH_HOME>/profiles/<profile>/cordis.patch.yml`：已有自定义 MCP 的 manager/server 行样例（不要动其它行）。
- `<DSH_HOME>/profiles/<profile>/.plugin-manager/logs/...`：安装日志（pnpm/log）。
- `<DSH_HOME>/skills/<name>/SKILL.md`：已安装 skill。
- 当前会话工具调用结果与 `plugin_manager list_plugins/list_bundles` 输出可证明 `enabled`/`fiberPhase`；仅 `plugin_manager list_bundles` 的 `enabled:true` 没有证明工具可见，尽量补一次真实调用和 UI 确认。
- 不要把 DSH 配置直接写进 profile package.json 代替 plugin_manager；不要动 DSH 的 61567 端口或浏览器。

## 6. 已安装和运行中分别核实

在新会话记录已加载的指南名、服务名与实际 catalog 版本。对比源、候选归档、bundle、安装入口及个人指南各自摘要。目录链接一致不能证明已启动的进程已刷新。共享 GUI、隔离 headless 和协议直连分开记证。真实宿主未启动时先核对可用权限与环境，不复制凭据，不修改其他项目的注册。
