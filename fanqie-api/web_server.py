#!/usr/bin/env python3
"""番茄小说本地 Web 界面服务（仅标准库）。

启动：
  python web_server.py
  python web_server.py --port 8765 --open

浏览器打开 http://127.0.0.1:8765/ 即可浏览：
  * App 榜单 / Web 榜单
  * 分类树 + 分类书目
  * App 书城首页 / 底部 tab 推荐流
  * 后台下载队列与 TXT 取回
"""
from __future__ import annotations

import argparse
import copy
import gzip
import hashlib
import json
import mimetypes
import os
import re
import sys
import threading
import time
import traceback
import uuid
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlsplit

import fanqie_api as F
import official_api as OA
from bookshelf_store import BookshelfStore
from fanqie_paths import (
    BOOKSHELF_ENV, DOWNLOAD_ENV, public_diagnostic_text, public_location,
    resolve_dir,
)

BASE_DIR = Path(__file__).resolve().parent
WEB_DIR = BASE_DIR / "web"
DEFAULT_DOWNLOADS = BASE_DIR / "downloads"
DEFAULT_BOOKSHELF = BASE_DIR / "bookshelf"
JOB_FILE_RE = re.compile(r"^/api/downloads/([0-9a-f]{32})/file/(\d+)$")
JOB_RE = re.compile(r"^/api/downloads/([0-9a-f]{32})$")


def resolve_runtime_dirs(downloads_arg=None, bookshelf_arg=None, *, env=None, cwd=None):
    """Apply explicit > shared env > historical Web defaults.

    Web defaults stay next to ``web_server.py`` for backwards compatibility;
    relative explicit values and relative env values resolve against the
    process working directory, exactly like the old ``Path(...).resolve()``
    behaviour.  Keeping this in one function makes the parser and tests use
    the same rules.
    """
    downloads = resolve_dir(downloads_arg, env_name=DOWNLOAD_ENV,
                            default=DEFAULT_DOWNLOADS, env=env, cwd=cwd)
    bookshelf = resolve_dir(bookshelf_arg, env_name=BOOKSHELF_ENV,
                            default=DEFAULT_BOOKSHELF, env=env, cwd=cwd)
    return downloads, bookshelf

TAB_TYPES = [
    ("推荐", 2), ("小说", 25), ("经典", 11), ("知识", 12), ("听书", 5),
    ("看剧", 8), ("视频", 16), ("短篇", 103), ("漫画", 9), ("新书", 31), ("商城", 15),
]
APP_SORT_OPTIONS = [
    ("综合", "0"), ("热门", "24"), ("最新", "76"), ("评分", "12"),
]
APP_STATUS_OPTIONS = [
    ("全部", ""), ("已完结", "0"), ("连载中", "1"), ("今日更新", "3"),
]
APP_WORD_OPTIONS = [
    ("全部字数", ""), ("100 万字以下", "1"), ("100 万–300 万", "2"), ("300 万以上", "3"),
]
WEB_SORT_OPTIONS = [("最热", "hot"), ("最新", "new"), ("字数", "word")]


class ApiError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status
        self.message = message


# ---------------------------------------------------------------------------
# 上游接口封装（带简单缓存）
# ---------------------------------------------------------------------------
class Discovery:
    def __init__(self, timeout=30.0, retries=3):
        self.client = F.FanqieClient(timeout=timeout, retries=retries)
        self._lock = threading.Lock()
        self._cache = {}
        self._inflight = {}
        self._stats = {"hits": 0, "misses": 0, "waiters": 0, "errors": 0, "refresh": 0}

    def _cache_state(self):
        """Tolerate objects created through __new__ in unit tests."""
        if not hasattr(self, "_inflight"):
            self._inflight = {}
        if not hasattr(self, "_stats"):
            self._stats = {"hits": 0, "misses": 0, "waiters": 0, "errors": 0, "refresh": 0}

    def ensure_device(self):
        with self._lock:
            return self.client.device()

    def cache_stats(self):
        self._cache_state()
        with self._lock:
            stats = dict(self._stats)
            stats["entries"] = len(self._cache)
            stats["inflight"] = len(self._inflight)
            return stats

    def _evict_locked(self, now):
        if len(self._cache) > 1024:
            self._cache = {k: v for k, v in self._cache.items() if now - v[0] < 900}

    def cached(self, key, ttl, loader, refresh=False):
        """Short in-memory TTL cache with per-key single-flight.

        - Hits return a deep copy so callers can never mutate cached shared data.
        - A non-refresh miss with the same key waits for the in-flight loader instead
          of firing a duplicate upstream request (single-flight).
        - refresh=True always loads from upstream and never joins the older in-flight
          request; the network call is always performed outside the lock.
        """
        self._cache_state()
        if refresh:
            with self._lock:
                self._stats["refresh"] += 1
            result = loader()
            stored_at = time.time()
            with self._lock:
                self._evict_locked(stored_at)
                self._cache[key] = (stored_at, result)
            return result
        while True:
            with self._lock:
                hit = self._cache.get(key)
                if hit and time.time() - hit[0] < ttl:
                    self._stats["hits"] += 1
                    return copy.deepcopy(hit[1])
                event = self._inflight.get(key)
                if event is None:
                    event = threading.Event()
                    self._inflight[key] = event
                    self._stats["misses"] += 1
                    owner = True
                else:
                    self._stats["waiters"] += 1
                    owner = False
            if owner:
                break
            # Another request is loading this key. Wait, then loop: either the
            # cache now has a fresh value, or the loader failed and we compete
            # to become the next owner.
            event.wait(60)
        try:
            result = loader()
            stored_at = time.time()
            with self._lock:
                self._evict_locked(stored_at)
                self._cache[key] = (stored_at, result)
            return result
        except BaseException:
            with self._lock:
                self._stats["errors"] += 1
            raise
        finally:
            with self._lock:
                if self._inflight.get(key) is event:
                    self._inflight.pop(key, None)
                    event.set()

    def web_categories(self, gender, refresh=False):
        g = F.parse_gender(gender, allow_neutral=False)
        normalized = "male" if g == 1 else "female"
        return self.cached(
            ("webcat", normalized), 600,
            lambda: self.client.web_category_tree(normalized), refresh=refresh)

    def comment_page(self, book_id, count=10, cursor="0", sort="smart", refresh=False):
        """书评页短缓存（默认 60 秒，避免弹窗/排序重复打上游；refresh 可绕过）。"""
        return self.cached(
            ("book_comments", str(book_id), int(count), str(cursor), str(sort)),
            60,
            lambda: self.client.book_comments(
                book_id, count=int(count), cursor=str(cursor), sort=str(sort)),
            refresh=refresh)


def qrefresh(qs):
    return qparam(qs, "refresh", "0") in ("1", "true", "yes")


def qparam(qs, name, default=None):
    values = qs.get(name)
    if not values:
        return default
    value = values[0]
    return value.strip() if isinstance(value, str) else value


def qint(qs, name, default=0, minimum=None, maximum=None):
    raw = qs.get(name)
    if not raw or raw[0].strip() == "":
        value = default
    else:
        try:
            value = int(raw[0].strip())
        except ValueError:
            raise ApiError(400, "参数 %s 必须是整数" % name)
    if minimum is not None and value < minimum:
        raise ApiError(400, "参数 %s 不能小于 %s" % (name, minimum))
    if maximum is not None and value > maximum:
        raise ApiError(400, "参数 %s 不能大于 %s" % (name, maximum))
    return value


def qgender(qs, name="gender", default="male", allow_neutral=False):
    raw = qparam(qs, name, default)
    try:
        code = F.parse_gender(raw, allow_neutral=allow_neutral)
    except ValueError as exc:
        raise ApiError(400, str(exc))
    return "male" if code == 1 else ("female" if code == 0 else "neutral")


def qenum(qs, name, mapping, default=None):
    raw = qparam(qs, name, None)
    if raw is None or raw == "":
        return default
    try:
        return F.parse_tagged_enum(raw, mapping, name)
    except ValueError as exc:
        raise ApiError(400, str(exc))


def build_meta():
    app_ranks = []
    for row in F.FanqieClient.app_rank_catalog():
        item = dict(row)
        item["kind"] = "gift" if row.get("group") == "gift" else "rank"
        app_ranks.append(item)
    return {
        "app": "com.dragon.read",
        "version": "%s (%d)" % (F.APP_TARGET_VERSION_NAME, F.APP_TARGET_VERSION_CODE),
        "comment_sorts": [
            {"value": "smart", "label": "智能热门（含点评人数/书评条数）"},
            {"value": "latest", "label": "最新书评（不返回统计）"},
        ],
        "app_ranks": app_ranks,
        "complete_ranks": F.FanqieClient.app_complete_rank_catalog(),
        "complete_rank_sections": [
            {"section": key, "label": spec["label"], "genre_tab": spec["genre_tab"],
             "count": len(spec["algos"])}
            for key, spec in F.COMPLETE_RANK_SECTIONS.items()
        ],
        "complete_peak_sub_cells": list(F.COMPLETE_PEAK_SUB_CELLS),
        "baseline": {
            "novel_rank": "complete_rank（7.5.1.32 小说 11 项；唯一权威小说榜）",
            "legacy_app_rank": "app_rank（旧 65 榜；扩展研究层）",
            "legacy_web_rank": "web_rank（Web 阅读/新书榜；扩展研究层）",
            "new_category": "7.5.1.32 新分类页（6 频道 tab；男生 4 维度）",
            "community_square": "广场四 tab（综合/书荒/讨论/创作）",
            "book_circle": "书圈（单本书书圈 + 书圈广场）",
        },
        "community_square_tabs": F.COMMUNITY_SQUARE_TABS,
        "book_circle": {
            "feed_cell_id": F.BOOK_CIRCLE_FEED_CELL,
            "feed_route": "/reading/bookapi/bookmall/cell/change/v:version/?from=forum_double_col",
            "tabs": [
                {"tab": key, "label": spec["label"], "tab_type": spec["tab_type"]}
                for key, spec in F.BOOK_CIRCLE_TABS.items()
            ],
            "sorts": [
                {"sort": key, "label": spec["label"], "selected_items": spec["selected_items"]}
                for key, spec in F.BOOK_CIRCLE_SORTS.items()
            ],
            "square_tabs": [
                {"tab_type": 1, "name": "全部圈子"},
                {"tab_type": 3, "name": "最近浏览"},
                {"tab_type": 2, "name": "我订阅的"},
            ],
        },
        "tab_types": [{"label": label, "value": value} for label, value in TAB_TYPES],
        "app_sorts": [{"label": l, "value": v} for l, v in APP_SORT_OPTIONS],
        "app_statuses": [{"label": l, "value": v} for l, v in APP_STATUS_OPTIONS],
        "app_words": [{"label": l, "value": v} for l, v in APP_WORD_OPTIONS],
        "web_sorts": [{"label": l, "value": v} for l, v in WEB_SORT_OPTIONS],
    }


def api_categories(discovery, qs):
    source = qparam(qs, "source", "app")
    refresh = qrefresh(qs)
    if source == "app":
        discovery.ensure_device()
        mode = qparam(qs, "mode", "new")
        if mode == "new":
            tab_raw = qparam(qs, "tab", "")
            tab = int(tab_raw) if tab_raw not in (None, "") and str(tab_raw).isdigit() else None
            need_hot = qparam(qs, "needHot", "0") in ("1", "true", "yes")
            legacy = qparam(qs, "legacy", "0") in ("1", "true", "yes")
            return discovery.cached(
                ("app_cat_new", tab, need_hot, legacy), 300,
                lambda: discovery.client.app_category_front_new(
                    tab=tab, need_hot=need_hot, legacy=legacy),
                refresh=refresh)
        payload = discovery.cached(
            ("app_cat_front",), 600,
            lambda: discovery.client.app_category_front(), refresh=refresh)
        dim = qparam(qs, "dim", "")
        if dim:
            rows = [c for c in payload.get("categories") or []
                    if str(c.get("dim")) == dim or c.get("dim_name") == dim]
            payload = dict(payload)
            payload["categories"] = rows
            payload["dim_filter"] = dim
            payload["total"] = len(rows)
        return payload
    if source != "web":
        raise ApiError(400, "source 只能是 web 或 app")
    gender = qgender(qs, "gender", "male", False)
    rows = discovery.web_categories(gender, refresh=refresh)
    label = qparam(qs, "label", "主分类") or "主分类"
    if label != "all":
        rows = [c for c in rows if c.get("label") == label]
    return {
        "source": "web_category_tree",
        "gender": gender,
        "label_filter": label,
        "categories": rows,
        "total": len(rows),
    }


def api_app_rank(discovery, qs):
    rank = qparam(qs, "rank", "app_peak") or "app_peak"
    group = qparam(qs, "group", "") or None
    try:
        spec = F.FanqieClient.resolve_app_rank(rank, group)
    except F.FanqieError as exc:
        raise ApiError(400, str(exc))
    offset = qint(qs, "offset", 0, 0)
    limit = qint(qs, "limit", 30, 1, 100)
    page_index = qint(qs, "pageIndex", 0, 0)
    cat_raw = qparam(qs, "categoryId", "")
    if cat_raw in (None, ""):
        category_id = None
    else:
        try:
            category_id = int(cat_raw)
        except (TypeError, ValueError):
            raise ApiError(400, "categoryId 必须是整数")
        if category_id < 0:
            raise ApiError(400, "categoryId 必须 >= 0")
    session_id = qparam(qs, "sessionId", "") or None
    crt_raw = qparam(qs, "clientReqType", "")
    if crt_raw in (None, ""):
        client_req_type = None if spec.get("group") == "gift" else (1 if offset == 0 else 2)
    else:
        try:
            client_req_type = int(crt_raw)
        except ValueError:
            raise ApiError(400, "clientReqType 必须是整数")
    discovery.ensure_device()
    key = ("app_rank", spec.get("key") or rank, group, offset, limit, page_index,
           session_id, client_req_type, category_id)
    return discovery.cached(
        key, 45,
        lambda: discovery.client.app_rank_books(
            rank, group=group, offset=offset, limit=limit, page_index=page_index,
            session_id=session_id, client_req_type=client_req_type,
            category_id=category_id),
        refresh=qrefresh(qs))


def api_complete_rank(discovery, qs):
    """App 7.5.1.32 完整榜单（新 cell）；与 /api/ranks/app 的旧 65 榜分开。"""
    rank = qparam(qs, "rank", "complete_recommend") or "complete_recommend"
    section = qparam(qs, "section", "") or None
    try:
        spec = F.FanqieClient.resolve_complete_rank(rank, section=section)
    except F.FanqieError as exc:
        raise ApiError(400, str(exc))
    offset = qint(qs, "offset", 0, 0)
    limit = qint(qs, "limit", 30, 1, 100)
    pages = qint(qs, "pages", 1, 1, 10)
    sub_cell = qparam(qs, "subCell", "") or None
    session_id = qparam(qs, "sessionId", "") or None
    discovery.ensure_device()
    if pages > 1:
        key = ("app_complete_rank_pages", spec["key"], offset, limit, pages, sub_cell, session_id)
        try:
            return discovery.cached(
                key, 45,
                lambda: discovery.client.app_complete_rank_pages(
                    spec["key"], pages=pages, offset=offset, limit=limit,
                    sub_cell=sub_cell, session_id=session_id),
                refresh=qrefresh(qs))
        except F.PartialPageError as exc:
            return exc.result
    key = ("app_complete_rank", spec["key"], offset, limit, sub_cell, session_id)
    return discovery.cached(
        key, 45,
        lambda: discovery.client.app_complete_rank_books(
            spec["key"], offset=offset, limit=limit, sub_cell=sub_cell,
            session_id=session_id,
            client_req_type=(1 if offset == 0 else 2)),
        refresh=qrefresh(qs))


def api_author_works(discovery, qs):
    author_id = qparam(qs, "authorId", "") or qparam(qs, "author_id", "")
    if not author_id:
        raise ApiError(400, "缺少作者 authorId")
    author_id = str(author_id).strip()
    if not re.fullmatch(r"(?:2_)?\d{6,25}", author_id):
        raise ApiError(400, "authorId 应为数字 AuthorId 或 2_<AuthorId>")
    offset = qint(qs, "offset", 0, 0)
    limit = qint(qs, "limit", 10, 1, 50)
    discovery.ensure_device()
    return discovery.cached(
        ("app_author_works", author_id, offset, limit), 60,
        lambda: discovery.client.author_works(author_id, offset=offset, count=limit),
        refresh=qrefresh(qs))


def api_topics(discovery, qs):
    action = qparam(qs, "action", "rank") or "rank"
    discovery.ensure_device()
    if action == "rank":
        return discovery.cached(
            ("app_book_topics_rank",), 120,
            lambda: discovery.client.book_topics_rank(), refresh=qrefresh(qs))
    topic_id = qparam(qs, "topicId", "") or qparam(qs, "topic_id", "")
    if not topic_id:
        raise ApiError(400, "缺少话题 topicId")
    topic_id = str(topic_id).strip()
    if not topic_id.isdigit():
        raise ApiError(400, "topicId 必须是数字")
    if action == "detail":
        return discovery.cached(
            ("app_book_topic", topic_id), 120,
            lambda: discovery.client.book_topic_detail(topic_id), refresh=qrefresh(qs))
    if action != "posts":
        raise ApiError(400, "action 只能是 rank、detail 或 posts")
    offset = qint(qs, "offset", 0, 0)
    count = qint(qs, "count", 10, 1, 50)
    sort = qparam(qs, "sort", "smart_hot") or "smart_hot"
    if sort not in ("smart_hot", "latest"):
        raise ApiError(400, "sort 只能是 smart_hot 或 latest")
    session_id = qparam(qs, "sessionId", "") or None
    return discovery.cached(
        ("app_book_topic_posts", topic_id, offset, count, sort, session_id), 30,
        lambda: discovery.client.book_topic_posts(
            topic_id, offset=offset, count=count, sort=sort,
            session_id=session_id),
        refresh=qrefresh(qs))


def api_square(discovery, qs):
    """7.5.1.32 广场四 tab（bookmall/tab?from=community_square）。"""
    tab_raw = qparam(qs, "tab", "") or qparam(qs, "tab_type", "")
    tab_type = None
    if tab_raw not in (None, ""):
        key = str(tab_raw)
        if key not in F.COMMUNITY_SQUARE_TAB_MAP:
            raise ApiError(400, "tab 只支持 综合(40)、书荒(41)、讨论(42)、创作(43)")
        tab_type = F.COMMUNITY_SQUARE_TAB_MAP[key]
    offset = qint(qs, "offset", 0, 0)
    limit = qint(qs, "limit", 20, 1, 100)
    discovery.ensure_device()
    return discovery.cached(
        ("app_community_square", tab_type, offset, limit), 60,
        lambda: discovery.client.community_square(
            tab=tab_type, offset=offset, limit=limit),
        refresh=qrefresh(qs))


def api_forum(discovery, qs):
    """7.5.1.32 书圈：广场、圈子分页、单本书书圈与帖子流。"""
    action = qparam(qs, "action", "square") or "square"
    discovery.ensure_device()
    if action == "square":
        tab_raw = qparam(qs, "tab", "") or qparam(qs, "tab_type", "")
        tab_type = None
        if tab_raw not in (None, ""):
            mapping = {"1": 1, "全部圈子": 1, "3": 3, "最近浏览": 3, "2": 2, "我订阅的": 2}
            key = str(tab_raw)
            if key not in mapping:
                raise ApiError(400, "tab 只支持 1/全部圈子、3/最近浏览、2/我订阅的")
            tab_type = mapping[key]
        result = discovery.cached(
            ("app_forum_square",), 120,
            lambda: discovery.client.book_circle_square(tab_type=tab_type or 1),
            refresh=qrefresh(qs))
        if tab_type is not None:
            result = dict(result)
            result["cells"] = [
                c for c in result.get("cells") or []
                if str(c.get("tab_type")) == str(tab_type)
            ]
            result["tab_type"] = tab_type
        return result
    if action == "square_cell":
        tab_type = qint(qs, "tab_type", None)
        if tab_type is None:
            tab_raw = qparam(qs, "tab", "")
            mapping = {"1": 1, "全部圈子": 1, "3": 3, "最近浏览": 3, "2": 2, "我订阅的": 2}
            if tab_raw not in mapping:
                raise ApiError(400, "square_cell 需要 tab_type（或 tab）")
            tab_type = mapping[tab_raw]
        cell_id = qint(qs, "cell_id", None)
        cell_name = qparam(qs, "cell_name", "")
        if cell_id is None or not cell_name:
            raise ApiError(400, "square_cell 需要 cell_id 和 cell_name")
        offset = qint(qs, "offset", 0, 0)
        limit = qint(qs, "limit", 20, 1, 50)
        return discovery.cached(
            ("app_forum_square_cell", tab_type, cell_id, cell_name, offset, limit), 60,
            lambda: discovery.client.book_circle_square_cell(
                tab_type, cell_id, cell_name, offset=offset, limit=limit),
            refresh=qrefresh(qs))
    if action == "desc":
        book_id = qparam(qs, "book_id", "") or qparam(qs, "bookId", "")
        if not book_id or not book_id.isdigit():
            raise ApiError(400, "desc 需要数字 book_id")
        return discovery.cached(
            ("app_forum_desc", book_id), 120,
            lambda: discovery.client.book_circle_desc(book_id),
            refresh=qrefresh(qs))
    if action == "detail":
        forum_id = qparam(qs, "forum_id", "") or qparam(qs, "forumId", "")
        if not forum_id or not forum_id.isdigit():
            raise ApiError(400, "detail 需要数字 forum_id")
        return discovery.cached(
            ("app_forum_detail", forum_id), 120,
            lambda: discovery.client.book_circle_detail(forum_id),
            refresh=qrefresh(qs))
    if action == "feed":
        book_id = qparam(qs, "book_id", "") or qparam(qs, "bookId", "") or None
        forum_id = qparam(qs, "forum_id", "") or qparam(qs, "forumId", "") or None
        if not book_id and not forum_id:
            raise ApiError(400, "feed 需要 book_id 或 forum_id")
        tab_raw = qparam(qs, "tab", "recommend") or "recommend"
        if tab_raw not in F.BOOK_CIRCLE_TAB_MAP:
            raise ApiError(400, "tab 只支持 recommend/creation/author 或 推荐/创作/作者下场")
        tab = F.BOOK_CIRCLE_TAB_MAP[tab_raw]
        sort_raw = qparam(qs, "sort", "common") or "common"
        if sort_raw not in F.BOOK_CIRCLE_SORT_MAP:
            raise ApiError(400, "sort 只支持 common/hot/new 或 综合/最热/最新")
        sort = F.BOOK_CIRCLE_SORT_MAP[sort_raw]
        offset = qint(qs, "offset", 0, 0)
        limit = qint(qs, "limit", 10, 1, 50)
        return discovery.cached(
            ("app_forum_feed", book_id, forum_id, tab, sort, offset, limit), 60,
            lambda: discovery.client.book_circle_feed(
                book_id=book_id, forum_id=forum_id, tab=tab, sort=sort,
                offset=offset, limit=limit),
            refresh=qrefresh(qs))
    raise ApiError(400, "action 只能是 square、square_cell、desc、detail 或 feed")


def api_category_board(discovery, qs):
    query = (qparam(qs, "q", "") or "").strip()
    if not query:
        raise ApiError(400, "缺少分类名 q")
    offset = qint(qs, "offset", 0, 0)
    selected_items = qparam(qs, "selectedItems", "") or None
    search_source_id = qparam(qs, "searchSourceId", "") or None
    clicked_content = qparam(qs, "clickedContent", "auto") or "auto"
    discovery.ensure_device()
    return discovery.cached(
        ("app_category_board", query, offset, selected_items, search_source_id, clicked_content), 30,
        lambda: discovery.client.category_board(
            query, offset=offset, search_source_id=search_source_id,
            selected_items=selected_items, clicked_content=clicked_content),
        refresh=qrefresh(qs))


def api_web_rank(discovery, qs):
    gender = qgender(qs, "gender", "male", False)
    rank_type = qparam(qs, "rankType", "reading") or "reading"
    if rank_type not in ("reading", "new"):
        raise ApiError(400, "rankType 只能是 reading 或 new")
    category = qparam(qs, "category", "")
    if not category:
        raise ApiError(400, "缺少分类参数 category")
    offset = qint(qs, "offset", 0, 0)
    limit = qint(qs, "limit", 20, 1, 100)
    rank_version = qparam(qs, "rankVersion", "") or ""
    try:
        resolved = discovery.client.resolve_web_category(
            gender, category, label="主分类")
    except F.FanqieError as exc:
        raise ApiError(400, str(exc))
    key = ("web_rank", gender, rank_type, resolved["category_id"], offset, limit, rank_version)

    def load():
        result = discovery.client.web_rank_books(
            resolved["category_id"], gender=gender, rank_type=rank_type,
            offset=offset, limit=limit, rank_version=rank_version)
        result["resolved_category"] = resolved
        result["query"]["gender"] = "male" if result["query"].get("gender") == 1 else "female"
        return result

    return discovery.cached(key, 45, load, refresh=qrefresh(qs))


def api_category_books(discovery, qs):
    source = qparam(qs, "source", "app")
    if source not in ("app", "web"):
        raise ApiError(400, "source 只能是 app 或 web")
    category = qparam(qs, "category", "")
    if not category:
        raise ApiError(400, "缺少分类参数 category")
    gender = qgender(qs, "gender", "male", allow_neutral=(source == "app"))
    new_page = (source == "app" and
                qparam(qs, "categoryNewPage", "0") in ("1", "true", "yes"))

    if new_page:
        if not category.isdigit():
            raise ApiError(400, "新版 App 分类页的 category 必须是数字 category_id")
        category_id = int(category)
        resolved = {"category_id": category_id, "name": "", "label": "", "gender": gender}
    elif category.isdigit():
        category_id = int(category)
        resolved = {"category_id": category_id, "name": "", "label": "", "gender": gender}
    else:
        if gender == "neutral":
            raise ApiError(400, "按分类名称查询时必须指定 male 或 female")
        try:
            resolved = discovery.client.resolve_web_category(gender, category)
        except F.FanqieError as exc:
            raise ApiError(400, str(exc))
    category_id = resolved["category_id"]

    if source == "app":
        try:
            sort_by = qenum(qs, "sort", F.APP_SORTS, 0)
            status = qenum(qs, "status", F.APP_BOOK_STATUS, None)
            word_number = qenum(qs, "wordNumber", F.APP_WORD_NUMBER, None)
        except ValueError as exc:
            raise ApiError(400, str(exc))
        offset = qint(qs, "offset", 0, 0)
        limit = qint(qs, "limit", 20, 1, 100)
        genre_type = qint(qs, "genreType", 0, 0, 1000)
        sub_raw = qparam(qs, "subCategory", "")
        sub_category = None
        if sub_raw not in (None, ""):
            if not str(sub_raw).isdigit():
                raise ApiError(400, "subCategory 必须是数字")
            sub_category = str(sub_raw)
        extra = {}
        if new_page:
            ct_raw = qparam(qs, "categoryType", "")
            category_type = None
            if ct_raw not in (None, ""):
                try:
                    category_type = int(ct_raw)
                except ValueError:
                    raise ApiError(400, "categoryType 必须是整数")
            selected_items = qparam(qs, "selectedItems", "") or str(category_id)
            selected_front = (qparam(qs, "selectedItemFromFrontPage", "")
                              or selected_items)
            front_source = qparam(qs, "frontSource", "front_category") or "front_category"
            extra.update({
                "category_new_page": True,
                "category_type": category_type,
                "selected_items": selected_items,
                "selected_item_from_front_page": selected_front,
                "source": front_source,
            })
            algo_raw = qparam(qs, "algoType", "")
            if algo_raw not in (None, ""):
                try:
                    extra["algo_type"] = int(algo_raw)
                except ValueError:
                    raise ApiError(400, "algoType 必须是整数")
        discovery.ensure_device()
        key = ("cat_books_app", category_id, gender, genre_type, offset, limit,
               sort_by, status, word_number, sub_category, tuple(sorted(extra.items())))

        def load():
            result = discovery.client.category_books(
                category_id, gender=gender, genre_type=genre_type,
                offset=offset, limit=limit, sort_by=sort_by,
                book_status=status, word_number=word_number,
                sub_category_id=sub_category, **extra)
            result["resolved_category"] = resolved
            return result

        return discovery.cached(key, 45, load, refresh=qrefresh(qs))

    if gender == "neutral":
        raise ApiError(400, "Web 书库只支持 male 或 female")
    try:
        web_sort = qenum(qs, "sort", F.WEB_SORTS, 0)
    except ValueError as exc:
        raise ApiError(400, str(exc))
    page_index = qint(qs, "pageIndex", 0, 0)
    page_size = qint(qs, "pageSize", 18, 1, 100)
    creation_status = qint(qs, "creationStatus", -1, -1, 100)
    word_count = qint(qs, "wordCount", -1, -1, 100000000)
    book_type = qint(qs, "bookType", -1, -1, 1000)
    key = ("cat_books_web", category_id, gender, page_index, page_size,
           creation_status, word_count, book_type, web_sort)

    def load():
        result = discovery.client.web_library_books(
            category_id, gender=gender, page_index=page_index,
            page_count=page_size, creation_status=creation_status,
            word_count=word_count, book_type=book_type, sort=web_sort)
        result["resolved_category"] = resolved
        return result

    return discovery.cached(key, 45, load, refresh=qrefresh(qs))


def api_book_detail(discovery, qs):
    book_id = qparam(qs, "bookId", "") or qparam(qs, "book_id", "") or ""
    if not re.fullmatch(r"\d{6,}", book_id):
        raise ApiError(400, "无效书号")
    include = qparam(qs, "includeComments", "0") in ("1", "true", "yes")
    discovery.ensure_device()
    return discovery.cached(
        ("book_detail", book_id, include), 45,
        lambda: discovery.client.book_detail(book_id, include_comment_summary=include),
        refresh=qrefresh(qs))


def _normalize_comment_sort(raw):
    text = str(raw or "smart").strip().lower()
    if text in ("smart", "hot", "smart_hot", "1"):
        return "smart"
    if text in ("latest", "newest", "new", "time_desc", "3"):
        return "latest"
    raise ApiError(400, "sort 只支持 smart 或 latest")


def api_book_comments(discovery, qs):
    book_id = qparam(qs, "bookId", "") or qparam(qs, "book_id", "") or ""
    if not re.fullmatch(r"\d{6,}", book_id):
        raise ApiError(400, "无效书号")
    sort = _normalize_comment_sort(qparam(qs, "sort", "smart"))
    count = qint(qs, "count", 10, 1, 50)
    cursor = qparam(qs, "cursor", "") or "0"
    refresh = qparam(qs, "refresh", "0") in ("1", "true", "yes")
    discovery.ensure_device()
    return discovery.comment_page(book_id, count=count, cursor=cursor,
                                  sort=sort, refresh=refresh)


def api_book_overview(discovery, store, qs):
    """详情弹窗聚合接口：作品详情 + 首页书评 + 本地书架状态，一次 HTTP 往返。

    服务端并行加载详情与书评（两者各自仍走原有短 TTL 缓存）；任意一部分失败
    只写 detail_error/comments_error，不拖垮另一部分。refresh=1 同时绕过两者缓存。
    """
    book_id = qparam(qs, "bookId", "") or qparam(qs, "book_id", "") or ""
    if not re.fullmatch(r"\d{6,}", book_id):
        raise ApiError(400, "无效书号")
    sort = _normalize_comment_sort(qparam(qs, "sort", "smart"))
    count = qint(qs, "count", 10, 1, 50)
    cursor = qparam(qs, "cursor", "") or "0"
    refresh = qrefresh(qs)
    discovery.ensure_device()
    detail_qs = {"bookId": [book_id]}
    comment_qs = {"bookId": [book_id], "sort": [sort],
                  "count": [str(count)], "cursor": [cursor]}
    if refresh:
        detail_qs["refresh"] = ["1"]
        comment_qs["refresh"] = ["1"]

    def load_detail():
        return api_book_detail(discovery, detail_qs)

    def load_comments():
        return api_book_comments(discovery, comment_qs)

    payload = {
        "book_id": book_id,
        "source": "book_overview",
        "detail": None,
        "comments": None,
        "detail_error": None,
        "comments_error": None,
        "shelf_entry": None,
        "fetched_at": int(time.time()),
    }
    with ThreadPoolExecutor(max_workers=2) as pool:
        detail_future = pool.submit(load_detail)
        comments_future = pool.submit(load_comments)
        try:
            payload["detail"] = detail_future.result()
        except Exception as exc:  # partial failure is part of this API's contract
            payload["detail_error"] = public_diagnostic_text(exc, "读取详情失败")
        try:
            payload["comments"] = comments_future.result()
        except Exception as exc:
            payload["comments_error"] = public_diagnostic_text(exc, "读取书评失败")
    if store is not None:
        try:
            payload["shelf_entry"] = store.get_entry(book_id)
        except Exception:
            payload["shelf_entry"] = None
    if payload["detail"] is None and payload["comments"] is None:
        raise ApiError(502, payload["detail_error"] or payload["comments_error"] or "详情加载失败")
    return payload


def api_search(discovery, qs):
    query = qparam(qs, "q", "") or ""
    if not query.strip():
        raise ApiError(400, "缺少搜索词 q")
    if qparam(qs, "suggest", "0") in ("1", "true", "yes"):
        discovery.ensure_device()
        return discovery.cached(
            ("search_suggest", query), 120,
            lambda: discovery.client.search_suggest(query), refresh=qrefresh(qs))
    tab_raw = qparam(qs, "tabType", "3") or "3"
    if not str(tab_raw).isdigit():
        raise ApiError(400, "tabType 必须是数字（书籍=3）")
    offset = qint(qs, "offset", 0, 0)
    search_id = qparam(qs, "searchId", "") or None
    passback = qparam(qs, "passback", "")
    if passback == "":
        passback = None
    selected_items = qparam(qs, "selectedItems", "") or ""
    search_source_id = qparam(qs, "searchSourceId", "") or ""
    clicked_content = qparam(qs, "clickedContent", "") or ""
    discovery.ensure_device()
    key = ("search", query, int(tab_raw), offset, search_id, passback,
           selected_items, search_source_id, clicked_content)
    return discovery.cached(
        key, 30,
        lambda: discovery.client.search_books(
            query, tab_type=int(tab_raw), offset=offset,
            search_id=search_id, passback=passback,
            selected_items=selected_items or None,
            search_source_id=search_source_id or None,
            clicked_content=clicked_content or None),
        refresh=qrefresh(qs))


def api_recommend(discovery, qs):
    source = qparam(qs, "source", "home")
    refresh = qrefresh(qs)
    if source == "home":
        discovery.ensure_device()
        return discovery.cached(("recommend", "home"), 60,
                                lambda: discovery.client.bookmall_home(), refresh=refresh)
    if source == "plan":
        discovery.ensure_device()
        return discovery.cached(("recommend", "plan"), 60,
                                lambda: discovery.client.plan_books(), refresh=refresh)
    if source == "book":
        book_id = qparam(qs, "bookId", "") or ""
        if not re.fullmatch(r"\d{6,}", book_id):
            raise ApiError(400, "source=book 需要合法的 bookId")
        offset = qint(qs, "offset", 0, 0)
        limit = qint(qs, "limit", 10, 1, 50)
        session_id = qparam(qs, "sessionId", "") or None
        discovery.ensure_device()
        return discovery.cached(
            ("recommend", "book", book_id, offset, limit, session_id), 45,
            lambda: discovery.client.book_recommendations(
                book_id, offset=offset, limit=limit, session_id=session_id),
            refresh=refresh)
    if source != "tab":
        raise ApiError(400, "source 只能是 home、tab、plan 或 book")
    tab_raw = qparam(qs, "tabType", "")
    tab_type = None
    if tab_raw not in (None, ""):
        try:
            tab_type = F.parse_tagged_enum(tab_raw, F.APP_TAB_TYPES, "tabType")
        except ValueError as exc:
            raise ApiError(400, str(exc))
    discovery.ensure_device()
    return discovery.cached(
        ("recommend", "tab", tab_type), 60,
        lambda: discovery.client.bookmall_tabs(tab_type=tab_type), refresh=refresh)


# ---------------------------------------------------------------------------
# 本地书架
# ---------------------------------------------------------------------------
SHELF_BOOK_RE = re.compile(r"^/api/bookshelf/(\d{6,})$")
SHELF_OFFLINE_RE = re.compile(r"^/api/bookshelf/(\d{6,})/offline$")
SHELF_FILE_RE = re.compile(r"^/api/bookshelf/(\d{6,})/file$")


def _storage_hint(store, *parts):
    prefix = public_location(store.root)
    return "/".join(part for part in (prefix, *parts) if part and part != ".")


def api_bookshelf_list(store, qs):
    query = qparam(qs, "q", "") or ""
    books = store.list_books(query)
    return {"source": "local_bookshelf", "books": books, "count": len(books),
            "query": query, "store": _storage_hint(store, "shelf.json"),
            "storage_id": "local_bookshelf.index"}


def api_bookshelf_detail(discovery, store, book_id, qs):
    try:
        detail = store.get_detail(book_id)
    except ValueError as exc:
        raise ApiError(400, str(exc))
    if not detail:
        raise ApiError(404, "书架中没有这本书")
    if qrefresh(qs):
        try:
            live = discovery.client.book_detail(book_id)
            store.snapshot_book(live, raw=live.get("raw"), source="live_detail")
            fresh = store.get_detail(book_id)
            fresh["refreshed"] = True
            return fresh
        except (F.FanqieError, OA.OfficialError) as exc:
            detail["stale"] = True
            detail["refresh_error"] = public_diagnostic_text(exc, "刷新详情失败")
            return detail
    return detail


def api_bookshelf_add(discovery, store, data):
    if not isinstance(data, dict):
        raise ApiError(400, "请求体必须是 JSON 对象")
    try:
        book_id = store.validate_book_id(data.get("book_id"))
    except ValueError as exc:
        raise ApiError(400, str(exc))
    fallback = data.get("book") if isinstance(data.get("book"), dict) else None
    # Refresh the snapshot from the live App detail endpoint when possible.
    try:
        live = discovery.client.book_detail(book_id)
        entry = store.snapshot_book(live, raw=live.get("raw"), source="live_detail")
        return {"ok": True, "entry": entry, "source": "live_detail"}
    except (F.FanqieError, OA.OfficialError) as exc:
        existing = store.get_detail(book_id)
        if existing and existing.get("entry", {}).get("has_snapshot"):
            return {"ok": True, "entry": existing["entry"], "source": "existing_snapshot",
                    "warning": "上游详情暂不可用，保留本地已有快照：%s" % exc}
        if fallback is None:
            raise ApiError(502, "保存失败：上游详情不可用（%s），且未提供可保存的页面元数据" % exc)
        try:
            entry = store.add_metadata_fallback(fallback, source="client_metadata")
        except ValueError as exc2:
            raise ApiError(400, str(exc2))
        return {"ok": True, "entry": entry, "source": "client_metadata",
                "warning": "上游详情不可用，已保存页面已有元数据：%s" % exc}


def api_bookshelf_remove(store, book_id):
    try:
        removed = store.remove(book_id)
    except ValueError as exc:
        raise ApiError(400, str(exc))
    if not removed:
        raise ApiError(404, "书架中没有这本书")
    return {"ok": True, "removed": removed,
            "note": "已移除索引与元数据快照；已下载的离线 TXT 仍保留在原位置。"}


def api_bookshelf_offline(manager, store, book_id, data):
    try:
        entry = store.get_entry(book_id)
    except ValueError as exc:
        raise ApiError(400, str(exc))
    if not entry:
        raise ApiError(404, "请先把这本书加入书架，再保存离线全文")
    offline = entry.get("offline") or {}
    force = bool(data.get("force")) if isinstance(data, dict) else False
    if offline.get("status") in ("queued", "saving") and not force:
        raise ApiError(409, "该书正在后台离线保存，请稍候")
    if offline.get("status") == "ready" and not force:
        path, _ = store.offline_path(book_id, (manager.output_dir, store.root))
        if path:
            return {"ok": True, "already": True, "entry": entry, "job": None}
    # Mark queued before submit so the worker callback can only move it forward.
    store.mark_offline_queued(book_id)
    try:
        job = manager.submit([book_id], meta={"purpose": "bookshelf_offline", "book_id": book_id})
    except Exception as exc:
        store.mark_offline_failed(book_id, "提交离线任务失败：%s" % exc)
        raise
    entry = store.attach_offline_job(book_id, job["id"])
    return {"ok": True, "already": False, "entry": entry, "job": job}


def api_bookshelf_file(manager, store, book_id):
    path, entry = store.offline_path(book_id, (manager.output_dir, store.root))
    if not path:
        raise ApiError(404, "离线 TXT 尚未保存，或文件已被删除")
    offline = entry.get("offline") or {}
    filename = offline.get("file") or ("%s.txt" % book_id)
    return path, filename


# ---------------------------------------------------------------------------
# 下载队列
# ---------------------------------------------------------------------------
class DownloadManager:
    def __init__(self, output_dir, workers=1, on_item_done=None):
        self.output_dir = Path(output_dir).expanduser().resolve()
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._jobs = {}
        self._order = []
        self._on_item_done = on_item_done
        self._pool = ThreadPoolExecutor(max_workers=workers,
                                        thread_name_prefix="fanqie-download")

    def submit(self, book_ids, start=None, end=None, indent=True,
               overwrite=True, delay=0.4, meta=None):
        job_id = uuid.uuid4().hex
        created = int(time.time())
        items = [{
            "book_id": bid, "status": "queued", "fraction": 0.0,
        } for bid in book_ids]
        job = {
            "id": job_id,
            "status": "queued",
            "created_at": created,
            "started_at": None,
            "finished_at": None,
            "progress": 0,
            "total_books": len(book_ids),
            "done_books": 0,
            "failed_books": 0,
            "current_index": None,
            "current_book_id": None,
            "meta": dict(meta or {}),
            "options": {
                "start": start, "end": end, "indent": bool(indent),
                "overwrite": bool(overwrite), "delay": float(delay),
            },
            "items": items,
        }
        with self._lock:
            self._jobs[job_id] = job
            self._order.insert(0, job_id)
        self._pool.submit(self._run, job_id)
        return self.public(job_id)

    def _public(self, job):
        public = copy.deepcopy(job)
        for item in public.get("items") or []:
            item.pop("_path", None)
            item.pop("fraction", None)
            item.pop("chapters_done", None)
            item.pop("chapters_total", None)
            if isinstance(item.get("error"), str):
                item["error"] = public_diagnostic_text(item["error"], "下载失败")
        return public

    def public(self, job_id):
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                raise KeyError(job_id)
            return self._public(job)

    def list_jobs(self):
        with self._lock:
            return [self._public(self._jobs[job_id]) for job_id in self._order]

    def get_file(self, job_id, index):
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                raise KeyError(job_id)
            items = job.get("items") or []
            if index < 0 or index >= len(items):
                raise KeyError("item")
            item = copy.deepcopy(items[index])
        path = Path(item.get("_path") or "")
        if not path.is_file():
            raise KeyError("file")
        try:
            resolved = path.resolve()
            resolved.relative_to(self.output_dir)
        except (OSError, ValueError):
            raise KeyError("file")
        return resolved, item.get("file") or resolved.name

    def _run(self, job_id):
        with self._lock:
            job = self._jobs[job_id]
            job["status"] = "running"
            job["started_at"] = int(time.time())
            ids = [item["book_id"] for item in job["items"]]
            options = dict(job["options"])
            meta = copy.deepcopy(job.get("meta") or {})
        total = len(ids)
        for index, book_id in enumerate(ids):
            result = None
            with self._lock:
                item = job["items"][index]
                item["status"] = "running"
                item["fraction"] = 0.0
                job["current_index"] = index
                job["current_book_id"] = book_id

            def on_progress(done, total_chapters, index=index):
                fraction = (done / total_chapters) if total_chapters else 0.0
                with self._lock:
                    item = job["items"][index]
                    item["fraction"] = min(1.0, max(0.0, fraction))
                    item["chapters_done"] = done
                    item["chapters_total"] = total_chapters
                    job["progress"] = int(round(
                        sum(x.get("fraction", 0.0) for x in job["items"]) / total * 100))

            try:
                client = F.FanqieClient(timeout=60.0, retries=3,
                                        delay=options["delay"])
                result = client.download_book(
                    book_id, self.output_dir, start=options["start"],
                    end=options["end"], indent=options["indent"],
                    overwrite=options["overwrite"], on_progress=on_progress)
                with self._lock:
                    item = job["items"][index]
                    item.update({
                        "status": "done",
                        "fraction": 1.0,
                        "title": result.get("title") or book_id,
                        "author": result.get("author") or "",
                        "file": Path(result["path"]).name,
                        "_path": result["path"],
                        "chapters": result.get("chapters"),
                        "missing": result.get("missing") or [],
                        "chars": result.get("chars"),
                        "finished_at": int(time.time()),
                    })
                    job["done_books"] += 1
            except Exception as exc:  # 单本失败继续处理下一本
                with self._lock:
                    item = job["items"][index]
                    item.update({
                        "status": "failed",
                        "fraction": 1.0,
                        "error": public_diagnostic_text(exc, "下载失败"),
                        "finished_at": int(time.time()),
                    })
                    job["failed_books"] += 1
            if self._on_item_done is not None:
                try:
                    with self._lock:
                        item_snapshot = copy.deepcopy(job["items"][index])
                    self._on_item_done(book_id, "done" if result is not None else "failed",
                                       item_snapshot, result, meta)
                except Exception:
                    traceback.print_exc()

            with self._lock:
                job["progress"] = int(round(
                    sum(x.get("fraction", 0.0) for x in job["items"]) / total * 100))
                job["current_index"] = None
                job["current_book_id"] = None

        with self._lock:
            if job["failed_books"] == 0:
                job["status"] = "done"
            elif job["done_books"] == 0:
                job["status"] = "failed"
            else:
                job["status"] = "partial"
            job["progress"] = 100
            job["finished_at"] = int(time.time())


# ---------------------------------------------------------------------------
# HTTP 服务
# ---------------------------------------------------------------------------
class AppHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


_STATIC_CACHE = {}
_STATIC_CACHE_LOCK = threading.Lock()


def static_asset(path):
    """Read a static file once per (mtime_ns, size); precompute ETag + gzip body."""
    st = path.stat()
    key = str(path)
    with _STATIC_CACHE_LOCK:
        cached = _STATIC_CACHE.get(key)
    if cached and cached["mtime_ns"] == st.st_mtime_ns and cached["size"] == st.st_size:
        return cached
    body = path.read_bytes()
    asset = {
        "mtime_ns": st.st_mtime_ns,
        "size": st.st_size,
        "body": body,
        "gzip": gzip.compress(body, compresslevel=6) if len(body) >= 512 else None,
        "etag": '"%s"' % hashlib.sha256(body).hexdigest()[:24],
    }
    with _STATIC_CACHE_LOCK:
        _STATIC_CACHE[key] = asset
    return asset


def make_handler(discovery, manager, store, verbose=False):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "FanqieWeb/1.0"

        def log_message(self, fmt, *args):
            if verbose:
                sys.stderr.write("[web] " + (fmt % args) + "\n")

        def _send_json(self, status, payload):
            body = json.dumps(payload, ensure_ascii=False,
                              separators=(",", ":")).encode("utf-8")
            encoding = "gzip" if (len(body) >= 1024 and "gzip" in
                                  (self.headers.get("Accept-Encoding") or "").lower()) else ""
            if encoding:
                body = gzip.compress(body, compresslevel=5)
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            if encoding:
                self.send_header("Content-Encoding", encoding)
            self.send_header("Vary", "Accept-Encoding")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def _send_bytes(self, status, body, content_type,
                        extra_headers=None, cache="no-store"):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", cache)
            self.send_header("X-Content-Type-Options", "nosniff")
            if extra_headers:
                for key, value in extra_headers.items():
                    self.send_header(key, value)
            self.end_headers()
            self.wfile.write(body)

        def _send_text_error(self, status, message):
            body = message.encode("utf-8")
            self._send_bytes(status, body, "text/plain; charset=utf-8")

        def _read_json(self):
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                raise ApiError(400, "无效的 Content-Length")
            if length > 1024 * 1024:
                raise ApiError(413, "请求体过大")
            if length <= 0:
                return {}
            raw = self.rfile.read(length)
            try:
                data = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, ValueError):
                raise ApiError(400, "请求体不是有效 JSON")
            if not isinstance(data, dict):
                raise ApiError(400, "请求体必须是 JSON 对象")
            return data

        def _serve_static(self, relative, versioned=False):
            relative = relative.lstrip("/")
            if not relative:
                relative = "index.html"
            candidate = (WEB_DIR / relative).resolve()
            web_root = WEB_DIR.resolve()
            try:
                candidate.relative_to(web_root)
            except ValueError:
                self._send_text_error(404, "Not Found")
                return
            if not candidate.is_file():
                self._send_text_error(404, "Not Found")
                return
            content_type = mimetypes.guess_type(str(candidate))[0] or "application/octet-stream"
            if content_type.startswith("text/") or content_type in (
                "application/javascript", "image/svg+xml"
            ):
                content_type += "; charset=utf-8"
            asset = static_asset(candidate)
            use_gzip = bool(asset["gzip"]) and "gzip" in (self.headers.get("Accept-Encoding") or "").lower()
            etag = asset["etag"]
            tag = etag[:-1] + '-gz"' if use_gzip else etag
            # Versioned /static/...?v=... URLs are content-addressed by the query
            # parameter we bump on each release, so the browser may cache them for a year.
            # HTML entry points and unversioned assets always revalidate.
            cache = ("public, max-age=31536000, immutable" if versioned else "no-cache")
            inm = (self.headers.get("If-None-Match") or "").strip()
            if inm and (inm == "*" or tag in [part.strip() for part in inm.split(",")]):
                self.send_response(304)
                self.send_header("ETag", tag)
                self.send_header("Cache-Control", cache)
                self.send_header("Vary", "Accept-Encoding")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                return
            body = asset["gzip"] if use_gzip else asset["body"]
            extra = {"ETag": tag, "Vary": "Accept-Encoding"}
            if use_gzip:
                extra["Content-Encoding"] = "gzip"
            self._send_bytes(200, body, content_type, extra_headers=extra, cache=cache)

        def _serve_txt_file(self, path, filename):
            body = path.read_bytes()
            fallback = re.sub(r"[^A-Za-z0-9_.-]", "_", filename) or "book.txt"
            extra = {
                "Content-Disposition": (
                    "attachment; filename=\"%s\"; filename*=UTF-8''%s"
                    % (fallback, quote(filename, safe=""))
                )
            }
            self._send_bytes(200, body, "text/plain; charset=utf-8", extra)

        def _serve_job_file(self, job_id, item_index):
            try:
                path, filename = manager.get_file(job_id, item_index)
            except (KeyError, IndexError):
                self._send_json(404, {"error": "任务文件不存在或尚未生成"})
                return
            self._serve_txt_file(path, filename)

        def _dispatch(self, method):
            try:
                parsed = urlsplit(self.path)
                path = unquote(parsed.path)
                qs = parse_qs(parsed.query, keep_blank_values=True)

                if method == "GET" and path.startswith("/api/"):
                    match = JOB_FILE_RE.match(path)
                    if match:
                        self._serve_job_file(match.group(1), int(match.group(2)))
                        return
                    self._route_get_api(path, qs)
                    return
                if method == "POST" and path.startswith("/api/"):
                    self._route_post_api(path, qs)
                    return
                if method == "DELETE" and path.startswith("/api/"):
                    self._route_delete_api(path, qs)
                    return
                if method == "GET":
                    if path == "/":
                        self._serve_static("index.html")
                    elif path.startswith("/static/"):
                        self._serve_static(path[len("/static/"):], versioned=bool(qs.get("v")))
                    elif path in ("/favicon.svg", "/favicon.ico"):
                        self._serve_static("favicon.svg")
                    else:
                        self._send_text_error(404, "Not Found")
                    return
                self._send_json(405, {"error": "Method Not Allowed"})
            except ApiError as exc:
                self._send_json(exc.status, {"error": public_diagnostic_text(
                    exc.message, "请求失败")})
            except (F.FanqieError, OA.OfficialError) as exc:
                self._send_json(502, {"error": public_diagnostic_text(
                    exc, "请求失败")})
            except ValueError as exc:
                self._send_json(400, {"error": public_diagnostic_text(
                    exc, "请求失败")})
            except (BrokenPipeError, ConnectionResetError):
                pass
            except Exception:
                traceback.print_exc()
                try:
                    self._send_json(500, {"error": "服务器内部错误，请查看终端日志"})
                except OSError:
                    pass

        def _route_get_api(self, path, qs):
            if path == "/api/bookshelf":
                self._send_json(200, api_bookshelf_list(store, qs))
                return
            match = SHELF_FILE_RE.match(path)
            if match:
                path_obj, filename = api_bookshelf_file(manager, store, match.group(1))
                self._serve_txt_file(path_obj, filename)
                return
            match = SHELF_BOOK_RE.match(path)
            if match:
                self._send_json(200, api_bookshelf_detail(
                    discovery, store, match.group(1), qs))
                return
            if path == "/api/health":
                self._send_json(200, {"ok": True, "service": "fanqie-web",
                                      "version": "2.1", "time": int(time.time()),
                                      "cache": discovery.cache_stats()})
                return
            if path == "/api/meta":
                self._send_json(200, build_meta())
                return
            if path == "/api/categories":
                self._send_json(200, api_categories(discovery, qs))
                return
            if path == "/api/ranks/app":
                self._send_json(200, api_app_rank(discovery, qs))
                return
            if path == "/api/ranks/complete":
                self._send_json(200, api_complete_rank(discovery, qs))
                return
            if path == "/api/author/works":
                self._send_json(200, api_author_works(discovery, qs))
                return
            if path == "/api/topics":
                self._send_json(200, api_topics(discovery, qs))
                return
            if path == "/api/square":
                self._send_json(200, api_square(discovery, qs))
                return
            if path == "/api/forum":
                self._send_json(200, api_forum(discovery, qs))
                return
            if path == "/api/category-board":
                self._send_json(200, api_category_board(discovery, qs))
                return
            if path == "/api/ranks/web":
                self._send_json(200, api_web_rank(discovery, qs))
                return
            if path == "/api/category/books":
                self._send_json(200, api_category_books(discovery, qs))
                return
            if path == "/api/book/overview":
                self._send_json(200, api_book_overview(discovery, store, qs))
                return
            if path == "/api/book/comments":
                self._send_json(200, api_book_comments(discovery, qs))
                return
            if path == "/api/book":
                self._send_json(200, api_book_detail(discovery, qs))
                return
            if path == "/api/search":
                self._send_json(200, api_search(discovery, qs))
                return
            if path == "/api/recommend":
                self._send_json(200, api_recommend(discovery, qs))
                return
            if path == "/api/downloads":
                self._send_json(200, {"jobs": manager.list_jobs()})
                return
            match = JOB_RE.match(path)
            if match:
                try:
                    self._send_json(200, {"job": manager.public(match.group(1))})
                except KeyError:
                    self._send_json(404, {"error": "任务不存在"})
                return
            self._send_json(404, {"error": "API 不存在"})

        def _route_post_api(self, path, qs):
            if path == "/api/bookshelf":
                data = self._read_json()
                self._send_json(200, api_bookshelf_add(discovery, store, data))
                return
            match = SHELF_OFFLINE_RE.match(path)
            if match:
                data = self._read_json()
                self._send_json(202, api_bookshelf_offline(manager, store, match.group(1), data))
                return
            if path != "/api/downloads":
                self._send_json(404, {"error": "API 不存在"})
                return
            data = self._read_json()
            raw_ids = data.get("bookIds")
            if not isinstance(raw_ids, list) or not raw_ids:
                raise ApiError(400, "bookIds 必须是非空数组")
            book_ids = []
            for value in raw_ids:
                text = str(value).strip()
                if not re.fullmatch(r"\d{6,}", text):
                    raise ApiError(400, "无效书号：%s" % text)
                if text not in book_ids:
                    book_ids.append(text)
            if len(book_ids) > 30:
                raise ApiError(400, "一次最多加入 30 本")
            start = data.get("start")
            end = data.get("end")
            if start in ("", None):
                start = None
            else:
                try:
                    start = int(start)
                except (TypeError, ValueError):
                    raise ApiError(400, "start 必须是整数")
                if start < 1:
                    raise ApiError(400, "start 必须 >= 1")
            if end in ("", None):
                end = None
            else:
                try:
                    end = int(end)
                except (TypeError, ValueError):
                    raise ApiError(400, "end 必须是整数")
                if end < 1:
                    raise ApiError(400, "end 必须 >= 1")
            if start is not None and end is not None and end < start:
                raise ApiError(400, "end 不能小于 start")
            try:
                delay = float(data.get("delay", 0.4))
            except (TypeError, ValueError):
                raise ApiError(400, "delay 必须是数字")
            if not (0.2 <= delay <= 5.0):
                raise ApiError(400, "delay 必须在 0.2–5 秒之间")
            job = manager.submit(
                book_ids, start=start, end=end,
                indent=bool(data.get("indent", True)),
                overwrite=bool(data.get("overwrite", True)),
                delay=delay)
            self._send_json(202, {"job": job})

        def _route_delete_api(self, path, qs):
            match = SHELF_BOOK_RE.match(path)
            if match:
                self._send_json(200, api_bookshelf_remove(store, match.group(1)))
                return
            self._send_json(404, {"error": "API 不存在"})

        def do_GET(self):
            self._dispatch("GET")

        def do_POST(self):
            self._dispatch("POST")

        def do_DELETE(self):
            self._dispatch("DELETE")

        def do_HEAD(self):
            # 只用于简单探测；不实现正文输出
            self._send_json(405, {"error": "Method Not Allowed"})

    return Handler


def main(argv=None):
    parser = argparse.ArgumentParser(description="番茄小说本地 Web 界面")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--downloads", default=None,
                        help="下载 TXT 的输出目录（未传时用 FANQIE_DOWNLOAD_DIR，否则脚本旁 downloads/）")
    parser.add_argument("--bookshelf", default=None,
                        help="本地书架目录（未传时用 FANQIE_BOOKSHELF_DIR，否则脚本旁 bookshelf/）")
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument("--retries", type=int, default=3)
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument("--open", action="store_true", help="启动后用默认浏览器打开")
    args = parser.parse_args(argv)

    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass

    if not (1 <= args.port <= 65535):
        parser.error("--port 必须在 1..65535")

    downloads_dir, bookshelf_dir = resolve_runtime_dirs(args.downloads, args.bookshelf)
    discovery = Discovery(timeout=args.timeout, retries=args.retries)
    try:
        discovery.ensure_device()
    except Exception as exc:
        print("提示：匿名设备暂未注册成功，首次请求会重试：%s" % exc, file=sys.stderr)
    store = BookshelfStore(bookshelf_dir)

    def on_item_done(book_id, status, item, result, meta):
        if (meta or {}).get("purpose") != "bookshelf_offline":
            return
        if status == "done" and result:
            store.mark_offline_done(book_id, result.get("path"), result)
        else:
            store.mark_offline_failed(book_id, item.get("error") or "离线保存失败")

    manager = DownloadManager(downloads_dir, on_item_done=on_item_done)
    handler = make_handler(discovery, manager, store, verbose=args.verbose)
    server = AppHTTPServer((args.host, args.port), handler)
    url = "http://%s:%d/" % ("127.0.0.1" if args.host in ("0.0.0.0", "::") else args.host, args.port)
    print("番茄小说 Web 界面已启动：%s" % url, flush=True)
    print("按 Ctrl+C 停止服务。下载任务保存在：%s" % manager.output_dir, flush=True)
    print("本地书架保存在：%s" % store.root, flush=True)
    if args.open:
        try:
            webbrowser.open(url)
        except Exception:
            pass
    try:
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        print("\n正在停止服务...", file=sys.stderr)
    finally:
        server.shutdown()
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
