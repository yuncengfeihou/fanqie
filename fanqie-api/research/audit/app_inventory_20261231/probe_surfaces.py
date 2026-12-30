from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
import fanqie_api as F  # noqa: E402

OUT = Path(__file__).with_name("probe_surfaces.json")
NEW_CELL = "7098235271900037133"
NOVEL_ALGOS = "101,100,108,207,109,102,200,208,188,111,205"
NOVEL_NAMES = "推荐榜,完本榜,新书榜,书友榜,追更榜,黑马榜,巅峰榜,书荒榜,礼物榜,阅读榜,作者榜"
PUB_ALGOS = "210,214,211,196,212,213,197"
PUB_NAMES = "热门榜,热搜榜,影视原著榜,典藏榜,知识榜,名家榜,飙升榜"


def rank_params(algo, main_algos, names, genre_tab, *, cell_gender=2, list_gender=1,
                gender_list_type=1, rank_sub_info_id=2):
    return {
        "cell_gender": cell_gender,
        "main_algo_type": main_algos,
        "genre_tab": genre_tab,
        "gender_list_type": gender_list_type,
        "change_type": 1,
        "rank_list_sub_tab_type_list": "1,2",
        "algo_type": algo,
        "web_page_version_code": 1,
        "tab_type": 2,
        "list_gender": list_gender,
        "limit": 12,
        "genre_tab_name_list": "小说,出版,短剧,漫剧,听书,短篇",
        "support_gender_list": "true",
        "cell_id": NEW_CELL,
        "rank_sub_info_type": 0,
        "book_type": 0,
        "genre_tab_list": "2,3,4,5,6,7",
        "rank_sub_info_id": rank_sub_info_id,
        "offset": 0,
        "web_page_key": "common-rank-list-v1",
        "main_algo_name": names,
        "list_type": "daily",
        "rank_list_style_type": 1,
        "client_req_type": 1,
        "need_personal_recommend": 1,
    }


def selector_tree(cv):
    out = []
    for top in ((cv.get("cell_selector") or {}).get("outer_row") or {}).get("items", []):
        subs = ((top.get("sub_cell_selector") or {}).get("outer_row") or {}).get("items", [])
        out.append({
            "name": top.get("show_name"), "id": top.get("selector_item_id"),
            "selected": top.get("is_selected"),
            "children": [{"name": s.get("show_name"), "id": s.get("selector_item_id"),
                          "selected": s.get("is_selected")} for s in subs],
        })
    return out


def book_brief(raw):
    if not isinstance(raw, dict):
        return None
    return {
        "book_id": raw.get("book_id"),
        "title": raw.get("book_name") or raw.get("title"),
        "author": raw.get("author"),
        "category": raw.get("category"),
        "status": raw.get("creation_status"),
        "word_number": raw.get("word_number"),
        "score": raw.get("score"),
        "read_count": raw.get("read_count"),
    }


def flat_books(cv, limit=3):
    books = []
    for item in cv.get("cell_data") or []:
        for raw in item.get("book_data") or []:
            b = book_brief(raw)
            if b and b.get("title"):
                books.append(b)
    return books[:limit]


def main():
    c = F.FanqieClient(timeout=30, retries=2)
    result = {
        "observed_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "anonymous": True,
        "note": "只读匿名探测；仅保留字段名、计数、公开书名/作者/话题名，不含用户资料、正文或评论原文。",
        "surfaces": {},
    }

    # 1. 完整榜单（小说推荐榜 / 出版热门榜 / 巅峰榜嵌套）
    try:
        p = c._app_get("/reading/bookapi/bookmall/cell/change/v1/", rank_params(101, NOVEL_ALGOS, NOVEL_NAMES, 2))
        d = p["data"]; cv = d["cell_view"]
        result["surfaces"]["complete_rank_novel"] = {
            "request": {"cell_id": NEW_CELL, "web_page_key": "common-rank-list-v1",
                        "main_algo_type": NOVEL_ALGOS, "algo_type": 101, "genre_tab": 2},
            "cell_name": cv.get("cell_name"), "operation": cv.get("cell_operation_type_text"),
            "has_more": d.get("has_more"), "next_offset": d.get("next_offset"),
            "item_count": len(cv.get("cell_data") or []),
            "selector": selector_tree(cv),
            "first_books": flat_books(cv, 3),
            "rank_with_category_data": {
                "rank_algos": [(x.get("rank_algo"), x.get("rank_name")) for x in ((cv.get("rank_with_category_data") or {}).get("rank_algo_list") or [])],
                "categories": [(x.get("category_id"), x.get("category_name")) for x in ((cv.get("rank_with_category_data") or {}).get("category_list") or [])],
            },
        }
    except Exception as exc:
        result["surfaces"]["complete_rank_novel"] = {"error": f"{type(exc).__name__}: {exc}"}

    try:
        p = c._app_get("/reading/bookapi/bookmall/cell/change/v1/", rank_params(210, PUB_ALGOS, PUB_NAMES, 3))
        d = p["data"]; cv = d["cell_view"]
        result["surfaces"]["complete_rank_pub"] = {
            "request": {"algo_type": 210, "genre_tab": 3, "main_algo_type": PUB_ALGOS},
            "cell_name": cv.get("cell_name"), "has_more": d.get("has_more"),
            "item_count": len(cv.get("cell_data") or []),
            "selected_top": [x for x in selector_tree(cv) if x.get("selected")],
            "first_books": flat_books(cv, 3),
        }
    except Exception as exc:
        result["surfaces"]["complete_rank_pub"] = {"error": f"{type(exc).__name__}: {exc}"}

    try:
        p = c._app_get("/reading/bookapi/bookmall/cell/change/v1/", rank_params(200, NOVEL_ALGOS, NOVEL_NAMES, 2))
        cv = p["data"]["cell_view"]
        subs = []
        for sub in cv.get("cell_data") or []:
            inner = []
            for item in sub.get("cell_data") or []:
                for raw in item.get("book_data") or []:
                    b = book_brief(raw)
                    if b and b.get("title"):
                        inner.append(b)
            subs.append({"name": sub.get("cell_name"), "inner_count": len(inner), "first_books": inner[:2]})
        result["surfaces"]["complete_rank_peak"] = {"cell_name": cv.get("cell_name"), "sub_cells": subs}
    except Exception as exc:
        result["surfaces"]["complete_rank_peak"] = {"error": f"{type(exc).__name__}: {exc}"}

    # 2. 作者榜（男/女）与作者作品
    for label, extra in (("male", {}), ("female", {"cell_gender": 1, "list_gender": 2, "gender_list_type": 0, "rank_sub_info_id": 1})):
        try:
            p = c._app_get("/reading/bookapi/bookmall/cell/change/v1/", rank_params(205, NOVEL_ALGOS, NOVEL_NAMES, 2, **extra))
            cv = p["data"]["cell_view"]
            authors = []
            for item in cv.get("cell_data") or []:
                for raw in item.get("book_data") or []:
                    info = (raw.get("original_author_infos") or [{}])[0]
                    authors.append({
                        "author_id": info.get("AuthorIdStr") or info.get("AuthorId"),
                        "author_name": info.get("AuthorName"),
                        "representative_book": raw.get("book_name"),
                        "tags": raw.get("recommend_tags"),
                    })
            result["surfaces"][f"author_rank_{label}"] = {"count": len(authors), "first_authors": authors[:3]}
        except Exception as exc:
            result["surfaces"][f"author_rank_{label}"] = {"error": f"{type(exc).__name__}: {exc}"}

    try:
        uid = "2_6981651790227838222"
        p1 = c._app_get("/reading/user/author_book/get/v:version/", {"user_id": uid, "offset": 0, "count": 2})
        p2 = c._app_get("/reading/user/author_book/get/v:version/", {"user_id": uid, "offset": 2, "count": 2})
        d1, d2 = p1["data"], p2["data"]
        result["surfaces"]["author_works"] = {
            "request": {"user_id": "2_<AuthorId>", "offset": 0, "count": 2},
            "total": d1.get("total"), "page1_has_more": d1.get("has_more"),
            "page1": [{"book_id": x.get("book_id"), "title": x.get("book_name")} for x in d1.get("data") or []],
            "page2_has_more": d2.get("has_more"),
            "page2": [{"book_id": x.get("book_id"), "title": x.get("book_name")} for x in d2.get("data") or []],
        }
    except Exception as exc:
        result["surfaces"]["author_works"] = {"error": f"{type(exc).__name__}: {exc}"}

    # 3. 书荒榜、话题详情、话题热读榜、话题帖子分页
    tid = "7502396410118259225"
    try:
        p = c._app_get("/reading/bookapi/bookmall/cell/change/v1/", rank_params(208, NOVEL_ALGOS, NOVEL_NAMES, 2))
        d = p["data"]; cv = d["cell_view"]; topics = []
        for item in cv.get("cell_data") or []:
            for t in item.get("topic_data") or []:
                desc = t.get("topic_desc") or {}
                topics.append({
                    "topic_id": desc.get("topic_id") or t.get("recommend_group_id"),
                    "title": desc.get("topic_title") or t.get("title"),
                    "comment_count": desc.get("comment_count"),
                    "with_book_count": desc.get("with_book_count"),
                    "visit_count": desc.get("visit_count"),
                })
        result["surfaces"]["topic_rank"] = {
            "cell_name": cv.get("cell_name"), "has_more": d.get("has_more"),
            "next_offset": d.get("next_offset"), "count": len(topics), "first_topics": topics[:3],
        }
    except Exception as exc:
        result["surfaces"]["topic_rank"] = {"error": f"{type(exc).__name__}: {exc}"}

    try:
        tc = c._app_get("/reading/ugc/topic/content/v:version/", {
            "topic_id": tid, "book_id": "11111", "booklist_sesssion_id": "", "hot_book_ids": "",
            "source_type": 20, "forum_id": "", "check_red_packet": "false",
            "no_need_rank_book": "true", "os": "android"})
        td = tc.get("data") or {}
        rb = c._app_get("/reading/ugc/rank_book/get/v:version/", {"scene": 1, "group_id": tid, "os": "android"})
        rd = rb.get("data") or {}
        result["surfaces"]["topic_detail"] = {
            "topic_id": td.get("topic_id"), "title": td.get("title"),
            "comment_count": td.get("comment_count"),
            "content_keys": sorted((td.get("content") or {}).keys()) if isinstance(td.get("content"), dict) else [],
            "rank_books": [{"book_id": x.get("book_id"), "title": x.get("book_name")} for x in (rd.get("book_rank_list") or [])[:3]],
            "rank_book_count": len(rd.get("book_rank_list") or []),
            "show_rank_book": rd.get("show_rank_book"),
        }
    except Exception as exc:
        result["surfaces"]["topic_detail"] = {"error": f"{type(exc).__name__}: {exc}"}

    try:
        base = {"topic_id": tid, "book_id": "11111", "count": 10, "has_book": "false",
                "sort": "smart_hot", "service_id": 6, "session_id": "", "hot_comment_id": "",
                "source_type": 20, "tag_id": 1, "os": "android"}
        p1 = c._app_get("/reading/ugc/novel_comment/topic/v:version/", {**base, "offset": 0})
        d1 = p1["data"]
        p2 = c._app_get("/reading/ugc/novel_comment/topic/v:version/", {**base, "offset": d1.get("next_offset") or 10, "session_id": d1.get("session_id") or ""})
        d2 = p2["data"]
        result["surfaces"]["topic_posts"] = {
            "comment_count": d1.get("comment_cnt"),
            "page1_has_more": d1.get("has_more"), "page1_next_offset": d1.get("next_offset"),
            "page1_count": len(d1.get("comment") or []),
            "page2_has_more": d2.get("has_more"), "page2_count": len(d2.get("comment") or []),
        }
    except Exception as exc:
        result["surfaces"]["topic_posts"] = {"error": f"{type(exc).__name__}: {exc}"}

    # 4. 搜索联想、分类入口、筛选与翻页
    try:
        sg = c._app_get("/reading/bookapi/search/suggest/v:version/", {"q": "女强"})
        items = ((sg.get("data") or {}).get("query_result_v2") or [])
        cat = next((x for x in items if "分类" in (x.get("tag") or [])), None)
        result["surfaces"]["search_suggest"] = {
            "suggest_count": len(items),
            "first_names": [x.get("name") for x in items[:5]],
            "category_item": {
                "name": cat.get("name"), "word_type": cat.get("word_type"),
                "word_type_str": cat.get("word_type_str"), "tag": cat.get("tag"),
                "has_search_source_id": bool(cat.get("search_source_id")),
            } if cat else None,
        }
        cat_source = cat.get("search_source_id") if cat else None
        cat_query = cat.get("name") if cat else "女强"
    except Exception as exc:
        result["surfaces"]["search_suggest"] = {"error": f"{type(exc).__name__}: {exc}"}
        cat_source, cat_query = None, "女强"

    def search_books(extra):
        p = c._app_get("/reading/bookapi/search/tab/v", {"query": "女强", "offset": 0, "tab_type": 3, **extra})
        sel = next((t for t in p.get("search_tabs", []) if t.get("tab_type") == 3), None)
        books = []
        for item in (sel or {}).get("data") or []:
            for raw in item.get("book_data") or []:
                b = book_brief(raw)
                if b and b.get("title"):
                    books.append(b)
        return sel, books

    try:
        sel, base_books = search_books({})
        rows = (((next((t for t in c._app_get("/reading/bookapi/search/tab/v", {"query": "女强", "offset": 0, "tab_type": 3}) .get("search_tabs", []) if t.get("tab_type") == 1), {}) or {}).get("selector") or {}).get("rows") or [])
        result["surfaces"]["search_selector"] = [
            {"row_name": r.get("row_name"), "type": r.get("type"), "selection_type": r.get("selection_type"),
             "items": [{"name": i.get("show_name"), "id": i.get("selector_item_id")} for i in r.get("items") or []]}
            for r in rows
        ]
        f1, fbooks = search_books({"selected_items": "creation_status_loading,word_num_gte100,sort_score"})
        f2, fbooks2 = search_books({"selected_items": "creation_status_loading,word_num_gte100,sort_score",
                                    "offset": f1.get("next_offset") or 10,
                                    "search_id": f1.get("search_id"), "passback": f1.get("passback")})
        result["surfaces"]["search_filters"] = {
            "baseline_first": base_books[:3],
            "filtered_first": fbooks[:3],
            "filtered_page1_has_more": f1.get("has_more"), "filtered_page1_next_offset": f1.get("next_offset"),
            "filtered_page2_has_more": f2.get("has_more"), "filtered_page2_next_offset": f2.get("next_offset"),
            "page1_ids": [b.get("book_id") for b in fbooks],
            "page2_ids": [b.get("book_id") for b in fbooks2],
            "overlap": len({b.get("book_id") for b in fbooks} & {b.get("book_id") for b in fbooks2}),
        }
        if cat_source:
            _, cbooks = search_books({"query": cat_query, "search_source_id": cat_source, "clicked_content": "auto"})
            base_ids = [b.get("book_id") for b in base_books[:3]]
            cat_ids = [b.get("book_id") for b in cbooks[:3]]
            result["surfaces"]["category_board"] = {
                "request": {"query": cat_query, "tab_type": 3, "search_source_id": "<from suggest>", "clicked_content": "auto"},
                "first_books": cbooks[:3],
                "same_first_three_as_keyword": base_ids == cat_ids,
                "overlap_first_three": len(set(base_ids) & set(cat_ids)),
            }
    except Exception as exc:
        result["surfaces"]["search_filters"] = {"error": f"{type(exc).__name__}: {exc}"}

    # 5. App 新分类页（已有 app_new 能力）与圈子广场
    try:
        p = c._app_get("/reading/bookapi/new_category/front/v:version/", {
            "need_hot": 0, "category_tab_v2": 0, "last_choose_tab_v2": 0, "source": "",
            "distinct_style": 1, "new_category_tab": -1, "category_new_page_715": 0,
            "os": "android", "gender": 2, "is_android_pad_screen": 1})
        d = p.get("data") or {}; cfg = d.get("category_tab_config") or {}; td = d.get("category_tab_data") or {}
        result["surfaces"]["new_category"] = {
            "tabs": cfg.get("tab_name_list"), "default_tab": cfg.get("default_tab"),
            "selected_tab": td.get("tab_name"), "cell_count": len(td.get("cell_data") or []),
        }
    except Exception as exc:
        result["surfaces"]["new_category"] = {"error": f"{type(exc).__name__}: {exc}"}

    try:
        p = c._app_get("/reading/ugc/forum/square/v:version/", {"os": "android"})
        d = p.get("data") or {}
        result["surfaces"]["forum_square"] = {
            "tab_type": d.get("tab_type"), "tab_info": d.get("tab_info"),
            "cell_keys": list((d.get("cell_data") or {}).keys()),
            "cell_counts": {k: len(v) for k, v in (d.get("cell_data") or {}).items() if isinstance(v, list)},
        }
    except Exception as exc:
        result["surfaces"]["forum_square"] = {"error": f"{type(exc).__name__}: {exc}"}

    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {OUT} ({OUT.stat().st_size} bytes)")
    for name, value in result["surfaces"].items():
        print(f"  {name}: {'ERROR ' + value['error'] if 'error' in value else 'ok'}")


if __name__ == "__main__":
    main()
