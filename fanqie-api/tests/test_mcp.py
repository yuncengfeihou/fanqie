#!/usr/bin/env python3
"""fanqie_mcp.py 的 stdio 协议自检（含两次联网调用）。"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class McpProcess:
    def __init__(self, env=None):
        self.proc = subprocess.Popen(
            [sys.executable, "-X", "utf8", str(ROOT / "fanqie_mcp.py")],
            cwd=str(ROOT), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True, encoding="utf-8", bufsize=1,
            env=env,
        )
        self._id = 0

    def close(self):
        try:
            if self.proc.stdin and not self.proc.stdin.closed:
                self.proc.stdin.close()
            if self.proc.poll() is None:
                try:
                    self.proc.wait(timeout=5)
                except Exception:
                    self.proc.kill()
                    self.proc.wait(timeout=5)
        finally:
            for stream in (self.proc.stdout, self.proc.stderr):
                try:
                    if stream and not stream.closed:
                        stream.close()
                except Exception:
                    pass

    def send(self, obj):
        self.proc.stdin.write(json.dumps(obj, ensure_ascii=False) + "\n")
        self.proc.stdin.flush()

    def request(self, method, params=None):
        self._id += 1
        rid = self._id
        msg = {"jsonrpc": "2.0", "id": rid, "method": method}
        if params is not None:
            msg["params"] = params
        self.send(msg)
        line = self.proc.stdout.readline()
        if not line:
            err = self.proc.stderr.read()
            raise AssertionError("MCP 服务无响应（method=%s）：%s" % (method, err))
        resp = json.loads(line)
        if resp.get("id") != rid:
            raise AssertionError("响应 id 不匹配：%s (want %s)" % (resp, rid))
        return resp

    def call(self, name, arguments=None):
        resp = self.request("tools/call", {"name": name, "arguments": arguments or {}})
        result = resp.get("result")
        if result is None:
            raise AssertionError("tools/call 失败：%s" % resp)
        text = result["content"][0]["text"]
        if result.get("isError"):
            return result, None
        return result, json.loads(text)


class McpTests(unittest.TestCase):
    def setUp(self):
        self.mcp = McpProcess()

    def tearDown(self):
        self.mcp.close()

    def test_initialize_list_and_catalog(self):
        resp = self.mcp.request("initialize", {
            "protocolVersion": "2025-11-25",
            "capabilities": {},
            "clientInfo": {"name": "smoke-test", "version": "0.1"},
        })
        result = resp["result"]
        self.assertEqual(result["protocolVersion"], "2025-11-25")
        self.assertIn("tools", result["capabilities"])
        self.assertIn("instructions", result)
        self.mcp.send({"jsonrpc": "2.0", "method": "notifications/initialized"})

        resp = self.mcp.request("tools/list", {})
        tools = resp["result"]["tools"]
        names = [tool["name"] for tool in tools]
        self.assertEqual(names, [
            "catalog", "app_rank", "web_rank", "categories",
            "app_category_books", "web_category_books", "recommend",
            "search", "book_detail", "batch_book_detail", "book_comments",
            "export_books", "local_bookshelf", "download_book", "download_job",
            "complete_rank", "author_works", "book_topics",
            "community_square", "book_circle",
        ])
        for tool in tools:
            self.assertEqual(tool["inputSchema"]["type"], "object")
            self.assertTrue(tool["description"])
            self.assertIn("readOnlyHint", tool["annotations"])

        result, catalog = self.mcp.call("catalog")
        self.assertFalse(result["isError"])
        self.assertEqual(catalog["counts"]["app_ranks"], 65)
        self.assertEqual(catalog["counts"]["groups"], 10)
        keys = {row["key"] for row in catalog["app_ranks"]}
        self.assertIn("app_recommend", keys)
        self.assertIn("classic_classics", keys)
        self.assertIn("category_new_108", keys)
        self.assertEqual(catalog["app_new_tabs"]["女生"], 0)
        self.assertEqual(catalog["search_tabs"]["书籍"], 3)
        self.assertEqual({x["value"] for x in catalog["book_comment_sorts"]}, {"smart", "latest"})
        self.assertTrue(any("book_comments" in hint for hint in catalog["hints"]))
        self.assertTrue(any("local_bookshelf" in hint for hint in catalog["hints"]))

    def test_modern_probe_falls_back(self):
        # 新版 SDK 先发 server/discover；本服务返回方法不存在，SDK 应回退旧协议。
        resp = self.mcp.request("server/discover", {"_meta": {}})
        self.assertEqual(resp["error"]["code"], -32601)
        resp = self.mcp.request("initialize", {"protocolVersion": "2024-11-05"})
        self.assertEqual(resp["result"]["protocolVersion"], "2024-11-05")

    def test_invalid_requests_keep_server_alive(self):
        resp = self.mcp.request("unknown/method", {})
        self.assertEqual(resp["error"]["code"], -32601)
        resp = self.mcp.request("tools/call", {"name": "nope", "arguments": {}})
        self.assertEqual(resp["error"]["code"], -32602)
        result, payload = self.mcp.call("app_rank", {"rank": "app_recommend", "limit": 0})
        self.assertTrue(result["isError"])
        self.assertIn("limit", result["content"][0]["text"])
        result, payload = self.mcp.call("app_rank", {"rank": "no_such_rank"})
        self.assertTrue(result["isError"])
        result, payload = self.mcp.call("book_comments", {"book_id": "7297316760233970688", "sort": "time_asc"})
        self.assertTrue(result["isError"])
        self.assertIn("sort", result["content"][0]["text"])
        result, payload = self.mcp.call("book_comments", {"book_id": "123"})
        self.assertTrue(result["isError"])
        self.assertIn("book_id", result["content"][0]["text"])
        resp = self.mcp.request("ping")
        self.assertEqual(resp["result"], {})

    def test_live_book_comments_and_detail(self):
        self.mcp.request("initialize", {"protocolVersion": "2025-06-18"})
        book_id = "7297316760233970688"
        result, comments = self.mcp.call("book_comments", {
            "book_id": book_id, "count": 3, "sort": "smart",
        })
        self.assertFalse(result["isError"])
        self.assertEqual(comments["source"], "app_book_comments")
        self.assertEqual(len(comments["comments"]), 3)
        self.assertTrue(comments["stats_available"])
        self.assertIsInstance(comments["score_count"], int)
        self.assertGreater(comments["score_count"], 0)
        self.assertGreater(comments["comment_count"], 0)
        self.assertEqual(comments["comment_count"], comments["total"])
        self.assertTrue(comments["score_text"])
        self.assertTrue(comments["next_cursor"])
        first = comments["comments"][0]
        for key in ("comment_id", "text", "user_name", "score", "created_at",
                    "digg_count", "reply_count"):
            self.assertIn(key, first)
        self.assertTrue(first["text"] and first["user_name"] and first["created_at"])

        result2, comments2 = self.mcp.call("book_comments", {
            "book_id": book_id, "count": 3, "sort": "smart",
            "cursor": comments["next_cursor"],
        })
        self.assertFalse(result2["isError"])
        ids1 = {c["comment_id"] for c in comments["comments"]}
        ids2 = {c["comment_id"] for c in comments2["comments"]}
        self.assertGreaterEqual(len(ids2), 1)
        self.assertEqual(len(ids1 & ids2), 0)

        result3, latest = self.mcp.call("book_comments", {
            "book_id": book_id, "count": 2, "sort": "latest",
        })
        self.assertFalse(result3["isError"])
        self.assertFalse(latest["stats_available"])
        self.assertIsNone(latest["score_count"])
        self.assertIsNone(latest["comment_count"])
        times = [c["created_ts"] for c in latest["comments"]]
        self.assertEqual(times, sorted(times, reverse=True))

        result4, detail = self.mcp.call("book_detail", {"book_id": book_id, "detail": "brief"})
        self.assertFalse(result4["isError"])
        book = detail["book"]
        self.assertIn("score_count", book)
        self.assertIn("comment_count", book)
        self.assertIn("created_at", book)
        self.assertIn("updated_at", book)
        self.assertIn(book.get("updated_at_source"), ("last_publish_time", "last_chapter_update_time"))
        self.assertTrue(book.get("created_at") and book.get("updated_at"))
        result5, detail_no = self.mcp.call("book_detail", {
            "book_id": book_id, "detail": "brief", "include_comments": False,
        })
        self.assertFalse(result5["isError"])
        self.assertNotIn("score_count", detail_no["book"])
        self.assertIn("created_at", detail_no["book"])

    def test_local_bookshelf_tool_with_isolated_store(self):
        book_id = "7350599113370520638"  # 最后一篇日记 (8 chapters)
        with tempfile.TemporaryDirectory(prefix="fanqie_mcp_shelf_") as tmp:
            env = dict(os.environ)
            env["FANQIE_BOOKSHELF_DIR"] = tmp
            mcp = McpProcess(env=env)
            try:
                mcp.request("initialize", {"protocolVersion": "2025-06-18"})
                _, initial = mcp.call("local_bookshelf", {"action": "list"})
                self.assertEqual(initial.get("source"), "local_bookshelf")
                self.assertEqual(initial.get("count"), 0)
                _, added = mcp.call("local_bookshelf", {"action": "add", "book_id": book_id})
                entry = added.get("entry") or {}
                self.assertTrue(added.get("ok"))
                self.assertEqual(added.get("source"), "live_detail")
                self.assertEqual(entry.get("book_id"), book_id)
                self.assertTrue(entry.get("has_snapshot"))
                self.assertTrue((Path(tmp) / "shelf.json").is_file())
                self.assertTrue((Path(tmp) / "snapshots" / (book_id + ".json")).is_file())
                _, detail = mcp.call("local_bookshelf", {"action": "get", "book_id": book_id})
                self.assertEqual(detail.get("source"), "local_bookshelf_snapshot")
                self.assertEqual(detail.get("book", {}).get("title"), entry.get("title"))
                self.assertIsNotNone(detail.get("book", {}).get("raw"))
                _, found = mcp.call("local_bookshelf", {"action": "list", "query": "最后一篇"})
                self.assertEqual(found.get("count"), 1)
                _, removed = mcp.call("local_bookshelf", {"action": "remove", "book_id": book_id})
                self.assertTrue(removed.get("ok"))
                self.assertEqual(removed.get("removed", {}).get("book_id"), book_id)
                self.assertFalse((Path(tmp) / "snapshots" / (book_id + ".json")).exists())
                err, _ = mcp.call("local_bookshelf", {"action": "get", "book_id": book_id})
                self.assertTrue(err.get("isError"))
                err, _ = mcp.call("local_bookshelf", {"action": "remove", "book_id": "abc"})
                self.assertTrue(err.get("isError"))
                err, _ = mcp.call("local_bookshelf", {"action": "save_offline", "book_id": book_id})
                self.assertTrue(err.get("isError"))
            finally:
                mcp.close()

    def test_live_app_rank_and_search(self):
        self.mcp.request("initialize", {"protocolVersion": "2025-06-18"})
        result, payload = self.mcp.call("app_rank", {
            "rank": "app_recommend", "limit": 3, "pages": 1, "detail": "brief",
        })
        self.assertFalse(result["isError"])
        self.assertEqual(payload["source"], "app_rank")
        self.assertEqual(payload["count"], 3)
        self.assertEqual(len(payload["books"]), 3)
        self.assertIn("book_id", payload["books"][0])
        self.assertIn("pagination", payload)

        result, payload = self.mcp.call("search", {
            "query": "斗破", "mode": "books", "offset": 0, "detail": "brief",
        })
        self.assertFalse(result["isError"])
        self.assertEqual(payload["source"], "app_search")
        self.assertGreaterEqual(payload["count"], 1)
        self.assertTrue(payload["search_id"])
        first_ids = {b["book_id"] for b in payload["books"]}
        result2, payload2 = self.mcp.call("search", {
            "query": "斗破", "mode": "books", "offset": payload["next_offset"],
            "search_id": payload["search_id"], "passback": payload["passback"],
            "detail": "brief",
        })
        self.assertFalse(result2["isError"])
        second_ids = {b["book_id"] for b in payload2["books"]}
        self.assertEqual(len(first_ids & second_ids), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
