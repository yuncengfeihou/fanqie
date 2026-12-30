# 正式 ZIP 匿名联网补充审计（脱敏摘要）

- 审计标签：`supplement_formal_zip_live`
- 审计对象：`dist/fanqie-agent.zip`（1.2.0 / MCP 0.5.0）
- 最终 ZIP：**128137 bytes**，SHA-256 `9bb3c75df80b902ea164ea9e26d9ef235bf52189b95b87b5ba168f674a763445`
- 查询时间：2026-12-25T05:34:41+00:00 至 2026-12-25T05:35:04+00:00（UTC；本地时区 UTC+08:00）
- 启动方式：干净临时解压，按包内 `.mcp.json` 以包根为 cwd 启动 stdio JSON-RPC；未启用 DSH bundle。
- 请求策略：串行、有限页数、工具间延迟 0.8s、网络工具最多 2 次尝试、下载轮询间隔 1.0s、整体审计上限 600s；未并发访问上游。
- 总体结论：**pass**
- 明细证据：`live_p1_p2_summary.json`

## 逐项结果

| 检查项 | 状态 | 关键证据 |
|---|---|---|
| package_identity | pass | {"all_manifest_hashes_match": true, "internal_manifest_matches_dist_manifest": true, "manifest_entries_verified": 14, "mcp_version": "0.5.0", "release_version": "1.2.0", "unsafe_zip_entry_count": 0} |
| isolated_launch | pass | {"audit_injected_fanqie_prefix_count": 5, "cwd_is_package_root": true, "dsh_bundle_enabled": false, "fanqie_prefix_removed_count": 0, "inherited_fanqie_prefix_present": false, "inherited_fanqie_prefix_remaining_count": 0, "inherited_pythonpath_present": false, "launch_args": ["-X", "utf8", "mcp/fanqie_mcp.py"], "launch_command": "python", "launch_config_source": "zip/.mcp.json", "pythonioencoding": "utf-8", "pythonnousersite": "1", "pythonpath_remaining": false, "pythonpath_removed": false, "runtime_state_isolated": true, "sanitization_applied": true} |
| stdio_initialize_and_tools | pass | {"all_tool_schemas_additional_properties_false": true, "capabilities": {"tools": {"listChanged": false}}, "instructions_present": true, "protocol_version": "2025-11-25", "server_name": "fanqie-api", "server_version": "0.5.0", "tool_count": 15, "tool_names": ["catalog", "app_rank", "web_rank", "categories", "app_category_books", "web_category_books", "recommend", "search", "book_detail", "batch_book_detail", "book_comments", "export_books", "local_bookshelf", "download_book", "download_job"]} |
| catalog | pass | {"app_rank_count": 65, "app_rank_group_count": 10, "counts": {"app_new_tabs": 11, "app_ranks": 65, "groups": 10, "search_tabs": 10}, "server": {"name": "fanqie-api", "transport": "stdio", "version": "0.5.0"}, "unique_app_rank_key_count": 65} |
| search_pages_2 | pass | {"books": {"book_field_sets": [["author", "book_id", "category", "read_count_text", "score", "status", "title", "word_count_text"]], "book_id_present_count": 20, "count": 20, "duplicate_book_id_count": 0, "unique_book_id_count": 20}, "export_snapshot": {"failed_items": 0, "failed_pages": 0, "partial": false, "present": true, "row_count": 20, "rows": 20, "source": "app_search"}, "page_summary": {"duplicates": 0, "failed_page": null, "pages_fetched": 2, "pages_requested": 2, "partial": false, "received": 20, "resume_field_set": ["detail", "mode", "offset", "passback", "query", "search_id", "tab_type"], "resume_present": true, "stop_reason": "page_limit", "unique": 20}, "parameters": {"detail": "brief", "mode": "books", "offset": 0, "pages": 2, "prepare_export": true, "query_character_count": 2, "query_present": true, "tab_type": 3}, "resume_contract_ok": true, "source": "app_search", "state_presence": {"has_more": true, "next_offset_present": true, "passback_present": true, "search_id_present": true}} |
| book_comments_pages_2 | pass | {"channel": "anonymous_app_post", "comment_count": 15700, "comments": {"comment_id_present_count": 20, "count": 20, "duplicate_comment_id_count": 0, "unique_comment_id_count": 20}, "has_more": true, "next_cursor_present": true, "page_summary": {"duplicates": 0, "failed_page": null, "pages_fetched": 2, "pages_requested": 2, "partial": false, "received": 20, "resume_field_set": ["book_id", "count", "cursor", "sort"], "resume_present": true, "stop_reason": "page_limit", "unique": 20}, "parameters": {"book_id_category": "search_fixture", "count": 10, "include_raw": false, "pages": 2, "sort": "smart"}, "resume_contract_ok": true, "score_count": 50263, "source": "app_book_comments", "stats_available": true, "total": 15700} |
| book_detail_title_score | pass | {"book_field_set": ["book_id", "score", "title"], "comment_count_present": false, "field_type_names": ["str"], "nonnull_field_set": ["book_id", "score", "title"], "parameters": {"book_id_category": "search_fixture", "fields": ["title", "score"]}, "score_category": "positive", "score_count_present": false, "score_negative": false, "score_positive": true, "score_type": "str", "score_zero": false, "top_level_field_set": ["book", "source"], "warnings_present": false, "zero_semantics_self_check": {"nan_category": "invalid", "zero_number_category": "zero", "zero_string_category": "zero"}} |
| book_detail_stats | pass | {"book_field_set": ["book_id", "comment_count", "score_count"], "comment_count": 15699, "dynamic_stats_note": "Cross-request count changes are recorded, not treated as implementation failures.", "field_type_names": ["int", "str"], "nonnull_field_set": ["book_id", "comment_count", "score_count"], "parameters": {"book_id_category": "search_fixture", "fields": ["score_count", "comment_count"]}, "reference_comment_count_delta": -1, "reference_comment_count_match": false, "reference_score_count_delta": 0, "reference_score_count_match": true, "reference_stats_match": false, "score_count": 50263, "top_level_field_set": ["book", "source"], "warnings_present": false} |
| batch_book_detail_dedup | pass | {"counts": {"failed_count": 0, "ok_count": 2, "partial": false, "partial_count": 0, "requested_count": 3, "unique_count": 2}, "detail_stats_comparison": [{"comment_count_delta": 1, "comment_count_match": false, "comparison_scope": "same_book_as_detail", "ordinal": 1, "score_count_delta": 0, "score_count_match": true}, {"comparison_scope": "not_applicable_different_book", "ordinal": 2}], "dynamic_stats_note": "Cross-request count changes are recorded, not treated as implementation failures.", "export_snapshot": {"partial": false, "present": true, "row_count": 2, "rows": 2}, "input_indices_contract_ok": true, "items": [{"book_field_set": ["book_id", "comment_count", "score", "score_count", "title"], "comment_count_nonnull": true, "error_code": null, "input_indices": [0, 2], "nonnull_field_set": ["book_id", "comment_count", "score", "score_count", "title"], "ordinal": 1, "score_category": "positive", "score_count_nonnull": true, "score_negative": false, "score_positive": true, "score_type": "str", "score_zero": false, "status": "ok"}, {"book_field_set": ["book_id", "comment_count", "score", "score_count", "title"], "comment_count_nonnull": true, "error_code": null, "input_indices": [1], "nonnull_field_set": ["book_id", "comment_count", "score", "score_count", "title"], "ordinal": 2, "score_category": "positive", "score_count_nonnull": true, "score_negative": false, "score_positive": true, "score_type": "str", "score_zero": false, "status": "ok"}], "ordered_identity_match": true, "parameters": {"book_id_input_count": 3, "duplicate_input_indices": [0, 2], "fields": ["title", "score", "score_count", "comment_count"], "prepare_export": true, "unique_book_id_count": 2}, "reference_stats_match": false, "source": "app_book_detail"} |
| export_json_csv_overwrite | pass | {"csv_bytes": 3772, "csv_column_count": 19, "csv_rows": 20, "csv_sha256": "c145130954f07f5e66b899eaaca807dc9886680a0dd696d4fa7e2cf182cace36", "csv_utf8_bom_present": true, "default_overwrite_refused": true, "explicit_overwrite_restored_original": true, "explicit_overwrite_succeeded": true, "filenames_use_required_label": true, "json_bytes": 9482, "json_column_count": 19, "json_rows": 20, "json_sha256": "4af7f3429447a585ca572c9bf52b7783baead3a1bb937c54f2822b93ebc30c88", "sentinel_preserved": true, "sentinel_sha256": "f9b41b0f9f8253704d5599a884ce9f4791a502fe0e4c43cebeac4988e27a5825", "snapshot_partial": false, "snapshot_source": "app_search"} |
| download_job_short_book | pass | {"bytes": 14935, "bytes_match_receipt": true, "chapter_1_marker_present": true, "chapter_2_marker_present": true, "chapters": 2, "error_code": null, "filename_extension": ".txt", "filename_present": true, "filename_sha256": "1ef7a059f54c22145fd3d48417212e917ca9e9f1561cda60f38119f5d7f2850e", "job_id_present": true, "missing": 0, "parameters": {"book_id_category": "search_fixture", "end_chapter": 2, "indent": true, "output_dir_category": "isolated_temporary_directory", "overwrite": false, "start_chapter": 1}, "poll_count": 3, "progress": {"processed": 2, "total": 2}, "requested_range": {"end": 2, "start": 1}, "result_field_set": ["bytes", "chapters", "filename", "missing", "requested_range"], "sha256": "26caa9ab3e23dd8f52ce366f579233a5d44344cae7ea6952b198139651de37c7", "statuses_observed": ["queued", "running", "succeeded"], "submit_status": "queued", "terminal_status": "succeeded", "txt_file_count": 1, "utf8_valid": true} |
| final_ping | pass | {"result_empty_object": true} |
| clean_shutdown | pass | {"non_json_stdout_line_count": 0, "returncode": 0, "stderr_empty": true, "stderr_line_count": 0, "stdout_line_count": 17} |
| final_zip_unchanged | pass | {"bytes": 128137, "matches_frozen_identity": true, "sha256": "9bb3c75df80b902ea164ea9e26d9ef235bf52189b95b87b5ba168f674a763445"} |
| privacy_scan | pass | {"absolute_path_hits": 0, "all_zero": true, "long_numeric_id_hits": 0, "private_path_fragment_hits": 0, "raw_text_field_hits": 0, "scanned_file_count": 2, "sensitive_key_value_hits": 0} |

## 制品哈希/字节数

- 正式 ZIP：128137 bytes，SHA-256 `9bb3c75df80b902ea164ea9e26d9ef235bf52189b95b87b5ba168f674a763445`。
- 导出 json_initial：9482 bytes，SHA-256 `4af7f3429447a585ca572c9bf52b7783baead3a1bb937c54f2822b93ebc30c88`，20 行。
- 导出 json_explicit_overwrite：9482 bytes，SHA-256 `4af7f3429447a585ca572c9bf52b7783baead3a1bb937c54f2822b93ebc30c88`，20 行。
- 导出 csv_initial：3772 bytes，SHA-256 `c145130954f07f5e66b899eaaca807dc9886680a0dd696d4fa7e2cf182cace36`，20 行。
- 下载 TXT：succeeded，14935 bytes，SHA-256 `26caa9ab3e23dd8f52ce366f579233a5d44344cae7ea6952b198139651de37c7`，2 章，缺失 0。

## 隐私扫描

- 扫描文件数：2。
- 敏感键值、绝对路径、私人路径片段、长数字 ID、原始正文字段均无命中：True。
- 未记录 search_id/passback/cursor/session_id/snapshot_id/job_id 的值，未记录书评正文、小说正文、Cookie、设备数据或私人路径。
- 导出文件与下载 TXT 仅在隔离临时目录用于核验，哈希后随临时目录清理；本目录只保留脱敏摘要与审计器。

## 历史说明

- 旧正式包 124825 bytes / `919d91bf29523a883c2807aa80b8a736206de1f752c323213d7e15e3f5492cd2` 的 summary/report 已保存在 `history/`，结论 superseded。
- 中间候选 127282 bytes / `b6e2ce90158e6e8c2a8a71095ef4d286001a3d8f328cc0361cef129e5f8abe7f` 因 download_jobs close/submit 跨进程竞态暂停，未形成最终 live 结论。
- 当前冻结包 128137 bytes / `9bb3c75df80b902ea164ea9e26d9ef235bf52189b95b87b5ba168f674a763445` 为本报告唯一审计对象。

## 限制

- 单次有限匿名联网样本；动态数值不是 App UI 真值，也不代表永久可用性。
- 仅验证包内 stdio MCP 入口，未启用 DSH bundle，未测试第三方宿主自然语言集成。
- 下载仅核验第 1–2 章且不保留正文；仅用于个人学习、研究与备份。
