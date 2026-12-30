# 番茄小说 Agent 1.0.3 第四轮验收

**结论：A01–A15 通过，A16 仍需修复。** 2026-12-25（上海时间）按 FQ-AGENT-001 v1.0 复核。第三轮附录已在正式 ZIP 上原样通过。书目保真问题可以关闭。剩余问题是诊断文本中某些合法目录名仍导致部分路径残留。

## 一、A16 实际结果

从正式标准 ZIP 加载 MCP 与书架模块，使用临时目录、合成书目和实际回环 HTTP。分别检查历史失败记录和新发生的系统错误。两组之间清空测试条目的离线状态，避免历史信息影响新结果。

- **业务字段通过。** MCP 和 Web 的列表、详情均保留 `白天/黑夜`、`悬疑/推理` 和含斜杠的简介。额外测试的作者、标签、章节名也保持原文。括号目录的原始复现不再出现私有路径标记。
- **错误字段仍有残留。** 测试在目录名后放置唯一标记 `PRIVATE_EXAMPLE`。旧错误示例为 `保存失败：<local-path>'Neil\PRIVATE_EXAMPLE\sample.txt`。完整路径前缀已隐藏，后续目录和文件名仍可见。以上全是合成测试值，未读取真实用户书架，也没有证据表明内容已被发送给外部服务。

| 目录名 | 历史记录的四个响应 | 新异常的即时 MCP 错误 | 新异常后的四个响应 |
|---|---|---|---|
| `合集 (测试)`、`合集（测试）`、`合集[测试]`、`合集【测试】`、`合集 甲` | 均通过 | 均通过 | 均通过 |
| `合集，乙` | 4 处残留 | 通过 | 通过 |
| `O'Neil` | 4 处残留 | 残留 | 4 处残留 |
| `整理；归档` | 4 处残留 | 通过 | 通过 |

四个响应分别为 MCP `local_bookshelf.list/get` 与 Web 书架列表、详情。历史记录同时含顶层错误和嵌套历史消息。新异常由隔离目录内读取不存在的文件触发，使用真实的操作系统错误文本，下载客户端为本地测试替身。测试不依赖联网。

## 二、只需修复诊断文本

`fanqie_paths.py` 中的 `_PATH_CHARS` 把单引号、中文逗号和中文分号等字符视作路径结束符。`bookshelf_store.py` 的 `mark_offline_failed`、`public_entry` 和 `fanqie_mcp.py` 的错误返回路径都依赖这套规则。前缀被替换后，下游再次脱敏也未必能识别残片。

建议按以下顺序处理，避免继续逐个补标点。

1. **新异常优先使用结构化信息。** 对含文件名的系统异常，在转换为字符串之前根据错误类型和错误码构造用户提示，例如“文件不存在，请检查保存位置”。避免把完整系统异常文本直接作为公开错误。保留操作类型、原因和必要的重试提示。
2. **历史错误优先防止残留。** 对诊断文本中的路径，若无法可靠判断路径和自然语言的边界，使用整条安全提示或替换整个不确定片段。不要默认目录内部的标点意味着路径结束。
3. **保持原边界。** 继续仅对诊断字段处理路径，保留书名、作者、分类、简介、标签和章节名。私有键继续移除，显式下载成功的结果路径保持原协议语义。
4. **验证闭环。** 将附录加入永久回归，保留前三轮附录和原有测试。8 组样本各 9 次标记检查全部通过，书目字段仍与输入一致。重新构建、同步安装副本并更新证据。无需改动原子写、工具架构或新增 P1/P2 功能。

## 三、其他验收结果

五套现有测试独立复跑，退出码均为 0。离线 14、联网 29、Web 62、MCP 6、交付 22，共 133 项。附录独立测试未计入这 133 项。使用 Windows 隔离副本及前轮临时目录创建适配，未修改原始测试断言、应用代码、正式 ZIP 或已安装配置。

| 编号 | 核验结果 |
|---|---|
| A01–A05 | 正式包只读校验、双构建逐字节对照、5 个篡改反例、独立加载、工具合同和错误恢复通过 |
| A06 | 第三方宿主连接及断开场景沿用 1.0.1 已验收轨迹 |
| A07–A10 | 推荐两页各 30 本，搜索两页各 10 本，各自无重复。新分类落地、热门续页、最新统计缺失、兼容 CLI 通过 |
| A11–A12 | 共享书架、防覆盖、写入中断、提交失败、成功替换、旧文件原字节取回及临时文件清理通过 |
| A13 | 安装链接、六个核心文件、标准 Skill 与发布源核对一致。直接启动安装副本的 stdio 返回 0.3.3、12 个工具、10 组、65 个榜单 key。旧 CLI Skill 未在原位置同时启用。连接器 UI 沿用 1.0.1 证据 |
| A14–A15 | 隔离回滚、五套测试及前端语法检查通过。浏览器交互沿用 1.0.1 证据，本轮另复测了实际 HTTP |
| A16 | 第三轮原始附录通过。特殊目录名仍可能留下诊断路径片段，见第一节 |

**证据边界**　本轮未重新操作第三方 Agent、DSH 连接器页面或浏览器界面。上述历史证据沿用上一轮已确认的范围，不能据此认定已运行的旧进程已重载到 0.3.3。

| 待签收制品 | 字节 | SHA-256 |
|---|---:|---|
| `dist/fanqie-agent.zip` | 93,412 | `d333e362764d6f314f1a118c70b349d8e1a925b97c6758ac948252875e748dbd` |
| `dist/fanqie-cli-skill.zip` | 96,714 | `0ddb8fff9ae0d5a5629f390698d8c70588ad67c6efc8f133a625d5f520af9b3c` |

## 附录 · 可复现的 A16 检查

在项目根将下列 Python 代码保存为临时脚本，使用 `python -B -X utf8` 执行。仅使用标准库。每行输出依次为历史记录四项、即时错误一项、新记录四项，True 表示无标记残留。当前包最后的汇总断言失败。测试中 MCP 直接经过工具处理函数，Web 使用真实回环 HTTP。

```python
from pathlib import Path
import sys,zipfile,shutil,uuid,os,json,threading,urllib.request
from types import SimpleNamespace
from unittest.mock import patch
root=Path.cwd().resolve()
audit=(root/'research/audit').resolve()
assert audit.is_relative_to(root)
work=audit/('audit103-'+uuid.uuid4().hex)
work.mkdir()
try:
    with zipfile.ZipFile("dist/fanqie-agent.zip") as z:
        assert all((work/n).resolve().is_relative_to(work) for n in z.namelist())
        z.extractall(work)
    sys.path.insert(0,str(work/'fanqie-agent/mcp'))
    import fanqie_mcp as M, web_server as W
    os.environ['FANQIE_BOOKSHELF_DIR']=str(work/'shelf')
    store=M.get_shelf_store()
    bid='1234567898765432100'
    meta=dict(book_id=bid,title='早/晚',author='张三 / 李四',category='悬疑/推理',
              abstract='双视角 / 慢热，测试。',tags=['标签/分组'],last_chapter_title='结局 / 番外')
    store.snapshot_book(meta,source='fixture')
    def mcp(action,**kwargs):
        args=dict(action=action,**kwargs)
        if action!='list':
            args['book_id']=bid
        result=M._handle_tools_call(dict(name='local_bookshelf',arguments=args))
        if action=='save_offline':
            assert result['isError']
            return result
        assert not result['isError']
        return json.loads(result['content'][0]['text'])
    def get(suffix):
        url='http://127.0.0.1:%d/api/bookshelf'%srv.server_port
        with urllib.request.urlopen(url+suffix,timeout=5) as r:
            return json.load(r)
    def rows():
        return [mcp('list')['books'][0],mcp('get')['entry'],get('')['books'][0],get('/'+bid)['entry']]
    def safe(value):
        return marker not in json.dumps(value,ensure_ascii=False)
    def fail_download(*args,**kwargs):
        # Trigger an actual missing-file exception in the isolated fixture.
        return missing.read_bytes()
    results=[]
    with W.AppHTTPServer(('127.0.0.1',0),W.make_handler(None,SimpleNamespace(output_dir=work/'txt'),store,verbose=False)) as srv:
        t=threading.Thread(target=srv.serve_forever,daemon=True)
        t.start()
        try:
            for folder in ['合集 (测试)','合集（测试）','合集[测试]','合集【测试】','合集 甲','合集，乙',"O'Neil",'整理；归档']:
                marker='PRIVATE_EXAMPLE'
                missing=work/folder/marker/'sample.txt'
                missing.parent.mkdir(parents=True)
                err='保存失败：'+str(missing)
                store.set_offline(bid,dict(status='failed',error=err,attempt={'history':[{'message':err}]}))
                old=rows()
                store.set_offline(bid,dict(status='none'))
                with patch.object(M,'get_client',return_value=SimpleNamespace(download_book=fail_download)):
                    immediate=mcp('save_offline',overwrite=False)
                fresh=rows()
                assert all(all(row[k]==v for k,v in meta.items()) for row in old+fresh)
                status=[safe(x) for x in old]+[safe(immediate)]+[safe(x) for x in fresh]
                print(folder, status)
                results.append(all(status))
        finally:
            srv.shutdown()
            t.join(3)
    assert all(results),'A16: diagnostic path marker remains'
finally:
    if work.resolve().parent==audit and work.name.startswith('audit103-'):
        shutil.rmtree(work)
```
