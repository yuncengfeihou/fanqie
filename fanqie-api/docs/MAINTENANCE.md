# 番茄小说 · 日常维护与 APK 升级

从产品根运行命令。版本状态只在 [交接单](../../FANQIE_ACCEPTANCE_HANDOFF.md) 更新。第三方执行以 [现行 SPEC](SPEC.md) 为准。

## 五分钟内先确定要做的事

| 变更 | 最先执行 | 扩展条件 |
|---|---|---|
| 只读盘点 | `python -B -X utf8 tools/project_check.py` | 摘要不符先辨别是新交付还是误改，不自动重建 |
| 礼物榜或可选参数回归 | `python -B -X utf8 tools/project_check.py --quick` | 当前签收基线 1.3.0（R04 已独立签收）；R03/1.2.2 证据保留。开发中源码测试可直接运行下方类名 |
| 修改搜索、书评或任务 | 选对应客户端夹具和 MCP 参数用例 | 影响同一分页机制、文件原子提交、共享状态时查所有调用方 |
| 调整缓存或 Web | 离线断言、Web smoke、原页面观察 | 渲染变化加动画计数和节点身份。缓存变化冷、热、刷新及并发分测 |
| 只改指南与流程 | 检查文档链接、结果表和受影响发布输入 | 标准包内指南属于制品输入，产品外维护文档不改变 ZIP |
| 改发布物、安装或入口合同 | 先取原件摘要，按 SPEC 在副本完整验收 | 使用新候选摘要，不得沿用旧宿主结果 |

```powershell
python -B -X utf8 tests/test_agent_p1.py RankExportRegressionTests
python -B -X utf8 tests/test_agent_p1.py SearchPaginationContractTests CommentsPaginationContractTests
python -B -X utf8 tests/test_agent_exports_unit.py
python -B -X utf8 tests/test_download_jobs_unit.py
python -B -X utf8 tests/test_detail_projection_unit.py
```

已知 Windows 临时目录权限问题可在隔离副本使用历史 `research/audit/independent_1.2.0_R01/adapt.py` 作为启动器，后接测试脚本和类名。它只适配 mkdtemp，不改变断言。记录适配。测试不能使用个人书架、下载目录、真实账户数据或运行中服务。快速检查仅核对发行版和固定用例，退出 0 不代表已签收。

## 新 APK 到手

1. **保留输入**　新旧 APK 分开存放，核对来源、包名、版本和 SHA-256。不得仅根据文件名确定版本。在产品根给脚本显式传入指定 APK。确认目标是 com.dragon.read，若包名不同则暂停升级判定。不要覆盖旧 APK 或直接运行含历史路径的批处理。
2. **冻结现状**　登记当前正式五件、MCP 版本与工具定义、上次签收版本、已知例外和旧回滚材料。以 `research/audit/upgrades/<版本号>/<轮次>/` 为新证据根。禁止重复写入 `new_apk/`。把 [升级差异单](UPGRADE_TEMPLATE.md) 复制到本轮目录，先写输入与范围。
3. **三向差异**　根据已获准分析的样本分别比对路由集合、页面到数据来源的调用链、请求默认值和响应字段。独立核对主机、身份、单位、缺失语义与缓存键。版本不变的入口也要看实际来源是否改变。旧结论只在旧版成立。
4. **逐项验证**　先固定一条真实用户路径和一条失败路径。兼容旧参数、未知值显示、限速和错误分层。优先确认源与真实页面一致，再做性能和入口扩展。每项标明已复核、仅静态、受阻、明确不接入。
5. **小步改造**　优先改根目录权威源。共享转换变化时同步 CLI、Web、MCP 和说明，按受影响范围执行测试。前端改动更新 index.html 资源版本。每次新缺陷先补固定反例，保留修前结果。
6. **冻结交回**　在隔离副本构建两次，核对摘要和安装副本，完成正式矩阵、升级与回滚演练。发布前保存旧候选及其摘要。新候选确认后再将 project_check.py 的版本、证据目录与文档指针同步到新记录。保留上代快照和测试依赖。回滚仅还原程序、配置及指南，保留用户数据和新任务记录。

```powershell
# 把文件名换成用户交付的实际文件名
Get-FileHash -LiteralPath ../new.apk -Algorithm SHA256
python -B -X utf8 research/axml.py ../new.apk
python -B -X utf8 tools/build_agent_packages.py --check
```

## 番茄必看的分支

| 领域 | 易漏差异 | 证据 |
|---|---|---|
| 数据通道 | 搜索、榜单、详情、书评与阅读链主机可不同 | 同对象、同参数、近时来源。不得合并不同口径的同名字段 |
| 翻页 | 普通榜偏移及会话、礼物榜页号、搜索三元组、书评游标 | 重放续页对象、已访问状态、跨页重复、失败重试、0 与空值 |
| 统计 | 热门书评条数和点评人数有不同来源，最新排序可能缺失 | 分别核对 total 和 score_count，未提供不补零 |
| 导出 | 列表裁剪、长书号、公式前缀、部分授权、同名竞争 | 同一快照双格式、读回逐行对照、无额外请求或覆盖 |
| 文件与任务 | 排队、运行、提交前后、崩溃重启 | 状态与实际文件一致，错误信息脱敏，历史记录可查 |
| 前端 | 旧回调覆盖新书、动画重播、缓存误判 | 同一节点、一次动画、刷新回源与热缓存命中分开 |
| 宿主 | 版本标签与进程不一致，已装指南未更新 | 新会话实调 catalog 与业务工具，比较安装摘要，断开 MCP 需停止 |

过往指标、缓存与 UI 测量方法见 [工程记录](FANQIE_ENGINEERING_NOTES.md)。
