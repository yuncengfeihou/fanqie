# 番茄小说 Agent 1.0.1 返工复验

**结论：需返工，暂缓签收。** 2026-12-25（上海时间）按 FQ-AGENT-001 v1.0 与首轮验收意见复核。上轮防覆盖导致 404 的问题已修复。本次复验发现，允许覆盖时遇到写入中断仍会损坏旧文件。同名冲突还会让本机绝对路径进入公开书架记录。

| 复验对象 | 已核对的内容 |
|---|---|
| 原规格 | SHA-256 `aba31f463a66d0bb52605adf179e9c0355cbafb20ed0f5d6d8449236c2c20258`，与原始版本一致 |
| 标准版 | `dist/fanqie-agent.zip`，90,364 字节，SHA-256 `d99fce8b775a7d42ced2d72bb15b02d118a74e6107fefcbd2b701667642b6c69` |
| 兼容版 | `dist/fanqie-cli-skill.zip`，93,789 字节，SHA-256 `2073faa13b8d6789b261b0353887d530907387e407c28c8b87d7db0f8239138e` |
| 安装副本 | DSH 已安装 bundle 链接到当前项目。六个核心文件与权威源一致。直接启动安装副本的 stdio 服务返回 0.3.1、12 个工具、10 组、65 个 App 榜单 key |
| 判定 | 16 项中 14 项通过，含 3 项依据补交证据通过。A12、A16 仍需返工。没有修改业务代码、正式包、安装配置或个人书架 |

## 一、原问题已修复的部分

- 从首轮报告原样取出附录脚本，在正式 ZIP 上独立运行。首次保存后 HTTP 200，传 `overwrite=false` 再次保存正确报错，重建书架后依旧 HTTP 200，原字节完全一致。旧版同一步骤为 404。
- 自定义书架位置提示、移除时保留 TXT 的说明、工作区端口 8766、书架读写说明和备份哈希已订正。旧备份、兼容源和已安装标准指南的摘要分别核对通过。旧 CLI Skill 未出现在原发现位置。
- 新版自动回归已覆盖首次失败、同名冲突、上游失败、重启、允许覆盖且成功等分支。两份归档各有一份 Skill，标准包无 CLI，归档成员摘要与源码一致，隔离重建结果与原件逐字节相同。

## 二、剩余两项

### A12 · 写入中断会破坏上次成功文件

**实测条件**　先用合成数据成功保存，再按用户已授权覆盖的情况传 `overwrite=true`。测试把写入器限制为写出前四个字符后抛出模拟磁盘空间不足异常。只作用于隔离目录，未填满实际磁盘。通过真实 HTTP 回环请求取文件，每次重新创建书架实例。

| 情况 | 本次尝试 | HTTP 取回 | 文件与索引 |
|---|---|---|---|
| 首次成功 | 成功 | 200 | 246 字节 |
| 同名，禁止覆盖 | 失败 | 200 | 原有 246 字节不变 |
| 允许覆盖，写入中断 | 失败 | 200 | 实际仅剩 10 字节，`last_success.bytes` 仍为 246 |

**定位**　`fanqie_api.py` 的 `download_book` 将正式文件名交给 `official_api.py` 的 `write_txt`。后者第 1279–1280 行以写模式打开原文件，打开即截断。新状态机保留成功路径和元数据，无法恢复该路径原有的字节。只判断文件存在或 HTTP 200 会把残缺内容当作旧版可用。这是对首轮 R1 “失败后旧 TXT 仍可取”的补充检查，属于原有数据完整性要求。

**返工验收**　用目标同目录的唯一临时文件完成写入、刷新、关闭，全部成功后再原子替换正式文件。保留禁止覆盖时的防覆盖语义，异常时清理本次临时文件。只有提交成功后才更新成功元数据。补测写到一半失败、提交失败、首次写入失败、成功替换。失败后重新打开书架，核对原件和 HTTP 返回的完整字节及摘要，不能只测状态码。原本没有文件时不得留下残片。

### A16 · 错误文本回传绝对路径，报告有两处表述需校正

**实测条件**　仅做普通同名冲突，无需故障注入。正式包 MCP 的 `local_bookshelf.list/get` 与实际 HTTP 的书架列表、单书详情共四个响应中，`offline.error` 都包含完整 TXT 绝对路径。虽然 `_path` 键被剥离，字符串仍含同一位置。这个观察限于本地响应，未发现对外发送的证据。

**定位**　`fanqie_api.py` 第 1809 行拼入绝对路径，`bookshelf_store.py` 的 `mark_offline_failed` 直接持久化异常文本。`public_entry` 只删除下划线开头的键。现有测试 `assert_public_redacted` 只检查键名。

**返工验收**　对持久化的公开错误提供可读、无绝对路径的描述，兼顾历史记录读取。覆盖 `offline.error` 与嵌套 `attempt.error`。在临时目录名中加入唯一标记，递归验证 MCP 与 Web 列表、详情的字符串值不会回传路径。不要删除用户明确调用下载时按原合同应得到的结果路径。

另请校正 `docs/AGENT_DELIVERY_REPORT.md`：

- §2.2 说原附录测试通过真实 stdio。它直接调用已解压 MCP 模块的 `_handle_tools_call`，Web 部分才使用真实 HTTP。其他测试的 stdio 结果可以单独列明。
- §3 说 Web 列表和详情都返回 `store` 与 `storage_id`。本轮实测详情没有这两个字段。按实况修正文案即可，无需为此扩展 API。

## 三、测试与验收口径

五套原测试均独立重跑，退出码均为 0，共 129 项。下方附录的两条额外断言不计入 129 项。Windows 测试环境沿用首轮的临时目录适配，在独立副本内以唯一普通目录代替 Python 默认临时目录，未修改业务实现、测试脚本或断言。原件只读校验、附录、安装副本核验直接执行。隔离副本已清理。

| 套件 | 结果 |
|---|---|
| 离线 | 14/14 |
| 联网 | 29/29 |
| Web | 62/62 |
| MCP | 6/6 |
| 交付 | 18/18 |

| SPEC 编号 | 判定 | 验收依据 |
|---|---|---|
| A01–A05 | 通过 | 只读校验、双构建、5 组篡改反例、解压启动、工具合同与错误恢复 |
| A06 | 补证通过 | 复核 `third_party_codex_trace.json`。有连接时仅一次 fanqie 业务调用返回 3 本，无连接时只读指南并提示配置 |
| A07–A10 | 通过 | 推荐两页 30+30，搜索两页 10+10，两组分别无交集。新分类落地 2 本。热门书评两页各 10 条，最新页统计为空。兼容 CLI 独立运行及批处理通过 |
| A11 | 通过 | 三入口顺序互读、目录优先级、移除与重启检查通过 |
| A12 | 失败 | 原防覆盖与上游错误分支通过，允许覆盖时写入中断损坏旧 TXT |
| A13 | 补证通过 | 已核对连接器开关、标准 Skill 启用截图、同一会话版本与调用记录，并独立比对已安装文件及直接运行安装副本 |
| A14 | 通过 | 隔离回滚通过，实际旧备份与新版指南分开记录，摘要相符 |
| A15 | 补证通过 | 原五套回归及 `node --check web/app.js` 通过。第三方浏览器探针记录 1 次动画、节点未替换、10→20 条书评，书架截图显示重存失败后仍能下载旧 TXT |
| A16 | 失败 | 包、哈希、端口和补交的脱敏证据已核对；公开错误文本及报告准确性仍需处理 |

**证据边界**　A06、A13、A15 的宿主与浏览器交互依据第三方补交的轨迹、截图和探针，本轮没有亲自操作这三个界面。新宿主测试脚本改用受限工作区，不再复制凭据，但仍建立到现有认证文件的符号链接，并调整临时目录权限。未运行此辅助脚本，未访问认证内容。建议后续通过宿主原生授权环境验证，不把认证文件链接放进测试工作区。该脚本未打入发布 ZIP。

## 四、下一轮最小交付

修复上述 A12、A16，在项目中加入对应永久回归，从同一源码重新构建并更新安装副本、校验值和报告。保留原有测试与 P0 范围。若写入器改为临时文件或其他写入接口，应同步调整故障注入点并证明故障实际触发。

## 附录 · 独立复现

在项目根把代码保存为临时测试脚本并用 `python -B -X utf8` 运行。使用合成数据和本机回环，不访问上游。当前 1.0.1 的最后一个断言会失败。修复后路径布尔值应全部为 False，下载和磁盘字节都应与首次成功完全相同。

```python
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import builtins, errno, json, os, shutil, sys, threading, urllib.request, uuid, zipfile

root = Path.cwd().resolve()
audit = (root / "research/audit").resolve()
assert audit.is_relative_to(root)
work = audit / ("verify-101-" + uuid.uuid4().hex)
work.mkdir()
try:
    with zipfile.ZipFile("dist/fanqie-agent.zip") as archive:
        assert all((work / n).resolve().is_relative_to(work) for n in archive.namelist())
        archive.extractall(work)
    pkg = work / "fanqie-agent/mcp"
    sys.path.insert(0, str(pkg))
    import fanqie_mcp as M, official_api as OA, web_server as W
    assert Path(M.__file__).parent == pkg
    dl = work / "custom_txt"
    shelf = work / "custom_shelf"
    os.environ.update(FANQIE_BOOKSHELF_DIR=str(shelf), FANQIE_DOWNLOAD_DIR=str(dl))
    bid = "1234567898765432100"
    store = M.get_shelf_store()
    store.snapshot_book(dict(book_id=bid, title="fixture", author="tester"), raw={}, source="fixture")
    book = OA.Book(bid, "fixture", "tester")
    book.chapters = [(1, "Test", ["test"])]
    book.missing = []
    client = M.F.FanqieClient.__new__(M.F.FanqieClient)
    client.device = lambda: {}
    client.delay = 0
    client.official = SimpleNamespace(fetch_book=lambda *a, **kw: book)

    def call(action, **kwargs):
        args = dict(action=action, **kwargs)
        if action != "list":
            args["book_id"] = bid
        return M._handle_tools_call(dict(name="local_bookshelf", arguments=args))

    def http(suffix):
        fresh = M.BookshelfStore(shelf)
        handler = W.make_handler(None, SimpleNamespace(output_dir=dl), fresh, verbose=False)
        with W.AppHTTPServer(("127.0.0.1", 0), handler) as server:
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            try:
                url = "http://127.0.0.1:%d/api/bookshelf" % server.server_port
                with urllib.request.urlopen(url + suffix, timeout=5) as r:
                    assert r.status == 200
                    return r.read()
            finally:
                server.shutdown()
                t.join(3)

    def mcp(action):
        return json.loads(call(action)["content"][0]["text"])

    real_open = builtins.open
    class BrokenWriter:
        def __init__(self, stream):
            self.stream = stream
        def __enter__(self):
            return self
        def write(self, text):
            self.stream.write(text[:4])
            raise OSError(errno.ENOSPC, "synthetic disk full")
        def __exit__(self, *args):
            self.stream.close()

    def failing_open(file, mode="r", *args, **kwargs):
        f = real_open(file, mode, *args, **kwargs)
        if mode == "w" and Path(file).parent.resolve() == dl.resolve():
            return BrokenWriter(f)
        return f

    with patch.object(M, "get_client", return_value=client):
        assert not call("save_offline", overwrite=False)["isError"]
        path = store.offline_path(bid, [dl])[0]
        initial = path.read_bytes()
        route = "/" + bid + "/file"
        assert http(route) == initial
        assert call("save_offline", overwrite=False)["isError"]
        assert http(route) == initial
        detail = json.loads(http("/" + bid))
        print("Web detail storage fields:", sorted({"store","storage_id"} & detail.keys()))
        entries = [mcp("list")["books"][0], mcp("get")["entry"],
                   json.loads(http(""))["books"][0], detail["entry"]]
        leaks = [str(path) in row["offline"].get("error", "") for row in entries]
        print("Absolute path in errors (MCP list/get, Web list/detail):", leaks)
        with patch.object(OA, "open", failing_open, create=True):
            failed = call("save_offline", overwrite=True)
        assert failed["isError"], "Check fault injection point if the writer changed"
        new = http(route)
        info = mcp("list")["books"][0]["offline"]
        print("old, HTTP 200 bytes, last_success.bytes:", len(initial), len(new),
              info["last_success"]["bytes"], "status:", info["status"])
        assert not any(leaks) and initial == new == path.read_bytes()
finally:
    if work.resolve().parent == audit and work.name.startswith("verify-101-"):
        shutil.rmtree(work)
```
