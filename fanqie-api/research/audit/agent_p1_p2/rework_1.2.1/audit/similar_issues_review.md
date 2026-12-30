# 1.2.1 返工 · P1/P2 同类问题只读审计

- 审计人：auditor（只读同类问题审计；共享任务 `task-2`）
- 审计时间：2026-12-25 16:56–17:25（Asia/Shanghai）
- 产品根：`fanqie-api/`（未修改任何产品源码、测试、dist、bundle、文档；仅创建本报告）
- 范围：`fanqie_mcp.py`、`fanqie_api.py`（分页/详情/导出相关）、`detail_projection.py`、`agent_exports.py`、`download_jobs.py` 及对应测试。
- 方法：全文只读审阅 + 系统临时目录中的离线合成探针（`python -B -X utf8`，不联网、不访问上游、不写产品目录）。未在正式副本上重跑完整测试套件；本报告只陈述源码与探针可复现的事实。

## 0. 审计基线（指纹与并发编辑说明）

审计期间 `fanqie_mcp.py` 与 `tests/test_agent_p1.py` 正由 lead 修复/补测。本报告的行号与结论基于下表快照；若之后源码继续变化，请以函数名和代码片段重新定位。

| 文件 | SHA-256 前 16 位 | 字节数 | 备注 |
|---|---|---|---|
| `fanqie_mcp.py` | `4F93739088EB760D` | 99,907 | 16:57:11 起稳定；已含 B01/B04/B06/B07 修复 |
| `fanqie_api.py` | `05D9C4F4A0EAA546` | 87,757 | 分页/详情客户端 |
| `detail_projection.py` | `ABEFF1923D07B5D7` | 11,991 | 未变 |
| `agent_exports.py` | `4B2447AC646BDB62` | 26,061 | 未变 |
| `download_jobs.py` | `77D322507A431813` | 44,864 | 未变 |
| `tests/test_agent_p1.py` | `D90996136DE46F4C` | 136,210 | 审计期间仍在增长，测试只引名称/近似行 |
| `tests/test_agent_p2.py` | `D629EEF1D7DB6A27` | 44,697 | |
| `tests/test_agent_exports_unit.py` | `90AB6B215061AA3D` | 27,509 | |
| `tests/test_download_jobs_unit.py` | `5AD9309E647AC087` | 50,193 | |
| `tests/test_detail_projection_unit.py` | `A87FEB5723B7CF02` | 22,600 | |

已知三项（B04 `_continuous_comments`、B06/B07 六个列表来源导出行、B01 suggest 默认值）在当前 `fanqie_mcp.py` 中已可见修复；本报告不重复它们，只列**修复后仍存在**或**其它同类**问题。当前 `_continuous_search` / `_continuous_comments` 的停止优先级、`seen_states` 预检与 `resume=null` 规则未发现 B04 式残留（见 §3「已核对未发现新问题」）。

## 1. 发现总览（按严重度）

| ID | 严重度 | 是否建议本轮修复 | 一句话发现 |
|---|---|---|---|
| S1 | **高** | **是（强烈建议）** | Windows 下第二个实例的只读 `download_job get/list` 会与任务记录 `os.replace` 冲突，导致正在运行的下载任务失败/自取消、`storage_unwritable` 永久锁死，或内存 succeeded 而磁盘仍 running（重启变 interrupted）。 |
| S2 | **中** | **是** | `web_rank` 的默认 `rank_version=""` 被 schema 声明为默认值，但显式传 `""` 被拒；`web_rank(prepare_export=true)` 返回的 `page_summary.resume` 恰含 `rank_version:""`，**照原样回传必然报错**。 |
| S3 | **中低** | **是（小改动）** | `web_rank` / `app_category_books` / `web_category_books` / `recommend(source=book)` 在 `prepare_export=true` 下顶层 `resume` 与 `page_summary.resume` 矛盾：无可续页时仍非空；`app_category` 丢过滤参数；`has_more=true` 但缺 `next_offset` 时仍报 `page_limit/partial=false` 并给出 `offset:null` 的 resume。 |
| S4 | **中低（历史基线）** | 建议本轮修（同类规则一致化；不阻断已报三项） | `app_rank(pages>1)` 仍走 `fanqie_api.app_rank_pages`：`has_more=false` 但 `next_offset` 非空会多请求一页；`empty_page`/`no_new_items`/`stalled` 部分结果仍返回非空 `resume`，`partial` 时 resume 不安全。P1 单测用 Fake 直接喂 `page_summary`，实际逻辑未被覆盖。 |
| S5 | 低 | 可选（观察，非阻断） | `ExportStore` 只在提交前复查过期、不复查是否已被淘汰：导出在途期间被新快照挤出 8 份上限时，仍会成功写文件。 |
| S6 | 低（描述层） | 观察/非阻断 | Schema 描述与运行校验的残余差异：`book_detail.include_comments` 默认 `true` 在 `fields` 模式下实为“按字段推导”；`book_comments` 未在 Schema 写明 `include_raw=true` 与 `pages>1` 互斥；`download_job` 的 Schema 未表达 action 级必填/禁填字段；`search(pages=1, prepare_export=true)` 会走 `strict_tab` 身份校验，与普通单页不同（疑似有意，建议写清）。 |

---

## 2. 详细发现

### S1（高 · 建议本轮修复）Windows 只读第二实例查询会打断后台下载任务（`download_jobs.py`）

**涉及位置**

- `download_jobs.py:171` `_atomic_write_json`；`download_jobs.py:184` `os.replace(tmp_name, path)`（无重试）。
- `download_jobs.py:540` `_load_from_disk`：`with (self.root / name).open("r", encoding="utf-8") as fh`；只读第二实例的 `get`/`list`（`download_jobs.py:708-735`）每次都调用 `_load_from_disk`。
- `download_jobs.py:561-571` `_persist`：任何 `OSError` 都把 `self._storage_error` 永久设为 `JobError("storage_unwritable", ...)`（565 行），之后 `submit` 在 632/635 行直接拒绝，即使磁盘已恢复可写。
- `download_jobs.py:930-944` 任务启动时写 `running` 记录若失败 → 任务直接 `failed(storage_unwritable)`，磁盘仍 `queued`。
- `download_jobs.py:949-964` `on_progress`：`except JobError: state.cancel_requested = True`（963-964 行）。随后真实客户端的 `should_cancel()` 会在下一个检查点抛 `_JobCancelled`；`_run_one` 的 `code == "cancelled" or state.cancel_requested` 分支把它记为 `cancelled`，最终对外显示 `{"code":"cancelled","message":"任务已取消"}`——**用户没有取消**。
- `download_jobs.py:1033-1097` `_finish_success`：末尾 `except JobError: pass`（1094-1097 行）吞掉最终写失败。于是内存状态 `succeeded`，磁盘记录仍是 `running`；进程重启后 `_interrupt_leftovers`（573-586 行）把它改成 `interrupted`。
- `download_jobs.py:761-765` `cancel` 的 `_persist` 同样无重试；冲突时对外报错但内存已改状态。
- 现有测试 `tests/test_download_jobs_unit.py:616-648` `test_second_instance_is_read_only_and_does_not_interrupt_live_job` 只在阻塞处理器**尚未写任何进度记录**时读取记录，然后 release 后才写，故未覆盖“读与写重叠”。Windows 上这是关键路径。

**根因（本机实测）**

CPython `open()` 在 Windows 上默认不以 `FILE_SHARE_DELETE` 共享；读者打开记录文件期间，写者的 `os.replace` 会得到 `PermissionError [WinError 5]`。最小验证（系统临时目录）：

```
# 读者 f = open(target) 保持打开，写者 os.replace(tmp, target)
replace while open: FAILED PermissionError 5 [WinError 5] 拒绝访问。: ...\tmp.json -> ...\job.json
```

同类错误也可来自第二实例 `download_job(action="get"/"list")`、备份/杀毒扫描等只读打开。`download_jobs` 本来就是“同目录只读第二实例”（`directory_busy`）设计，故不是外部假设。

**离线复现 A（不人为长时间持锁；两个真实 `JobManager`，自然轮询）**

```python
# 伪代码；完整脚本见 §4.1。真实 JobManager + 真实 _atomic_write_json；
# 第一实例 fake client 每次批次 on_progress(k,120)（模拟真实客户端每批进度），
# 第二实例只看锁、只读 get(job) 轮询（每 5ms）。
```

5 次独立 trial（全部在 Windows，临时目录）：

```
trial 1 final: cancelled | reads: 1 | storage_error: True | disk: running
trial 2 final: cancelled | reads: 1 | storage_error: True | disk: running
trial 3 final: failed    | reads: 1 | storage_error: True | disk: queued
trial 4 final: failed    | reads: 1 | storage_error: True | disk: queued
trial 5 final: failed    | reads: 1 | storage_error: True | disk: queued
```

即：**第二实例成功读到一次记录，就足以让第一实例任务失败或报“任务已取消”**（trial 3-5 是撞上启动时 `running` 持久化，任务 `failed(storage_unwritable)` 而磁盘 `queued`；trial 1-2 是撞上 `on_progress` 持久化，被标成 `cancelled`）。之后 `submit` 因 `_storage_error` 被永久拒绝，直到重启进程。

**离线复现 B（确定性持有，验证最终提交与重启恢复）**

用文本读取线程把记录文件打开约 0.9s，分别安排在 `on_progress` 和 `_finish_success` 期间：

```
A in-memory status: cancelled | error: {'code': 'cancelled', 'message': '任务已取消'}
A resubmit after reader closed -> storage_unwritable 任务目录不可写，无法保存任务状态
A on-disk record status after cancelled: running
A restarted status: interrupted
---
B in-memory status: succeeded | result: {'filename': 'book.txt', ... 'chapters': 2, 'missing': 0, 'bytes': 9}
B on-disk record status after success: running
B restarted status: interrupted
```

B 场景：TXT 已成功提交、内存里返回 succeeded，但最终记录写失败被吞；磁盘仍是 `running`，重开调度器后变成 `interrupted`，与真实成功状态不一致。

**期望（对照规格 / 已宣称行为）**

- 多实例只读查询不得打断任务；验收把“存活第二实例 directory_busy、只读查询不打断任务”列为已验证能力。
- 进度持久化失败不应被记成用户主动取消（`cancelled` / “任务已取消”）。
- 最终提交已成功时，状态不应因瞬时共享冲突退回 `interrupted`；写失败也不应永久 poison `_storage_error`。
- `cancel` / `close` / `submit` 的持久化同样不应因短读失败而返回 `storage_unwritable`。

**建议修法（本轮）**

1. `_atomic_write_json` 的 `os.replace` 对 `PermissionError`（WinError 5/32）做**有界短重试**（例如 5 次 × 10–30ms 退避）；这是对短命读者最直接、最低风险的修法。更彻底的做法是记录读取侧改为 `FILE_SHARE_DELETE` 打开（`ctypes` `CreateFileW` 或等价）或改用 `ReplaceFileW`，但改动面更大。
2. `_persist` 不要把一次瞬时 `PermissionError` 永久写入 `_storage_error`；仅对确定性不可写（创建/写临时文件失败等）保持持久错误，或在后续成功持久化后清除。
3. `on_progress` 的 `except JobError` 不应设置 `cancel_requested`；可记录降级标志，但不要转成 `cancelled`。
4. `_finish_success` 的最终 `_persist` 失败应在重试后作为明确的降级信号（或至少保留可重试写回），不要静默吞掉；并在重启恢复时区分“已提交但终态记录未落盘”。
5. 补一条**真实并发读写**回归：FakeClient 在 `on_progress` 里触发持久化，同时第二实例循环 `get/list`；断言任务 final 状态与磁盘一致，且 `_storage_error is None`。不要再用“处理器阻塞期间读取”的测试代替。

**证据路径**：本报告 §4.1；源码行号见上。

---

### S2（中 · 建议本轮修复）`web_rank` 默认 `rank_version=""` 不可显式回传，其 `page_summary.resume` 照抄即报错

**涉及位置**

- `fanqie_mcp.py:534` `rank_version = _arg_text(args, "rank_version", default="")`
- `fanqie_mcp.py:208-217` `_arg_text`：`value.strip()` 为空即 `ToolInputError("%s 不能为空")`
- `fanqie_mcp.py:1614` Schema：`"rank_version": {"type": "string", "default": ""}`
- `fanqie_mcp.py:564-567` `web_rank` 的 `out["resume"]` 无条件写入 `"rank_version": rank_version`；`fanqie_mcp.py:147-156` `_export_single_page` 用 `out.get("resume")` 生成 `page_summary.resume`（第 154 行）。

**复现（离线 Fake）**

```
omitted rank_version -> OK; fake received rank_version: ""
explicit rank_version='' -> ToolInputError rank_version 不能为空

web_rank page_limit resume: {'category': 1140, 'gender': 'male', 'rank_type': 'reading',
                            'offset': 30, 'limit': 20, 'rank_version': ''}
  reapply -> ToolInputError rank_version 不能为空
  reapply with rank_version='v1' -> OK ({'gender': 'male', 'rank_type': 'reading',
                                       'offset': 30, 'limit': 20, 'rank_version': 'v1'})
```

**期望**

- “省略参数与显式默认值等价”：Schema 声明默认 `""`，则显式 `rank_version=""` 应与省略同样成功。
- `MCP_AND_SKILL.md:99` 明确承诺 `page_summary.resume` 是“下一次可直接使用的参数对象”；对 `web_rank(prepare_export=true)` 当前不成立。
- 修复方向（二选一或同时）：(a) 让 `rank_version` 接受空串（`""` 表示默认无版本；只对真正必填文本拒绝空串）；(b) 在 `out["resume"]` 中省略空 `rank_version`（或不要给单页导出工具暴露顶层/摘要 resume 的空值键）。建议同时做 (a)+(b)，并补一条“取 `page_summary.resume` 原样回传”的回归。

**备注**：`app_rank` / `app_category` / `recommend` 的其它 resume 空值键（如 `group:null`、`selected_items:null`、`session_id:null`）会被对应 `_arg_*` 当作缺省接受；仅 `rank_version:""` 会失败。

---

### S3（中低 · 建议本轮修复，小改动）四个单页导出来源的 `resume` 与 `page_summary.resume` 不一致、不可安全续查

**涉及位置**

- `fanqie_mcp.py:147-156` `_export_single_page`：`page_summary.resume = out.get("resume") if has_more else None`（154 行），随后 `_maybe_export(...)`（156 行）。
- `fanqie_mcp.py:564-567` `web_rank`：`out["resume"] = {..., "offset": result.get("next_offset"), "rank_version": rank_version}`。
- `fanqie_mcp.py:771-775` `app_category_books`：`out["resume"] = {category, gender, new_page, offset: next_offset, limit, session_id, selected_items, category_type}`。
- `fanqie_mcp.py:821-825` `web_category_books`：`out["resume"] = {..., "page_index": (result.get("page_index") or 0) + 1, ...}`。
- `fanqie_mcp.py:857-860` `recommend(source="book")`：`out["resume"] = {source, book_id, offset: next_offset, limit, session_id}`。

四者均在 `if prepare_export:` 内调用 `_export_single_page`，但 `out["resume"]` 在此之前已无条件写入，**没有在 `has_more=false` 时清空**，也没有处理 `has_more=true, next_offset=None`。

**复现输出（离线 Fake）**

1. `web_rank` 已到尾页（`has_more=false`）：
```
top-level resume: {'category': 1140, 'gender': 'male', 'rank_type': 'reading', 'offset': None, 'limit': 20, 'rank_version': ''}
page_summary.stop_reason: exhausted | page_summary.resume: None
```
2. `web_category_books` 已到尾页（`has_more=false`）：
```
top-level resume: {'category': 1140, 'gender': 'male', 'page_index': 1, 'limit': 18, 'sort': 0, 'creation_status': -1, 'word_count': -1, 'book_type': -1}
page_summary.stop_reason: exhausted | page_summary.resume: None
reapply top-level resume -> client page_index: 1   # 已被判 exhausted 仍指向下一页
```
3. `app_category_books` 带 `sort=hot, status=completed, word_number=100-300, algo_type=7` 且 `has_more=true, next_offset=40`：
```
first call kwargs: gender=male, genre_type=0, offset=0, limit=20, sort_by=24, book_status='0', word_number='2', sub_category_id=None, session_id=None
top-level resume: {..., 'offset': 40, 'session_id': 'sess-1', 'selected_items': None, 'category_type': None}
resume call kwargs: sort_by=None, book_status=None, word_number=None, sub_category_id=None, session_id='sess-1'
```
`resume` 丢掉了 `sort_by`、`book_status`、`word_number`、`sub_category_id`、`genre_type`、`algo_type`、`front_source` 等过滤/排序参数；原样续查会静默换序或换集合。`session_id` 等虽有值，但不足以恢复过滤条件。
4. `recommend(source="book")` 已到尾页（fake 返回 `has_more=false,next_offset=10`）：
```
top-level resume: {'source': 'book', 'book_id': '1000004', 'offset': 10, 'limit': 10, 'session_id': 'rs'}
page_summary.stop_reason: exhausted | page_summary.resume: None
```
5. `has_more=true` 但 `next_offset` 缺失时（`web_rank`/`app_category_books`/`recommend` 同构）：
```
app_category has_more=true,next_offset=null: stop= page_limit partial= False
  resume= {..., 'offset': None, ...}
  reapply resume -> client offset: 0   # None 被 _is_absent 当缺省，又回第一页
```
`web_rank` 此场景还会因 S2 的 `rank_version:""` 直接在参数校验报错；对 `app_category` 则确实重发 `offset=0`。

**为什么算同类问题**

- `_export_single_page` 生成的 `page_summary.resume` 依据 `has_more` 变成 `null`，而同一响应顶层 `resume` 仍非空——同一个响应给了两个互相矛盾的续查答案。
- 按 `page_summary.resume` 续查的调用方是安全的（除非 S2 的 `rank_version`）；按顶层 `resume`（同名字段，客观上很容易被调用方/模型当作续查参数）会重复第一页、拉取不存在的下一页或丢过滤条件。
- 规格 §2 的 `missing_state -> partial=true, resume=null` 只被 `_continuous_search`/`_continuous_comments` 实现；单页导出路径没有对应的缺 `next_offset` 保护，却会输出 `page_limit` 与一个 offset 为空的 `resume`。

**期望与建议**

- 单页来源只保留一个权威续查入口（建议就是 `page_summary.resume`）：当 `not has_more` 时顶层 `resume` 也置 `null`（或直接不在顶层输出 `resume`，统一由 `_export_single_page` 派生 `page_summary.resume`）；避免两套值。
- `app_category_books` 的续查对象要带全调用方过滤/排序参数（`sort`、`status`、`word_number`、`sub_category`、`genre_type`、`algo_type`、`front_source`、`selected_item_from_front_page` 等），或明确这些参数不进入续查对象且文档说明续查只保证 offset/session。
- `has_more=true` 且 `next_offset` 缺失时，仿照 `missing_state` 处理：`partial=true`、`resume=null`（`web_library` 用 `page_index+1` 不受影响）；至少不能把 `offset:null` 包装成可回传的 `page_limit` resume。
- 回归把 `page_summary.resume` 与顶层 `resume` 的一致性、以及“取 resume 原样回传后请求参数/过滤条件与首页一致”作为断言。

**范围说明**：此问题仅影响 `prepare_export=true` 的四个单页来源（`web_rank`、`app_category_books`、`web_category_books`、`recommend(source=book)`）；`app_rank` 的 resume 在 `page_summary` 内且尾页为 `null`，不涉及本项。

---

### S4（中低 · 历史基线同类问题 · 建议本轮一并评估修复）`app_rank(pages>1)` 的 `app_rank_pages` 停止条件与 resume 仍不符合 B04 同类规则

**涉及位置**：`fanqie_api.py:945-1107` `app_rank_pages`（B04 修复未触及此函数，属 1.0.4 基线）。P1 `tool_app_rank` 在 `pages>1` 时调用它（`fanqie_mcp.py:480-488`），并用它的 `page_summary` 做 `prepare_export`（`fanqie_mcp.py:501-520`）。

**复现（真实 `FanqieClient.app_rank_pages`，仅 monkeypatch `app_rank_books` 返回合成页；无网络）**

```
A has_more=false but next_offset=30 present
  requests: [offset 0, offset 30]         # 上游已声明没有更多，仍多请求一页
  fetched: 2 | stop: exhausted | partial: False | unique: 2
  summary.resume: None | top has_more: False

B page2 empty with has_more=true and next=30
  fetched: 2 | stop: empty_page | partial: True
  summary.resume: {'rank':'app_recommend','group':'male','offset':30,...,'session_id':'s1',...}
  top has_more: True

C page2 all duplicates has_more=true next=60
  fetched: 2 | stop: no_new_items | partial: True | duplicates: 2
  summary.resume: {..., 'offset': 60, ...}
  top has_more: True

D page2 stalled next=30 again
  fetched: 2 | stop: stalled | partial: True
  summary.resume: {..., 'offset': 30, ...}
  top has_more: True
```

**源码原因**

- 非礼物分支：`fanqie_api.py:1083` `if not current.get("has_more") and next_offset is None:` —— 只有 `has_more=false` 且无 `next_offset` 才 `exhausted`；`has_more=false` 但带 `next_offset` 时会走 `advanced` 判断继续翻页（A 场景多一请求），或进入 `stalled`。
- `fanqie_api.py:1079` 先把 `resume` 设为下一页对象；随后 `empty_page`（1086-1088）、`stalled`（1097-1099）、`no_new_items`（1100-1102）均 `break` 而不清 `resume`；`finish()` 再返回它。因此 `partial=true` 的停止原因仍给非空 `resume`（B/C/D）。
- 礼物分支 `fanqie_api.py:1015-1025` 同样在 `empty_page` / `no_new_items` 前设置了 `resume` 并保留。
- P1/P2 MCP 单测通过 `FakeClient` 直接提供 `page_summary`（如 `tests/test_agent_p1.py:1746`、`1775` 两个测试），不会执行真实 `app_rank_pages` 的停止逻辑；`tests/live_smoke.py:43` 才是真实路径，且未覆盖上述异常尾页。

**影响与建议**

- 直接暴露给调用方：`app_rank(pages>1)` 的 `page_summary.resume` 在 `empty_page`/`no_new_items`/`stalled` 时非空；按它续查会重复请求同一尾页/空页，且 `partial` 与可续查语义冲突。`has_more=false` 未被优先判定，导致多请求一次（与 §2 规则“若 has_more=false 正常结束，不再请求”不一致）。
- 因 `prepare_export` 依赖该 `page_summary`，快照会把这类结果标 `partial=true`（这是对的）但连同不可安全使用的 resume 一起；`failed_pages` 由 `_maybe_export` 从 summary 推断为 0，这一点与测试一致。
- **建议**：若本轮允许小幅触碰基线，统一 `app_rank_pages` 规则：`has_more=false` 优先 `exhausted`（忽略残留 next_offset）；`empty_page`/`no_new_items`/`stalled`/`missing_state` 均 `resume=None`；并补真实 `app_rank_pages` 的合成单测。若本轮严格冻结在已知三项，则请把它作为**已登记的历史基线观察项**，不当作本轮回归阻断；但其 `has_more=false` 优先与 partial-resume 两项风险低、建议顺手修。

---

### S5（低 · 观察/非阻断，可选一行加固）导出在途快照被淘汰后仍可写文件

**涉及位置**：`agent_exports.py:497-502` `_ensure_snapshot_valid` 只比较 `expires_monotonic`；`export_books` 在 `_lookup_snapshot` 后分别调用 `_ensure_export_dir`、`_validate_target`、`_serialise_rows`、`_write_atomic`（`_write_atomic` 在提交前再调 `before_commit` → `_ensure_snapshot_valid`）；`_ensure_snapshot_valid` 不检查 `self._snapshots.get(snapshot_id) is snapshot`。`create_snapshot` 在超过 `MAX_SNAPSHOTS=8` 时按插入顺序淘汰最早快照（`agent_exports.py:460-465`）。

**离线复现**

填充 8 个快照；线程导出第 1 个，在 `_ensure_export_dir` 处暂停；主线程创建第 9 个快照（第 1 个被淘汰，`get_snapshot(old) is None`）；释放线程：

```
new snapshot created: True None
old snapshot still known after eviction? False
in-flight export result: {'filename': 'evicted.json', 'rows_written': 1}
written file exists: True
```

**期望**：错误信息已把“已被淘汰”与过期、未知并列为不得写文件的情形（`snapshot_not_found` 描述）；当前在途导出会绕过淘汰。建议在 `_ensure_snapshot_valid`（或其调用点）加锁复查 `self._snapshots.get(snapshot.snapshot_id) is snapshot`，不满足则按 unknown/evicted 处理。属窄竞态（导出与第 9 个快照创建重叠），不影响单线程语义与现有过期测试；**非阻断**。

---

### S6（低 · 描述/契约层，观察/非阻断）Schema 描述与运行校验的残余差异

1. **`book_detail.include_comments` 的默认值在 `fields` 模式下名不符实**
   - Schema：`fanqie_mcp.py:1776` `"include_comments": {"type": "boolean", "default": True}`；描述仍说“By default also fetches …”。`tests/test_agent_p2.py:264` 断言该默认值为 `true`。
   - 运行：`tool_book_detail` 的 `fields` 分支（`fanqie_mcp.py:1268-1285`）调用 `detail_projection.fetch_one(..., include_comments=include_comments)`；`detail_projection.py:218-291`（`fetch_one`）中 `needs_stats` 由所选字段是否含 `score_count`/`comment_count` 推导，`include_comments=None` 不会强制统计。`fields=["title","score"]` 时只调用一次详情、零书评统计（`tests/test_agent_p2.py:312-331` 正是此期望）。
   - 影响：按 Schema 默认值理解，客户端/模型会以为未显式传 `include_comments` 时仍会发书评统计请求；实际省略时是“按字段推导”。不是运行错误，但属于 Schema 与行为不一致。建议在 `book_detail` 的 `include_comments` 描述中注明“仅在未指定 `fields` 时默认 true；指定 `fields` 时省略按所选统计字段推导；显式 true 也不会为未选统计字段发请求”。不必改默认值（会破坏既有 Schema 兼容/测试）。
2. **`book_comments` 未在 Schema 写明两条限制/形状变化**
   - `fanqie_mcp.py:1842-1844`：`include_raw` 默认 false、`pages` 复用 `PAGES_PROP`；描述只说“Include raw data object from upstream”。运行在 `tool_book_comments`（`fanqie_mcp.py:1358-1377`）拒绝 `pages>1 && include_raw=true`（`include_raw 仅支持单页`），且 `pages=1` 与 `pages>1` 的返回键/停止语义不同。建议在 `pages` 或工具描述写明；仅描述层，运行时已正确拒绝。
3. **`download_job` 的 Schema 未表达 action 级契约**
   - `fanqie_mcp.py:1930-1944` 只声明 `required:["action"]` 与全部属性（`book_id`、`job_id`、`start_chapter`、`end_chapter`、`indent`、`overwrite`、`output_dir`、`limit`）。运行（`fanqie_mcp.py:1386-1422`）按 action 用 `_check_args` 拒绝不允许的字段，并要求 `submit -> book_id`、`get/cancel -> job_id`、`list` 才允许 `limit`。因此 Schema 校验会接受 `{"action":"get"}`、`{"action":"submit"}`、`{"action":"get","job_id":"x","limit":5}` 等运行必拒的输入。这是多 action 工具的常见折中；若希望 Schema 本身可作契约，可加 `description` 列明，或用 `if/then/oneOf`。非阻断。
4. **`search(pages=1, prepare_export=true)` 与普通 `pages=1` 的身份校验不同（疑似有意，建议写清）**
   - `fanqie_mcp.py:1234` `continuous = pages > 1 or prepare_export`；为 true 时进 `_continuous_search`，其对客户端传 `strict_tab=True`（`fanqie_mcp.py:1013-1015`）。若上游目标 Tab 缺失回退首 Tab，普通单页（无导出）沿用基线可返回数据，而 `pages=1, prepare_export=true` 会 `identity_mismatch` 报错。为快照来源身份而从严是合理的；建议在 `prepare_export` / `pages` 描述里注明“准备快照即按连续分页的 Tab 身份校验”，避免被当成回归。

---

## 3. 已核对、未发现新问题的范围（供 lead 界定边界）

以下为本轮只读审阅/探针确认 **未发现** 需要新增报告的问题（不代表穷尽证明）：

- **`_continuous_comments` / `_continuous_search`（修复后）**：`has_more=false` → `exhausted` 优先；`empty_page` → `no_new_items` → `missing_state` → `stalled` 顺序；`seen_states` 在设置 `state` 之前预检，覆盖 0→A→0、非零初始游标、多节点循环与页上限同现；`stalled`/`empty`/`no_new`/`missing_state` 均 `partial=true,resume=null`；`page_limit` 才 `partial=false` 且 `resume` 为下一页；顶层续页字段来自最后成功页；书评 `smart` 统计取首个成功页。搜索的 `int(next_offset) > int(state[0])` 单调前进还额外排除了状态循环。首错走工具错误、后页错保留已收页并给失败页 resume。
- **预算/失败/超时叠加**：`_continuous_search`/`_continuous_comments` 在页首预算检查，超时点在请求前 → 记 `upstream_error(timeout)` 并保留失败页 resume；首请求即超时 → 工具错误；身份错配同理；未发现“失败被 page_limit 吞掉”或“page_limit 被误标 partial”的残余路径。
- **详情投影**：`batch_book_detail` 的 1–20 唯一化/顺序/`input_indices`；`fields` 白名单/重复/未知/空数组；`include_comments` 与字段推导、统计失败置 null 且不旧值回填；`book_id` 原始响应身份（raw 的 `book_id/bookId/id`）对照；全失败 `ToolResultError` 且不建快照；部分失败 `partial_count`/`failed_count` 与可导出授权；单书字段投影失败/部分失败语义。未发现新的可复现缺陷。
- **快照/导出**：六个列表来源已改为 `_returned_books(out)`（B06/B07 修复）；`full/brief` 行与实际返回一致；正常空表可导出（JSON `[]` / CSV 表头）；重复保留；部分快照须 `allow_partial=true`；导出不重新请求；`rows` 超 1000/4 MiB 拒绝且不截断；CSV 公式注入前缀与 `book_id` 原样；文件名/目录越界/符号链接/竞态不覆盖（除 S5 外）；`failed_pages=1` 表示“1 个失败页”（summary 的 `failed_page` 是页码 2 时测试也期望 1，这是 `failed_pages` 计数的既定语义，不计为缺陷）。
- **后台任务正常路径**：`cancel` 的运行中协作取消、提交前取消保旧文件、最终检查后取消仍报真实成功、排队取消不建 client、幂等取消、同请求去重/冲突/默认语义、目录锁第二实例只读、陈旧锁接管、强制终止恢复 interrupted、close 等待在途 submit、close 超时不确定标 interrupted 与 commit-lock 检查、终态保留 100 条——源码与单测均覆盖；唯一新发现的竞态是 S1（读/写共享冲突）。
- **显式默认值（除 S2 `rank_version`）**：`prepare_export`/`overwrite`/`allow_partial`/`indent`/`include_comments`(fields/batch)/`pages`/`fields` 的 strict 校验与 schema 一致；显式 `null` 在新参数上按契约拒绝，`false` 与省略等价；`search(mode="suggest")` 的 `pages=1`/`prepare_export=false` 等价及越界拒绝有测试覆盖；`book_comments` 的 `cursor=0`/`"0"` 归一一致。

---

## 4. 复现附录（离线、系统临时目录）

以下均在 `fanqie-api/` 根用 PowerShell 执行 `@' ... '@ | python -B -X utf8 -`（不联网、不写产品目录）。`root/out` 均为 `tempfile.mkdtemp`。可把代码复制到任意临时 `.py` 用 `python -B -X utf8` 运行；本报告不附额外文件，以遵守“只写本报告”。

### 4.1 S1：真实双 `JobManager` 读/写冲突（自然轮询，5 trial）

```python
import sys, tempfile, threading, time, json
from pathlib import Path
sys.path.insert(0, r"<project>")  # sanitized: was the local fanqie-api path
import download_jobs as DJ

def trial(i):
    root = Path(tempfile.mkdtemp(prefix="audit-natural-")); out = Path(tempfile.mkdtemp(prefix="audit-out-"))
    class C:
        def download_book(self, book_id, output_dir, should_cancel=None, on_progress=None, **kw):
            for k in range(1, 121):            # 模拟真实客户端逐批进度
                on_progress(k, 120); time.sleep(0.002); should_cancel()
            p = Path(output_dir) / "book.txt"; p.write_text("x", encoding="utf-8")
            return {"book_id": book_id, "path": str(p), "chapters": 120, "missing": []}
    m = DJ.JobManager(root, client_factory=C)
    rec = m.submit("1234567890", output_dir=str(out)); job = rec["job_id"]
    obs = DJ.JobManager(root, client_factory=C)     # 第二个实例：只读 observer
    stop = threading.Event(); reads = {"n": 0}
    def poll():
        while not stop.is_set():
            try: obs.get(job); reads["n"] += 1
            except Exception: pass
            time.sleep(0.005)
    th = threading.Thread(target=poll, daemon=True); th.start()
    deadline = time.time() + 10
    while time.time() < deadline:
        cur = m.get(job)
        if cur["status"] not in ("queued", "running", "cancelling"): break
        time.sleep(0.01)
    stop.set(); th.join(1)
    disk = json.loads((root / (job + ".json")).read_text(encoding="utf-8"))["status"]
    print("trial", i, "final:", cur["status"], "| reads:", reads["n"],
          "| storage_error:", getattr(m, "_storage_error", None) is not None, "| disk:", disk)
    m.close()
for i in range(1, 6): trial(i)
```

观测输出见 §S1（5/5 失败：cancelled/failed，磁盘 running/queued，storage_error=True）。

确定性持有版（A：进度持久化冲突；B：最终持久化冲突；输出见 §S1）：用文本读取线程打开 `root/(job+".json")` 并 `time.sleep(0.9)` 再读完；A 在 `download_book` 中先启动读线程并等待其打开，再 `on_progress(1,2)`、`should_cancel()`；B 在 `download_book` 中写好 TXT、启动读线程并等待打开后直接返回结果。脚本与输出已在本轮审计工具记录中，可按上述描述重建。

### 4.2 S2 / S3：FakeClient + 真实 `tool_*` 与 `ExportStore`

见 §S2、§S3 各段输出；核心输入：

- `tool_web_rank({"category":1140, "rank_version": ""})` → `ToolInputError rank_version 不能为空`；省略 → OK 且 `client` 收到 `""`。
- `tool_web_rank({"category":1140, "prepare_export": True})`，Fake `web_rank_books` 返回 `has_more=True, next_offset=30` → `page_summary.resume == {... "rank_version": ""}`；再调用 `tool_web_rank(dict(resume))` → 同一错误；将 `rank_version` 改为 `"v1"` 后 OK。
- `tool_app_category_books({"category":1140, "sort":"hot", "status":"completed", "word_number":"100-300", "algo_type":7, "prepare_export": True})` → `out["resume"]` 缺 `sort/status/word_number/algo_type`；以该 resume 再调，`client.category_books` 收到 `sort_by=None, book_status=None, word_number=None`。
- `tool_web_category_books({"category":1140, "prepare_export": True})`，Fake 返回 `has_more=False` → 顶层 `resume.page_index == 1`、`page_summary.resume is None`；以顶层 resume 再调 → `client.web_library_books(page_index=1)`。
- `tool_app_category_books({"category":1140, "prepare_export": True})`，Fake 返回 `has_more=True, next_offset=None` → `page_summary.stop_reason == "page_limit"`, `partial == False`, `resume.offset is None`；以 resume 再调 → `client.category_books(offset=0)`（`_is_absent` 视 `None` 为缺省）。

### 4.3 S4：真实 `FanqieClient.app_rank_pages` + monkeypatch `app_rank_books`

```python
import sys
sys.path.insert(0, r"<project>")  # sanitized: was the local fanqie-api path
import fanqie_api as F
def page(ids, has_more, next_offset, sid="s1"):
    return {"source":"app_rank", "books":[{"book_id":i,"title":"T"} for i in ids],
            "has_more":has_more, "next_offset":next_offset, "session_id":sid, "count":len(ids)}
c = F.FanqieClient.__new__(F.FanqieClient)
c.resolve_app_rank = lambda rank, group: {"key":"app_recommend", "group": group or "male"}
seq = [page(["1000001","1000002"], False, 30), page([], False, None)]  # A: has_more=false + next_offset
calls = []
def fake(rank, group=None, offset=0, limit=30, session_id=None, client_req_type=1, category_id=None):
    calls.append({"offset":offset, "session_id":session_id, "req":client_req_type})
    return seq[min(len(calls)-1, len(seq)-1)]
c.app_rank_books = fake
out = c.app_rank_pages("app_recommend", pages=2)
print(calls); print(out["page_summary"])
```
将 `seq` 换成 §S4 的 B/C/D 页即可复现 `empty_page`/`no_new_items`/`stalled` 的非空 `resume`；输出见 §S4。

### 4.4 S5：在途导出与第 9 个快照淘汰

```python
import sys, tempfile, threading, time
from pathlib import Path
sys.path.insert(0, r"<project>")  # sanitized: was the local fanqie-api path
import agent_exports as AE
root = Path(tempfile.mkdtemp(prefix="audit-evict-")); exports = root / "exports"
store = AE.ExportStore(str(exports), clock=lambda: 1000.0)
snaps = []
for i in range(AE.MAX_SNAPSHOTS):
    s, err = store.create_snapshot("app_rank", "2026-12-25T10:00:00+08:00",
                                   [{"book_id": str(1000000+i), "title": "T", "author": "A"}])
    snaps.append(s)
old = snaps[0]["snapshot_id"]
entered = threading.Event(); release = threading.Event()
orig = store._ensure_export_dir
def slow():
    entered.set(); release.wait(5); return orig()
store._ensure_export_dir = slow
res = {}
def go():
    try: res["receipt"] = store.export_books(old, "json", "evicted.json")
    except Exception as exc: res["error"] = repr(exc)
t = threading.Thread(target=go); t.start(); entered.wait(3)
new, err = store.create_snapshot("app_rank", "2026-12-25T10:00:01+08:00",
                                 [{"book_id":"1999999","title":"T","author":"A"}])
print("evicted known?", store.get_snapshot(old) is not None)   # False
release.set(); t.join(5)
print(res, (exports / "evicted.json").exists())                # receipt rows_written=1, True
```
输出见 §S5。

---

## 5. 给 lead 的处置建议（摘要）

1. **先修 S1**（高，Windows 实际可触发，直接违反“第二实例只读不打断任务”与取消/恢复自洽）；修后补一条真实并发读写测试。
2. **S2 与 S3 一起修**：`rank_version` 允许默认空串 + 单页导出 resume 与 `page_summary.resume` 统一（尾页/缺 next_offset/过滤参数）。改动集中在 `fanqie_mcp.py` 的 `_arg_text`、`_export_single_page` 及四个单页工具，风险低、测试容易加。
3. **S4**：属 1.2.0 之前基线的同类分页规则缺口；建议本轮至少修 `has_more=false` 优先与 partial 时 `resume=null`，并补真实 `app_rank_pages` 单测；若范围冻结则登记为非阻断历史项。
4. **S5/S6**：非阻断；S5 是一行 membership 复查；S6 是 Schema 描述澄清，建议顺手补以免下一轮验收按 Schema 读默认值产生歧义。

（本报告为只读审计产物；未改动任何产品文件、测试、dist、bundle 或既有文档。）
