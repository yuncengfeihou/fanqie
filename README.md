# 番茄小说工具箱

在本机查榜、找书、读书评，或让第三方 Agent 比较多部作品、导出选书结果、管理本地书架。日常使用只需 Python 3.10 及以上版本和标准库。查询实时数据需要联网，无需安装原 APK 或启动模拟器。

| 使用场景 | 从这里开始 |
|---|---|
| 在浏览器中浏览作品、看详情、管理书架 | [启动本地 Web](#本地使用) |
| 让支持 MCP 的 Agent 调用工具 | [标准包 fanqie-agent.zip](fanqie-api/dist/fanqie-agent.zip) · [接入步骤](#接入第三方-agent) |
| 宿主仅支持运行脚本，或明确使用 CLI | [兼容包 fanqie-cli-skill.zip](fanqie-api/dist/fanqie-cli-skill.zip) · [命令参考](fanqie-api/README.md) |
| 交给开发 Agent 适配新版本或修复缺陷 | [维护入口](AGENTS.md) · [现行 SPEC](fanqie-api/docs/SPEC.md) · [升级指南](fanqie-api/docs/MAINTENANCE.md) |

当前签收基线为 **1.3.0 / MCP 0.6.0**，适配番茄小说 7.4.9.32；1.3.0（R04）已由独立第三方复核建议签收。签收状态与已知边界以[当前交接](FANQIE_ACCEPTANCE_HANDOFF.md)为准。

## 本地使用

以下命令从本 README 所在目录执行。先确认 `python --version`，再选择一个入口。

```powershell
python -B -X utf8 fanqie-api/web_server.py --host 127.0.0.1 --port 8766
```

打开 [本地 Web](http://127.0.0.1:8766/)，从榜单或搜索进入书籍详情。用 Ctrl+C 停止自己启动的服务。请保留显式端口，避免占用本机其他项目的服务。

只想查看可用榜单时，直接运行以下命令。CLI 与 MCP 都可以独立运行。

```powershell
python -B -X utf8 fanqie-api/fanqie_cli.py ranks
```

## 接入第三方 Agent

### 标准版

1. 对照 [SHA256SUMS.txt](fanqie-api/dist/SHA256SUMS.txt) 校验标准包，解压到新的空目录。找到同时含有 `.mcp.json`、`mcp/` 和 `skills/` 的 **fanqie-agent/** 子目录。
2. 在宿主中添加名为 `fanqie` 的本地 stdio 服务。将服务工作目录设为上一步的 `fanqie-agent/`。支持导入的宿主可以直接读取随包 `.mcp.json`。已有其他服务时只合并 `fanqie` 这一项。
3. 宿主支持 Skill 时，将解压包里的 `skills/fanqie-novel/` 整个目录放到该宿主识别的技能根目录并启用。指南负责说明如何调用工具，服务提供实际能力。只支持 MCP 的宿主也能直接调用工具。
4. 重新加载该连接，打开一个新会话，按下文验证。无需开启 Web 端口。

随包配置如下。如果宿主只有表单，分别填写命令、参数和工作目录。参数按数组逐项传入。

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

**从源码运行**时，工作目录改为 `fanqie-api/`，使用[源码配置](fanqie-api/.mcp.json)。入口是 `fanqie_mcp.py`，少一层 `mcp/`。两种配置只选一种，避免注册同名服务。

### 验证连接

先发送这条不依赖上游的指令。

> 只调用 fanqie 的 catalog，告诉我服务版本、App 榜单分组数和榜单总数。如果没有连接，请停止并说明缺少什么。

当前基线应返回 **0.6.0、10 组、65 个榜单**；在宿主工具列表或 MCP 的 `tools/list` 中应看到 18 个工具（另有 1.3.0 的完整榜单等能力）。再用一次只读查询验证联网能力。

> 用 fanqie 的 app_rank 查男频推荐榜，rank 为 app_recommend，取第一页，只展示前 5 本的书名和作者。不要下载、导出或写入书架。

| 现象 | 先检查 |
|---|---|
| 找不到入口文件 | 工作目录是否含有配置中指定的相对脚本，解压后是否漏进了一层目录 |
| 有指南却看不到工具 | 宿主进程能否找到 Python、是否启用了 stdio 服务、是否在新会话中加载了连接 |
| 工具数或版本不符 | 查看该服务实际启动的目录，排除旧版进程或重复注册 |
| 目录正常，实时查询失败 | 分别记录网络错误、上游状态与查询参数。不要把连接成功当作实时数据验证通过 |

### 兼容版

仅在宿主无法使用 MCP 或明确使用 CLI 时选用。解压兼容包后，将 `fanqie-novel-api/` 连同 `scripts/` 一起安装到宿主的技能目录。不要同时启用两个番茄指南。可在兼容包解压根运行 `python -B -X utf8 fanqie-novel-api/scripts/fanqie.py ranks` 验证。

## 15 个工具可以做什么

| 场景 | 工具 | 使用要点 |
|---|---|---|
| 确认目录、看榜 | `catalog`、`app_rank`、`web_rank` | 同名榜先确认分组和 key。普通 App 榜按偏移续页，礼物榜按页号续页 |
| 按分类发现作品 | `categories`、`app_category_books`、`web_category_books` | 分类与筛选条件使用对应来源的值 |
| 搜书和推荐 | `search`、`recommend` | 联想词仅支持单页，不支持导出 |
| 了解和比较作品 | `book_detail`、`batch_book_detail`、`book_comments` | 点评人数与书评条数分别展示，未返回的值保留为空 |
| 保存选书结果 | `export_books` | 先在列表请求中设置 `prepare_export=true`，再在同一服务进程中导出该快照。需要的字段应在查询时选好 |
| 本地书架和 TXT | `local_bookshelf`、`download_book`、`download_job` | 明确授权后再写入。后台任务可查询进度和取消 |

只使用匿名公开且有权访问的内容。书架为本地数据，不同步 App 账户。升级时保留用户数据，可通过 `FANQIE_BOOKSHELF_DIR`、`FANQIE_DOWNLOAD_DIR`、`FANQIE_EXPORT_DIR`、`FANQIE_JOB_DIR` 指定独立目录。相对值以进程工作目录为基准。不要把缓存、用户文件或整个工作区发送给第三方。

## 更多资料

- [产品使用手册](fanqie-api/README.md) · [API 参考](fanqie-api/API_REFERENCE.md) · [MCP、DSH 与 CLI 接入详解](fanqie-api/MCP_AND_SKILL.md)
- [开发文档与保留规则](fanqie-api/docs/README.md) · [跨项目开发工作流](engineering/README.md)。开发工作流只供维护者使用，安装番茄工具时无需复制。
