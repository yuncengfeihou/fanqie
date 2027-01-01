#!/usr/bin/env python3
"""联网冒烟测试：验证榜单、分类、推荐与 PUA 解码。

运行：
  python tests/live_smoke.py
  FANQIE_LIVE_DOWNLOAD=1 python tests/live_smoke.py   # 额外测试 1 章下载
"""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import fanqie_api as F  # noqa: E402


def check(label, condition, detail=""):
    if not condition:
        raise AssertionError("%s 失败 %s" % (label, detail))
    print("[PASS] %s %s" % (label, detail))


def main():
    client = F.FanqieClient(timeout=30.0, retries=4, delay=0.4)

    # 1. App 榜单
    result = client.app_rank_books("app_peak", limit=2)
    check("App 巅峰榜", len(result["books"]) == 2 and result["rank"]["cell_name"] == "巅峰榜",
          "top=%s" % (result["books"][0]["title"] if result["books"] else "-"))

    female = client.app_rank_books("female_reading", limit=2)
    check("App 女频榜", len(female["books"]) == 2 and
          female["rank"]["group"] == "female" and
          female["rank"]["cell_name"] == "阅读榜",
          "top=%s" % (female["books"][0]["title"] if female["books"] else "-"))

    gift = client.app_gift_rank_books("gift_male", limit=1)
    check("App 礼物榜首页", len(gift["books"]) == 1 and gift["books"][0].get("rank") == 1,
          "gift=%s" % gift["books"][0].get("gift_value"))

    paged = client.app_rank_pages("app_recommend", pages=2, limit=30)
    unique_ids = {b["book_id"] for b in paged.get("books") or []}
    check("App 榜单翻页", len(unique_ids) > 30 and paged.get("pages_fetched") == 2,
          "unique=%d next=%s" % (len(unique_ids), paged.get("next_offset")))

    extra = client.app_rank_books("classic_classics", limit=1)
    check("扩展榜单", extra["rank"].get("cell_name") == "名著榜" and
          len(extra.get("books") or []) == 1, "key=classic_classics")
    filtered = client.app_rank_books("app_reading", limit=2, category_id=37)
    check("榜单主分类过滤", filtered.get("category_id") == 37 and
          len(filtered.get("categories") or []) >= 10,
          "categories=%d" % len(filtered.get("categories") or []))
    category_rank = client.app_rank_books("category_new_108", limit=2)
    check("分类子榜默认分类", category_rank.get("category_id") == 37 and
          len(category_rank.get("books") or []) == 2,
          "cell=%s" % category_rank.get("rank", {}).get("cell_name"))

    # 2. App 分类落地页（女频 豪门总裁）
    cats = client.web_category_tree("female")
    target = next((c for c in cats if c["name"] == "豪门总裁"), None)
    check("Web 女频分类树", target is not None and len(cats) == 182, "count=%d" % len(cats))
    page = client.category_books(target["category_id"], gender="female", limit=2)
    check("App 分类落地页", len(page["books"]) == 2 and page["category"]["name"] == "豪门总裁",
          "next_offset=%s" % page["next_offset"])

    # 3. Web 阅读榜（PUA 解码）
    rank = client.web_rank_books(1139, gender="female", rank_type="reading", limit=2)
    titles = [b["title"] for b in rank["books"]]
    check("Web 阅读榜", len(rank["books"]) == 2 and rank["total"] == 100,
          "top=%s" % (titles[0] if titles else "-"))
    check("Web 榜单 PUA 解码", all(F.pua_count(t) == 0 for t in titles))

    # 4. Web 书库
    lib = client.web_library_books(1140, gender="male", page_count=2)
    check("Web 书库", len(lib["books"]) == 2,
          "top=%s" % (lib["books"][0]["title"] if lib["books"] else "-"))
    check("Web 书库 PUA 解码", all(
        F.pua_count(b["title"]) == 0 and F.pua_count(b["author"]) == 0
        for b in lib["books"]))

    # 5. App 书城首页与 tab 推荐
    home = client.bookmall_home()
    mods = home.get("modules") or []
    check("App 书城首页", bool(mods) and any(m.get("books") for m in mods),
          "modules=%s" % [m.get("name") for m in mods])
    tabs = client.bookmall_tabs(tab_type=25)
    tab_books = []
    for tab in tabs.get("tabs") or []:
        for module in tab.get("modules") or []:
            tab_books.extend(module.get("books") or [])
    check("App tab 小说推荐", len(tab_books) > 0,
          "books=%d selected=%s" % (len(tab_books), tabs.get("requested_tab_type")))

    # 6. App 7.5.1.32 新分类页与新版落地页（6 tab / 4 维）
    front = client.app_category_front_new(tab=0)
    dims = front.get("dimensions") or []
    first_atom = (dims[0].get("atoms") or [{}])[0] if dims else {}
    check("App 7.5.1.32 新分类页", front["selected_tab"].get("tab_name") == "女生" and
          len(dims) == 4 and first_atom.get("category_id"),
          "dims=%s atom=%s" % ([d.get("name") for d in dims], first_atom.get("name")))
    new_page = client.category_books(
        first_atom["category_id"], gender="neutral", limit=2,
        category_new_page=True,
        category_type=front["selected_tab"].get("new_category_type"),
        selected_items=first_atom.get("selected_items"),
        selected_item_from_front_page=first_atom.get("selected_item_from_front_page"),
        source="front_category")
    check("App 新分类落地页", len(new_page.get("books") or []) == 2 and
          new_page.get("mode") == "new_715",
          "next_offset=%s" % new_page.get("next_offset"))

    # 7. 详情 / 书评 / 搜索（新接入）
    detail = client.book_detail("7297316760233970688", include_comment_summary=True)
    check("App 书籍详情", detail.get("title") and len(detail.get("raw") or {}) > 50,
          "title=%s raw_keys=%d" % (detail.get("title"), len(detail.get("raw") or {})))
    check("创建/更新时间字段",
          bool(detail.get("created_at")) and bool(detail.get("updated_at")) and
          detail.get("updated_at_source") in ("last_publish_time", "last_chapter_update_time") and
          bool(detail.get("last_chapter_update_at")) and detail.get("created_at_ts", 0) > 0,
          "created=%s updated=%s via=%s" % (
              detail.get("created_at"), detail.get("updated_at"), detail.get("updated_at_source")))
    check("详情附带点评人数与书评条数",
          isinstance(detail.get("score_count"), int) and detail.get("score_count") > 0 and
          isinstance(detail.get("comment_count"), int) and detail.get("comment_count") > 0 and
          bool(detail.get("score_text")) and detail.get("comments_source") == "app_book_comments",
          "score_count=%s score_text=%s comment_count=%s" % (
              detail.get("score_count"), detail.get("score_text"), detail.get("comment_count")))
    comments = client.book_comments("7297316760233970688", count=5, sort="smart")
    first_comment = (comments.get("comments") or [{}])[0]
    check("匿名书评列表",
          len(comments.get("comments") or []) == 5 and
          comments.get("stats_available") is True and
          isinstance(comments.get("score_count"), int) and comments.get("score_count") > 0 and
          isinstance(comments.get("comment_count"), int) and comments.get("comment_count") > 0 and
          comments.get("comment_count") == comments.get("total") and
          bool(comments.get("score_text")) and bool(comments.get("has_more")) and
          bool(comments.get("next_cursor")) and bool(first_comment.get("comment_id")) and
          bool(first_comment.get("text")) and bool(first_comment.get("user_name")) and
          bool(first_comment.get("created_at")) and first_comment.get("digg_count") is not None and
          first_comment.get("reply_count") is not None,
          "score_count=%s(%s) comment_count=%s first=%s" % (
              comments.get("score_count"), comments.get("score_text"),
              comments.get("comment_count"), first_comment.get("user_name")))
    comments2 = client.book_comments(
        "7297316760233970688", count=5, cursor=comments.get("next_cursor"), sort="smart")
    ids1 = {c["comment_id"] for c in comments.get("comments") or []}
    ids2 = {c["comment_id"] for c in comments2.get("comments") or []}
    check("书评游标翻页", len(ids2) >= 1 and len(ids1 & ids2) == 0,
          "first=%d second=%d overlap=%d" % (len(ids1), len(ids2), len(ids1 & ids2)))
    latest = client.book_comments("7297316760233970688", count=3, sort="latest")
    latest_times = [c.get("created_ts") for c in latest.get("comments") or []]
    check("最新书评排序（不返回统计）",
          len(latest.get("comments") or []) == 3 and latest.get("stats_available") is False and
          latest.get("score_count") is None and latest.get("comment_count") is None and
          latest_times == sorted(latest_times, reverse=True),
          "times=%s" % latest_times)
    no_comments = client.book_detail("7297316760233970688", include_comment_summary=False)
    check("详情可跳过书评统计", "score_count" not in no_comments and bool(no_comments.get("created_at")))
    suggestions = client.search_suggest("斗破")
    check("App 搜索联想", len(suggestions.get("suggestions") or []) >= 1,
          "n=%d" % len(suggestions.get("suggestions") or []))
    search = client.search_books("斗破", tab_type=3, offset=0)
    check("App 搜索书籍", len(search.get("books") or []) >= 1,
          "n=%d top=%s" % (len(search.get("books") or []),
                           (search.get("books") or [{}])[0].get("title")))
    search2 = client.search_books(
        "斗破", tab_type=3, offset=search.get("next_offset") or 10,
        search_id=search.get("search_id"), passback=search.get("passback"))
    ids_first = {b["book_id"] for b in search.get("books") or []}
    ids_second = {b["book_id"] for b in search2.get("books") or []}
    check("App 搜索翻页", bool(search.get("search_id")) and len(ids_second) >= 1 and
          len(ids_first & ids_second) == 0,
          "first=%d second=%d overlap=%d" % (
              len(ids_first), len(ids_second), len(ids_first & ids_second)))
    plan = client.plan_books()
    check("新书首秀", any(m.get("books") for m in plan.get("modules") or []) and
          len(plan.get("books") or []) > 0,
          "modules=%d books=%d" % (len(plan.get("modules") or []), len(plan.get("books") or [])))
    rec = client.book_recommendations("7297316760233970688", limit=2)
    check("按书推荐", len(rec.get("books") or []) >= 1,
          "n=%d has_more=%s" % (len(rec.get("books") or []), rec.get("has_more")))

    if os.environ.get("FANQIE_LIVE_DOWNLOAD") == "1":
        book_id = result["books"][0]["book_id"]
        with tempfile.TemporaryDirectory(prefix="fanqie_live_") as td:
            got = client.download_book(book_id, td, start=1, end=1, overwrite=True)
            path = Path(got["path"])
            check("整本链路 1 章", path.is_file() and got["chapters"] == 1 and
                  path.stat().st_size > 200, "size=%d" % path.stat().st_size)

    print("ALL LIVE SMOKE TESTS PASSED")


if __name__ == "__main__":
    main()
