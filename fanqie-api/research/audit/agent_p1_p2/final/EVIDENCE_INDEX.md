# FQ-AGENT-002 最终证据索引

> 对应交付：1.2.0 / MCP 0.5.0 / 15 tools  
> 正式 ZIP：`fanqie-agent.zip`，128137 bytes，SHA-256 `9bb3c75df80b902ea164ea9e26d9ef235bf52189b95b87b5ba168f674a763445`  
> 兼容 ZIP：`fanqie-cli-skill.zip`，100006 bytes，SHA-256 `508a3403d049e1fb00631ccf22300c6d856bd0c930842dd1df544d9ebe5e5398`

| 证据 | 路径 | 说明 |
|---|---|---|
| 最终报告 | `docs/AGENT_P1_P2_DELIVERY_REPORT.md` | 22 项矩阵、A01–A16 索引、合同差异、限制与结论。 |
| 构建输出 | `final/build.txt` | 最终构建版本与五个制品哈希。 |
| 构建校验 | `final/build_check.txt` | `--check`、回归后复核、DSH 验收后清理复核。 |
| 制品哈希 | `final/artifact_hashes.json` | 最终制品字节数与 SHA-256。 |
| 顺序回归汇总 | `final/suite_results.json` | 307/307，强制 224 + 单元 83，全部退出码 0。 |
| 离线回归 | `final/offline.txt` | 14/14。 |
| 源码 live | `final/live.txt` | 29/29。 |
| Web smoke | `final/web.txt` | 62/62。 |
| MCP 协议 | `final/mcp.txt` | 6/6。 |
| Agent 交付 | `final/agent_delivery.txt` | 23/23，A01–A12/A14/A16。 |
| P1 合同 | `final/agent_p1.txt` | 59/59。 |
| P2 合同与成本 | `final/agent_p2.txt` | 31/31，含 C04 `[COST]` 原始统计。 |
| 导出单元 | `final/exports_unit.txt` | 19/19。 |
| 后台任务单元 | `final/jobs_unit.txt` | 29/29，含 close/submit、并发 close、提交锁与取消竞态。 |
| 投影单元 | `final/projection_unit.txt` | 35/35。 |
| 安装副本核验 | `final/installed_copy_verification_1.2.0.json` | 17 个静态文件与标准 Skill 源副本一致。 |
| 隐私审计 | `final/privacy_audit.json` | 35 个证据/报告文件，0 命中。 |
| R03 报告 | `migration/r03_report.md` | 重建、篡改、隔离、兼容包、升级/回滚逐项通过。 |
| R03 结构化结果 | `migration/r03_results.json` | 子项状态、退出码、哈希、清理与隐私。 |
| R03 源码指纹 | `migration/source_fingerprint.json` | 源码/测试/文档/构建副本/dist/基线哈希。 |
| R03 控制台 | `migration/r03_console.txt` | 脱敏运行摘要。 |
| 正式 ZIP live | `live_p1_p2/live_p1_p2_report.md` | 最终 ZIP 15/15，标签 `supplement_formal_zip_live`。 |
| 正式 ZIP live 摘要 | `live_p1_p2/live_p1_p2_summary.json` | 请求关系、动态差值、哈希与隐私扫描。 |
| R04 Codex 宿主 | `host/codex_r03_summary.md` | 五场景均在模型轮次前因未登录受阻。 |
| R04 Codex 结构化证据 | `host/codex_r03_host.json` | 最终 ZIP 注册/直连 stdio 与受阻轨迹。 |
| R04 DSH 新会话 | `dsh_fresh_session/final/dsh_fresh_session_summary.json` | catalog → app_rank → batch_book_detail，连接器/Skill 可见。 |
| R04 DSH 新会话说明 | `dsh_fresh_session/final/dsh_fresh_session_summary.md` | 新会话 ID、工具顺序、安装哈希与限制。 |
| R05 浏览器摘要 | `browser/r04_browser_summary.json` | 最终源码 Chromium 159 主路径、弹窗与队列。 |
| R05 浏览器探针 | `browser/r04_browser_probe.json` | DOM/API/动画/节点 identity 观测。 |
| R05 Web 队列 | `browser/r05_web_queue_probe.json` | 队列状态与 TXT 取回哈希。 |
| R05 源码身份 | `browser/r05_source_identity.json` | Web 源码、app.js 与最终 ZIP 哈希。 |

## 结论

- 21 项矩阵通过；R04 因第三方 Codex 未登录受阻，DSH 半边已通过。
- 最终整体结论为“待补验”，维护方独立验收尚未发生。
- 所有动态联网数值均标注查询时间/参数关系；证据不包含凭据、Cookie、设备数据、私人路径、未脱敏令牌或正文。
