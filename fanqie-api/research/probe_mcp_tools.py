#!/usr/bin/env python3
"""对 fanqie_mcp.py 的全部工具做一次联网功能探测（直接走 MCP stdio）。"""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from test_mcp import McpProcess  # noqa: E402


def summarize(value):
    if isinstance(value, dict):
        return {k: (len(v) if isinstance(v, (list, dict)) else v) for k, v in value.items()
                if k in ("source", "count", "total", "total_count", "page_index", "has_more",
                         "next_offset", "search_id", "mode", "selected_tab", "label_filter",
                         "rank_type", "book_id", "chapters", "chars", "bytes", "path",
                         "tabs", "dimensions", "pagination", "recommendations", "title",
                         "score_count", "score_text", "comment_count", "stats_available",
                         "sort", "next_cursor", "comments", "has_more")}
    return value


m = McpProcess()
try:
    print(m.request("initialize", {"protocolVersion": "2025-06-18"})["result"]["protocolVersion"])
    calls = [
        ("catalog", {}),
        ("web_rank", {"category": 1140, "gender": "male", "rank_type": "reading", "limit": 2}),
        ("categories", {"source": "web", "gender": "male", "label": "主分类"}),
        ("categories", {"source": "app_new", "tab": "女生"}),
        ("categories", {"source": "app_new", "tab": 0, "dimension": "热门"}),
        ("app_category_books", {"category": 1140, "gender": "male", "limit": 2}),
        ("app_category_books", {"category": 326956014, "new_page": True, "category_type": 8,
                                "selected_items": "326956014", "selected_item_from_front_page": "326956014",
                                "limit": 2}),
        ("web_category_books", {"category": "东方仙侠", "gender": "male", "limit": 2}),
        ("recommend", {"source": "home"}),
        ("recommend", {"source": "tab", "tab_type": "小说"}),
        ("recommend", {"source": "plan"}),
        ("recommend", {"source": "book", "book_id": "7297316760233970688", "limit": 3}),
        ("search", {"query": "斗破", "mode": "suggest"}),
        ("book_detail", {"book_id": "7297316760233970688", "include_recommendations": True, "rec_limit": 2}),
        ("book_comments", {"book_id": "7297316760233970688", "count": 3, "sort": "smart"}),
        ("book_comments", {"book_id": "7297316760233970688", "count": 2, "sort": "latest"}),
        ("local_bookshelf", {"action": "list"}),
    ]
    for name, args in calls:
        result, payload = m.call(name, args)
        if payload is None:
            print("ERR", name, args, "=>", result["content"][0]["text"])
        else:
            print("OK ", name, json.dumps(args, ensure_ascii=False), "=>", json.dumps(summarize(payload), ensure_ascii=False)[:600])
    # 分类旧模式与新版落地页返回分类对象检查
    result, payload = m.call("app_category_books", {"category": 1140, "gender": "male", "limit": 2})
    if payload:
        print(" app category legacy", payload.get("mode"), payload.get("query"), payload.get("category"))
    result, payload = m.call("app_category_books", {"category": 326956014, "new_page": True, "category_type": 8, "limit": 2})
    if payload:
        print(" app category new", payload.get("mode"), payload.get("query"), payload.get("category"))
    # 部分下载（只下 1 章，完成后清理临时目录）
    with tempfile.TemporaryDirectory(prefix="fanqie_mcp_dl_") as td:
        result, payload = m.call("download_book", {"book_id": "7297316760233970688",
                                                   "start_chapter": 1, "end_chapter": 1,
                                                   "output_dir": td, "preview_chars": 80})
        if payload is None:
            print("ERR download", result["content"][0]["text"])
        else:
            print("OK  download_book", json.dumps(summarize(payload), ensure_ascii=False))
            print("    file exists", Path(payload["path"]).exists(), "preview", (payload.get("preview") or "")[:80].replace("\n", "\\n"))
finally:
    m.close()
