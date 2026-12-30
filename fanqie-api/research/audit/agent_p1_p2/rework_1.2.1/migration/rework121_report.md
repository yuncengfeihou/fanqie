# R03 重建、隔离解压、升级与回滚审计

> 实施方自测结论；本脚本不写权威源码或 dist。所有构建/解压/fixture 写入均在临时目录，fixture 均为合成数据，未联网、未读取真实私人目录、未复制凭据。

- 开始时间：2026-12-25T18:13:51+08:00
- 环境：Python 3.14.0 / Windows / AMD64
- 源码聚合 SHA-256：`0c29055904bb6e213d269eb7970cf5c41249351cde83dad20d19f57b11eca620`
- 指纹口径：docs/AGENT_P1_P2_DELIVERY_REPORT.md is a non-build input and is excluded from the source fingerprint; other build-related docs, Skill files, code, tests and dist remain included.
- 源码前后一致：是
- 正式 dist 前后一致：是
- 正式包 SHA-256：标准 `81cc8b39c641d23252af4e2a14b289278325055e249338b85ac0e596444f1359`；兼容 `4a98724a949eb306b015a2aecbc595a21680ee2a2cb7293389923623bb5f8b60`

| 子项 | 状态 | 预期与实际 | 命令 | 证据 |
|---|---|---|---|---|
| reproducible_build | 通过 | 两次重建字节/SHA 一致，与正式 dist 一致；合成运行数据未被构建改动；清理临时哨兵后 --check 通过；标准包无 CLI/Web/脚本副本 | python -X utf8 tools/build_agent_packages.py（cwd=<TMP>/build source）<br>python -X utf8 tools/build_agent_packages.py --check --dist-dir <TMP>/build source/dist | `rework121_results.json#/subitems/reproducible_build` |
| tamper_check | 通过 | 7 类篡改/禁用成员均被只读 --check 拒绝并定位；正式 dist 未参与写入 | python -X utf8 tools/build_agent_packages.py --check --dist-dir <TMP>/tamper/<case> | `rework121_results.json#/subitems/tamper_check` |
| isolated_standard_startup | 通过 | 中文+空格目录安全解压；清空 FANQIE_*/PYTHONPATH 后按包根 .mcp.json 从包根及无关 cwd 启动；标准 Skill 仅 SKILL.md | python -X utf8 <PKG>/mcp/fanqie_mcp.py（由 <PKG>/.mcp.json 驱动，cwd=<TMP>/无关 cwd）<br>python -X utf8 -c <import-origin-probe> <PKG> mcp（cwd=<TMP>/无关 cwd） | `rework121_results.json#/subitems/isolated_standard_startup` |
| compat_independent_startup | 通过 | 兼容包在中文+空格目录独立解压；清空 FANQIE_*/PYTHONPATH 后从无关 cwd 运行 --help/ranks，导入均来自包内 | python -X utf8 <COMPAT>/fanqie-novel-api/scripts/fanqie.py --help（cwd=<TMP>/无关 cwd）<br>python -X utf8 <COMPAT>/fanqie-novel-api/scripts/fanqie.py ranks（cwd=<TMP>/无关 cwd）<br>python -X utf8 -c <import-origin-probe> <COMPAT>/fanqie-novel-api/scripts . | `rework121_results.json#/subitems/compat_independent_startup` |
| upgrade_and_rollback | 通过 | 真实 1.0.4 基线包升级到 1.2.1 再回滚；旧书架/TXT 全程字节不变，新 jobs/exports/TXT 保留，旧版恢复可读，无重复 Skill/服务 | python -X utf8 <TMP>/migration/fixtures/old_shelf_fixture.py <OLD>/mcp <SHARED>/shelf <SHARED>/downloads <SYNTHETIC_ID><br>python -X utf8 <TMP>/migration/fixtures/new_jobs_exports_fixture.py <NEW>/mcp <SHARED>/jobs <SHARED>/exports <SHARED>/new-downloads <SYNTHETIC_ID><br>python -X utf8 <ACTIVE>/mcp/fanqie_mcp.py（由 <ACTIVE>/.mcp.json 驱动）<br>python -X utf8 <SKILL>/scripts/fanqie.py shelf list --json | `rework121_results.json#/subitems/upgrade_and_rollback` |
| source_and_dist_untouched | 通过 | 权威源码与正式 dist 前后字节/SHA 一致 | python -X utf8 research/audit/agent_p1_p2/rework_1.2.1/scripts/run_rework_checks.py | `rework121_results.json#/subitems/source_and_dist_untouched` |
| temporary_cleanup | 通过 | 临时目录已删除且无残留 MCP 子进程 | python -X utf8 research/audit/agent_p1_p2/rework_1.2.1/scripts/run_rework_checks.py | `rework121_results.json#/subitems/temporary_cleanup` |
| evidence_privacy | 通过 | 脱敏证据未发现私有绝对路径/UNC/file URL | python -X utf8 research/audit/agent_p1_p2/rework_1.2.1/scripts/run_rework_checks.py | `rework121_results.json#/subitems/evidence_privacy` |

## 证据索引

- `rework121_results.json`：逐子项状态、命令、退出码、哈希与清理状态。
- `source_fingerprint.json`：本次证据对应的源码、测试、文档、构建副本输入、正式 dist 与 1.0.4 基线包哈希。
- `rework121_console.txt`：脱敏运行摘要。
- `run_rework_checks.py`：可复跑脚本；构建只发生在临时完整构建源副本。

## 清理与限制

- 临时目录清理：True
- 残留 MCP 子进程：0
- 若源码前后哈希不同，本报告仅对开始时的源码快照有效，需在最终源码/包稳定后复跑。
