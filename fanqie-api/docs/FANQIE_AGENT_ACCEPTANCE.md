# 番茄小说 Agent 交付独立验收报告

**结论：需返工，暂缓签收 1.0.0。** 标准版确实实现了 MCP 单入口，兼容版可独立运行。阻塞发布的主要问题是重复离线保存失败会破坏已有文件关联。第三方报告的“全部通过”也有几处证据不足。

| 项目 | 复核范围 |
|---|---|
| 规格 | FQ-AGENT-001 v1.0，原始 SPEC 的 SHA-256 为 `aba31f463a66d0bb52605adf179e9c0355cbafb20ed0f5d6d8449236c2c20258`，与编写时一致 |
| 交付版本 | Agent 1.0.0，MCP 0.3.0，按 0.2.0 工具合同复核 |
| 标准包 | `dist/fanqie-agent.zip`，87,426 字节，SHA-256 `cc44134cfdb05343051e5d7ce7609127ed0bfb5286963b8f8f50526c8a73fb53` |
| 兼容包 | `dist/fanqie-cli-skill.zip`，91,346 字节，SHA-256 `f462a00067c352ef878f24285131570393991dbe9b954cc5841eec06fb63a972` |
| 方法 | Windows，Python 3.14。先只读校验原件，再用隔离副本跑套件，另从原 ZIP 解压执行独立场景。没有修改业务代码、正式 ZIP、第三方报告、在用服务或个人书架 |
| 判定 | 16 项中 11 项通过，2 项失败，3 项现场复验受阻。受阻仅表示本次无法独立确认，不推断产品功能失效 |

## 一、必须修复

### R1 · A12 · 已有离线 TXT 在一次正常的防覆盖操作后失去关联

**影响**　用户按标准 Skill 指示传入 `overwrite=false`。第一次成功保存后，再次请求保存同一本书，文件内容仍在，Web 书架却无法取回。重建书架对象读取磁盘后依旧失败。

| 观测 | 首次成功 | 同名重试被拒绝后 |
|---|---|---|
| MCP 结果 | 成功 | 已存在，拒绝覆盖 |
| TXT 字节 | 记录原字节 | 逐字节一致 |
| 书架私有记录 | `_path` 存在 | `_path` 丢失，状态为 `failed` |
| 实际 HTTP 请求 `GET /api/bookshelf/<book_id>/file` | 200，内容正确 | 404 |

**定位**　`fanqie_mcp.py` 第 862–869 行在调用下载前标记 saving，异常后标记 failed。`bookshelf_store.py` 的 `mark_offline_running` 和 `mark_offline_failed` 都从 `get_entry` 取得已去掉私有路径的公开记录，再经 `set_offline` 整体写回。首次标记 saving 时旧路径已丢失。Web 的 `api_bookshelf_file` 依赖 `offline_path`，因此即使本地文件存在也会报 404。

**原测试为何漏掉**　`tests/test_agent_delivery.py` 的 A12 在一个尚未关联 TXT 的书架条目旁放置同名哨兵，验证拒绝覆盖和失败状态。它没有覆盖“先成功，后失败，最后重新取回”这一序列。附录使用正式包 MCP、真实书架和真实 HTTP 回环，只替换上游取书为合成夹具，已在本轮运行并触发断言。

**返工验收**　分开记录上次成功的离线文件和本次尝试结果。失败不得冒充成功，原已验证可用的 TXT 应继续在界面可取。保留私有路径，不把 `_path` 暴露到公开结果。补测同名冲突、上游异常、首次失败、重启复查与显式允许覆盖的成功分支。用同一共享目录确认旧文件在失败后仍可由 Web 取回，内容不变。不要通过修改默认覆盖参数规避问题。

### R2 · A16 · 目录、文档及证据需校正

| 复核发现 | 返工要求 |
|---|---|
| 用自定义 `custom_shelf` 与 `custom_txt` 复测，实际写入位置正确，但 `local_bookshelf.list` 仍报告 `bookshelf/shelf.json`，`remove` 仍声称文件保留在 `downloads/`。`add` 返回的存储说明也写死默认目录 | 保持字段兼容，明确逻辑标识与实际位置。配置了其他目录时提示应准确或只说“保留原 TXT”，顾及路径隐私。补测三项操作及 Web 同类提示 |
| 根 `README.md` 第 72–78 行仍推荐 8765，与本工作区红果服务冲突。`MCP_AND_SKILL.md` 第 30 行仍称下载之外均只读，遗漏书架写入和删除。根 README 第 66 行也漏掉移出书架的副作用 | 工作区示例显式使用 8766，保留历史参数默认值说明。列清 `list/get` 与 `add/remove/save_offline` 的差异，区分 App 榜已支持多页与搜索、书评仍需接续 |
| 交付报告 A14 称“DSH 实际备份与源哈希一致”。实测旧备份指南摘要为 `d1200a4f…cc357`，当前兼容指南为 `a9be3fa8…065a7`，两者描述确实不同。原 A14 自动化从新版兼容 ZIP 构造旧版 | 保留旧备份原样，分别标记旧版与新版摘要。旧备份与新版不同符合迁移预期。不得改写旧备份来凑一致。本轮另用真实备份验证回滚读取成功 |
| `third_party_codex_trace.json` 仍带本机用户名、解释器与项目绝对路径。DSH 插件截图含账号片段和无关工作区内容，且没有展示连接器开关 | 提交脱敏轨迹，截图仅保留必要区域。记录实际工具、版本、结果、开关和时间，不带用户目录、账号或原始分页值 |

**复验脚本注意事项**　`research/audit/agent_delivery/run_third_party_codex.py` 第 51、62–65、242–270 行会复制个人 `auth.json` 到工作区的固定目录，设置 `approval_policy=never` 和 `sandbox_mode=danger-full-access`，末尾清理忽略错误。本轮未运行该脚本。正式 ZIP 中未发现此脚本或凭据，未发现该临时目录残留。改为通过已授权宿主执行受限测试，避免复制个人凭据与放开权限。未获得安全的宿主环境时应如实标记待补验。

## 二、独立测试记录

五套测试退出码均为 0。统计沿用原脚本口径，包含断言分组和测试用例，合计 126 项。附录额外回归独立计为失败，不包含在 126 项内。

| 测试入口 | 结果 |
|---|---|
| `tests/test_offline.py` | 14/14 |
| `tests/live_smoke.py` | 29/29 |
| `tests/web_smoke.py` | 62/62 |
| `tests/test_mcp.py` | 6/6 |
| `tests/test_agent_delivery.py` | 15/15 |

**环境差异**　本机隔离环境拒绝写入 Python 默认安全临时目录。通过外层 Python 运行器将 `tempfile.mkdtemp` 替换为在独立测试副本中创建唯一普通目录，未改原脚本、业务代码、请求或断言。原制品只读校验、独立 ZIP 场景与附录不依赖该适配。复测后已清理主要隔离副本。首次尝试创建的 `research/audit/fq-ver-ks3vdcgu/` 在首个文件写入前即遭拒绝，系统也拒绝删除该目录。

### A01–A16 逐项签收表

| 编号 | 结论 | 依据及缺口 |
|---|---|---|
| A01 | 通过 | 正式包只读校验通过。在独立副本放入模拟设备缓存及业务文件后连续构建，两份 ZIP 均与原件逐字节相同。标准包 11 个清单成员、兼容包 12 个，另各有清单自身 |
| A02 | 通过 | 缺依赖、改核心、混入缓存、混入 CLI、改清单掩盖额外成员共 5 个反例均非零退出并定位 |
| A03 | 通过 | 中文空格目录、清空外部配置、由配置指定 cwd，独立初始化、加载 12 工具、目录及真实榜单查询通过 |
| A04 | 通过 | 根服务、解压标准包、DSH 白名单干净副本与基线比较通过。12 个工具、10 组、65 个唯一 key，未逐榜联网 |
| A05 | 通过 | 未知方法、未知工具、非法页数后仍能调目录，协议输出正常 |
| A06 | 受阻 | 标准指南单文件，第三方轨迹显示已连接时只用 fanqie 业务工具、未连接时停止。本轮未独立复跑有无 MCP 的两次真实宿主会话，原因见 R2 |
| A07 | 通过 | 推荐榜两页 30+30，书号无交集。另从正式 ZIP 查询女频完本和阅读榜，各请求 2 页，实收分别为 2 页 60 本、1 页 30 本，均有名次，本次交集 0 |
| A08 | 通过 | 搜索两页各 10 本，三参数续页无重复。新分类原子传至落地页返回 2 本 |
| A09 | 通过 | 详情和热门统计一致，热门两页各 10 条无重复，最新 10 条统计缺失。另从第二页搜索结果选书，热门、最新各 3 条，统计有无符合预期 |
| A10 | 通过 | 兼容包无外部源码，帮助、目录、JSON/CSV、搜索多页及输入 JSON 提取书号通过 |
| A11 | 通过 | 三端使用同一临时书架，顺序读写、移出、重启、旧格式复查通过。目录显示错误列入 R2，不据此推断并发安全 |
| A12 | 失败 | 基础优先级与防覆盖测试通过。额外测试在已有离线关联时稳定复现 200 → 404，见 R1 |
| A13 | 受阻 | 已安装标准 Skill 与 ZIP 的 SHA-256 一致，旧 Skill 已移出原发现位置。现有图片仅显示“插件 → 我的”。当前会话无 DSH 连接器调用入口，无法独立确认唯一启用行和真实调用。补交同一会话启用行与版本、目录、榜单调用证据 |
| A14 | 通过 | 在隔离环境从真实备份复制旧指南与运行文件，旧 CLI 读空书架，切换到标准包，仅加入一本书，无 TXT 下载，切回旧 CLI 能读取同一书号。原测试亦覆盖快照及 TXT 字节保持。文档哈希错误列入 R2 |
| A15 | 受阻 | 原四层与交付套件全部通过。审阅第三方弹窗截图及探针。当前环境启动 Chrome 退出，Edge 报访问拒绝并超时，未能独立完成真实页面交互。补验榜单、弹窗、最新书评、加载更多和书架 |
| A16 | 失败 | 正式归档与哈希相符。部分文档、目录提示和证据脱敏不符合规格，见 R2 |

榜单、搜索与书评样本均来自本轮匿名调用，只用于确认翻页、数据关系和缺失值，不作为固定业务统计。原始页面及第三方观测可对照 `research/audit/agent_delivery/`，其中原有日志均为实施方证据。

## 三、下一轮交付要求

1. 修复 R1，新增“已成功保存后重复保存失败”的自动回归。修正 R2，核对安装说明、共享目录反馈、宿主脚本和脱敏证据。保留两版 Skill 的边界和 12 工具合同。
2. 从权威源码重新构建两个归档与 DSH 依赖，更新版本、清单和校验值。旧备份保持原样。重跑五套回归并单列新增用例。
3. 按 A06、A13、A15 补齐现场证据，交回更新的 `docs/AGENT_DELIVERY_REPORT.md`。只处理 P0。P1/P2 继续另行排期。

## 附录 · 可独立复现 R1 的 Python 测试

在项目根运行，使用 Python 标准库。下面代码可直接保存为项目根临时测试文件，使用 `python -B -X utf8` 执行。仅使用合成数据和回环临时端口。当前包在最后一个断言失败，修复后应为两次 200，重试返回明确错误，文件字节不变。

```python
from pathlib import Path
import sys,os,zipfile,uuid,tempfile,shutil,hashlib,threading,urllib.request,urllib.error
from unittest.mock import patch
from types import SimpleNamespace
root=Path.cwd().resolve()
work=(root/'research'/'audit'/('offline-check-'+uuid.uuid4().hex)).resolve()
assert work.parent==(root/'research'/'audit').resolve()
work.mkdir()
try:
 with zipfile.ZipFile('dist/fanqie-agent.zip') as z:
  for name in z.namelist():
   assert (work/name).resolve().is_relative_to(work)
  z.extractall(work)
 pkg=work/'fanqie-agent/mcp'
 sys.path.insert(0,str(pkg))
 import fanqie_mcp as M,official_api as OA,web_server as W
 assert Path(M.__file__).parent==pkg
 dl=work/'custom_txt'
 os.environ.update(FANQIE_BOOKSHELF_DIR=str(work/'custom_shelf'),FANQIE_DOWNLOAD_DIR=str(dl))
 bid='1234567898765432100'
 s=M.get_shelf_store()
 s.snapshot_book({'book_id':bid,'title':'fixture','author':'tester'},raw={},source='fixture')
 client=M.F.FanqieClient.__new__(M.F.FanqieClient)
 client.device=lambda:{}
 client.delay=0
 b=OA.Book(bid,'fixture','tester')
 b.chapters=[(1,'Test',['test'])];b.missing=[]
 client.official=SimpleNamespace(fetch_book=lambda *a,**kw:b)
 def save():
  return M._handle_tools_call({'name':'local_bookshelf','arguments':{'action':'save_offline','book_id':bid,'overwrite':False}})
 def http():
  store=M.BookshelfStore(work/'custom_shelf')
  handler=W.make_handler(None,SimpleNamespace(output_dir=dl),store,verbose=False)
  with W.AppHTTPServer(('127.0.0.1',0),handler) as srv:
   t=threading.Thread(target=srv.serve_forever,daemon=True);t.start()
   try:
    with urllib.request.urlopen('http://127.0.0.1:%s/api/bookshelf/%s/file'%(srv.server_port,bid),timeout=5) as r:
     return r.status,r.read()
   except urllib.error.HTTPError as exc:
    return exc.code,None
   finally:
    srv.shutdown();t.join(3)
 with patch.object(M,'get_client',return_value=client):
  assert not save()['isError']
  path=s.offline_path(bid,[dl])[0]
  initial=path.read_bytes()
  before=http()
  assert before==(200,initial)
  retry=save()
  after=http()
  print('before',before[0],'retry_error',retry['isError'],'unchanged',path.read_bytes()==initial,'after',after[0])
  assert retry['isError'] and path.read_bytes()==initial and after==before, 'A12: retry lost offline association'
finally:
 if work.parent==(root/'research'/'audit').resolve() and work.name.startswith('offline-check-'):
  shutil.rmtree(work)
```
