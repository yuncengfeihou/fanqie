# 番茄小说 Agent 兼容版（自包含 CLI Skill）

版本 **1.2.2** · 无 MCP、无 Web、无原项目源码依赖 · 仅 Python 3.10+ 标准库

本次更新标准版 MCP 礼物榜续页逻辑，兼容版 CLI 行为不变。

本包保留自包含的 CLI Skill，适合**没有 MCP 的宿主**，或用户**明确要求 CLI/批处理/JSON-CSV 导出/TXT 下载**的场景。
它不注册 MCP 服务。若当前宿主已连接 fanqie MCP，请改用标准版 `fanqie-agent.zip` 的 `fanqie-novel` Skill，不要同时启用两个番茄 Skill。

## 包内结构

| 路径 | 内容 |
|---|---|
| `fanqie-novel-api/SKILL.md` | 兼容 Skill 指南（名称 `fanqie-novel-api`，仅无 MCP/明确 CLI 时使用） |
| `fanqie-novel-api/scripts/fanqie.py` | 相对定位的 CLI 入口；同目录含 `fanqie_cli.py`、`fanqie_api.py`、`official_api.py`、`bookshelf_store.py`、`fanqie_paths.py`、`pua_tables.json` |
| `fanqie-novel-api/THIRD_PARTY_NOTICES.md` | 来源说明 |
| `README.md`、`manifest.json` | 安装说明与清单（字节数、SHA-256、版本） |
| `THIRD_PARTY_NOTICES.md`、`licenses/GPL-3.0.txt` | 许可与来源 |

## 安装

1. 解压 `fanqie-cli-skill.zip` 到临时目录。
2. 把完整的 **`fanqie-novel-api/`** 文件夹复制到宿主的 Skill 发现根（DSH 用户技能根示例：`<DSH_HOME>/skills/fanqie-novel-api/`）。整个文件夹一起复制：`SKILL.md` 和 `scripts/` 都不能少。
3. 不要注册 MCP；本包没有 MCP 服务。不要再同时启用标准 Skill `fanqie-novel`（两者只选一个）。
4. 在 Skill 根目录（或把路径拼成相对该根目录）自检：

   ```powershell
   python -X utf8 scripts/fanqie.py --help
   python -X utf8 scripts/fanqie.py ranks
   ```

   `--help` 应列出 `ranks/rank/categories/category-books/search/recommend/info/comments/shelf/download` 等子命令；`ranks` 列出 App 榜单 key。
5. 可选：`FANQIE_API_HOME` 只作为开发覆盖（指向含 `fanqie_cli.py` 的另一目录）。普通使用不要设置它，脚本用 `Path(__file__).resolve().parent` 找随包核心，所有路径相对，不依赖原仓库。

## CLI 能力与常用示例

```powershell
# 榜单与分页（普通 App 榜无损连续翻页保持 --limit 30 或 --pages）
python -X utf8 scripts/fanqie.py rank --source app --rank female_completed --pages 2 --limit 30 --format json --out female_completed_p2.json

# 搜索真实翻页（自动带 search_id/passback；或手动 --offset/--search-id/--passback）
python -X utf8 scripts/fanqie.py search 斗破 --pages 2 --limit 20 --format json --out search_p2.json

# 新分类页原子（把返回的 category_id/category_type/selected_items/... 一起用）
python -X utf8 scripts/fanqie.py categories --source app --app-mode new --tab 女生 --dim 口碑 --format json --out atoms.json
python -X utf8 scripts/fanqie.py category-books --category <原子ID> --app-new-page --category-type <Tab类型> --selected-items <值> --selected-item-from-front-page <值> --limit 20

# 详情/书评（区分 score、score_count 点评人数、comment_count/total 书评条数；latest 统计为 null）
python -X utf8 scripts/fanqie.py info <book_id> --format json --out detail.json
python -X utf8 scripts/fanqie.py comments <book_id> --sort smart --limit 10 --format json --out reviews_hot.json
python -X utf8 scripts/fanqie.py comments <book_id> --sort latest --limit 10 --format json --out reviews_new.json

# JSON/CSV 落盘、从导出 JSON 提取书号批量下载（--input-json）
python -X utf8 scripts/fanqie.py rank --source app --rank app_recommend --limit 30 --format csv --out rank.csv
python -X utf8 scripts/fanqie.py download --input-json search_p2.json --out downloads --limit 2 --start 1 --end 1

# 本地书架（资料快照；移出保留已下载 TXT）
python -X utf8 scripts/fanqie.py shelf add <book_id> --shelf-dir bookshelf
python -X utf8 scripts/fanqie.py shelf list --json
python -X utf8 scripts/fanqie.py shelf remove <book_id> --shelf-dir bookshelf
```

- `--format json --out X.json` / `--format csv --out X.csv` 会按扩展名和参数写文件；`--input-json` 从 `rank/categories/recommend/search` 导出的元数据 JSON 递归提取 `book_id/bookId`（需要 title/book_name 等元数据）。
- 下载目录优先级：`download --out DIR` 或列表附带 `--download DIR`（显式） > `FANQIE_DOWNLOAD_DIR` > 当前工作目录 `downloads/`。**相对环境变量按当前进程 cwd 解析**；`download --out` 与其它子命令的输出文件 `--out` 含义不同。
- 书架目录优先级：`--shelf-dir`（显式） > `FANQIE_BOOKSHELF_DIR` > cwd 下 `bookshelf/`。Web 对应 `--bookshelf`，MCP 共享同一环境变量（MCP/Web 未设置时默认在脚本旁目录）。要跨入口/跨 cwd 共享，由宿主给所有入口注入**同一个绝对路径**；未设置时保留各自原默认，不自动共享。
- **1.2.1 同步**：CLI 命令与参数不变；共享 `fanqie_api.py` 随包更新了 `app_rank_pages` 的停止/resume 一致性（`exhausted`/`empty_page`/`missing_state`/`stalled`/`no_new_items` 不留下无效续页状态，循环/异常优先于页数上限）。
- **R1/1.2.0 离线重试修复**：书架 `shelf list` 的 `offline.status`/`attempt` 只表示本次尝试，`last_success` 保留上次成功 TXT 关联。已成功后重复 `save_offline` 因同名冲突或上游异常失败时状态显示“本次重存失败 · 旧 TXT 可用”，不冒充成功、不丢旧文件关联；原 TXT 字节不变且 Web/MCP 仍可取回；只有显式 `overwrite=true` 成功才替换。CLI `shelf` 的 `list/get` 只读，`add` 写索引/快照，`remove` 删除索引/快照但**不删除已下载 TXT**（只说原位置保留）；CLI 用法提示不写死自定义目录。默认 `overwrite` 与目录优先级均未改变。
- **第二至四轮 A12/A16**：TXT 使用同目录唯一临时文件原子提交，写入中断、磁盘不足或提交失败不会破坏旧成功文件；仅公开书架的错误、异常与历史诊断字段（含嵌套与历史记录）处理本地路径：新系统异常按类型/错误码转译，历史诊断无法可靠判断边界时整条降级为安全提示，书名、分类、简介、标签等业务数据保持原文；CLI 显式下载成功路径仍按原合同输出。
- 下载/书架写入只在用户明确要求时执行；同一本书已存在 TXT 时 CLI 默认不覆盖（`--overwrite` 才替换）。仅用于个人学习、研究与备份，遵守版权。

## 自检与边界

- 本包离线只依赖 Python 标准库；`--help`、`ranks` 不联网。实际抓取/书评/下载需要网络（匿名公开接口，小样本、有限重试、原有节流）。
- 原有指标口径不变：`score` 是评分，`score_count` 是点评人数，`comment_count`/`total` 是书评条数；`latest` 页统计 `null`（未下发）不是 0；不编造。
- CLI 已支持搜索/书评连续分页、结果 JSON/CSV 输出与 TXT 下载；**不提供** MCP 的查询快照导出、后台任务队列、批量详情与字段投影。这些能力在标准版 MCP 中，Web 后台队列属于开发版/Web，不是本 CLI Skill。
- 若安装后 `fanqie-novel-api` 不可见，检查安装副本 frontmatter 的 `disable-model-invocation: false`，或通过宿主支持的方式重新扫描 Skill。

## 更新、迁移与回滚

- 更新：先停用旧 Skill 并备份整个 `fanqie-novel-api/` 目录与数据，再把新 `fanqie-novel-api/` 复制到发现根；核对 `manifest.json` 哈希。数据默认在 cwd 的 `bookshelf/`/`downloads/`；要跨越 cwd 或升级保留，请让宿主通过 `FANQIE_BOOKSHELF_DIR`/`FANQIE_DOWNLOAD_DIR` 指向固定的外部目录。
- 从旧版迁移：记录旧 Skill 路径、旧书架/TXT 数据位置；复制或重命名旧目录为备份（不要删除）；停用旧版后安装本兼容版或标准版（二选一），把环境变量/显式参数指向原数据位置即可读取旧书架索引、快照与离线 TXT，不自动复制/搬运/清空。
- 回滚：停用当前 Skill，恢复备份的原 Skill 目录与原来的服务配置/目录指向，重新验证工具/技能发现及旧书架可读。本兼容版不注册 MCP，不会覆盖其他服务。
- 许可与来源：见包内 `THIRD_PARTY_NOTICES.md` 与 `licenses/GPL-3.0.txt`。
