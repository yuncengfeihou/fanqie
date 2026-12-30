# DSH 全新子会话半边验收摘要

- 生成时间：2026-12-25T13:33:34+08:00
- 会话标识：`session-8aff8166-c6e4-4039-a515-219a7d5f2133`
- 工作区：番茄小说
- 时区：Asia/Shanghai
- 会话类型：全新 DSH 子会话
- 结论：**PASS**

## 1. 只读边界

本次验证未修改源码、dist、既有报告、配置或插件；未调用 `plugin_manager`；未下载正文、未写书架、未调用导出或后台下载。除用户指定的两份 final 证据外，不写入其它报告。

## 2. Skill 与 MCP 调用顺序

首先加载 `fanqie-novel`，随后仅按以下顺序调用 fanqie MCP：

| 顺序 | 工具 | 关键参数 | 结果 |
|---|---|---|---|
| 1 | `mcp__fanqie__catalog` | 无 | 成功 |
| 2 | `mcp__fanqie__app_rank` | `rank="app_recommend"`, `limit=3`, `detail="brief"` | 成功 |
| 3 | `mcp__fanqie__batch_book_detail` | 两个字符串书号；`fields=["title","score"]` | 成功 |

模型侧可见 fanqie 工具共 **15** 个：`catalog`、`app_rank`、`web_rank`、`categories`、`app_category_books`、`web_category_books`、`recommend`、`search`、`book_detail`、`batch_book_detail`、`book_comments`、`local_bookshelf`、`download_book`、`export_books`、`download_job`。

### 2.1 catalog 身份与计数

- Server：`fanqie-api`
- Version：`0.5.0`
- Transport：`stdio`（由 catalog 自报）
- `app_ranks=65`、`groups=10`、`app_new_tabs=11`、`search_tabs=10`
- 验证 `app_recommend`：`group=male`、`label=推荐榜`、`algo_type=101`

### 2.2 app_rank 返回关系

- 返回身份：`source=app_rank`、`rank.key=app_recommend`、`group=male`、`algo_type=101`、`category_id=0`
- 实际返回 **3** 条，书号去重后 **3** 条，重复 **0**
- `pagination.has_more=true`、`next_offset=30`、`offset=0`、`limit=3`
- 参数关系：`limit=3` 只截断服务端通常 30 本一页的首屏，因此本次是 3 本样本，不是完整榜单页；续页游标值未记录

### 2.3 batch_book_detail 返回关系

- 返回身份：`source=app_book_detail`
- 观测时间：2026-12-25T13:28:36+08:00
- `requested_count=2`、`unique_count=2`、`ok_count=2`、`partial_count=0`、`failed_count=0`、`partial=false`
- 两个输入均为字符串书号，顺序通过 `input_indices=[0]`、`[1]` 保留
- 虽只请求 `title`、`score`，返回仍自动保留 `book_id`
- 动态书名与评分值未写入证据

## 3. DSH 页面核对

通过本会话 DSH 窗口的无障碍树及截图只读核对：

- 连接器页面中名称为 `fanqie` 的行恰好 **1** 条，开关可见为**开启**
- 该结论仅针对 fanqie 连接器行，不表示页面只有这一个连接器
- 技能中心可见标准 Skill `fanqie-novel`，状态为“已启用：模型可调用（点击禁用）”
- 安装副本 frontmatter：`disable-model-invocation: false`
- 核对后已恢复原会话页面

## 4. initialize / tools/list 可见性

`initialize` 与 `tools/list` 由 **DSH host** 管理。本次只读检查了可访问的 DSH desktop-profile 日志，未找到包含 `fanqie`、`MCP`、`initialize` 或 `tools/list` 的相关宿主记录。

因此本证据只声明：**模型侧可见 15 个 fanqie 工具，并通过宿主暴露的 `mcp__fanqie__*` 工具调用**；不声称模型直接建立或检查了 stdio 会话。

## 5. SHA-256 计算范围与结果

计算使用 Python 标准库逐字节读取，未写入被检查文件。

范围：

1. 当前安装 bundle 的 **17 个静态包文件**（`package.json` 的 `files` 清单范围）
2. 当前安装 Skill 的 `SKILL.md`，并与源 Skill 对比
3. `dist` 中 5 个发布产物
4. standard ZIP 整文件哈希、15 个条目清单，以及其中 9 个 MCP 核心文件和 Skill 与安装副本的内容比对
5. 排除 `__pycache__`、`.cache`、运行期书架、任务、下载和动态 API 响应

安装 bundle 是指向源 bundle 的符号链接；本次仍分别读取安装路径与源 bundle 路径计算，17/17 静态文件哈希一致。

### 5.1 standard ZIP

- 文件：`fanqie-agent.zip`
- 大小：128137 字节
- 期望 SHA-256：`9bb3c75df80b902ea164ea9e26d9ef235bf52189b95b87b5ba168f674a763445`
- 实际 SHA-256：`9bb3c75df80b902ea164ea9e26d9ef235bf52189b95b87b5ba168f674a763445`
- 结果：**匹配**
- ZIP 条目数：15
- 已比对的 10 个 MCP/Skill 条目内容全部与当前安装副本一致

### 5.2 关键安装文件

| 文件 | 字节 | SHA-256 |
|---|---:|---|
| `fanqie_mcp.py` | 97862 | `ed3f01a483284bbf94672cc3bd3eefab208b5e11aca6f7797efca693bf902045` |
| `fanqie_api.py` | 87757 | `05d9c4f4a0eaa5467ce8e98de0ad00980976a77c3232c18d7b1bf22c95471932` |
| `official_api.py` | 59145 | `df2e32f88f91676ed81864c8fc508c1fc1d79396c54755948e9b5080272501a1` |
| `bookshelf_store.py` | 22999 | `c39b10b150f4825c66707e67f621c6f287c359bce829c384ba85059ad16bce0e` |
| `fanqie_paths.py` | 11832 | `e6e3bc023ff084bd463fe021acf521326bb8d1c09f61218d5d8670ee852c29d5` |
| `agent_exports.py` | 26061 | `4b2447ac646bdb624ff80a82701df3f1f5da6e356a22cd5b5b03527251b546c2` |
| `download_jobs.py` | 44864 | `77d322507a4318130caf26ed501bfbfa9091d10533dc709800126f6732081205` |
| `detail_projection.py` | 11991 | `abeff1923d07b5d7867f1643a7114ea1e815b0bf986bdde18951823a5515f1c4` |
| `pua_tables.json` | 9818 | `82215c36db26075ad4018040277e1b3e2f86a42cf65da37a157282c140ae8b05` |
| `SKILL.md` | 15774 | `2389d095e97c5c8435cb8f0efc5e7c031aa0156538ad4c85cffa46d015ae25fc` |

完整 17 文件哈希及其余发布产物哈希见同目录 JSON 证据。

## 6. 限制与脱敏

- 未取得可读的宿主 `initialize` / `tools/list` 日志，不冒充直接 stdio 验证
- 动态书名、评分正文、分页 session 值、token、凭据、私人路径与截图附件路径均未记录
- 书号仅作为用户指定的请求参数与计数关系保留

## 7. 证据文件

- `research/audit/agent_p1_p2/dsh_fresh_session/final/dsh_fresh_session_summary.json`
- `research/audit/agent_p1_p2/dsh_fresh_session/final/dsh_fresh_session_summary.md`
