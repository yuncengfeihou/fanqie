# 番茄小说 Agent 1.0.2 第三轮验收

**结论：15 项通过，A16 需返工，暂缓签收。** 2026-12-25（上海时间），按 FQ-AGENT-001 v1.0 和前两轮验收意见复核。上轮两个复现脚本均已通过。离线文件保护问题关闭。剩余问题集中在公开书架记录的脱敏规则。

## 唯一待修项 · A16

直接从正式标准 ZIP 加载 MCP 和书架模块，用合成书目、临时书架和真实 Web 回环验证。两组测试都没有访问个人书架。第一组直接读取刚保存的书目。第二组另加一条含括号路径的历史失败记录。

| 检查 | 预期 | 1.0.2 实际结果 |
|---|---|---|
| 书名 | `白天/黑夜` | `白天<local-path>` |
| 分类 | `悬疑/推理` | `悬疑<local-path>` |
| 简介 | `双视角 / 慢热，故事发生在夏天。` | `双视角 <local-path>，故事发生在夏天。` |
| 历史错误中的路径，目录名含括号 | 仅保留安全错误说明 | `保存失败：<local-path>(测试)\PRIVATE_EXAMPLE\sample.txt`，仍可见模拟私有子目录和文件名 |

MCP 的 `local_bookshelf.list/get`、Web 的书架列表与单书详情中，四处 `entry` 或列表条目的书名均被改写。磁盘记录和详情的 `book.title` 仍为原文，同一详情响应的两处标题不一致。上述例子来自人为构造的回归夹具，不代表平台某本真实作品；未观察到原始书目被永久改写。

**定位**

- `bookshelf_store.py` 的 `BookshelfStore.public_entry` 对所有字符串调用路径脱敏。普通中文文本中的斜杠也会匹配 `fanqie_paths.py` 的 POSIX 路径表达式。
- `fanqie_paths.py` 的 `_PATH_STOP` 将括号当作路径结束符。目录名本身带括号时，后续片段会残留。这次观察到的是残留片段，上次四路返回完整绝对路径的原用例已通过。

**最小返工范围**

1. 保留递归去除私有键。将路径处理限定在错误、异常、历史诊断等可能包含文件系统信息的字段，原样保留书名、分类、简介、标签、作者、章节名等业务字段。不要通过放宽全部路径匹配来恢复书名。
2. 历史错误中若无法可靠识别完整路径边界，可采用不含原始路径的安全提示。保留必要的失败类型和重试建议。兼顾嵌套的 `attempt.error`、历史消息、即时 MCP 错误及 Web 任务错误。显式下载成功后的路径合同保持不变。
3. 自动测试同时验证正常信息未改写、错误中无目录标记。下方附录应通过，前两轮附录与现有套件也应继续通过。更新受影响的发布包、安装副本及报告。无需重做已经通过的架构或增加 P1/P2 功能。

## 已通过部分与证据

| 范围 | 结果 |
|---|---|
| A01–A05 | 正式包只读校验、隔离双构建、5 个篡改反例、解压启动、12 工具合同、错误恢复通过。两个 ZIP 与重建件逐字节一致 |
| A06 | 延用 1.0.1 第三方宿主有无 MCP 两种场景的已验收证据。此次未重跑外部 Agent |
| A07–A10 | 推荐榜两页 30+30，搜索两页 10+10，各自书号无交集。新分类落地、书评游标和最新页统计缺失检查、兼容 CLI 独立运行通过 |
| A11 | 三个入口共享临时书架，顺序读写、重启、移除和配置优先级通过。新增的字段保真问题集中计入 A16 |
| A12 | 上轮原始附录重跑成功。触发写入中断后，原件、HTTP 取回与成功记录均为 246 字节，内容逐字节相同。禁止覆盖、首次写入失败、提交失败、成功替换、临时文件清理通过 |
| A13 | 已独立核对 DSH 安装链接、六个核心文件及标准 Skill。直接启动安装副本的 stdio 服务返回 MCP 0.3.2、12 工具、10 组及 65 个 key。连接器页面与宿主实际交互沿用 1.0.1 证据 |
| A14 | 隔离回滚测试通过。旧 CLI Skill 未在原发现位置同时启用 |
| A15 | 五套测试共 132 项通过，退出码均为 0。前端语法检查通过。浏览器交互沿用 1.0.1 证据，本次独立测试了当前版 Web HTTP 响应 |
| A16 | 上轮四路同名冲突完整路径检查已通过，原报告两处表述已更正。新增的正常元数据保真及带括号目录名用例未通过 |

**测试口径**　离线 14、联网 29、Web 62、MCP 6、交付 21，合计 132 项，额外手工复现独立计数。Windows 隔离副本沿用上轮临时目录创建适配，未修改原有业务逻辑、测试断言或正式交付物。未把旧版宿主截图当成本版的现场复测。

**验收制品**　原 SPEC 的 SHA-256 为 `aba31f463a66d0bb52605adf179e9c0355cbafb20ed0f5d6d8449236c2c20258`，与首轮一致。

| 文件 | 字节 | SHA-256 |
|---|---:|---|
| `dist/fanqie-agent.zip` | 92,218 | `440b300cb074cf4b45dab8733448a69def27493297c8f8caba7e0b39522466a0` |
| `dist/fanqie-cli-skill.zip` | 95,538 | `4e33c0eed1d4793fd66d29bb8052e70ea2cfb9a84a86ca13a190f032dadba1e4` |

## 附录 · 最小复现

在项目根保存为临时 Python 文件，以 `python -B -X utf8` 执行。仅使用标准库、合成数据、独立目录和回环临时端口。路径文本为虚构的测试输入，不需要创建或访问该路径。MCP 使用包内工具处理函数，Web 使用真实 HTTP。1.0.2 的最后一个断言预期失败。修复后四处书目字段应与输入逐字相同，且所有错误中都没有测试目录标记。

```python
from pathlib import Path
import json,os,sys,shutil,threading,urllib.request,zipfile,uuid
from types import SimpleNamespace
audit=Path("research/audit").resolve()
assert audit.is_relative_to(Path.cwd().resolve())
work=audit/('metadata-102-'+uuid.uuid4().hex)
work.mkdir()
try:
    with zipfile.ZipFile('dist/fanqie-agent.zip') as z:
        assert all((work/p).resolve().is_relative_to(work) for p in z.namelist())
        z.extractall(work)
    pkg=work/'fanqie-agent/mcp'
    sys.path.insert(0,str(pkg))
    import fanqie_mcp as M, web_server as W
    assert Path(M.__file__).parent==pkg
    os.environ['FANQIE_BOOKSHELF_DIR']=str(work/'shelf')
    store=M.get_shelf_store()
    bid='1234567898765432100'
    fixture={'book_id':bid,'title':'白天/黑夜','author':'测试作者','abstract':'双视角 / 慢热，故事发生在夏天。','category':'悬疑/推理'}
    store.snapshot_book(fixture,raw={},source='fixture')
    def mcp(action):
        a={'action':action}
        if action=='get':a['book_id']=bid
        result=M._handle_tools_call({'name':'local_bookshelf','arguments':a})
        assert not result['isError']
        return json.loads(result['content'][0]['text'])
    legacy = r'D:\合集 (测试)\PRIVATE_EXAMPLE\sample.txt'
    store.set_offline(bid,{'status':'failed','error':'保存失败：'+legacy, 'attempt':{'error':'失败：'+legacy}})
    with W.AppHTTPServer(('127.0.0.1',0),W.make_handler(None,SimpleNamespace(output_dir=work/'txt'),store,verbose=False)) as server:
        t=threading.Thread(target=server.serve_forever,daemon=True)
        t.start()
        try:
            def http(suffix):
                with urllib.request.urlopen('http://127.0.0.1:%d/api/bookshelf'%server.server_port+suffix,timeout=5) as r:
                    return json.load(r)
            detail=http('/'+bid)
            records=[mcp('list')['books'][0],mcp('get')['entry'],http('')['books'][0],detail['entry']]
            print('original',fixture['title'],'detail.book',detail['book']['title'])
            print('list/get titles', [e['title'] for e in records])
            print('abstract,category',records[0]['abstract'],records[0]['category'])
            print('unmodified private record',store.get_private_entry(bid)['title']==fixture['title'])
            print('error example:',records[0]['offline']['error'])
            clean = all('PRIVATE_EXAMPLE' not in json.dumps(e) for e in records)
            print('No private path component left:',clean)
            assert all(all(row[k]==v for k,v in fixture.items()) for row in records) and clean
        finally:
            server.shutdown()
            t.join(3)
finally:
    if work.resolve().parent==audit and work.name.startswith('metadata-102-'):
        shutil.rmtree(work)
```
