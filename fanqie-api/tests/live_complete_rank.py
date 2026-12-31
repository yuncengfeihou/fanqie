"""Live check for the 1.3.0 additions (read-only, anonymous, no writes).

Run from product root: python -B -X utf8 tests/live_complete_rank.py
It uses the normal anonymous device cache; it does not register more devices
than needed and never downloads正文 or writes user data.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import fanqie_api as F  # noqa: E402


def main():
    client = F.FanqieClient(timeout=20, retries=3, delay=0.5)
    checks = []

    def ok(name, cond, detail=""):
        checks.append((name, bool(cond), detail))
        print(("[PASS] " if cond else "[FAIL] ") + name + (" " + str(detail) if detail else ""))

    # 1. old 65 catalog untouched + complete catalog 18
    old = client.app_rank_catalog()
    ok("旧 65 榜仍在", len(old) == 65, "count=%d" % len(old))
    complete = client.app_complete_rank_catalog()
    ok("完整榜单 18 项", len(complete) == 18,
       "novel=%d pub=%d" % (sum(r["section"] == "novel" for r in complete),
                            sum(r["section"] == "pub" for r in complete)))

    # 2. flat recommendation first two pages, no overlap, cursor advances
    p1 = client.app_complete_rank_books("complete_recommend", limit=30, offset=0)
    ok("推荐榜首屏 30 本", len(p1["books"]) == 30 and p1["has_more"], "next_offset=%s" % p1["next_offset"])
    p2 = client.app_complete_rank_books("complete_recommend", limit=30,
                                        offset=p1["next_offset"], session_id=p1["session_id"],
                                        client_req_type=2)
    ids1 = {b["book_id"] for b in p1["books"]}
    ids2 = {b["book_id"] for b in p2["books"]}
    ok("推荐榜第二页无重复", len(ids1 & ids2) == 0,
       "p1=%d p2=%d overlap=%d" % (len(ids1), len(ids2), len(ids1 & ids2)))
    ok("完整榜单翻页位置前进", (p2["next_offset"] or 0) > (p1["next_offset"] or 0),
       "%s -> %s" % (p1["next_offset"], p2["next_offset"]))

    # 3. peak nested subcells: month + male + female (specific_sub_tab_type)
    peak = client.app_complete_rank_books("complete_peak", limit=30)
    names = [c["name"] for c in peak["sub_cells"]]
    ok("巅峰榜嵌套子榜", names == ["月榜", "男生榜", "女生榜"] and len(peak["books"]) == 30,
       "子榜=%s 月榜=%d" % (names, len(peak["books"])))
    male = client.app_complete_rank_books("complete_peak", sub_cell="男生榜", limit=30)
    female = client.app_complete_rank_books("complete_peak", sub_cell="女生榜", limit=30)
    ok("巅峰男生榜有书", len(male["books"]) >= 20 and male["sub_cell"] == "男生榜",
       "books=%d" % len(male["books"]))
    ok("巅峰女生榜有书", len(female["books"]) >= 20 and female["sub_cell"] == "女生榜",
       "books=%d" % len(female["books"]))
    ok("巅峰三子榜不是同一份书单",
       {b["book_id"] for b in peak["books"]} != {b["book_id"] for b in male["books"]}
       and {b["book_id"] for b in male["books"]} != {b["book_id"] for b in female["books"]},
       "月=%d 男=%d 女=%d" % (len(peak["books"]), len(male["books"]), len(female["books"])))

    # 4. author rank -> author works with 2_ prefix
    authors = client.app_complete_rank_books("complete_author")
    ok("作者榜 50 位", authors["kind"] == "authors" and len(authors["authors"]) == 50)
    author = authors["authors"][0]
    works = client.author_works(author["author_id"], offset=0, count=50)
    ok("作者作品可查", works["total"] >= 1 and len(works["books"]) >= 1,
       "%s total=%s" % (author["author_name"], works["total"]))
    ok("作者作品 user_id 带 2_ 前缀",
       works["author"].get("user_id") == "2_" + author["author_id"],
       str(works["author"].get("user_id")))

    # 5. topic rank 14 -> detail + hot books + posts
    topics = client.book_topics_rank()
    ok("书荒榜 14 话题", len(topics["topics"]) == 14, "count=%d" % len(topics["topics"]))
    topic = topics["topics"][0]
    detail = client.book_topic_detail(topic["topic_id"])
    ok("话题详情 + 10 本热读榜", len(detail["hot_books"]) == 10,
       "hot=%d" % len(detail["hot_books"]))
    posts = client.book_topic_posts(topic["topic_id"], offset=0, count=10)
    ok("话题帖子可读", len(posts["posts"]) >= 1,
       "posts=%d count=%s" % (len(posts["posts"]), posts["comment_count"]))

    # 6. search filters + category suggestion source
    filtered = client.search_books("女强", selected_items=["creation_status_end", "word_num_gte100"])
    ok("搜索 selected_items 生效", filtered.get("selected_items") == "creation_status_end,word_num_gte100",
       "count=%s rows=%d" % (filtered.get("count"), len(filtered.get("selector_rows") or [])))
    sug = client.search_suggest("女强")
    cats = [x for x in (sug.get("category_suggestions") or []) if x.get("search_source_id")]
    ok("搜索联想带分类 search_source_id", bool(cats), "cats=%d" % len(cats))
    board = client.category_board("女强")
    ok("分类标签书单可出书", len(board["books"]) >= 1 and board.get("category", {}).get("search_source_id"),
       "books=%d source_id=%s" % (len(board["books"]),
                                  (board.get("category", {}).get("search_source_id") or "")[:24]))

    # 7. old app_peak path still returns old flat page (not mixed with new cell)
    old_peak = client.app_rank_books("app_peak", limit=5)
    ok("旧 app_peak 仍走旧 cell", old_peak["source"] == "app_rank" and len(old_peak["books"]) == 5,
       "source=%s books=%d" % (old_peak["source"], len(old_peak["books"])))

    failed = [c for c in checks if not c[1]]
    print("\n%d/%d passed at %s" % (len(checks) - len(failed), len(checks),
                                    time.strftime("%Y-%m-%d %H:%M:%S")))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
