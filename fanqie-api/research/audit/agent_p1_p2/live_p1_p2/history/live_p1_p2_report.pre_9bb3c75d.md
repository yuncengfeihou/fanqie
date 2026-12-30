# 正式 ZIP 匿名联网补充审计（脱敏摘要）

- 审计对象：`dist/fanqie-agent.zip`（1.2.0 / MCP 0.5.0）
- 启动方式：解压包根目录，按 `.mcp.json` 启动 stdio JSON-RPC；执行 `FANQIE_*`/`PYTHONPATH` 清理。继承环境本无这两类变量，子进程剩余计数均为 0。
- 请求策略：串行、有限页数、工具间延迟 0.7s、下载轮询间隔 1.0s；未并发访问上游。
- 总体结论：**pass**
- 明细证据：`live_p1_p2_summary.json`

## 逐项结果

| 检查项 | 状态 | 关键证据 |
|---|---|---|
| package_identity | pass | {"release_version":"1.2.0","mcp_version":"0.5.0","manifest_entries_verified":14,"all_manifest_hashes_match":true,"unsafe_zip_entry_count":0} |
| isolated_launch | pass | {"cwd_is_package_root":true,"imported_module_count":8,"all_imports_within_package":true,"imported_server_version":"0.5.0","fanqie_prefix_remaining_count":0,"pythonpath_remaining":false} |
| stdio_initialize_and_tools | pass | {"protocol_version":"2025-11-25","server_name":"fanqie-api","server_version":"0.5.0","capabilities":{"tools":{"listChanged":false}},"instructions_present":true,"tool_count":15,"tool_names":["catalog","app_rank","web_rank","categories","app_category_books","web_category_books","recommend","search","book_detail","batch_book_detail","book_comments","export_books","local_bookshelf","download_book","download_job"],"all_tool_schemas_additional_properties_false":true} |
| catalog | pass | {"server":{"name":"fanqie-api","version":"0.5.0","transport":"stdio"},"counts":{"app_ranks":65,"groups":10,"app_new_tabs":11,"search_tabs":10},"app_rank_group_count":10,"app_rank_count":65,"unique_app_rank_key_count":65,"top_level_field_set":["app_category_sources","app_new_tabs","app_rank_groups","app_ranks","batch_book_detail_defaults","book_comment_sorts","book_detail_fields","book_detail_projection_fields","counts","hints","recommend_sources","recommend_tab_types","search_tabs","server","... |
| search_pages_2 | pass | {"parameters":{"query_present":true,"query_character_count":2,"mode":"books","tab_type":3,"offset":0,"pages":2,"prepare_export":true,"detail":"brief"},"source":"app_search","top_level_field_set":["actual_tab_type","books","count","export_snapshot","has_more","next_offset","page_summary","passback","query","search_id","source","tab_title","tab_type","tabs"],"state_presence":{"search_id_present":true,"passback_present":true,"next_offset_present":true,"has_more":true},"page_summary":{"present":t... |
| book_comments_pages_2 | pass | {"parameters":{"book_id_category":"provided_fixture","sort":"smart","count":10,"pages":2,"include_raw":false},"source":"app_book_comments","channel":"anonymous_app_post","top_level_field_set":["book_id","book_name","channel","comment_count","comments","count","cursor","fetched_at","has_more","next_cursor","page_summary","score","score_count","score_text","sort","sort_value","source","stats_available","total"],"stats_available":true,"score_count":81131,"comment_count":11517,"total":11517,"has_... |
| book_detail_title_score | pass | {"parameters":{"book_id_category":"provided_fixture","fields":["title","score"]},"top_level_field_set":["book","source"],"book_field_set":["book_id","score","title"],"nonnull_field_set":["book_id","score","title"],"field_type_names":["str"],"score_positive":true,"score_count":null,"comment_count":null,"warnings_present":false} |
| book_detail_stats | pass | {"parameters":{"book_id_category":"provided_fixture","fields":["score_count","comment_count"]},"top_level_field_set":["book","source"],"book_field_set":["book_id","comment_count","score_count"],"nonnull_field_set":["book_id","comment_count","score_count"],"field_type_names":["int","str"],"score_positive":false,"score_count":81131,"comment_count":11517,"warnings_present":false} |
| batch_book_detail_dedup | pass | {"parameters":{"book_id_input_count":3,"unique_book_id_count":2,"duplicate_input_indices":[0,2],"fields":["title","score","score_count","comment_count"]},"source":"app_book_detail","top_level_field_set":["failed_count","items","observed_at","ok_count","partial","partial_count","requested_count","source","unique_count"],"counts":{"requested_count":3,"unique_count":2,"ok_count":2,"partial_count":0,"failed_count":0,"partial":false},"items":[{"ordinal":1,"input_indices":[0,2],"status":"ok","book_... |
| export_json_csv_overwrite | pass | {"snapshot_source":"app_search","snapshot_partial":false,"json_rows":20,"json_column_count":19,"json_bytes":9356,"json_sha256":"629bf0d016131b83c2838d3e45d18f3ba94b067dbcf200e0ffa99e00a7df7d8c","default_overwrite_refused":true,"default_overwrite_error_category":"target_exists","sentinel_preserved":true,"sentinel_sha256":"f2393fb8b39baba219183a270a1ddd5d2f7f96d99d115e07dd46f1875c10c465","explicit_overwrite_succeeded":true,"explicit_overwrite_restored_original":true,"csv_rows":20,"csv_column_co... |
| download_job_short_book | pass | {"parameters":{"book_id_category":"provided_short_fixture","start_chapter":1,"end_chapter":2,"indent":true,"output_dir_category":"explicit_temporary_directory","overwrite":false},"submit_status":"queued","job_id_present":true,"statuses_observed":["queued","succeeded"],"terminal_status":"succeeded","poll_count":1,"progress":{"processed":2,"total":2},"result_field_set":["bytes","chapters","filename","missing","requested_range"],"error_code":null,"filename_present":true,"filename_sha256":"f8d33c... |
| final_ping | pass | {"result_empty_object":true} |
| clean_shutdown | pass | {"returncode":0,"stderr_empty":true,"stderr_line_count":0,"stdout_line_count":15,"non_json_stdout_line_count":0} |

## 制品哈希/字节数

- 正式 ZIP：124825 bytes，SHA-256 `919d91bf29523a883c2807aa80b8a736206de1f752c323213d7e15e3f5492cd2`。
- 导出 json_initial：9356 bytes，SHA-256 `629bf0d016131b83c2838d3e45d18f3ba94b067dbcf200e0ffa99e00a7df7d8c`。
- 导出 json_explicit_overwrite：9356 bytes，SHA-256 `629bf0d016131b83c2838d3e45d18f3ba94b067dbcf200e0ffa99e00a7df7d8c`。
- 导出 csv_initial：3646 bytes，SHA-256 `f0144107f1efa1d41ef4424ae4c3608ab060343522c8f0f7e7d305142bc8b8a8`。
- 下载 TXT：succeeded，6920 bytes，SHA-256 `36d7a66b1444dd9d40988ebbf19d01f7c21f4c79db41ab03f342483ab6b294a2`。

## 隐私与边界

- 未记录 search_id/passback/cursor/session_id/snapshot_id/job_id 的值。
- 未记录书评正文、小说正文、Cookie、device.json 或私人路径。
- 导出文件与下载 TXT 仅用于临时核验，哈希后随临时目录清理；本目录只保留脱敏摘要。
- 这是单次有限匿名联网样本，不代表 App UI 真值或永久可用性。
