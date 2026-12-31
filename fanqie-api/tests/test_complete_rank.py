"""Offline tests for the App 7.4.9.32 complete-rank / author / topic / search-filter layer.

These tests never touch the network. They pin the new cell identity, payload
shapes (flat, nested peak, authors, topics), author user_id=2_<AuthorId>, and
the selected_items / search_source_id request contract.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import fanqie_api as F  # noqa: E402


class FakeClient(F.FanqieClient):
    """FanqieClient with `_app_get` replaced by a route table."""

    def __init__(self, responses):
        super().__init__(timeout=1, retries=1)
        self.responses = responses
        self.calls = []

    def _app_get(self, path, params=None, **kwargs):
        self.calls.append((path, dict(params or {})))
        handler = self.responses.get(path)
        if handler is None:
            raise AssertionError("unexpected path: %s" % path)
        return handler(params or {}) if callable(handler) else handler


def complete_payload(cell_data, *, selector=None, has_more=False, next_offset=0):
    return {"data": {
        "has_more": has_more, "next_offset": next_offset, "session_id": "sess-1",
        "cell_view": {
            "cell_name": "排行榜", "cell_operation_type_text": "完整榜单",
            "cell_alias": "完整榜单", "cell_data": cell_data,
            "cell_selector": {"outer_row": {"items": selector or []}},
        },
    }}


class CompleteRankCatalogTests(unittest.TestCase):
    def test_catalog_shape(self):
        rows = F.FanqieClient.app_complete_rank_catalog()
        self.assertEqual(len(rows), 18)
        self.assertEqual(sum(r["section"] == "novel" for r in rows), 11)
        self.assertEqual(sum(r["section"] == "pub" for r in rows), 7)
        keys = {r["key"] for r in rows}
        self.assertIn("complete_recommend", keys)
        self.assertIn("complete_author", keys)
        self.assertIn("complete_topic", keys)
        self.assertIn("complete_pub_hot", keys)
        kinds = {r["key"]: r["kind"] for r in rows}
        self.assertEqual(kinds["complete_author"], "authors")
        self.assertEqual(kinds["complete_topic"], "topics")
        self.assertEqual(kinds["complete_peak"], "books")

    def test_resolution(self):
        self.assertEqual(F.FanqieClient.resolve_complete_rank("complete_peak")["algo"], 200)
        self.assertEqual(F.FanqieClient.resolve_complete_rank("作者榜")["key"], "complete_author")
        self.assertEqual(F.FanqieClient.resolve_complete_rank("书荒")["key"], "complete_topic")
        self.assertEqual(F.FanqieClient.resolve_complete_rank("热门榜")["key"], "complete_pub_hot")
        with self.assertRaises(F.FanqieError):
            F.FanqieClient.resolve_complete_rank("app_recommend")
        with self.assertRaises(F.FanqieError):
            F.FanqieClient.resolve_complete_rank("推荐榜", section="pub")


class CompleteRankParsingTests(unittest.TestCase):
    def test_flat_books_and_selectors(self):
        selector = [
            {"show_name": "小说", "selector_item_id": "2", "is_selected": True},
            {"show_name": "出版", "selector_item_id": "3", "is_selected": False},
        ]
        payload = complete_payload([
            {"book_data": [{"book_id": "1001", "book_name": "甲", "author": "作者甲"}]},
            {"book_data": [{"book_id": "1002", "book_name": "乙", "author": "作者乙"}]},
        ], selector=selector, has_more=True, next_offset=30)
        client = FakeClient({"/reading/bookapi/bookmall/cell/change/v1/": payload})
        result = client.app_complete_rank_books("complete_recommend", limit=2)
        self.assertEqual(result["source"], "app_complete_rank")
        self.assertEqual(result["kind"], "books")
        self.assertEqual([b["book_id"] for b in result["books"]], ["1001", "1002"])
        self.assertEqual([b["rank"] for b in result["books"]], [1, 2])
        self.assertEqual(result["next_offset"], 30)
        self.assertTrue(result["has_more"])
        self.assertEqual(result["rank"]["cell_name"], "排行榜")
        self.assertEqual(result["rank"]["key"], "complete_recommend")
        self.assertEqual(result["selectors"][0]["name"], "小说")
        self.assertEqual(len(result["left_tabs"]), 11)
        path, params = client.calls[0]
        self.assertEqual(path, "/reading/bookapi/bookmall/cell/change/v1/")
        self.assertEqual(params["cell_id"], "7098235271900037133")
        self.assertEqual(params["web_page_key"], "common-rank-list-v1")
        self.assertEqual(params["algo_type"], 101)
        self.assertEqual(params["genre_tab"], 2)
        self.assertEqual(params["offset"], 0)
        self.assertEqual(params["client_req_type"], 1)
        self.assertEqual(params["main_algo_type"], "101,100,108,207,109,102,200,208,188,111,205")

    def test_identity_mismatch(self):
        payload = complete_payload([{"book_data": [{"book_id": "1", "book_name": "x"}]}])
        payload["data"]["cell_view"]["cell_name"] = "别的榜"
        client = FakeClient({"/reading/bookapi/bookmall/cell/change/v1/": payload})
        with self.assertRaises(F.IdentityMismatchError):
            client.app_complete_rank_books("complete_recommend")

    def test_nested_peak_default_month_and_subcell(self):
        payload = complete_payload([
            {"cell_name": "月榜", "cell_data": [{"book_data": [{"book_id": "2001", "book_name": "月书"}]}]},
            {"cell_name": "男生榜", "cell_data": []},
            {"cell_name": "女生榜", "cell_data": []},
        ])
        client = FakeClient({"/reading/bookapi/bookmall/cell/change/v1/": payload})
        result = client.app_complete_rank_books("complete_peak", limit=10)
        self.assertEqual(result["sub_cell"], "月榜")
        self.assertEqual([b["book_id"] for b in result["books"]], ["2001"])
        self.assertEqual([s["name"] for s in result["sub_cells"]], ["月榜", "男生榜", "女生榜"])
        # 一次响应只填充被选中的子榜；未观测的子榜 count 为 None，不能误报 0 本。
        self.assertEqual([s["count"] for s in result["sub_cells"]], [1, None, None])
        male = client.app_complete_rank_books("complete_peak", sub_cell="男生榜")
        self.assertEqual(male["books"], [])
        self.assertEqual(male["sub_cell"], "男生榜")
        self.assertEqual([s["name"] for s in male["sub_cells"] if s["selected"]], ["男生榜"])
        self.assertEqual(client.calls[-1][1].get("specific_sub_tab_type"), 5)
        self.assertEqual(client.calls[-1][1].get("client_req_type"), 4)
        female = client.app_complete_rank_books("complete_peak", sub_cell="女生榜")
        self.assertEqual(female["sub_cell"], "女生榜")
        self.assertEqual(client.calls[-1][1].get("specific_sub_tab_type"), 4)
        self.assertEqual(client.calls[-1][1].get("client_req_type"), 4)
        with self.assertRaises(F.FanqieError):
            client.app_complete_rank_books("complete_peak", sub_cell="不存在")

    def test_author_rank_not_books(self):
        payload = complete_payload([
            {"book_data": [{
                "book_name": "代表作", "recommend_tags": ["殿堂作家"],
                "original_author_infos": [{"AuthorId": 9001, "AuthorIdStr": "9001", "AuthorName": "作者甲"}],
            }]},
        ])
        client = FakeClient({"/reading/bookapi/bookmall/cell/change/v1/": payload})
        result = client.app_complete_rank_books("complete_author", limit=5)
        self.assertEqual(result["kind"], "authors")
        self.assertEqual(result["books"], [])
        self.assertEqual(len(result["authors"]), 1)  # full list, not truncated by default limit
        a = result["authors"][0]
        self.assertEqual(a["author_id"], "9001")
        self.assertEqual(a["author_name"], "作者甲")
        self.assertEqual(a["representative_book"], "代表作")
        self.assertEqual(a["tags"], ["殿堂作家"])
        self.assertEqual(a["rank"], 1)

    def test_topic_rank_not_books(self):
        payload = complete_payload([{"topic_data": [{
            "recommend_group_id": "7001",
            "topic_desc": {"topic_id": "7001", "topic_title": "话题甲", "comment_count": 12,
                           "with_book_count": 3, "visit_count": 99, "topic_type": 9},
        }]}])
        client = FakeClient({"/reading/bookapi/bookmall/cell/change/v1/": payload})
        result = client.app_complete_rank_books("complete_topic")
        self.assertEqual(result["kind"], "topics")
        self.assertEqual(result["books"], [])
        self.assertEqual(result["topics"][0]["topic_id"], "7001")
        self.assertEqual(result["topics"][0]["title"], "话题甲")
        self.assertEqual(result["topics"][0]["comment_count"], 12)


class AuthorAndTopicTests(unittest.TestCase):
    def test_author_works_requires_2_prefix(self):
        payload = {"data": {"total": 2, "has_more": False,
                            "data": [{"book_id": "3001", "book_name": "书甲"}]}}
        client = FakeClient({"/reading/user/author_book/get/v:version/": payload})
        result = client.author_works("9001", offset=0, count=10)
        path, params = client.calls[0]
        self.assertEqual(params["user_id"], "2_9001")
        self.assertEqual(result["total"], 2)
        self.assertEqual(result["books"][0]["book_id"], "3001")
        client.author_works("2_9001")
        self.assertEqual(client.calls[-1][1]["user_id"], "2_9001")

    def test_topic_posts_shape_and_params(self):
        payload = {"data": {
            "comment_cnt": 7, "has_more": True, "next_offset": 2, "session_id": "s2",
            "comment": [
                {"comment_id": "c1", "group_id": "7001", "text": "帖子正文",
                 "user_info": {"user_id": "u1", "user_name": "书友", "user_avatar": ""},
                 "create_timestamp": 1760000000, "digg_count": 3, "reply_count": 1,
                 "book_info_list": [{"book_id": "3001", "book_name": "书甲"}]},
                {"comment_id": "c1", "text": "重复"},
            ],
        }}
        client = FakeClient({"/reading/ugc/novel_comment/topic/v:version/": payload})
        result = client.book_topic_posts("7001", offset=0, count=2, sort="smart_hot")
        self.assertEqual(result["comment_count"], 7)
        self.assertEqual(len(result["posts"]), 1)
        self.assertEqual(result["posts"][0]["text"], "帖子正文")
        self.assertEqual(result["posts"][0]["related_books"][0]["title"], "书甲")
        path, params = client.calls[0]
        self.assertEqual(params["topic_id"], "7001")
        self.assertEqual(params["sort"], "smart_hot")
        self.assertEqual(params["has_book"], "false")


class SearchContractTests(unittest.TestCase):
    def test_selected_items_and_selector_rows(self):
        payload = {
            "search_tabs": [{
                "tab_type": 3, "title": "书籍", "search_id": "sid", "passback": "pb", "has_more": True,
                "next_offset": 10,
                "selector": {"rows": [{"row_name": "更新状态", "type": 1,
                                       "items": [{"show_name": "连载中", "selector_item_id": "creation_status_loading",
                                                  "is_selected": False}]}]},
                "data": [{"book_data": [{"book_id": "4001", "book_name": "书甲"}]}],
            }],
        }
        client = FakeClient({"/reading/bookapi/search/tab/v/": payload})
        result = client.search_books(
            "女强", selected_items=["creation_status_loading", "sort_score"],
            search_source_id="sug#x", clicked_content="auto")
        path, params = client.calls[0]
        self.assertEqual(params["selected_items"], "creation_status_loading,sort_score")
        self.assertEqual(params["search_source_id"], "sug#x")
        self.assertEqual(params["clicked_content"], "auto")
        self.assertEqual(result["selected_items"], "creation_status_loading,sort_score")
        self.assertEqual(result["selector_rows"][0]["items"][0]["selector_item_id"],
                         "creation_status_loading")
        self.assertEqual(result["books"][0]["book_id"], "4001")

    def test_category_board_uses_suggestion_source_id(self):
        class CategoryFake(FakeClient):
            def search_suggest(self, query):
                return {"category_suggestions": [{"name": "女强", "search_source_id": "sug#cat",
                                                  "word_type_str": "short_play_category", "tag": ["分类"]}]}

            def search_books(self, query, **kwargs):
                self.calls.append(("search_books", {"query": query, **kwargs}))
                return {"source": "app_search", "query": query, "books": [], "has_more": False}

        client = CategoryFake({})
        result = client.category_board("女强")
        self.assertEqual(result["source"], "app_category_board")
        self.assertEqual(result["category"]["search_source_id"], "sug#cat")
        name, kwargs = client.calls[0]
        self.assertEqual(name, "search_books")
        self.assertEqual(kwargs["search_source_id"], "sug#cat")
        self.assertEqual(kwargs["clicked_content"], "auto")


if __name__ == "__main__":
    unittest.main(verbosity=2)
