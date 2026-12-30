# FQ-AGENT-002 · R02 返工指令

请在 1.2.1 / MCP 0.5.1 基础上修复 B06，提交新版本供维护方 R03 独立验收。保留 1.2.1 正式五件、原测试、历次报告和维护方探针。仅处理番茄小说。上轮联想、书评游标、精简导出问题已通过复验，保留回归。

## 必修 · 礼物榜正常单页无法默认导出

1. 在标准包中调用 `app_rank({"rank":"gift_male","group":"gift","page_index":0,"prepare_export":true})`。在同一 MCP 进程使用返回的快照分别调用 `export_books`，格式为 json 和 csv，文件名分别为 gift.json、gift.csv，保持默认不覆盖，省略 allow_partial。
2. 本轮实测首屏 16 本、有后页，手动请求 page_index=1 得到不同的 17 本。首屏却显示 missing_state、partial=true、resume=null，正常导出被拒。数量动态变化，禁止写死。固定夹具的两个格式均拒绝，提示“快照包含部分结果，需要显式允许后导出”。
3. 定位 `fanqie_mcp.py` 的 `tool_app_rank` 单页摘要分支。它只认可 next_offset。对照 `fanqie_api.py` 的 `app_gift_rank_books` 和 `app_rank_pages`，礼物榜按 page_index 翻页，正常响应无需 next_offset。按已解析的榜单类型处理，覆盖未显式传 group 的礼物榜 key。保持原单页顺序、重复、条数、筛选和请求次数。
4. 有有效书目且有后页时应为 page_limit、partial=false，快照同步，resume.page_index 为当前值加一，原样重放能取下一页。尾页 exhausted、resume=null。正常样本一次查询、同一快照双格式默认可导出，行序及字段与响应一致，导出不联网。保留真正异常中断的保护，禁止统一打开 allow_partial、吞掉错误、额外请求确认页或改变普通榜的 offset 行为。

## 验证与交回

从产品根将下列脚本复制到隔离解压的标准包根之外，令其与 fanqie-agent 目录同级。从该目录运行以下命令。脚本只替换礼物榜网络响应，自动清理自身的合成输出。

```powershell
Set-Location -LiteralPath .\fanqie-agent
python -B -X utf8 ..\gift_export.py
```

原脚本在 `research/audit/independent_1.2.1_R02/gift_export.py`。1.2.1 退出 1，五个场景中前三个失败。新包需原样运行退出 0，五个 passed 均为 true。将这五种情况纳入正式测试，补充按 key 自动识别礼物榜、普通榜对照及异常部分结果保护。再用一个可翻页礼物榜做真实小样本验证，取回双格式比对，留脱敏摘要。

另建议检查 `resume_optional.py`。普通榜、App 分类、按书推荐若有下一偏移但未下发 session_id，返回的 resume 带 null，直接回传被拒。可选且未提供的参数应省略，必需状态确实缺失才报告不可续查。不要放宽输入校验。此项独立列为建议，不另设签收门槛。

按原规格交回递增版本、两份 ZIP、清单和摘要、同步的安装副本、隔离双构建、十套回归和新增用例、旧附录、真实宿主及 Web 证据、22 项矩阵与 A01–A16 索引。标明实跑、替身和沿用证据。不要占用 8765、重启共享 GUI 或修改其他服务。只报自测结论，最终签收由维护方执行。
