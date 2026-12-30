# 番茄小说 · Antigravity 插件

本目录是 `fanqie-api` 的 Antigravity 插件打包源，安装到 `~/.gemini/config/plugins/fanqie-novel/` 后由 Antigravity 自动发现并启用。

## 组成

- `plugin.json`：插件清单（显示名、描述、版本、建议提示）。
- `mcp_config.json`：注册名为 `fanqie` 的 stdio MCP 服务；启动参数使用 `${PLUGIN_ROOT}` 定位随包入口 `fanqie_mcp.py`，运行数据目录通过 `${PLUGIN_DATA}` 隔离，不写入插件目录。
- `skills/fanqie-novel/SKILL.md`：标准版纯 MCP 指南（只在使用已连接的 `fanqie` MCP 时启用；不要同时安装兼容 CLI Skill `fanqie-novel-api`）。
- `sidecars/status/`：轻量状态与快捷入口侧边栏面板（Node sidecar + 原生 JS/CSS）。只读本地书架、下载任务、数据目录和本地 Web 状态；快捷入口把指令发给当前/新对话，由 Agent 调用 MCP 工具，不直接修改数据。
- `fanqie_mcp.py` 及随包依赖：由 `tools/build_agent_packages.py` 从项目根权威源同步，不要只改本目录副本。
- `THIRD_PARTY_NOTICES.md`、`licenses/GPL-3.0.txt`、`assets/logo.svg`：来源、许可与图标。

## 更新方式

在 `fanqie-api/` 根目录修改权威源后，运行：

```powershell
python -B -X utf8 tools/build_agent_packages.py --sync-bundles
python -B -X utf8 tools/build_agent_packages.py --check
```

`--sync-bundles` 只同步生成副本（兼容 Skill、DSH bundle、Antigravity 插件），不修改 `dist/`。再把 `antigravity-plugin/fanqie-novel/` 同步到 `~/.gemini/config/plugins/fanqie-novel/`；不要在插件安装目录中保存用户数据。

## 运行数据目录

插件默认将以下目录放在 Antigravity 提供的 `${PLUGIN_DATA}` 下：

- `FANQIE_BOOKSHELF_DIR`：`${PLUGIN_DATA}/bookshelf`
- `FANQIE_DOWNLOAD_DIR`：`${PLUGIN_DATA}/downloads`
- `FANQIE_EXPORT_DIR`：`${PLUGIN_DATA}/exports`
- `FANQIE_JOB_DIR`：`${PLUGIN_DATA}/jobs`
- `FANQIE_DEVICE_CACHE`：`${PLUGIN_DATA}/cache/device.json`

如需与本地 CLI/Web 共享书架或下载目录，可修改 `mcp_config.json` 中对应环境变量为同一个绝对路径（面板会跟随显示）。

`${PLUGIN_DATA}` 在本机解析为 `~/.gemini/antigravity/plugin_data/fanqie-novel`。侧边栏面板的“本地数据位置”卡片会读取 `mcp_config.json` 并显示实际解析路径；面板只读本地数据，不直接修改书架或任务。项目 CLI/Web 默认使用各自目录（如 `fanqie-api/bookshelf`、`fanqie-api/downloads`），与插件目录分开。
