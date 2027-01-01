#!/usr/bin/env python3
"""Offline regression tests for the 7.5.1.32 baseline additions.

Covers the new MCP tools (community_square, book_circle), the 6-tab/4-dim
category default with the 8-tab/9-dim legacy option, the new-page default
without category_type, and the retained legacy CLI/MCP entry points.
No network or real device registration is used.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import fanqie_api as F  # noqa: E402
import fanqie_cli as C  # noqa: E402
import fanqie_mcp as M  # noqa: E402


class FakeClient:
    def __init__(self):
        self.calls = []

    def app_category_front_new(self, tab=None, need_hot=False, legacy=False):
        self.calls.append(("app_category_front_new", tab, need_hot, legacy))
        if legacy:
            return {
                "config": "7.1.5_legacy", "legacy": True,
                "selected_tab": {"tab_id": 0, "tab_name": "女生"},
                "tabs": [{"tab_id": i} for i in range(8)],
                "tab_type_list": list(range(8)),
                "tab_name_list": ["男生", "女生", "经典", "知识", "有声", "短剧", "漫剧", "漫画"],
                "dimensions": [
                    {"name": name, "atoms": [{"name": name + "原子"}]}
                    for name in ("热门", "主题", "情节", "角色", "口碑", "口味", "状态", "篇幅", "时间")
                ],
            }
        return {
            "config": "7.5.1.32", "legacy": False,
            "selected_tab": {"tab_id": 0, "tab_name": "女生"},
            "tabs": [{"tab_id": i} for i in range(6)],
            "tab_type_list": [1, 0, 3, 2, 6, 5],
            "tab_name_list": ["男生", "女生", "听书", "出版", "短剧", "漫画"],
            "dimensions": [
                {"name": name, "atoms": [
                    {"name": name + "原子", "category_id": 7,
                     "selected_items": "7", "genre_type": 0, "gender": "female",
                     "selected_item_from_front_page": "7"}
                ]}
                for name in ("热门标签", "主题", "情节", "角色")
            ],
        }

    def category_books(self, category_id, **kwargs):
        self.calls.append(("category_books", category_id, kwargs))
        return {
            "mode": "new_715" if kwargs.get("category_new_page") else "legacy",
            "category": {"category_id": category_id, "name": "玄幻"},
            "books": [{"book_id": "1", "title": "测试书", "author": "作者",
                       "category": "玄幻", "status": "连载中", "score": 9.0}],
            "has_more": bool(kwargs.get("category_new_page")),
            "next_offset": 20 if kwargs.get("category_new_page") else None,
            "query": kwargs,
        }

    def community_square(self, tab=None, offset=0, limit=20):
        self.calls.append(("community_square", tab, offset, limit))
        return {
            "source": "app_community_square", "tab_type": tab or 40,
            "tab_title": "综合", "bookstore_id": "bookstore-1",
            "tabs": F.COMMUNITY_SQUARE_TABS,
            "posts": [{"post_id": "p1", "title": "帖子", "text": "正文",
                       "author": {"name": "用户"}, "digg_count": 1, "reply_count": 2}],
            "topics": [{"topic_id": "t1", "title": "话题", "comment_count": 3}],
            "book_groups": [{"booklist_id": "g1", "title": "书单",
                             "books": [{"book_id": "1", "title": "测试书"}]}],
            "modules": [{"cell_id": "m1", "cell_name": "模块"}],
            "has_more": True, "next_offset": 20, "query": {"tab_type": tab or 40},
        }

    def book_circle_square(self, tab_type=1):
        self.calls.append(("book_circle_square", tab_type))
        return {
            "source": "app_forum_square", "tab_type": int(tab_type),
            "tabs": F.BOOK_CIRCLE_SQUARE_TABS,
            "cells": [
                {"tab_type": "1", "categories": [{
                    "cell_id": 2, "name": "动漫衍生", "has_more": True,
                    "forums": [{"forum_id": "f1", "title": "书圈",
                                "relative_id": "b1", "join_count": 1}],
                }]},
                {"tab_type": "3", "categories": []},
            ],
        }

    def book_circle_square_cell(self, tab_type, cell_id, cell_name, offset=0, limit=20):
        self.calls.append(("book_circle_square_cell", tab_type, cell_id, cell_name, offset, limit))
        return {
            "source": "app_forum_square_cell", "tab_type": int(tab_type),
            "cell_id": int(cell_id), "cell_name": cell_name,
            "forums": [{"forum_id": "f1", "title": "书圈", "relative_id": "b1"}],
            "count": 1, "has_more": True, "next_offset": 20,
        }

    def book_circle_desc(self, book_id):
        self.calls.append(("book_circle_desc", book_id))
        return {
            "source": "app_forum_desc", "book_id": book_id, "has_forum": True,
            "forum": {"forum_id": "f1", "title": "书圈", "relative_id": book_id,
                      "join_count": 2, "post_count": 3, "topic_count": 0,
                      "total_count": 4},
            "book": {"book_id": book_id, "title": "测试书"},
            "posts": [{"post_id": "p1", "title": "入口帖子"}],
        }

    def book_circle_detail(self, forum_id):
        self.calls.append(("book_circle_detail", forum_id))
        return {
            "source": "app_forum_detail", "has_forum": True,
            "forum": {"forum_id": forum_id, "title": "书圈", "relative_id": "b1",
                      "join_count": 2, "post_count": 0, "topic_count": 0,
                      "total_count": 4},
            "book": {"book_id": "b1", "title": "测试书"},
            "author": {"name": "作者", "user_id": "2"},
            "other_forums": [{"forum_id": "f2", "title": "相关书圈"}],
        }

    def book_circle_feed(self, book_id=None, forum_id=None, tab="recommend",
                         sort="common", offset=0, limit=10):
        self.calls.append(("book_circle_feed", book_id, forum_id, tab, sort, offset, limit))
        return {
            "source": "app_book_circle_feed", "book_id": book_id,
            "forum_id": forum_id, "has_forum": True,
            "posts": [{"post_id": "p1", "title": "帖子", "text": "正文"}],
            "topics": [], "book_groups": [], "modules": [],
            "count": 1, "has_more": True, "next_offset": 10,
            "session_id": "s", "tab": tab, "sort": sort,
            "selected_items": ("recommend_hot" if tab == "recommend" and sort == "hot" else ""),
            "offset": offset, "limit": limit,
            "query": {"from": "forum_double_col", "tab_type": 54},
        }


class NewBaselineTests(unittest.TestCase):
    def setUp(self):
        self.fake = FakeClient()
        self.patcher = mock.patch.object(M, "get_client", return_value=self.fake)
        self.patcher.start()

    def tearDown(self):
        self.patcher.stop()

    def test_categories_default_6_tabs_4_dims_and_legacy_8_tabs_9_dims(self):
        out = M.tool_categories({})
        self.assertEqual(out["config"], "7.5.1.32")
        self.assertEqual(len(out["tab_name_list"]), 6)
        self.assertEqual(len(out["dimensions"]), 4)
        self.assertEqual(self.fake.calls[-1], ("app_category_front_new", None, False, False))

        legacy = M.tool_categories({"legacy": True})
        self.assertEqual(legacy["config"], "7.1.5_legacy")
        self.assertEqual(len(legacy["tab_name_list"]), 8)
        self.assertEqual(len(legacy["dimensions"]), 9)
        self.assertEqual(self.fake.calls[-1], ("app_category_front_new", None, False, True))

    def test_new_category_page_default_works_without_category_type(self):
        out = M.tool_app_category_books({
            "category": "7", "selected_items": "7",
            "selected_item_from_front_page": "7", "genre_type": 0,
        })
        self.assertEqual(out["mode"], "new_715")
        self.assertEqual(out["category"]["category_id"], 7)
        kind, category_id, kwargs = self.fake.calls[-1]
        self.assertEqual((kind, category_id), ("category_books", 7))
        self.assertTrue(kwargs["category_new_page"])
        self.assertIsNone(kwargs["category_type"])
        self.assertEqual(kwargs["genre_type"], 0)
        self.assertEqual(kwargs["gender"], "neutral")

        old = M.tool_app_category_books({"category": "7", "new_page": False})
        self.assertEqual(old["mode"], "legacy")
        self.assertFalse(self.fake.calls[-1][2].get("category_new_page", False))

    def test_square_four_tabs_keep_posts_topics_groups_modules(self):
        expected = {"综合": 40, "书荒": 41, "讨论": 42, "创作": 43}
        for name, tab_type in expected.items():
            out = M.tool_community_square({"tab": name})
            self.assertEqual(out["tab_type"], tab_type)
            self.assertEqual(len(out["posts"]), 1)
            self.assertEqual(len(out["topics"]), 1)
            self.assertEqual(len(out["book_groups"]), 1)
            self.assertEqual(len(out["modules"]), 1)
            self.assertTrue(out["pagination"]["has_more"])
            self.assertEqual(out["pagination"]["next_offset"], 20)
            self.assertEqual(self.fake.calls[-1], ("community_square", tab_type, 0, 20))

    def test_book_circle_square_and_square_cell(self):
        square = M.tool_book_circle({"action": "square", "tab": "全部圈子"})
        self.assertEqual(square["tab_type"], 1)
        self.assertEqual(len(square["cells"]), 1)
        self.assertEqual(square["cells"][0]["categories"][0]["name"], "动漫衍生")
        self.assertTrue(square["cells"][0]["categories"][0]["has_more"])
        self.assertEqual(self.fake.calls[-1], ("book_circle_square", 1))

        cell = M.tool_book_circle({
            "action": "square_cell", "tab_type": 1, "cell_id": 2,
            "cell_name": "动漫衍生", "offset": 20, "limit": 20,
        })
        self.assertEqual(cell["cell_name"], "动漫衍生")
        self.assertEqual(cell["forums"][0]["forum_id"], "f1")
        self.assertTrue(cell["pagination"]["has_more"])
        self.assertEqual(cell["pagination"]["next_offset"], 20)
        self.assertEqual(
            self.fake.calls[-1],
            ("book_circle_square_cell", 1, 2, "动漫衍生", 20, 20))

    def test_book_circle_desc_and_detail(self):
        desc = M.tool_book_circle({"action": "desc", "book_id": "b1"})
        self.assertTrue(desc["has_forum"])
        self.assertEqual(desc["forum"]["forum_id"], "f1")
        self.assertEqual(desc["book_id"], "b1")
        self.assertEqual(len(desc["posts"]), 1)

        detail = M.tool_book_circle({"action": "detail", "forum_id": "f1"})
        self.assertEqual(detail["forum"]["forum_id"], "f1")
        self.assertEqual(detail["book"]["title"], "测试书")
        self.assertEqual(detail["author"]["name"], "作者")
        self.assertEqual(detail["other_forums"][0]["forum_id"], "f2")

    def test_book_circle_feed_maps_tab_and_sort(self):
        out = M.tool_book_circle({
            "action": "feed", "book_id": "b1", "tab": "recommend",
            "sort": "hot", "offset": 0, "limit": 5,
        })
        self.assertEqual(out["posts"][0]["post_id"], "p1")
        self.assertTrue(out["pagination"]["has_more"])
        self.assertEqual(out["pagination"]["next_offset"], 10)
        self.assertEqual(
            self.fake.calls[-1],
            ("book_circle_feed", "b1", None, "recommend", "hot", 0, 5))

    def test_legacy_tools_ranks_and_web_tabs_are_retained(self):
        self.assertEqual(len(F.APP_RANKS) + len(F.APP_GIFT_RANKS), 65)
        self.assertEqual(len(F.COMMUNITY_SQUARE_TABS), 4)
        self.assertEqual(len(F.BOOK_CIRCLE_TABS), 3)
        for name in ("app_rank", "web_rank", "book_topics", "complete_rank",
                     "community_square", "book_circle"):
            self.assertIn(name, M.TOOL_HANDLERS)
        by_name = {tool["name"]: tool for tool in M.TOOLS}
        self.assertIn("legacy", by_name["categories"]["inputSchema"]["properties"])
        self.assertEqual(
            by_name["categories"]["inputSchema"]["properties"]["source"]["default"],
            "app_new")
        self.assertIn("app_category_books", by_name)

    def test_cli_defaults_and_new_commands(self):
        parser = C.build_parser()
        cats = parser.parse_args(["categories"])
        self.assertEqual(cats.source, "app")
        self.assertEqual(cats.app_mode, "new")
        self.assertFalse(cats.legacy)

        legacy = parser.parse_args(["categories", "--legacy", "--tab", "女生"])
        self.assertTrue(legacy.legacy)

        old_cats = parser.parse_args(["categories", "--app-mode", "legacy"])
        self.assertEqual(old_cats.app_mode, "legacy")

        rank = parser.parse_args(["rank"])
        self.assertEqual(rank.source, "complete")
        self.assertIsNone(rank.rank)

        old_rank = parser.parse_args(["rank", "--source", "app", "--rank", "app_recommend"])
        self.assertEqual(old_rank.source, "app")

        books = parser.parse_args(["category-books", "--category", "7"])
        self.assertFalse(books.legacy_page)

        square = parser.parse_args(["square", "--tab", "创作"])
        self.assertIs(square.func, C.cmd_square)

        forum = parser.parse_args([
            "forum", "feed", "--book-id", "1", "--tab", "recommend", "--sort", "hot",
        ])
        self.assertIs(forum.func, C.cmd_forum)


if __name__ == "__main__":
    unittest.main()
