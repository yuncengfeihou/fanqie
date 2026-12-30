#!/usr/bin/env python3
"""离线单元测试（不联网）。运行：python tests/test_offline.py"""
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import fanqie_api as F  # noqa: E402
import fanqie_cli as CLI  # noqa: E402
import bookshelf_store as BS  # noqa: E402
import web_server as WEB  # noqa: E402


class OfflineTests(unittest.TestCase):
    def test_catalog_counts(self):
        self.assertEqual(len(F.APP_RANKS), 61)
        self.assertEqual(len(F.APP_GIFT_RANKS), 4)
        self.assertEqual(len(F.FanqieClient.app_rank_catalog()), 65)
        self.assertEqual(
            F.FanqieClient.resolve_app_rank("audio_male_recommend")["algo"], 105)
        self.assertEqual(
            F.FanqieClient.resolve_app_rank("classic_classics")["algo"], 181)
        self.assertEqual(
            F.FanqieClient.resolve_app_rank("category_new_108")["algo"], 108)
        self.assertEqual(
            F.FanqieClient.resolve_app_rank("category_new_108")["default_category_id"], 37)
        self.assertEqual(F.APP_RANK_GROUPS["audio_male"]["genre_type"], 1)
        self.assertEqual(F.APP_RANK_GROUPS["audio_female"]["gender_list_type"], 0)
        self.assertEqual(F.APP_RANK_GROUPS["pub"]["gender_list_type"], 1)

    def test_rank_resolution(self):
        self.assertEqual(
            F.FanqieClient.resolve_app_rank("app_peak")["algo"], 200)
        self.assertEqual(
            F.FanqieClient.resolve_app_rank("推荐榜", group="pub")["key"],
            "pub_recommend")
        self.assertEqual(
            F.FanqieClient.resolve_app_rank("推荐榜", group="male")["key"],
            "app_recommend")
        self.assertEqual(
            F.FanqieClient.resolve_app_rank("推荐榜", group="female")["key"],
            "female_recommend")
        self.assertEqual(F.APP_RANK_GROUPS["female"]["gender_list_type"], 0)
        self.assertEqual(F.APP_RANK_GROUPS["female"]["cell_id"],
                         F.APP_RANK_GROUPS["male"]["cell_id"])
        with self.assertRaises(F.FanqieError):
            F.FanqieClient.resolve_app_rank("不存在")
        with self.assertRaises(F.FanqieError):
            F.FanqieClient.resolve_app_rank("推荐榜")

    def test_pua_decode(self):
        self.assertEqual(F.decode_pua(chr(58344), "web"), "体")
        self.assertEqual(F.decode_pua(chr(58344), "rank"), "D")
        self.assertEqual(F.pua_count(chr(58344) + "abc"), 1)
        self.assertEqual(F.decode_pua("abc", "web"), "abc")
        self.assertEqual(len(F._pua_tables()["web"]), 356)
        self.assertEqual(len(F._pua_tables()["rank"]), 361)

    def test_gender_values(self):
        self.assertEqual(F.parse_gender("male"), 1)
        self.assertEqual(F.parse_gender("female"), 0)
        self.assertEqual(F.parse_gender("neutral"), 2)
        with self.assertRaises(ValueError):
            F.parse_gender("neutral", allow_neutral=False)
        with self.assertRaises(ValueError):
            F.parse_gender("x")

    def test_normalize_book(self):
        raw = {
            "book_id": "1234567890",
            "book_name": "测试书",
            "author": "作者",
            "category": "玄幻",
            "abstract": "简介",
            "creation_status": "0",
            "word_number": "12345",
            "read_count": "6789",
            "read_cnt_text": "6.7万人在读",
            "score": "9.1",
            "thumb_url": "https://p3-reading-sign.fqnovelpic.com/novel-pic-r/abc~tplv-x:1:0.heic?x=1",
        }
        book = F.normalize_book(raw, rank=3, decoder=lambda s: s)
        self.assertEqual(book["book_id"], "1234567890")
        self.assertEqual(book["title"], "测试书")
        self.assertEqual(book["status"], "已完结")
        self.assertEqual(book["word_count"], 12345)
        self.assertEqual(book["read_count_text"], "6.7万人在读")
        self.assertEqual(book["rank"], 3)
        self.assertEqual(
            book["cover"],
            "https://p6-novel.byteimg.com/novel-pic-r/abc~tplv-shrink:320:0.image")
        self.assertTrue(F.normalize_cover("https://x/novel-static/id~tplv-a.image")
                        .startswith("https://p6-novel.byteimg.com/novel-static/"))

    def test_safe_filename(self):
        self.assertEqual(F.safe_filename('a/b:c*?"<>|'), "a_b_c______")
        self.assertEqual(F.safe_filename("CON"), "_CON")
        self.assertEqual(F.safe_filename(" . "), "book")

    def test_parse_book_ids(self):
        cases = {
            "7297316760233970688": "7297316760233970688",
            "https://fanqienovel.com/page/7297316760233970688": "7297316760233970688",
            "https://fanqienovel.com/reader/7601234567890123456": "7601234567890123456",
            "bookId=7601234567890123456": "7601234567890123456",
        }
        for text, expected in cases.items():
            self.assertEqual(CLI.parse_book_id(text), expected)
        self.assertIsNone(CLI.parse_book_id("not-a-number"))

    def test_collect_ids_dedupes(self):
        payload = {
            "books": [
                {"book_id": "1111111", "title": "a"},
                {"book_id": "1111111", "title": "a"},
                {"book_id": "2222222", "title": "b"},
            ],
            "modules": [{"books": [{"bookId": "3333333", "bookName": "c"}]}],
        }
        got = CLI._collect_ids_from_payload(payload)
        self.assertEqual(got, ["1111111", "2222222", "3333333"])

    def test_timestamp_and_book_time_fields(self):
        self.assertIsNone(F.parse_timestamp("0"))
        self.assertIsNone(F.parse_timestamp(""))
        self.assertEqual(F.parse_timestamp("2023-11-04T03:15:58+08:00"), 1699038958)
        self.assertEqual(F.parse_timestamp("1757960708000"), 1757960708)  # 毫秒兼容
        times = F.book_time_fields({
            "create_time": "2023-11-04T03:15:58+08:00",
            "last_publish_time": "1757960708",
            "last_chapter_update_time": "1757960699",
            "first_online_time": '{"1967":1699040451,"35":1699040400}',
            "creation_latest_finish_time": "1736562503",
        })
        self.assertEqual(times["created_at"], "2023-11-04T03:15:58+08:00")
        self.assertEqual(times["updated_at"], "2025-09-16T02:25:08+08:00")
        self.assertEqual(times["updated_at_source"], "last_publish_time")
        self.assertEqual(times["last_chapter_update_at"], "2025-09-16T02:24:59+08:00")
        self.assertEqual(times["first_online_at"], "2023-11-04T03:40:00+08:00")
        self.assertEqual(times["finished_at"], "2025-01-11T10:28:23+08:00")
        # last_publish_time 缺失/为 0 时明确回退末章更新时间并标记来源
        fallback = F.book_time_fields({
            "last_publish_time": "0", "last_chapter_update_time": "1757960699",
        })
        self.assertEqual(fallback["updated_at_source"], "last_chapter_update_time")
        self.assertEqual(fallback["updated_at_ts"], 1757960699)
        empty = F.book_time_fields({"create_time": "", "last_publish_time": "0"})
        self.assertEqual(empty["created_at"], "")
        self.assertIsNone(empty["created_at_ts"])
        self.assertEqual(empty["updated_at_source"], "")

    def test_normalize_comment(self):
        raw = {
            "data_type": 4,
            "comment": {
                "comment_id": "7357159338589651737",
                "common": {
                    "comment_type": 0,
                    "content": {"text": "书评正文", "image_data_list": {}},
                    "content_type": 0,
                    "create_timestamp": 1712975429,
                    "group_id": "7297316760233970688",
                    "service_id": 2,
                    "status": 1,
                    "user_info": {"base_info": {
                        "user_id": "2845171685272156",
                        "user_name": "读者甲",
                        "user_avatar": "https://p3-novel.byteimg.com/a.png",
                        "description": "简介",
                    }},
                },
                "expand": {
                    "score": "10", "score_suffix_text": "阅读80小时后点评",
                    "reply_show_count": 1, "book_info": {"book_name": "测试书"},
                },
                "stat": {
                    "digg_count": 326, "forwarded_count": 0, "read_duration": 250096,
                    "read_book_count": 0, "reply_count": 15, "show_pv": 158271,
                },
                "user_action": {
                    "is_author_stick": False, "user_digg": False, "user_disagree": False,
                },
            },
        }
        c = F.normalize_comment(raw)
        self.assertEqual(c["comment_id"], "7357159338589651737")
        self.assertEqual(c["text"], "书评正文")
        self.assertEqual(c["user_name"], "读者甲")
        self.assertEqual(c["score"], "10")
        self.assertEqual(c["score_value"], 10)
        self.assertEqual(c["score_suffix_text"], "阅读80小时后点评")
        self.assertEqual(c["created_at"], "2024-04-13T10:30:29+08:00")
        self.assertEqual(c["digg_count"], 326)
        self.assertEqual(c["reply_count"], 15)
        self.assertEqual(c["read_duration_ms"], 250096)
        self.assertIsNone(F.normalize_comment({"comment": {}}))
        self.assertIsNone(F.normalize_comment(None))
        partial = F.normalize_comment({"comment": {"comment_id": "1", "common": {"content": {"text": "x"}}}})
        self.assertEqual(partial["text"], "x")
        self.assertIsNone(partial["digg_count"])
        self.assertEqual(partial["score"], "")

    def test_comment_sort_validation(self):
        client = F.FanqieClient(cache_path="unused.json")
        with self.assertRaises(F.FanqieError):
            client.book_comments("123", sort="time_asc")
        with self.assertRaises(F.FanqieError):
            client.book_comments("123", count=0)
        with self.assertRaises(F.FanqieError):
            client.book_comments("abc")
        # 常量来自新 APK 枚举（防止后来误改）
        self.assertEqual(F.BOOK_COMMENT_SOURCE, 1)
        self.assertEqual(F.BOOK_COMMENT_CHANNEL, 6)
        self.assertEqual(F.BOOK_COMMENT_GROUP_TYPE, 1)
        self.assertEqual(F.BOOK_COMMENT_TYPE, 2)
        self.assertEqual(F.BOOK_COMMENT_SORTS, {"smart": 1, "latest": 3})
        # 新 APK 的主机：阅读数据走 sinfonlinea，下载链仍保留已验证的 c 主机
        self.assertEqual(F.APP_HOST, "api5-normal-sinfonlinea.fqnovel.com")
        self.assertEqual(F.OA.HOST, "api5-normal-sinfonlinec.fqnovel.com")

    def test_shelf_snapshot_and_offline_lifecycle(self):
        with tempfile.TemporaryDirectory(prefix="shelf_unit_") as tmp:
            root = Path(tmp)
            store = BS.BookshelfStore(root / "bookshelf")
            book = {"book_id": "7350599113370520638", "title": "最后一篇日记",
                    "author": "测试作者", "score": "9.1", "word_count_text": "1.4万字",
                    "category": "短篇", "status": "已完结", "abstract": "本地快照测试",
                    "created_at": "2024-01-01T00:00:00+08:00",
                    "updated_at": "2024-02-01T00:00:00+08:00",
                    "raw": {"title": "最后一篇日记", "chapters": []}}
            entry = store.snapshot_book(book, raw=book["raw"], source="unit_test")
            self.assertEqual(entry["book_id"], book["book_id"])
            self.assertEqual(entry["title"], book["title"])
            self.assertTrue(entry["has_snapshot"])
            self.assertEqual(entry["offline"]["status"], "none")
            self.assertTrue((root / "bookshelf" / "snapshots" /
                             (book["book_id"] + ".json")).is_file())
            # A second instance reads the persisted JSON from disk.
            again = BS.BookshelfStore(root / "bookshelf")
            detail = again.get_detail(book["book_id"])
            self.assertEqual(detail["source"], "local_bookshelf_snapshot")
            self.assertEqual(detail["book"]["raw"]["title"], "最后一篇日记")
            self.assertEqual(detail["book"]["updated_at"], "2024-02-01T00:00:00+08:00")
            self.assertEqual(len(again.list_books("日记")), 1)
            self.assertEqual(len(again.list_books("不存在")), 0)
            # Offline result callback writes status and path, hidden from public JSON.
            txt = root / "downloads" / "last_diary.txt"
            txt.parent.mkdir(parents=True)
            txt.write_text("书名：最后一篇日记\n第1章 开始\n", encoding="utf-8")
            again.mark_offline_done(book["book_id"], txt, {"chapters": 1, "chars": 12})
            public = again.get_entry(book["book_id"])
            self.assertEqual(public["offline"]["status"], "ready")
            self.assertNotIn("_path", public["offline"])
            found, raw_entry = again.offline_path(book["book_id"], (root / "downloads",))
            self.assertEqual(found, txt.resolve())
            self.assertIsNotNone(raw_entry)
            # Paths outside allowed roots are rejected.
            self.assertEqual(again.offline_path(book["book_id"], (root / "other",))[0], None)
            # A missing file degrades to stale on next snapshot, never crashes.
            txt.unlink()
            stale = again.snapshot_book(book, raw=book["raw"], source="unit_refresh")
            self.assertEqual(stale["offline"]["status"], "stale")
            self.assertEqual(stale["added_at"], entry["added_at"])
            # Remove clears index + snapshot but keeps a downloaded TXT if present.
            txt.write_text("keep me", encoding="utf-8")
            again.mark_offline_done(book["book_id"], txt, {"chapters": 1})
            removed = again.remove(book["book_id"])
            self.assertEqual(removed["book_id"], book["book_id"])
            self.assertIsNone(again.get_entry(book["book_id"]))
            self.assertFalse((root / "bookshelf" / "snapshots" /
                              (book["book_id"] + ".json")).exists())
            self.assertTrue(txt.is_file())

    def test_shelf_metadata_fallback_and_validation(self):
        with tempfile.TemporaryDirectory(prefix="shelf_fallback_") as tmp:
            store = BS.BookshelfStore(Path(tmp) / "bookshelf")
            book = {"book_id": "1234567", "title": "页面元数据", "author": "作者",
                    "cover": "https://example.test/a.jpg", "raw": {"ignored": True}}
            entry = store.add_metadata_fallback(book)
            self.assertEqual(entry["source"], "client_metadata")
            self.assertEqual(entry["title"], "页面元数据")
            detail = store.get_detail("1234567")
            self.assertEqual(detail["source"], "local_bookshelf_snapshot")
            self.assertNotIn("raw", detail["book"])
            # Existing snapshot is not downgraded by a metadata-only fallback.
            store.snapshot_book({"book_id": "1234567", "title": "更新标题", "author": "作者"},
                                raw={"ok": True})
            kept = store.add_metadata_fallback({"book_id": "1234567", "title": "旧元数据"})
            self.assertEqual(kept["title"], "更新标题")
            with self.assertRaises(ValueError):
                store.snapshot_book({"book_id": "abc", "title": "bad"})
            with self.assertRaises(ValueError):
                store.add_metadata_fallback({"book_id": "1234567"})
            empty = BS.BookshelfStore(Path(tmp) / "other" / "bookshelf")
            self.assertIsNone(empty.get_detail("9999999"))
            self.assertIsNone(empty.get_entry("9999999"))
            self.assertEqual(empty.remove("7654321"), None)

    def test_discovery_cache_and_refresh(self):
        d = WEB.Discovery.__new__(WEB.Discovery)
        import threading
        d._lock = threading.Lock()
        d._cache = {}
        d._hits = 0
        def loader():
            d._hits += 1
            return {"n": d._hits}
        first = d.cached(("k",), 60, loader)
        second = d.cached(("k",), 60, loader)
        self.assertEqual(first, {"n": 1})
        self.assertEqual(second, {"n": 1})
        self.assertEqual(d._hits, 1)
        self.assertEqual(d.cached(("k",), 60, loader, refresh=True), {"n": 2})
        self.assertEqual(d.cached(("k",), 60, loader), {"n": 2})
        expired = d.cached(("old",), 0, loader)
        self.assertEqual(expired, {"n": 3})
        self.assertEqual(d.cache_stats()["hits"], 2)
        self.assertEqual(d.cache_stats()["refresh"], 1)

        # Concurrent misses on the same key share one upstream call (single-flight).
        d2 = WEB.Discovery.__new__(WEB.Discovery)
        d2._lock = threading.Lock()
        d2._cache = {}
        started = threading.Event()
        release = threading.Event()
        calls = []

        def slow_loader():
            calls.append(1)
            started.set()
            release.wait(5)
            return {"ok": True, "n": len(calls)}

        results = []
        threads = [threading.Thread(
            target=lambda: results.append(d2.cached(("same",), 60, slow_loader)))
            for _ in range(4)]
        for t in threads:
            t.start()
        self.assertTrue(started.wait(3), "loader did not start")
        time.sleep(0.15)
        release.set()
        for t in threads:
            t.join(5)
        self.assertEqual(len(calls), 1, "duplicate upstream loads for same key")
        self.assertEqual(len(results), 4)
        self.assertTrue(all(r == {"ok": True, "n": 1} for r in results))
        stats = d2.cache_stats()
        self.assertEqual(stats["misses"], 1)
        self.assertEqual(stats["waiters"], 3)
        self.assertEqual(stats["inflight"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
