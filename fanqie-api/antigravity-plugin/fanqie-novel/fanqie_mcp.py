#!/usr/bin/env python3
"""番茄小说接口的本地 MCP stdio 服务（只用 Python 标准库）。

用法（由 MCP 客户端启动，stdin/stdout 传输逐行 JSON-RPC）：
  python -X utf8 fanqie_mcp.py

也可以直接进行一次 initialize / tools/list / tools/call 自检，见 tests/test_mcp.py。
服务只提供匿名可用的 App/Web 数据接口，不包含登录态能力。
"""
from __future__ import annotations

import json
import os
import re
import socket
import sys
import time
import traceback
from collections import Counter
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import fanqie_api as F  # noqa: E402
import detail_projection as DP  # noqa: E402
from agent_exports import ExportStore, SnapshotError  # noqa: E402
from bookshelf_store import BookshelfStore  # noqa: E402
from download_jobs import JobManager, JobError  # noqa: E402
from fanqie_paths import (  # noqa: E402
    BOOKSHELF_ENV, DOWNLOAD_ENV, public_diagnostic_text, public_location,
    resolve_dir,
)

SERVER_NAME = "fanqie-api"
SERVER_VERSION = "0.6.0"
BATCH_DETAIL_BUDGET_SECONDS = 120.0
# The DSH bundle allows 600s per tool call.  Reserve time for one worst-case
# client request (30s timeout x 4 attempts plus backoff) before starting each
# page, and keep a further margin for serialization/cleanup.
PAGINATION_BUDGET_SECONDS = 540.0
PAGINATION_REQUEST_RESERVE_SECONDS = 125.0
# 2025-11-25 等为旧版 SDK 可协商的稳定协议；新 SDK 会先发 server/discover 探测，
# 本服务对它返回 -32601，客户端会按规范回退到这些 legacy 版本。
SUPPORTED_PROTOCOLS = (
    "2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05", "2024-10-07",
)
DEFAULT_PROTOCOL = "2025-06-18"
INSTRUCTIONS = (
    "Anonymous Fanqie novel API (rankings, categories, search, book details, "
    "book reviews/rating counts, recommendations, TXT download). Call `catalog` "
    "first to discover rank keys, groups and hints. `book_comments` returns "
    "score_count (点评人数), comment_count (书评条数) and concrete reviews; "
    "`book_detail` also includes created_at/updated_at and optional counts. "
    "Prefer detail='brief' for lists. Pagination is stateful for some sources: "
    "pass back next_offset/session_id (rank, recommendations), search_id+passback+offset "
    "(search), or next_cursor (book_comments). Data is live and dynamic. "
    "`local_bookshelf` manages a local persistent shelf (list/add/get/remove/save_offline), "
    "saving metadata snapshots locally before a title may disappear. "
    "Respect copyright; personal backup/study only."
)

DEBUG = bool(os.environ.get("FANQIE_MCP_DEBUG"))
_DEVICE_CLIENT = None
_SHELF_STORE = None
_EXPORT_STORE = None
_JOB_MANAGER = None


def log(*parts):
    if DEBUG:
        print("[fanqie-mcp]", *parts, file=sys.stderr, flush=True)


def get_client():
    global _DEVICE_CLIENT
    if _DEVICE_CLIENT is None:
        _DEVICE_CLIENT = F.FanqieClient(timeout=30.0, retries=3, delay=0.4)
    return _DEVICE_CLIENT


def get_shelf_store():
    global _SHELF_STORE
    if _SHELF_STORE is None:
        # Shared config (relative to process cwd) then the historical MCP
        # default next to the server script.  There is no explicit shelf-dir
        # parameter in the MCP contract.
        root = resolve_dir(None, env_name=BOOKSHELF_ENV,
                           default=BASE_DIR / "bookshelf")
        _SHELF_STORE = BookshelfStore(root)
    return _SHELF_STORE


def get_export_store():
    global _EXPORT_STORE
    if _EXPORT_STORE is None:
        root = resolve_dir(None, env_name="FANQIE_EXPORT_DIR",
                           default=BASE_DIR / "exports")
        _EXPORT_STORE = ExportStore(root)
    return _EXPORT_STORE


def get_job_manager():
    global _JOB_MANAGER
    if _JOB_MANAGER is None:
        root = resolve_dir(None, env_name="FANQIE_JOB_DIR",
                           default=BASE_DIR / "jobs")
        _JOB_MANAGER = JobManager(
            root, client_factory=lambda: F.FanqieClient(timeout=30, retries=3, delay=0.4))
    return _JOB_MANAGER


def _returned_books(out):
    """Return only the shaped ``books`` rows actually exposed to the caller."""
    books = out.get("books")
    return books if isinstance(books, list) else []


def _maybe_export(out, rows, source, partial=False, failed_pages=None,
                  failed_items=None, partial_items=None, unknown_remaining=None):
    """Create an export snapshot from rows the caller actually received.

    List responses must pass ``_returned_books(out)`` (the post-``_shape_books``
    rows), never the pre-shaping internal books: a brief response must not
    reappear in a snapshot/export with fields it never returned.  Only the
    batch response passes projection rows built from its returned items.
    """
    summary = out.get("page_summary") or {}
    if failed_pages is None and summary.get("failed_page") is not None:
        failed_pages = 1
    snapshot, error = get_export_store().create_snapshot(
        source=source,
        observed_at=(out.get("observed_at") or summary.get("observed_at")
                      or _observed_at()),
        rows=rows, partial=partial, failed_pages=failed_pages,
        failed_items=failed_items, partial_items=partial_items,
        unknown_remaining=unknown_remaining,
    )
    if snapshot is not None:
        out["export_snapshot"] = snapshot
    elif error is not None:
        out["export_snapshot_error"] = error


def _list_resume(params):
    """Omit absent optional inputs. Explicit null is invalid for MCP scalars."""
    if params is None:
        return None
    return {k: v for k, v in params.items()
            if v is not None and not (k == "session_id" and v == "")}


def _export_single_page(out, source, partial=False):
    rows = _returned_books(out)
    pagination = out.get("pagination") or {}
    has_more = bool(out.get("has_more", pagination.get("has_more")))
    resume = _list_resume(out.get("resume")) if has_more else None
    if (has_more and isinstance(resume, dict)
            and "page_index" not in resume and resume.get("offset") is None):
        # has_more=true without a next offset is not a safely resumable page.
        resume = None
    if has_more and resume is None:
        stop_reason, partial = "missing_state", True
    else:
        stop_reason = "page_limit" if has_more else "exhausted"
    summary = _page_summary(
        1, 1, len(rows), 0, len(rows), stop_reason, partial,
        resume=resume, source=source)
    out["page_summary"] = summary
    # One authoritative continuation object: top-level resume mirrors the
    # page_summary (null when exhausted / missing next state).
    out["resume"] = summary["resume"]
    _maybe_export(out, rows, source, partial)


def _download_dir(explicit=None):
    """Resolve a TXT directory: explicit > FANQIE_DOWNLOAD_DIR > mcp/downloads.

    Relative explicit ``output_dir`` values keep the documented MCP meaning
    (relative to the server/package directory).  A relative shared env value
    is anchored at the process working directory, as documented in README.
    """
    return resolve_dir(explicit, env_name=DOWNLOAD_ENV,
                       default=BASE_DIR / "downloads",
                       explicit_base=BASE_DIR)


class ToolInputError(ValueError):
    """工具参数错误（返回 isError 结果，不中断 MCP 连接）。"""


class ToolResultError(Exception):
    """结构化工具错误：content 仍为可解析的完整业务 JSON。"""

    def __init__(self, payload):
        super().__init__("structured tool error")
        self.payload = payload


# ---------------------------------------------------------------------------
# 参数校验
# ---------------------------------------------------------------------------
def _check_args(args, allowed):
    if not isinstance(args, dict):
        raise ToolInputError("arguments 必须是 JSON 对象")
    unknown = [k for k in args if k not in allowed]
    if unknown:
        raise ToolInputError("未知参数：%s；支持：%s" % (
            "、".join(unknown), "、".join(allowed)))


def _is_absent(args, name):
    return name not in args or args.get(name) is None


def _arg_required_text(args, name):
    if _is_absent(args, name):
        raise ToolInputError("缺少必填参数：%s" % name)
    value = args.get(name)
    if not isinstance(value, str) or not value.strip():
        raise ToolInputError("%s 必须是非空字符串" % name)
    return value.strip()


def _arg_text(args, name, default=None, allowed=None, allow_empty=False):
    if _is_absent(args, name):
        return default
    value = args.get(name)
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise ToolInputError("%s 必须是字符串" % name)
    text = str(value).strip()
    if not text and not allow_empty:
        raise ToolInputError("%s 不能为空" % name)
    if allowed is not None and text not in allowed:
        raise ToolInputError("%s 必须是以下之一：%s" % (name, "、".join(allowed)))
    return text


def _arg_scalar_text(args, name, default=None):
    """接受字符串或整数并转成字符串（分类 ID、selected_items 等）。"""
    if _is_absent(args, name):
        return default
    value = args.get(name)
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise ToolInputError("%s 必须是字符串或整数" % name)
    text = str(value).strip()
    if not text:
        raise ToolInputError("%s 不能为空" % name)
    return text


def _arg_opaque_text(args, name, default=None):
    """Accept a non-empty opaque string/integer token without normalizing it."""
    if name not in args:
        return default
    value = args[name]
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise ToolInputError("%s 必须是字符串或整数" % name)
    text = str(value)
    if text == "":
        raise ToolInputError("%s 不能为空" % name)
    return text


def _arg_int(args, name, default=None, minimum=None, maximum=None):
    if _is_absent(args, name):
        return default
    value = args.get(name)
    if isinstance(value, bool):
        raise ToolInputError("%s 必须是整数" % name)
    if isinstance(value, int):
        number = value
    elif isinstance(value, float) and value.is_integer():
        number = int(value)
    elif isinstance(value, str) and re.fullmatch(r"[+-]?\d+", value.strip()):
        number = int(value.strip())
    else:
        raise ToolInputError("%s 必须是整数" % name)
    if minimum is not None and number < minimum:
        raise ToolInputError("%s 必须 >= %s" % (name, minimum))
    if maximum is not None and number > maximum:
        raise ToolInputError("%s 必须 <= %s" % (name, maximum))
    return number


def _arg_strict_int(args, name, default=None, minimum=None, maximum=None):
    """Strict JSON integer for new controls; explicit null is invalid."""
    if name not in args:
        return default
    value = args[name]
    if isinstance(value, bool) or not isinstance(value, int):
        raise ToolInputError("%s 必须是 JSON 整数" % name)
    if minimum is not None and value < minimum:
        raise ToolInputError("%s 必须 >= %s" % (name, minimum))
    if maximum is not None and value > maximum:
        raise ToolInputError("%s 必须 <= %s" % (name, maximum))
    return value


def _arg_strict_bool(args, name, default=None):
    """Strict JSON boolean for new controls; explicit null is invalid."""
    if name not in args:
        return default
    value = args[name]
    if not isinstance(value, bool):
        raise ToolInputError("%s 必须是 true 或 false" % name)
    return value


def _arg_bool(args, name, default=False):
    if _is_absent(args, name):
        return default
    value = args.get(name)
    if not isinstance(value, bool):
        raise ToolInputError("%s 必须是 true 或 false" % name)
    return value


def _arg_choice(args, name, choices, default=None):
    return _arg_text(args, name, default=default, allowed=choices)


def _parse_tagged(args, name, mapping, default=None):
    if _is_absent(args, name):
        return default
    value = args.get(name)
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise ToolInputError("%s 必须是字符串或整数" % name)
    try:
        return F.parse_tagged_enum(str(value), mapping, name)
    except Exception as exc:
        raise ToolInputError("%s 取值无效：%s" % (name, exc))


# ---------------------------------------------------------------------------
# 结果整形
# ---------------------------------------------------------------------------
BRIEF_FIELDS = (
    "book_id", "title", "author", "category", "status", "score",
    "word_count_text", "read_count_text", "rank",
)


def _brief_book(book):
    out = {}
    for key in BRIEF_FIELDS:
        value = book.get(key)
        if value not in (None, ""):
            out[key] = value
    if not out.get("book_id") and book.get("book_id") is not None:
        out["book_id"] = str(book["book_id"])
    return out


def _shape_books(books, detail):
    items = [b for b in (books or []) if isinstance(b, dict)]
    if detail == "full":
        return items
    return [_brief_book(b) for b in items]


def _shape_modules(modules, detail):
    out = []
    for module in modules or []:
        books = module.get("books") or []
        if not books:
            continue
        out.append({
            "name": str(module.get("name") or ""),
            "books": _shape_books(books, detail),
        })
    return out


def _pagination(result):
    keys = ("has_more", "next_offset", "session_id", "offset", "limit",
            "page_index", "pages_fetched")
    out = {}
    for key in keys:
        if result.get(key) is not None:
            out[key] = result.get(key)
    return out


# ---------------------------------------------------------------------------
# 工具实现
# ---------------------------------------------------------------------------
APP_NEW_TABS = {
    "女生": 0, "男生": 1, "出版": 2, "有声": 3, "听书": 3, "视频": 4, "漫画": 5,
    "短剧": 6, "全部": 8, "经典": 9, "知识": 10, "漫剧": 11,
}
SEARCH_TABS = {
    "综合": 1, "听书": 2, "书籍": 3, "社区": 4, "全文": 5, "用户": 6,
    "漫画": 8, "短剧": 11, "买书": 13, "漫剧": 19,
}


def _display_groups():
    labels = {k: v.get("label", k) for k, v in F.APP_RANK_GROUPS.items()}
    labels["gift"] = "礼物榜"
    order = ("male", "female", "pub", "gift", "audio_male", "audio_female",
             "knowledge", "classic", "special", "category")
    return [(g, labels.get(g, g)) for g in order]


def tool_catalog(args):
    _check_args(args, ())
    ranks = F.FanqieClient.app_rank_catalog()
    counts = Counter(row.get("group") for row in ranks)
    groups = [{"group": g, "label": label, "count": counts.get(g, 0)}
              for g, label in _display_groups() if counts.get(g, 0)]
    complete_ranks = F.FanqieClient.app_complete_rank_catalog()
    complete_compact = []
    for row in complete_ranks:
        complete_compact.append({
            "key": row.get("key"), "group": row.get("group"),
            "section": row.get("section"), "section_label": row.get("section_label"),
            "label": row.get("label"), "algo_type": row.get("algo_type"),
            "kind": row.get("kind"), "nested": bool(row.get("nested")),
            "baseline": bool(row.get("baseline")),
            "scope": row.get("scope"),
        })
    compact_ranks = []
    for row in ranks:
        item = {
            "key": row.get("key"), "group": row.get("group"),
            "label": row.get("label"), "algo_type": row.get("algo_type"),
        }
        if row.get("default_category_id") is not None:
            item["default_category_id"] = row.get("default_category_id")
        compact_ranks.append(item)
    return {
        "server": {"name": SERVER_NAME, "version": SERVER_VERSION, "transport": "stdio"},
        "counts": {
            "app_ranks": len(ranks), "groups": len(groups),
            "complete_ranks": len(complete_ranks),
            "complete_novel_ranks": sum(1 for row in complete_ranks if row.get("baseline")),
            "complete_pub_ranks": sum(1 for row in complete_ranks if not row.get("baseline")),
            "app_new_tabs": len(APP_NEW_TABS), "search_tabs": len(SEARCH_TABS),
            "community_square_tabs": len(F.COMMUNITY_SQUARE_TABS),
            "book_circle_tabs": len(F.BOOK_CIRCLE_TABS),
        },
        "baseline": {
            "novel_rank": "complete_rank（7.5.1.32 小说 11 项；唯一权威小说榜）",
            "legacy_app_rank": "app_rank（旧 65 榜；扩展研究层，不作默认竞争榜）",
            "legacy_web_rank": "web_rank（Web 阅读/新书榜；扩展研究层，不作默认竞争榜）",
            "new_category": "categories(source=app_new)（7.5.1.32 新分类页）",
            "community_square": "community_square（广场四 tab：综合/书荒/讨论/创作）",
            "book_circle": "book_circle（单本书书圈 + 书圈广场）",
        },
        "app_rank_groups": groups,
        "app_ranks": compact_ranks,
        "complete_ranks": complete_compact,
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
        "recommend_sources": [
            {"source": "home", "description": "App 书城首页模块（排行榜/高分佳作/猜你喜欢）"},
            {"source": "tab", "description": "底部 Tab 推荐流，可选 tab_type"},
            {"source": "plan", "description": "新书首秀（plan/v1）"},
            {"source": "book", "description": "按书推荐（reader/recommend/book），支持 offset"},
        ],
        "recommend_tab_types": sorted({str(v) for v in F.APP_TAB_TYPES.values()}, key=int),
        "web_rank_types": ["reading", "new"],
        "web_genders": ["male", "female"],
        "app_category_sources": ["app_new", "app_legacy", "web"],
        "app_new_tabs": APP_NEW_TABS,
        "search_tabs": SEARCH_TABS,
        "book_comment_sorts": [
            {"value": "smart", "description": "智能热门书评；返回点评人数 score_count、书评条数 total 及书评列表"},
            {"value": "latest", "description": "最新书评；只取书评列表，不返回统计（统计字段为 null）"},
        ],
        "book_detail_fields": [
            "score", "score_count", "score_text", "comment_count",
            "created_at", "updated_at", "updated_at_source",
            "last_chapter_update_at", "first_online_at", "finished_at",
        ],
        "book_detail_projection_fields": sorted(DP.ALLOWED_FIELDS),
        "batch_book_detail_defaults": list(DP.DEFAULT_BATCH_FIELDS),
        "hints": [
            "App 榜单 rank 传 key（推荐 app_recommend、完本 app_completed、经典·名著 classic_classics、分类·新书 category_new_108 ...）。旧 65 榜是扩展研究层，不作默认小说榜。",
            "分类子榜 108/116/135 默认 category_id=37（穿越）；显式传 category_id=0 可能为空。",
            "App 榜单翻页：pages=1 返回 next_offset/session_id；下一次传 offset=next_offset 和 session_id；或增大 pages。无损翻页请保持 limit=30；limit 更小只会截断服务端按 30 本切好的当页，next_offset 仍按 30 前进。",
            "Web 榜单/书库需先选主分类；可用 categories(source=web) 查 ID/名称；Web 榜单仅作扩展研究层。",
            "搜索翻页必须带上一页返回的 search_id 与 passback；只传 offset 会重复第一页。",
            "App 7.5.1.32 当前小说榜基线用 complete_rank：cell 7098235271900037133；小说 11 项（推荐/完本/新书/书友/追更/黑马/巅峰/书荒/礼物/阅读/作者）是唯一权威小说榜；出版 7 项仅保留为兼容/扩展，不属于网络小说基线。旧 65 榜继续用 app_rank 作为扩展研究层；Web 榜单继续用 web_rank 作为扩展研究层。complete_rank(mode='catalog') 列出全部 key 并标 baseline/scope；rank='complete_author' 返回 authors，rank='complete_topic' 返回 topics；巅峰榜用 sub_cell=月榜/男生榜/女生榜。",
            "搜索筛选传 selected_items（逗号分隔 selector_item_id，来自 search 的 selector_rows）；分类榜=先 search(mode='suggest') 取 category_suggestions[].search_source_id，再 search(mode='books', query=分类名, search_source_id=..., clicked_content='auto')。",
            "作者作品用 author_works(author_id=AuthorId 或 2_AuthorId)；旧书荒榜/话题/帖子用 book_topics(action=rank|detail|posts)。书荒榜是 14 个话题，不是书籍榜。",
            "新分类页：categories(source=app_new) 默认新分类页；7.5.1.32 当前 6 个频道 tab（男生/女生/听书/出版/短剧/漫画），男生 4 个维度（热门/主题/角色/情节）；指定 dimension 获取原子；把原子的 category_id/category_type/selected_items/selected_item_from_front_page 传给 app_category_books(new_page=true, ...)。旧模式用 new_page=false。",
            "广场四 tab 用 community_square(tab=综合|书荒|讨论|创作)：bookmall/tab?from=community_square，tab_type 40-43；不是书圈 forum/square。",
            "书圈用 book_circle(action=square|square_cell|desc|detail|feed)：书圈广场 forum/square；单本书 book_id 经 forum/desc 找 forum_id；帖子流 7.5.1.32 走 bookmall/cell/change?from=forum_double_col，tab=推荐/创作/作者下场（tab_type 54/50/51），推荐下 sort=综合/最热/最新 对应 selected_items=recommend_common/hot/create_time；不是 forum/get_mixed。",
            "书籍详情 include_raw=true 才会返回 218 个字段原文；默认还会附带点评人数/书评条数（include_comments=false 可关闭）。指定 fields 时仅允许 book_id/fields/include_comments，按字段推导是否请求书评统计。",
            "batch_book_detail 接受 1--20 个字符串书号，按首次出现顺序去重并记录 input_indices；fields 省略使用默认组，显式 include_comments=false 从默认组移除统计。全批失败仍返回可解析批量 JSON。",
            "书评：book_comments 默认 sort=smart 返回统计；续页把上一页 next_cursor 传回 cursor。sort=latest 不返回统计。comment_count 是书评条数（接口 total），score_count 是点评人数（extra.score_cnt），两者不是同一指标。",
            "download_book 会写入本地文件，整本可能耗时数分钟。",
            "local_bookshelf 是本地持久化书架（索引 shelf.json + snapshots/；位置按显式启动配置 > FANQIE_BOOKSHELF_DIR > 服务旁默认 bookshelf/ 解析，相对环境值基于进程 cwd）：action=list/add/get/remove/save_offline；加入时保存完整元数据快照，save_offline 再下载 TXT 并关联；失败时 status=failed 且 last_success 保留上次成功文件信息，不把失败冒充成功；不访问他人书架，也不能读取未公开的下架内容。",
            "数据是匿名动态下发的；榜单/推荐/书评会随时间与设备变化，只用于个人学习、研究与备份。",
        ],
    }


def tool_app_rank(args):
    _check_args(args, (
        "rank", "group", "offset", "limit", "pages", "page_index",
        "category_id", "session_id", "detail", "include_categories",
        "prepare_export",
    ))
    rank = _arg_required_text(args, "rank")
    group = _arg_text(args, "group", allowed=(
        "male", "female", "pub", "gift", "audio_male", "audio_female",
        "knowledge", "classic", "special", "category",
    ))
    offset = _arg_int(args, "offset", default=0, minimum=0)
    limit = _arg_int(args, "limit", default=30, minimum=1, maximum=100)
    pages = _arg_strict_int(args, "pages", default=1, minimum=1, maximum=10)
    page_index = _arg_int(args, "page_index", default=0, minimum=0)
    category_id = _arg_int(args, "category_id", default=None, minimum=0)
    session_id = _arg_opaque_text(args, "session_id", default=None)
    detail = _arg_choice(args, "detail", ("brief", "full"), default="brief")
    include_categories = _arg_bool(args, "include_categories", True)
    prepare_export = _arg_strict_bool(args, "prepare_export", False)
    client = get_client()
    if pages == 1:
        result = client.app_rank_books(
            rank, group=group, offset=offset, limit=limit,
            page_index=page_index, category_id=category_id,
            session_id=session_id,
            client_req_type=(1 if offset == 0 else 2),
        )
    else:
        try:
            result = client.app_rank_pages(
                rank, group=group, pages=pages, offset=offset, limit=limit,
                page_index=page_index, session_id=session_id,
                category_id=category_id,
            )
        except F.PartialPageError as exc:
            result = exc.result
    books = result.get("books") or []
    out = {
        "source": "app_rank",
        "rank": result.get("rank") or {"key": rank, "group": group},
        "category_id": result.get("category_id"),
        "books": _shape_books(books, detail),
        "count": len(books),
        "pagination": _pagination(result),
        "note": result.get("warning"),
    }
    if include_categories:
        out["categories"] = result.get("categories") or []
    if pages > 1 or prepare_export:
        summary = result.get("page_summary")
        if summary is None:
            has_more = bool(result.get("has_more"))
            next_offset = result.get("next_offset")
            resume = None
            # Gift ranks advance by page number, even when group was inferred
            # from the rank key. The endpoint never returns next_offset.
            if has_more and out["rank"].get("group") == "gift":
                resume = {
                    "rank": out["rank"].get("key") or rank, "group": "gift",
                    "offset": offset, "limit": limit, "page_index": page_index + 1,
                }
            elif has_more and next_offset is not None:
                resume = {
                    "rank": rank, "group": group, "offset": next_offset,
                    "limit": limit, "session_id": result.get("session_id"),
                    "category_id": category_id, "page_index": page_index,
                }
            if not has_more:
                stop = "exhausted"
            elif not books:
                stop, resume = "empty_page", None
            elif resume is None:
                stop = "missing_state"
            else:
                stop = "page_limit"
            summary = _page_summary(
                1, 1, len(books), 0, len(books), stop,
                has_more and resume is None, resume=resume, source="app_rank")
        else:
            summary = dict(summary)
            summary.setdefault("source", "app_rank")
            summary.setdefault("observed_at", _observed_at())
        resume = _list_resume(summary.get("resume"))
        if resume is not None:
            if detail != "brief":
                resume["detail"] = detail
            if not include_categories:
                resume["include_categories"] = False
        summary["resume"] = resume
        out["page_summary"] = summary
        if prepare_export:
            _maybe_export(out, _returned_books(out), "app_rank",
                          summary.get("partial", False))
    return out


def tool_web_rank(args):
    _check_args(args, ("category", "gender", "rank_type", "offset", "limit",
                       "rank_version", "detail", "prepare_export"))
    category_raw = _arg_scalar_text(args, "category", default=None)
    if category_raw is None:
        raise ToolInputError("缺少必填参数：category")
    gender = _arg_choice(args, "gender", ("male", "female"), default="male")
    rank_type = _arg_choice(args, "rank_type", ("reading", "new"), default="reading")
    offset = _arg_int(args, "offset", default=0, minimum=0)
    limit = _arg_int(args, "limit", default=20, minimum=1, maximum=100)
    rank_version = _arg_text(args, "rank_version", default="", allow_empty=True)
    detail = _arg_choice(args, "detail", ("brief", "full"), default="brief")
    prepare_export = _arg_strict_bool(args, "prepare_export", False)
    client = get_client()
    if category_raw.isdigit():
        category_id = int(category_raw)
        resolved = {"category_id": category_id, "name": "", "label": ""}
    else:
        try:
            resolved = client.resolve_web_category(gender, category_raw, label="主分类")
        except F.FanqieError as exc:
            raise ToolInputError(str(exc))
        category_id = int(resolved["category_id"])
    result = client.web_rank_books(
        category_id, gender=gender, rank_type=rank_type,
        offset=offset, limit=limit, rank_version=rank_version,
    )
    books = result.get("books") or []
    out = {
        "source": "web_rank",
        "category": resolved,
        "rank_type": rank_type,
        "books": _shape_books(books, detail),
        "count": len(books),
        "total": result.get("total"),
        "rank_name": result.get("rank_name"),
        "rank_version": result.get("rank_version"),
        "pagination": _pagination(result),
    }
    if prepare_export:
        out["resume"] = {"category": category_id, "gender": gender,
                         "rank_type": rank_type, "offset": result.get("next_offset"),
                         "limit": limit, "rank_version": rank_version}
        _export_single_page(out, "web_rank")
    return out


def _parse_app_new_tab(args):
    if _is_absent(args, "tab"):
        return None
    value = args.get("tab")
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise ToolInputError("tab 必须是整数或 Tab 名称")
    text = str(value).strip()
    if text.isdigit():
        return int(text)
    if text in APP_NEW_TABS:
        return APP_NEW_TABS[text]
    raise ToolInputError("未知 App 新分类 Tab：%s；可用：%s" % (
        text, "、".join(APP_NEW_TABS)))


def _compact_atom(atom, include_urls):
    out = {}
    for key in ("name", "category_id", "selected_items", "category_type",
                "selected_item_from_front_page", "source", "genre_type",
                "gender", "category_new_page_715"):
        value = atom.get(key)
        if value not in (None, ""):
            out[key] = value
    if include_urls and atom.get("category_landpage_url"):
        out["category_landpage_url"] = atom.get("category_landpage_url")
    return out


def tool_categories(args):
    _check_args(args, (
        "source", "gender", "label", "tab", "dimension", "include_atoms",
        "include_urls", "need_hot", "include_descriptions", "legacy",
    ))
    source = _arg_choice(args, "source", ("web", "app_legacy", "app_new"), default="app_new")
    include_descriptions = _arg_bool(args, "include_descriptions", False)
    client = get_client()
    if source == "web":
        gender = _arg_choice(args, "gender", ("male", "female"), default="male")
        label = _arg_text(args, "label")
        rows = client.web_category_tree(gender)
        label_counts = Counter(row.get("label") for row in rows)
        if label:
            rows = [row for row in rows if row.get("label") == label]
        cats = []
        for row in rows:
            item = {
                "category_id": row.get("category_id"), "name": row.get("name"),
                "label": row.get("label"), "gender": row.get("gender"),
            }
            if include_descriptions:
                item["description"] = row.get("description") or ""
                item["cover"] = row.get("cover") or ""
            cats.append(item)
        return {
            "source": "web_category_tree", "gender": gender, "label_filter": label,
            "label_counts": dict(label_counts), "count": len(cats), "categories": cats,
        }

    if source == "app_legacy":
        result = client.app_category_front()
        rows = result.get("categories") or []
        wanted = _arg_text(args, "dimension")
        if wanted:
            rows = [r for r in rows if str(r.get("dim")) == wanted or r.get("dim_name") == wanted]
        cats = []
        for row in rows:
            item = {"category_id": row.get("category_id"), "name": row.get("name"),
                    "dim": row.get("dim"), "dim_name": row.get("dim_name"),
                    "genre_type": row.get("genre_type"), "book_type": row.get("book_type")}
            if include_descriptions:
                item["description"] = row.get("description") or ""
                item["cover"] = row.get("cover") or ""
            cats.append(item)
        return {
            "source": "app_category_front", "tab_filter": wanted,
            "count": len(cats), "categories": cats,
            "tabs": result.get("tabs") or [], "tab_map": result.get("tab_map") or {},
            "dimensions": result.get("dimensions") or [],
        }

    tab_id = _parse_app_new_tab(args)
    dimension = _arg_text(args, "dimension")
    include_atoms = _arg_bool(args, "include_atoms", False)
    include_urls = _arg_bool(args, "include_urls", False)
    need_hot = _arg_bool(args, "need_hot", False)
    legacy = _arg_bool(args, "legacy", False)
    result = client.app_category_front_new(tab=tab_id, need_hot=need_hot, legacy=legacy)
    dims = result.get("dimensions") or []
    names = [str(d.get("name") or "") for d in dims]
    out = {
        "source": "app_category_front_715",
        "config": result.get("config"),
        "legacy": bool(result.get("legacy")),
        "selected_tab": result.get("selected_tab"),
        "tabs": result.get("tabs") or [],
        "tab_type_list": result.get("tab_type_list") or [],
        "tab_name_list": result.get("tab_name_list") or [],
        "default_tab": result.get("default_tab"),
        "sub_tabs": result.get("sub_tabs") or [],
        "hide_side_bar": bool(result.get("hide_side_bar")),
    }
    if dimension:
        picked = [d for d in dims if str(d.get("name")) == dimension]
        if not picked and dimension == "热门":
            picked = [d for d in dims if str(d.get("name")) == "热门标签"]
        if not picked:
            raise ToolInputError("未知筛选维度：%s；当前 Tab 可用：%s" % (
                dimension, "、".join(names)))
        out["dimensions"] = [
            {"name": d.get("name"),
             "atoms": [_compact_atom(a, include_urls) for a in (d.get("atoms") or [])]}
            for d in picked
        ]
    elif include_atoms:
        out["dimensions"] = [
            {"name": d.get("name"),
             "atoms": [_compact_atom(a, include_urls) for a in (d.get("atoms") or [])]}
            for d in dims
        ]
    else:
        out["dimensions"] = [
            {"name": d.get("name"), "count": len(d.get("atoms") or []),
             "sample_names": [str(a.get("name") or "") for a in (d.get("atoms") or [])[:3]]}
            for d in dims
        ]
        out["hint"] = "传 dimension=<维度名> 获取该维度的分类/过滤原子；或 include_atoms=true 取全部。"
    return out


def tool_app_category_books(args):
    _check_args(args, (
        "category", "gender", "new_page", "category_type", "selected_items",
        "selected_item_from_front_page", "front_source", "genre_type", "offset",
        "limit", "sort", "status", "word_number", "sub_category", "algo_type",
        "session_id", "detail", "prepare_export",
    ))
    category_raw = _arg_scalar_text(args, "category", default=None)
    if category_raw is None:
        raise ToolInputError("缺少必填参数：category（数字分类 ID）")
    new_page = _arg_bool(args, "new_page", True)
    gender = _arg_text(args, "gender", allowed=("male", "female", "neutral"))
    if gender is None:
        gender = "neutral" if new_page else "male"
    client = get_client()
    if category_raw.isdigit():
        category_id = int(category_raw)
        resolved = {"category_id": category_id, "name": ""}
    else:
        if new_page:
            raise ToolInputError("new_page=true 时 category 必须是数字 category_id（来自 categories(app_new) 原子）")
        if gender == "neutral":
            raise ToolInputError("按分类名称查询时必须指定 male 或 female")
        try:
            resolved = client.resolve_web_category(gender, category_raw, label="主分类")
        except F.FanqieError as exc:
            raise ToolInputError(str(exc))
        category_id = int(resolved["category_id"])
    category_type = _arg_int(args, "category_type", default=None, minimum=0)
    selected_items = _arg_scalar_text(args, "selected_items", default=None)
    selected_front = _arg_scalar_text(args, "selected_item_from_front_page", default=None)
    front_source = _arg_text(args, "front_source", default="front_category")
    genre_type = _arg_int(args, "genre_type", default=0, minimum=0, maximum=1000)
    offset = _arg_int(args, "offset", default=0, minimum=0)
    limit = _arg_int(args, "limit", default=20, minimum=1, maximum=100)
    sort_by = _parse_tagged(args, "sort", F.APP_SORTS)
    book_status = _parse_tagged(args, "status", F.APP_BOOK_STATUS)
    word_number = _parse_tagged(args, "word_number", F.APP_WORD_NUMBER)
    sub_category = _arg_scalar_text(args, "sub_category", default=None)
    algo_type = _arg_int(args, "algo_type", default=None, minimum=0)
    session_id = _arg_opaque_text(args, "session_id", default=None)
    detail = _arg_choice(args, "detail", ("brief", "full"), default="brief")
    prepare_export = _arg_strict_bool(args, "prepare_export", False)
    kwargs = {
        "genre_type": genre_type, "offset": offset, "limit": limit,
        "sort_by": sort_by, "book_status": book_status,
        "word_number": word_number, "sub_category_id": sub_category,
        "session_id": session_id,
    }
    if new_page:
        if selected_items is None:
            selected_items = str(category_id)
        if selected_front is None:
            selected_front = selected_items
        kwargs.update({
            "category_new_page": True, "category_type": category_type,
            "selected_items": selected_items,
            "selected_item_from_front_page": selected_front,
            "source": front_source, "algo_type": algo_type,
        })
    result = client.category_books(category_id, gender=gender, **kwargs)
    books = result.get("books") or []
    cat = result.get("category") or {}
    out = {
        "source": "app_category", "mode": result.get("mode"),
        "category": {
            "category_id": cat.get("category_id", category_id),
            "name": cat.get("name") or resolved.get("name") or "",
            "description": cat.get("description") or "",
        },
        "books": _shape_books(books, detail), "count": len(books),
        "pagination": _pagination(result),
        "query": result.get("query"),
        "filters_present": bool(result.get("selector") or result.get("order") or result.get("rule")),
    }
    if prepare_export:
        out["resume"] = {
            "category": category_id, "gender": gender, "new_page": new_page,
            "offset": result.get("next_offset"), "limit": limit,
            "session_id": result.get("session_id"),
            "sort": sort_by, "status": book_status,
            "word_number": word_number, "sub_category": sub_category,
            "genre_type": genre_type, "algo_type": algo_type,
            "front_source": front_source,
            "selected_items": selected_items, "category_type": category_type,
            "selected_item_from_front_page": selected_front,
        }
        _export_single_page(out, "app_category")
    return out


def tool_web_category_books(args):
    _check_args(args, (
        "category", "gender", "page_index", "limit", "sort", "creation_status",
        "word_count", "book_type", "detail", "prepare_export",
    ))
    category_raw = _arg_scalar_text(args, "category", default=None)
    if category_raw is None:
        raise ToolInputError("缺少必填参数：category（数字分类 ID 或中文分类名）")
    gender = _arg_choice(args, "gender", ("male", "female"), default="male")
    page_index = _arg_int(args, "page_index", default=0, minimum=0)
    limit = _arg_int(args, "limit", default=18, minimum=1, maximum=50)
    sort = _parse_tagged(args, "sort", F.WEB_SORTS, default=0)
    creation_status = _arg_int(args, "creation_status", default=-1)
    word_count = _arg_int(args, "word_count", default=-1)
    book_type = _arg_int(args, "book_type", default=-1)
    detail = _arg_choice(args, "detail", ("brief", "full"), default="brief")
    prepare_export = _arg_strict_bool(args, "prepare_export", False)
    client = get_client()
    if category_raw.isdigit():
        category_id = int(category_raw)
        resolved = {"category_id": category_id, "name": ""}
    else:
        try:
            resolved = client.resolve_web_category(gender, category_raw, label="主分类")
        except F.FanqieError as exc:
            raise ToolInputError(str(exc))
        category_id = int(resolved["category_id"])
    result = client.web_library_books(
        category_id, gender=gender, page_index=page_index, page_count=limit,
        creation_status=creation_status, word_count=word_count,
        book_type=book_type, sort=sort,
    )
    books = result.get("books") or []
    out = {
        "source": "web_library", "category": resolved,
        "books": _shape_books(books, detail), "count": len(books),
        "has_more": bool(result.get("has_more")),
        "total_count": result.get("total_count"),
        "page_index": result.get("page_index"),
        "limit": result.get("page_count"),
    }
    if prepare_export:
        out["resume"] = {"category": category_id, "gender": gender,
                         "page_index": (result.get("page_index") or 0) + 1,
                         "limit": limit, "sort": sort,
                         "creation_status": creation_status,
                         "word_count": word_count, "book_type": book_type}
        _export_single_page(out, "web_library")
    return out


def tool_recommend(args):
    _check_args(args, ("source", "tab_type", "book_id", "offset", "limit",
                       "session_id", "detail", "prepare_export"))
    source = _arg_choice(args, "source", ("home", "tab", "plan", "book"), default="home")
    detail = _arg_choice(args, "detail", ("brief", "full"), default="brief")
    prepare_export = _arg_strict_bool(args, "prepare_export", False)
    client = get_client()
    if source == "book":
        if not _is_absent(args, "tab_type"):
            raise ToolInputError("tab_type 只能与 source=tab 一起使用")
        if _is_absent(args, "book_id"):
            raise ToolInputError("source=book 需要 book_id")
        book_id = _arg_scalar_text(args, "book_id")
        if not re.fullmatch(r"\d{6,}", book_id):
            raise ToolInputError("book_id 不合法：%s" % book_id)
        offset = _arg_int(args, "offset", default=0, minimum=0)
        limit = _arg_int(args, "limit", default=10, minimum=1, maximum=50)
        session_id = _arg_opaque_text(args, "session_id", default=None)
        result = client.book_recommendations(
            book_id, offset=offset, limit=limit, session_id=session_id)
        books = result.get("books") or []
        out = {
            "source": "app_book_recommend", "book_id": book_id,
            "books": _shape_books(books, detail), "count": len(books),
            "pagination": _pagination(result),
        }
        if prepare_export:
            out["resume"] = {"source": "book", "book_id": book_id,
                             "offset": result.get("next_offset"), "limit": limit,
                             "session_id": result.get("session_id")}
            _export_single_page(out, "app_book_recommend")
        return out
    if prepare_export:
        raise ToolInputError("prepare_export 仅支持 source=book")
    # 其它来源不接受按书推荐参数
    if not _is_absent(args, "book_id"):
        raise ToolInputError("book_id 只能与 source=book 一起使用")
    if not _is_absent(args, "offset") or not _is_absent(args, "limit") or not _is_absent(args, "session_id"):
        raise ToolInputError("offset/limit/session_id 只能与 source=book 一起使用")
    if source == "tab":
        tab_type = _parse_tagged(args, "tab_type", F.APP_TAB_TYPES)
        result = client.bookmall_tabs(tab_type=tab_type)
        tabs = []
        total = 0
        for tab in result.get("tabs") or []:
            modules = _shape_modules(tab.get("modules") or [], detail)
            if not modules:
                continue
            count = sum(len(m["books"]) for m in modules)
            total += count
            tabs.append({
                "title": tab.get("title"), "tab_type": tab.get("tab_type"),
                "modules": modules,
            })
        return {
            "source": "app_bookmall_tabs", "requested_tab_type": result.get("requested_tab_type"),
            "tabs": tabs, "count": total,
        }
    if not _is_absent(args, "tab_type"):
        raise ToolInputError("tab_type 只能与 source=tab 一起使用")
    if source == "home":
        result = client.bookmall_home()
    else:
        result = client.plan_books()
    modules = _shape_modules(result.get("modules") or [], detail)
    count = sum(len(m["books"]) for m in modules)
    return {
        "source": result.get("source"), "modules": modules, "count": count,
    }


def _parse_search_tab(args):
    if _is_absent(args, "tab_type"):
        return 3
    value = args.get("tab_type")
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise ToolInputError("tab_type 必须是整数或 Tab 名称")
    text = str(value).strip()
    if text.isdigit():
        return int(text)
    if text in SEARCH_TABS:
        return SEARCH_TABS[text]
    raise ToolInputError("未知搜索 tab：%s；可用：%s 或数字" % (
        text, "、".join(SEARCH_TABS)))


def _observed_at():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _pagination_error(exc):
    if isinstance(exc, F.IdentityMismatchError):
        return "identity_mismatch"
    if isinstance(exc, (TimeoutError, socket.timeout)):
        return "timeout"
    text = str(exc).lower()
    if "timeout" in text or "timed out" in text or "超时" in text:
        return "timeout"
    return "upstream_error"


def _pagination_error_message(code, label=None):
    if code == "identity_mismatch":
        if label == "搜索":
            return "搜索响应未命中目标 Tab 或身份不一致"
        if label == "书评":
            return "书评响应身份与请求不一致"
        return "分页响应身份与请求不一致"
    return {
        "timeout": "分页请求超时",
        "upstream_error": "分页上游请求失败",
        "budget_exhausted": "连续分页时间预算不足，未继续请求",
    }.get(code, "分页上游请求失败")


def _raise_first_page_error(exc, label):
    code = _pagination_error(exc)
    if isinstance(exc, F.IdentityMismatchError):
        raise F.IdentityMismatchError(_pagination_error_message(code, label)) from None
    raise F.FanqieError("%s：%s" % (label, _pagination_error_message(code, label))) from None


def _page_summary(pages_requested, pages_fetched, received, duplicates, unique,
                  stop_reason, partial=False, failed_page=None, error=None,
                  resume=None, source=None):
    return {
        "pages_requested": pages_requested,
        "pages_fetched": pages_fetched,
        "received": received,
        "duplicates": duplicates,
        "unique": unique,
        "stop_reason": stop_reason,
        "partial": bool(partial),
        "failed_page": failed_page,
        "error": error,
        "resume": resume,
        "source": source,
        "observed_at": _observed_at(),
    }


def _search_resume(query, tab_type, detail, offset, search_id, passback,
                   selected_items="", search_source_id="", clicked_content=""):
    resume = {
        "query": query, "mode": "books", "tab_type": tab_type, "detail": detail,
        "offset": offset, "search_id": search_id, "passback": passback,
    }
    if selected_items:
        resume["selected_items"] = selected_items
    if search_source_id:
        resume["search_source_id"] = search_source_id
    if clicked_content:
        resume["clicked_content"] = clicked_content
    return resume


def _comments_resume(book_id, sort, count, cursor):
    return {"book_id": book_id, "sort": sort, "count": count, "cursor": cursor}


def _continuous_search(client, query, tab_type, detail, pages, offset,
                       search_id, passback, selected_items="",
                       search_source_id="", clicked_content=""):
    merged = []
    seen = set()
    seen_states = set()
    received = duplicates = fetched = 0
    first = last = None
    stop_reason = "page_limit"
    partial = False
    failed_page = None
    error = None
    resume = None
    state = (offset, search_id, passback)
    deadline = time.monotonic() + PAGINATION_BUDGET_SECONDS
    for page_no in range(1, pages + 1):
        if deadline - time.monotonic() < PAGINATION_REQUEST_RESERVE_SECONDS:
            if first is None:
                raise F.FanqieError("连续搜索分页时间预算不足")
            failed_page = page_no
            stop_reason, partial = "upstream_error", True
            error = {"code": "budget_exhausted",
                     "message": _pagination_error_message("budget_exhausted")}
            resume = _search_resume(
                query, tab_type, detail, *state,
                selected_items=selected_items, search_source_id=search_source_id,
                clicked_content=clicked_content)
            break
        state_key = (state[0], state[1], state[2])
        if state_key in seen_states:
            stop_reason, partial = "stalled", True
            resume = None
            break
        seen_states.add(state_key)
        try:
            result = client.search_books(
                query, tab_type=tab_type, offset=state[0],
                search_id=state[1], passback=state[2], strict_tab=True,
                selected_items=selected_items or None,
                search_source_id=search_source_id or None,
                clicked_content=clicked_content or None)
        except Exception as exc:
            if first is None:
                _raise_first_page_error(exc, "搜索")
            failed_page = page_no
            stop_reason, partial = _pagination_error(exc), True
            error = {"code": stop_reason,
                     "message": _pagination_error_message(stop_reason, "搜索")}
            resume = _search_resume(
                query, tab_type, detail, *state,
                selected_items=selected_items, search_source_id=search_source_id,
                clicked_content=clicked_content)
            break
        if first is None:
            first = result
        last = result
        fetched += 1
        page_books = result.get("books") or []
        received += len(page_books)
        new_count = 0
        for index, book in enumerate(page_books):
            book_id = book.get("book_id")
            key = str(book_id) if book_id not in (None, "") else "__row_%d_%d" % (page_no, index)
            if key in seen:
                duplicates += 1
            else:
                seen.add(key)
                merged.append(book)
                new_count += 1
        next_offset = result.get("next_offset")
        next_search_id = result.get("search_id") or ""
        next_passback = result.get("passback")
        if not result.get("has_more"):
            stop_reason, partial = "exhausted", False
            resume = None
            break
        if not page_books:
            stop_reason, partial = "empty_page", True
            resume = None
            break
        if new_count == 0:
            stop_reason, partial = "no_new_items", True
            resume = None
            break
        if next_offset is None or not next_search_id or next_passback in (None, ""):
            stop_reason, partial = "missing_state", True
            resume = None
            break
        try:
            advanced = int(next_offset) > int(state[0])
        except (TypeError, ValueError):
            advanced = False
        if not advanced:
            stop_reason, partial = "stalled", True
            resume = None
            break
        next_state = (next_offset, next_search_id, next_passback)
        if next_state in seen_states:
            stop_reason, partial = "stalled", True
            resume = None
            break
        state = next_state
    else:
        stop_reason, partial = "page_limit", False
        resume = _search_resume(
            query, tab_type, detail, *state,
            selected_items=selected_items, search_source_id=search_source_id,
            clicked_content=clicked_content)
    summary = _page_summary(
        pages, fetched, received, duplicates, len(merged), stop_reason, partial,
        failed_page, error, resume, "app_search")
    out = {
        "source": "app_search", "query": query, "tab_type": tab_type,
        "tab_title": (first or {}).get("tab_title") or "",
        "books": _shape_books(merged, detail), "count": len(merged),
        "has_more": bool((last or {}).get("has_more")),
        "next_offset": (last or {}).get("next_offset"),
        "search_id": (last or {}).get("search_id") or "",
        "passback": (last or {}).get("passback"),
        "tabs": (first or {}).get("tabs") or [],
        "actual_tab_type": (first or {}).get("actual_tab_type"),
        "selected_items": selected_items,
        "search_source_id": search_source_id,
        "clicked_content": clicked_content,
        "page_summary": summary,
    }
    # Only the shaped rows above are eligible for export snapshots.
    return out, out["books"]


def _continuous_comments(client, book_id, sort, count, pages, cursor,
                         include_raw=False):
    merged = []
    seen = set()
    seen_states = set()
    received = duplicates = fetched = 0
    first = last = None
    stop_reason = "page_limit"
    partial = False
    failed_page = None
    error = None
    resume = None
    state = str(cursor)
    deadline = time.monotonic() + PAGINATION_BUDGET_SECONDS
    for page_no in range(1, pages + 1):
        if deadline - time.monotonic() < PAGINATION_REQUEST_RESERVE_SECONDS:
            if first is None:
                raise F.FanqieError("连续书评分页时间预算不足")
            failed_page = page_no
            stop_reason, partial = "upstream_error", True
            error = {"code": "budget_exhausted",
                     "message": _pagination_error_message("budget_exhausted")}
            resume = _comments_resume(book_id, sort, count, state)
            break
        if state in seen_states:
            stop_reason, partial = "stalled", True
            resume = None
            break
        seen_states.add(state)
        try:
            result = client.book_comments(
                book_id, count=count, cursor=state, sort=sort,
                include_raw=include_raw, strict_identity=True)
        except Exception as exc:
            if first is None:
                _raise_first_page_error(exc, "书评")
            failed_page = page_no
            stop_reason, partial = _pagination_error(exc), True
            error = {"code": stop_reason,
                     "message": _pagination_error_message(stop_reason, "书评")}
            resume = _comments_resume(book_id, sort, count, state)
            break
        if str(result.get("book_id")) != book_id:
            if first is None:
                raise F.IdentityMismatchError("书评响应书号与请求不一致")
            failed_page = page_no
            stop_reason, partial = "identity_mismatch", True
            error = {"code": stop_reason, "message": "书评响应书号与请求不一致"}
            resume = _comments_resume(book_id, sort, count, state)
            break
        if first is None:
            first = result
        last = result
        fetched += 1
        page_comments = result.get("comments") or []
        received += len(page_comments)
        new_count = 0
        for index, comment in enumerate(page_comments):
            comment_id = comment.get("comment_id")
            key = str(comment_id) if comment_id not in (None, "") else "__row_%d_%d" % (page_no, index)
            if key in seen:
                duplicates += 1
            else:
                seen.add(key)
                merged.append(comment)
                new_count += 1
        next_cursor = result.get("next_cursor")
        if not result.get("has_more"):
            stop_reason, partial = "exhausted", False
            resume = None
            break
        if not page_comments:
            stop_reason, partial = "empty_page", True
            resume = None
            break
        if new_count == 0:
            stop_reason, partial = "no_new_items", True
            resume = None
            break
        if next_cursor in (None, ""):
            stop_reason, partial = "missing_state", True
            resume = None
            break
        # Check every visited cursor *before* handing state to the next loop
        # iteration: on the last allowed page the loop would otherwise fall
        # into the page_limit branch and expose a resume pointing at a cursor
        # that was already fetched (self-loop or multi-node cycle).
        next_state = str(next_cursor)
        if next_state in seen_states:
            stop_reason, partial = "stalled", True
            resume = None
            break
        state = next_state
    else:
        stop_reason, partial = "page_limit", False
        resume = _comments_resume(book_id, sort, count, state)
    summary = _page_summary(
        pages, fetched, received, duplicates, len(merged), stop_reason, partial,
        failed_page, error, resume, "app_book_comments")
    out = dict(first or {})
    out.update({
        "comments": merged, "count": len(merged),
        "has_more": bool((last or {}).get("has_more")),
        "next_cursor": (last or {}).get("next_cursor"),
        "cursor": (last or {}).get("cursor"),
        "page_summary": summary,
    })
    return out, merged


def tool_search(args):
    _check_args(args, ("query", "mode", "tab_type", "offset", "search_id",
                       "passback", "detail", "pages", "prepare_export",
                       "selected_items", "search_source_id", "clicked_content"))
    query = _arg_required_text(args, "query")
    mode = _arg_choice(args, "mode", ("books", "suggest"), default="books")
    detail = _arg_choice(args, "detail", ("brief", "full"), default="brief")
    pages = _arg_strict_int(args, "pages", default=1, minimum=1, maximum=10)
    prepare_export = _arg_strict_bool(args, "prepare_export", False)
    selected_items = _arg_text(args, "selected_items", default="", allow_empty=True)
    search_source_id = _arg_text(args, "search_source_id", default="", allow_empty=True)
    clicked_content = _arg_text(args, "clicked_content", default="", allow_empty=True)
    client = get_client()
    if mode == "suggest":
        if pages != 1:
            raise ToolInputError(
                "search(mode=suggest) 仅支持单页：pages 只能省略或为 1")
        if prepare_export:
            raise ToolInputError(
                "search(mode=suggest) 不支持 prepare_export=true")
        result = client.search_suggest(query)
        return {
            "source": "app_search_suggest", "query": query,
            "suggestions": result.get("suggestions") or [],
            "category_suggestions": result.get("category_suggestions") or [],
            "count": len(result.get("suggestions") or []),
            "hint": (
                "分类联想（tag 含 分类）先取 category_suggestions[].search_source_id，"
                "再以 mode=books、query=分类名、search_source_id=该值、clicked_content=auto 查询标签书单。"
            ),
        }
    if selected_items and mode != "books":
        raise ToolInputError("selected_items 仅用于 mode=books")
    tab_type = _parse_search_tab(args)
    offset = _arg_int(args, "offset", default=0, minimum=0)
    search_id = _arg_opaque_text(args, "search_id", default=None)
    passback = _arg_opaque_text(args, "passback", default=None)
    if pages > 1 and offset > 0 and (not search_id or passback in (None, "")):
        raise ToolInputError("连续搜索从非零 offset 续查时必须同时提供 search_id 与 passback")
    continuous = pages > 1 or prepare_export
    if continuous:
        out, rows = _continuous_search(
            client, query, tab_type, detail, pages, offset, search_id, passback,
            selected_items=selected_items, search_source_id=search_source_id,
            clicked_content=clicked_content)
        if prepare_export:
            _maybe_export(out, rows, "app_search", out["page_summary"]["partial"])
        return out
    result = client.search_books(
        query, tab_type=tab_type, offset=offset,
        search_id=search_id, passback=passback,
        selected_items=selected_items or None,
        search_source_id=search_source_id or None,
        clicked_content=clicked_content or None,
    )
    books = result.get("books") or []
    return {
        "source": "app_search", "query": query, "tab_type": tab_type,
        "tab_title": result.get("tab_title") or "",
        "books": _shape_books(books, detail), "count": len(books),
        "has_more": bool(result.get("has_more")),
        "next_offset": result.get("next_offset"),
        "search_id": result.get("search_id") or "",
        "passback": result.get("passback"),
        "selected_items": result.get("selected_items") or "",
        "search_source_id": result.get("search_source_id") or "",
        "clicked_content": result.get("clicked_content") or "",
        "selector_rows": result.get("selector_rows") or [],
        "tabs": result.get("tabs") or [],
        "selectors": result.get("selectors"),
    }


def tool_complete_rank(args):
    _check_args(args, (
        "mode", "rank", "section", "offset", "limit", "pages", "sub_cell",
        "session_id", "detail", "prepare_export",
    ))
    mode = _arg_choice(args, "mode", ("catalog", "rank"), default="rank")
    detail = _arg_choice(args, "detail", ("brief", "full"), default="brief")
    prepare_export = _arg_strict_bool(args, "prepare_export", False)
    client = get_client()
    if mode == "catalog":
        if prepare_export:
            raise ToolInputError("complete_rank(mode=catalog) 不支持 prepare_export")
        rows = client.app_complete_rank_catalog()
        groups = []
        for section, spec in F.COMPLETE_RANK_SECTIONS.items():
            groups.append({
                "section": section, "label": spec["label"],
                "genre_tab": spec["genre_tab"],
                "count": sum(1 for r in rows if r["section"] == section),
                "baseline": section == "novel",
                "scope": "network_novel" if section == "novel" else "extension",
            })
        return {
            "source": "app_complete_rank_catalog",
            "count": len(rows),
            "sections": groups,
            "ranks": rows,
            "note": (
                "7.5.1.32 当前小说榜基线是 cell 7098235271900037133 的小说 11 项"
                "（推荐/完本/新书/书友/追更/黑马/巅峰/书荒/礼物/阅读/作者）；"
                "出版 7 项保留为兼容/扩展，不属于网络小说基线。"
                "旧 65 榜用 app_rank（扩展研究层），Web 榜用 web_rank（Web 扩展层）；"
                "不要把这些层混在一起作默认竞争榜。作者榜/书荒榜分别返回 authors/topics，"
                "不是 books；作者作品用 author_works，旧书荒话题详情/帖子用 book_topics；"
                "广场四 tab 用 community_square，书圈用 book_circle。"
            ),
        }
    rank = _arg_required_text(args, "rank")
    section = _arg_text(args, "section", default=None)
    if section not in (None, "novel", "pub"):
        raise ToolInputError("section 只能是 novel 或 pub")
    offset = _arg_int(args, "offset", default=0, minimum=0)
    limit = _arg_int(args, "limit", default=30, minimum=1, maximum=100)
    pages = _arg_strict_int(args, "pages", default=1, minimum=1, maximum=10)
    sub_cell = _arg_text(args, "sub_cell", default=None)
    session_id = _arg_opaque_text(args, "session_id", default=None)
    try:
        spec = client.resolve_complete_rank(rank, section=section)
    except F.FanqieError as exc:
        raise ToolInputError(str(exc)) from None
    if prepare_export and spec["kind"] != "books":
        raise ToolInputError(
            "prepare_export 仅支持书籍榜；作者榜/书荒榜请分别用 author_works/book_topics")
    if pages == 1:
        try:
            result = client.app_complete_rank_books(
                spec["key"], offset=offset, limit=limit, sub_cell=sub_cell,
                session_id=session_id,
                client_req_type=(1 if offset == 0 else 2))
        except F.FanqieError as exc:
            raise ToolInputError(str(exc)) from None
    else:
        try:
            result = client.app_complete_rank_pages(
                spec["key"], pages=pages, offset=offset, limit=limit,
                sub_cell=sub_cell, session_id=session_id)
        except F.PartialPageError as exc:
            result = exc.result
        except F.FanqieError as exc:
            raise ToolInputError(str(exc)) from None
    kind = result.get("kind") or spec["kind"]
    books = result.get("books") or []
    authors = result.get("authors") or []
    topics = result.get("topics") or []
    out = {
        "source": "app_complete_rank",
        "kind": kind,
        "rank": result.get("rank") or {"key": spec["key"], "label": spec["label"]},
        "books": _shape_books(books, detail),
        "authors": authors,
        "topics": topics,
        "count": len(books) + len(authors) + len(topics),
        "counts": {"books": len(books), "authors": len(authors), "topics": len(topics)},
        "pagination": _pagination(result),
        "selectors": result.get("selectors") or [],
        "left_tabs": result.get("left_tabs") or [],
        "sub_cells": result.get("sub_cells") or [],
        "sub_cell": result.get("sub_cell"),
        "note": result.get("warning"),
    }
    if pages > 1 or prepare_export:
        summary = result.get("page_summary")
        if summary is None:
            has_more = bool(result.get("has_more"))
            next_offset = result.get("next_offset")
            resume = None
            if has_more and next_offset is not None:
                resume = {
                    "mode": "rank", "rank": spec["key"], "offset": next_offset,
                    "limit": limit, "session_id": result.get("session_id"),
                    "sub_cell": sub_cell,
                }
            if not has_more:
                stop = "exhausted"
            elif not (books or authors or topics):
                stop, resume = "empty_page", None
            elif resume is None:
                stop = "missing_state"
            else:
                stop = "page_limit"
            summary = _page_summary(
                1, 1, len(books) + len(authors) + len(topics), 0,
                len(books) + len(authors) + len(topics), stop,
                has_more and resume is None, resume=resume,
                source="app_complete_rank")
        else:
            summary = dict(summary)
            summary.setdefault("source", "app_complete_rank")
            summary.setdefault("observed_at", _observed_at())
        resume = _list_resume(summary.get("resume"))
        if resume is not None:
            if detail != "brief":
                resume["detail"] = detail
        summary["resume"] = resume
        out["page_summary"] = summary
        if prepare_export:
            _maybe_export(out, _returned_books(out), "complete_rank",
                          summary.get("partial", False))
    return out


def tool_author_works(args):
    _check_args(args, ("author_id", "offset", "limit", "detail", "prepare_export"))
    author_id = _arg_scalar_text(args, "author_id", default=None)
    if author_id is None:
        raise ToolInputError("缺少必填参数：author_id")
    if not re.fullmatch(r"2_\d{6,25}|\d{6,25}", author_id):
        raise ToolInputError("author_id 应为数字 AuthorId 或 2_<AuthorId>")
    offset = _arg_int(args, "offset", default=0, minimum=0)
    limit = _arg_int(args, "limit", default=10, minimum=1, maximum=50)
    detail = _arg_choice(args, "detail", ("brief", "full"), default="brief")
    prepare_export = _arg_strict_bool(args, "prepare_export", False)
    client = get_client()
    try:
        result = client.author_works(author_id, offset=offset, count=limit)
    except F.FanqieError as exc:
        raise ToolInputError(str(exc)) from None
    books = result.get("books") or []
    out = {
        "source": "app_author_works",
        "author": result.get("author") or {},
        "books": _shape_books(books, detail),
        "count": len(books),
        "total": result.get("total"),
        "has_more": bool(result.get("has_more")),
        "next_offset": result.get("next_offset"),
        "pagination": _pagination(result),
        "note": result.get("warning"),
    }
    if prepare_export:
        has_more = bool(result.get("has_more"))
        resume = None
        if has_more and result.get("next_offset") is not None:
            resume = {
                "author_id": (result.get("author") or {}).get("author_id") or author_id,
                "offset": result.get("next_offset"), "limit": limit,
            }
        summary = _page_summary(
            1, 1, len(books), 0, len(books),
            "page_limit" if has_more and resume else ("exhausted" if not has_more else "missing_state"),
            has_more and resume is None, resume=resume, source="app_author_works")
        resume = _list_resume(summary.get("resume"))
        if resume is not None and detail != "brief":
            resume["detail"] = detail
        summary["resume"] = resume
        out["page_summary"] = summary
        _maybe_export(out, _returned_books(out), "author_works", summary.get("partial", False))
    return out


def tool_book_topics(args):
    _check_args(args, ("action", "topic_id", "offset", "count", "sort",
                       "session_id", "detail"))
    action = _arg_choice(args, "action", ("rank", "detail", "posts"), default="rank")
    detail = _arg_choice(args, "detail", ("brief", "full"), default="brief")
    client = get_client()
    if action == "rank":
        result = client.book_topics_rank()
        topics = result.get("topics") or []
        return {
            "source": "app_book_topics_rank",
            "topics": topics,
            "count": len(topics),
            "has_more": bool(result.get("has_more")),
            "next_offset": result.get("next_offset"),
            "rank": result.get("rank"),
            "note": result.get("warning"),
        }
    topic_id = _arg_scalar_text(args, "topic_id", default=None)
    if topic_id is None:
        raise ToolInputError("缺少必填参数：topic_id")
    if not topic_id.isdigit():
        raise ToolInputError("topic_id 必须是数字")
    if action == "detail":
        try:
            result = client.book_topic_detail(topic_id)
        except F.FanqieError as exc:
            raise ToolInputError(str(exc)) from None
        hot_books = result.get("hot_books") or []
        return {
            "source": "app_book_topic",
            "topic": result.get("topic") or {},
            "hot_books": _shape_books(hot_books, detail),
            "hot_book_count": len(hot_books),
            "show_rank_book": bool(result.get("show_rank_book")),
            "note": result.get("warning"),
        }
    offset = _arg_int(args, "offset", default=0, minimum=0)
    count = _arg_int(args, "count", default=10, minimum=1, maximum=50)
    sort = _arg_choice(args, "sort", ("smart_hot", "latest"), default="smart_hot")
    session_id = _arg_opaque_text(args, "session_id", default=None)
    try:
        result = client.book_topic_posts(
            topic_id, offset=offset, count=count, sort=sort, session_id=session_id)
    except F.FanqieError as exc:
        raise ToolInputError(str(exc)) from None
    posts = result.get("posts") or []
    out = {
        "source": "app_book_topic_posts",
        "topic_id": topic_id,
        "posts": posts,
        "count": len(posts),
        "comment_count": result.get("comment_count"),
        "pagination": _pagination(result),
        "sort": result.get("sort"),
        "offset": result.get("offset"),
    }
    has_more = bool(result.get("has_more"))
    resume = None
    if has_more and result.get("next_offset") is not None:
        resume = {
            "action": "posts", "topic_id": topic_id,
            "offset": result.get("next_offset"), "count": count, "sort": sort,
            "session_id": result.get("session_id"),
        }
    summary = _page_summary(
        1, 1, len(posts), 0, len(posts),
        "page_limit" if has_more and resume else ("exhausted" if not has_more else "missing_state"),
        has_more and resume is None, resume=resume, source="app_book_topic_posts")
    out["page_summary"] = summary
    out["resume"] = _list_resume(summary.get("resume"))
    return out


def _forum_square_tab(value):
    if value is None:
        return None
    text = str(value).strip()
    mapping = {"1": 1, "全部圈子": 1, "3": 3, "最近浏览": 3, "2": 2, "我订阅的": 2}
    if text not in mapping:
        raise ToolInputError("tab 只支持 1/全部圈子、3/最近浏览、2/我订阅的")
    return mapping[text]


def tool_community_square(args):
    _check_args(args, ("tab", "offset", "limit"))
    tab = _arg_scalar_text(args, "tab", default=None)
    tab_type = None
    if tab is not None:
        if tab not in F.COMMUNITY_SQUARE_TAB_MAP:
            raise ToolInputError("tab 只支持 综合(40)、书荒(41)、讨论(42)、创作(43) 或对应数字")
        tab_type = F.COMMUNITY_SQUARE_TAB_MAP[tab]
    offset = _arg_int(args, "offset", default=0, minimum=0)
    limit = _arg_int(args, "limit", default=20, minimum=1, maximum=100)
    client = get_client()
    try:
        result = client.community_square(tab=tab_type, offset=offset, limit=limit)
    except F.FanqieError as exc:
        raise ToolInputError(str(exc)) from None
    return {
        "source": result.get("source"),
        "tab_type": result.get("tab_type"),
        "tab_title": result.get("tab_title"),
        "bookstore_id": result.get("bookstore_id"),
        "tabs": result.get("tabs") or [],
        "posts": result.get("posts") or [],
        "topics": result.get("topics") or [],
        "book_groups": result.get("book_groups") or [],
        "modules": result.get("modules") or [],
        "counts": {
            "posts": len(result.get("posts") or []),
            "topics": len(result.get("topics") or []),
            "book_groups": len(result.get("book_groups") or []),
        },
        "pagination": _pagination(result),
        "query": result.get("query"),
        "note": (
            "7.5.1.32 广场四 tab（bookmall/tab?from=community_square）；"
            "不是书圈 forum/square。广场 tab 是服务端编排页，has_more/next_offset 原样返回。"
        ),
    }


def tool_book_circle(args):
    _check_args(args, (
        "action", "book_id", "forum_id", "tab", "sort", "tab_type",
        "cell_id", "cell_name", "offset", "limit",
    ))
    action = _arg_choice(
        args, "action", ("square", "square_cell", "desc", "detail", "feed"),
        default="square")
    client = get_client()
    offset = _arg_int(args, "offset", default=0, minimum=0)
    limit = _arg_int(args, "limit", default=10, minimum=1, maximum=50)
    if action == "square":
        tab = _arg_scalar_text(args, "tab", default=None)
        tab_type = _forum_square_tab(tab)
        try:
            result = client.book_circle_square(tab_type=tab_type or 1)
        except F.FanqieError as exc:
            raise ToolInputError(str(exc)) from None
        cells = result.get("cells") or []
        if tab_type is not None:
            cells = [c for c in cells if str(c.get("tab_type")) == str(tab_type)]
        return {
            "source": result.get("source"),
            "tab_type": tab_type or 1,
            "tabs": result.get("tabs") or [],
            "cells": cells,
            "note": (
                "书圈广场（forum/square）：全部圈子/最近浏览/我订阅；"
                "单个圈子分页用 action=square_cell + tab_type + cell_id + cell_name。"
                "最近浏览/我订阅在匿名状态下可能为空，不绕过登录。"
            ),
        }
    if action == "square_cell":
        tab_type = _arg_int(args, "tab_type", default=None, minimum=1)
        if tab_type is None:
            tab_type = _forum_square_tab(_arg_scalar_text(args, "tab", default=None))
        if tab_type is None:
            raise ToolInputError("square_cell 需要 tab_type（或 tab）")
        cell_id = _arg_int(args, "cell_id", default=None, minimum=0)
        cell_name = _arg_scalar_text(args, "cell_name", default=None)
        if cell_id is None or cell_name is None:
            raise ToolInputError("square_cell 需要 cell_id 和 cell_name")
        try:
            result = client.book_circle_square_cell(
                tab_type, cell_id, cell_name, offset=offset, limit=limit)
        except F.FanqieError as exc:
            raise ToolInputError(str(exc)) from None
        out = {
            "source": result.get("source"),
            "tab_type": result.get("tab_type"),
            "cell_id": result.get("cell_id"),
            "cell_name": result.get("cell_name"),
            "forums": result.get("forums") or [],
            "count": result.get("count"),
            "pagination": _pagination(result),
        }
        resume = None
        if result.get("has_more") and result.get("next_offset") is not None:
            resume = {
                "action": "square_cell", "tab_type": tab_type,
                "cell_id": cell_id, "cell_name": cell_name,
                "offset": result.get("next_offset"), "limit": limit,
            }
        out["resume"] = resume
        return out
    book_id = _arg_scalar_text(args, "book_id", default=None)
    forum_id = _arg_scalar_text(args, "forum_id", default=None)
    if action == "desc":
        if not book_id:
            raise ToolInputError("desc 需要 book_id")
        try:
            result = client.book_circle_desc(book_id)
        except F.FanqieError as exc:
            raise ToolInputError(str(exc)) from None
        return {
            "source": result.get("source"),
            "book_id": result.get("book_id"),
            "has_forum": bool(result.get("has_forum")),
            "forum": result.get("forum"),
            "topic": result.get("topic"),
            "posts": result.get("posts") or [],
            "enter_msg": result.get("enter_msg"),
            "scroll_bar": result.get("scroll_bar"),
            "basic_style": result.get("basic_style"),
        }
    if action == "detail":
        if not forum_id:
            raise ToolInputError("detail 需要 forum_id")
        try:
            result = client.book_circle_detail(forum_id)
        except F.FanqieError as exc:
            raise ToolInputError(str(exc)) from None
        return {
            "source": result.get("source"),
            "forum_id": result.get("forum_id"),
            "has_forum": bool(result.get("has_forum")),
            "forum": result.get("forum"),
            "book": result.get("book"),
            "author": result.get("author"),
            "other_forums": result.get("other_forums") or [],
            "has_wiki": bool(result.get("has_wiki")),
            "is_book_completed": result.get("is_book_completed"),
        }
    if not book_id and not forum_id:
        raise ToolInputError("feed 需要 book_id 或 forum_id")
    tab = _arg_scalar_text(args, "tab", default="recommend")
    if tab not in F.BOOK_CIRCLE_TAB_MAP:
        raise ToolInputError("tab 只支持 recommend/creation/author 或 推荐/创作/作者下场")
    tab = F.BOOK_CIRCLE_TAB_MAP[tab]
    sort = _arg_scalar_text(args, "sort", default="common")
    if sort not in F.BOOK_CIRCLE_SORT_MAP:
        raise ToolInputError("sort 只支持 common/hot/new 或 综合/最热/最新")
    sort = F.BOOK_CIRCLE_SORT_MAP[sort]
    try:
        result = client.book_circle_feed(
            book_id=book_id, forum_id=forum_id, tab=tab, sort=sort,
            offset=offset, limit=limit)
    except F.FanqieError as exc:
        raise ToolInputError(str(exc)) from None
    out = {
        "source": result.get("source"),
        "book_id": result.get("book_id"),
        "forum_id": result.get("forum_id"),
        "has_forum": bool(result.get("has_forum")),
        "cell_name": result.get("cell_name"),
        "cell_id": result.get("cell_id"),
        "tab": result.get("tab"),
        "sort": result.get("sort"),
        "selected_items": result.get("selected_items"),
        "posts": result.get("posts") or [],
        "topics": result.get("topics") or [],
        "book_groups": result.get("book_groups") or [],
        "modules": result.get("modules") or [],
        "count": result.get("count"),
        "pagination": _pagination(result),
        "query": result.get("query"),
        "note": (
            "7.5.1.32 书圈帖子流实际走 bookmall/cell/change?from=forum_double_col，"
            "不是 forum/get_mixed；tab_type 54/50/51，推荐下 综合/最热/最新 用 "
            "selected_items=recommend_common/hot/create_time 区分。"
        ),
    }
    resume = None
    if result.get("has_more") and result.get("next_offset") is not None:
        resume = {
            "action": "feed", "book_id": result.get("book_id"),
            "forum_id": result.get("forum_id"), "tab": tab, "sort": sort,
            "offset": result.get("next_offset"), "limit": limit,
        }
    out["resume"] = resume
    return out


def tool_book_detail(args):
    if "fields" in args:
        _check_args(args, ("book_id", "fields", "include_comments"))
    else:
        _check_args(args, ("book_id", "include_raw", "include_recommendations",
                           "include_comments", "rec_limit", "rec_offset", "detail"))
    book_id = _arg_scalar_text(args, "book_id", default=None)
    if not book_id or not re.fullmatch(r"\d{6,}", book_id):
        raise ToolInputError("book_id 必须是至少 6 位的数字书号")

    if "fields" in args:
        include_comments = _arg_strict_bool(args, "include_comments", None)
        try:
            selected = DP.validate_fields(args.get("fields"))
        except ValueError as exc:
            raise ToolInputError(str(exc)) from None
        if include_comments is False and any(
                field in DP.STAT_FIELDS for field in selected):
            raise ToolInputError("include_comments=false 与已选统计字段冲突")
        item = DP.fetch_one(get_client(), book_id, selected,
                            include_comments=include_comments)
        if item["status"] == "failed":
            raise F.FanqieError("%s：%s" % (
                item["error"]["code"], item["error"]["message"]))
        out = {"source": "app_book_detail", "book": item["book"]}
        if item["status"] == "partial":
            out["warnings"] = [item["error"]]
        return out

    include_raw = _arg_bool(args, "include_raw", False)
    include_rec = _arg_bool(args, "include_recommendations", False)
    include_comments = _arg_bool(args, "include_comments", True)
    rec_limit = _arg_int(args, "rec_limit", default=5, minimum=1, maximum=50)
    rec_offset = _arg_int(args, "rec_offset", default=0, minimum=0)
    detail = _arg_choice(args, "detail", ("brief", "full"), default="brief")
    client = get_client()
    result = client.book_detail(book_id, include_comment_summary=include_comments)
    book = {k: v for k, v in result.items() if k != "raw"}
    if detail == "brief":
        # 详情接口的常用展示字段（保留归一化后的元数据）；
        # 章节信息、简介、时间、点评人数/书评条数等常被需要。
        keep = ("book_id", "title", "book_short_name", "author", "author_id",
                "category", "status", "creation_status", "score", "word_count",
                "word_count_text", "read_count", "read_count_text", "read_count_all",
                "all_bookshelf_count", "listen_count", "abstract", "chapter_count",
                "serial_count", "first_chapter_title", "last_chapter_title",
                "last_chapter_update_time", "last_chapter_update_at", "created_at",
                "updated_at", "updated_at_source", "first_online_at", "finished_at",
                "score_count", "score_text", "comment_count", "comments_error",
                "publisher", "isbn", "related_bookids")
        book = {k: book[k] for k in keep if book.get(k) not in (None, "")}
    out = {"source": "app_book_detail", "book": book}
    if include_raw:
        out["raw"] = result.get("raw") or {}
    if include_rec:
        rec = client.book_recommendations(
            book_id, offset=rec_offset, limit=rec_limit)
        rec_books = rec.get("books") or []
        out["recommendations"] = {
            "books": _shape_books(rec_books, detail),
            "count": len(rec_books), "pagination": _pagination(rec),
        }
    return out


def tool_batch_book_detail(args):
    _check_args(args, ("book_ids", "fields", "include_comments", "prepare_export"))
    try:
        unique_ids, _ = DP.validate_book_ids(args.get("book_ids"))
    except ValueError as exc:
        raise ToolInputError(str(exc)) from None
    include_comments = _arg_strict_bool(args, "include_comments", None)
    prepare_export = _arg_strict_bool(args, "prepare_export", False)
    try:
        if "fields" in args:
            selected = DP.validate_fields(args["fields"])
        else:
            selected = list(DP.DEFAULT_BATCH_FIELDS)
            if include_comments is False:
                selected = [f for f in selected if f not in DP.STAT_FIELDS]
    except ValueError as exc:
        raise ToolInputError(str(exc)) from None
    if include_comments is False and any(
            field in DP.STAT_FIELDS for field in selected):
        raise ToolInputError("include_comments=false 与已选统计字段冲突")

    result = DP.batch(get_client(), args["book_ids"], fields=selected,
                      include_comments=include_comments,
                      deadline=time.monotonic() + BATCH_DETAIL_BUDGET_SECONDS)
    if result["failed_count"] == result["unique_count"]:
        raise ToolResultError(result)
    if prepare_export:
        rows = [item["book"] for item in result["items"]
                if item["status"] in ("ok", "partial") and item["book"] is not None]
        _maybe_export(result, rows, result["source"], partial=result["partial"],
                      failed_items=result["failed_count"],
                      partial_items=result["partial_count"])
    return result


def tool_book_comments(args):
    _check_args(args, ("book_id", "sort", "count", "cursor", "include_raw",
                       "pages"))
    book_id = _arg_scalar_text(args, "book_id", default=None)
    if not book_id or not re.fullmatch(r"\d{6,}", book_id):
        raise ToolInputError("book_id 必须是至少 6 位的数字书号")
    sort = _arg_text(args, "sort", default="smart", allowed=("smart", "latest"))
    count = _arg_int(args, "count", default=10, minimum=1, maximum=50)
    cursor = _arg_opaque_text(args, "cursor", default="0")
    include_raw = _arg_bool(args, "include_raw", False)
    pages = _arg_strict_int(args, "pages", default=1, minimum=1, maximum=10)
    if include_raw and pages > 1:
        raise ToolInputError("book_comments include_raw=true 不支持 pages>1")
    client = get_client()
    if pages > 1:
        out, _rows = _continuous_comments(
            client, book_id, sort, count, pages, cursor, include_raw)
        return out
    return client.book_comments(
        book_id, count=count, cursor=cursor, sort=sort, include_raw=include_raw)


def _shelf_storage_label(store, *parts):
    """Privacy-conscious location hint that follows the configured root."""
    prefix = public_location(store.root)
    return "/".join(part for part in (prefix, *parts) if part and part != ".")


def tool_download_job(args):
    if "action" not in args or args["action"] is None:
        raise ToolInputError("缺少必填参数：action")
    action = _arg_choice(args, "action", ("submit", "get", "list", "cancel"))
    try:
        if action == "submit":
            _check_args(args, ("action", "book_id", "start_chapter", "end_chapter",
                               "indent", "output_dir", "overwrite"))
            book_id = args.get("book_id")
            if not isinstance(book_id, str) or re.fullmatch(r"[0-9]{6,}", book_id) is None:
                raise ToolInputError("book_id 必须是至少 6 位的 ASCII 十进制字符串")
            start = _arg_strict_int(args, "start_chapter", default=None, minimum=1)
            end = _arg_strict_int(args, "end_chapter", default=None, minimum=1)
            if start is not None and end is not None and end < start:
                raise ToolInputError("end_chapter 必须 >= start_chapter")
            indent = _arg_strict_bool(args, "indent", True)
            overwrite = _arg_strict_bool(args, "overwrite", False)
            output_dir = args.get("output_dir")
            if "output_dir" in args and (
                    not isinstance(output_dir, str) or not output_dir.strip()):
                raise ToolInputError("output_dir 必须是非空字符串")
            resolved_output = _download_dir(output_dir)
            return get_job_manager().submit(
                book_id, start=start, end=end, indent=indent,
                output_dir=resolved_output, overwrite=overwrite)
        if action == "get":
            _check_args(args, ("action", "job_id"))
            job_id = _arg_required_text(args, "job_id")
            return get_job_manager().get(job_id)
        if action == "list":
            _check_args(args, ("action", "limit"))
            limit = _arg_strict_int(args, "limit", default=10, minimum=1, maximum=50)
            jobs = get_job_manager().list(limit=limit)
            return {"jobs": jobs, "count": len(jobs)}
        _check_args(args, ("action", "job_id"))
        job_id = _arg_required_text(args, "job_id")
        return get_job_manager().cancel(job_id)
    except JobError as exc:
        raise ToolInputError(str(exc)) from None


def tool_export_books(args):
    _check_args(args, ("snapshot_id", "format", "filename", "overwrite",
                       "allow_partial"))
    snapshot_id = _arg_required_text(args, "snapshot_id")
    if "format" not in args or args["format"] is None:
        raise ToolInputError("缺少必填参数：format")
    export_format = _arg_choice(args, "format", ("json", "csv"))
    filename = args.get("filename")
    if not isinstance(filename, str) or filename == "":
        raise ToolInputError("filename 必须是非空字符串")
    overwrite = _arg_strict_bool(args, "overwrite", False)
    allow_partial = _arg_strict_bool(args, "allow_partial", False)
    try:
        return get_export_store().export_books(
            snapshot_id, export_format, filename, overwrite=overwrite,
            allow_partial=allow_partial)
    except SnapshotError as exc:
        raise ToolInputError(str(exc)) from None


def tool_local_bookshelf(args):
    _check_args(args, ("action", "book_id", "query", "output_dir", "overwrite"))
    action = _arg_text(args, "action", default="list",
                       allowed=("list", "add", "get", "remove", "save_offline"))
    store = get_shelf_store()
    if action == "list":
        query = _arg_text(args, "query", default="") if args.get("query") is not None else ""
        books = store.list_books(query=query)
        return {"source": "local_bookshelf", "books": books, "count": len(books),
                "query": query, "storage": _shelf_storage_label(store, "shelf.json"),
                "storage_id": "local_bookshelf.index"}
    book_id = _arg_scalar_text(args, "book_id", default=None)
    if not book_id or not re.fullmatch(r"\d{6,}", book_id):
        raise ToolInputError("book_id 必须是至少 6 位的数字书号")
    if action == "get":
        detail = store.get_detail(book_id)
        if not detail:
            raise ToolInputError("书架中没有这本书：%s" % book_id)
        return detail
    if action == "remove":
        removed = store.remove(book_id)
        if not removed:
            raise ToolInputError("书架中没有这本书：%s" % book_id)
        return {"ok": True, "source": "local_bookshelf", "removed": removed,
                "note": "已移除索引与元数据快照；已下载的离线 TXT 仍保留在原位置。"}
    if action == "add":
        if not store.get_entry(book_id):
            live = get_client().book_detail(book_id)
            entry = store.snapshot_book(live, raw=live.get("raw"), source="live_detail")
        else:
            entry = store.get_entry(book_id)
        return {"ok": True, "source": "live_detail", "entry": entry,
                "storage": _shelf_storage_label(store, "snapshots", "%s.json" % book_id),
                "storage_id": "local_bookshelf.snapshot"}
    # save_offline: download TXT and link it to the local shelf entry.
    entry = store.get_entry(book_id)
    if not entry:
        raise ToolInputError("请先 action='add' 加入书架，再 action='save_offline'")
    output_dir = _arg_text(args, "output_dir", default=None)
    out_path = _download_dir(output_dir)
    overwrite = _arg_bool(args, "overwrite", True)
    store.mark_offline_running(book_id)
    try:
        result = get_client().download_book(book_id, str(out_path), overwrite=overwrite)
    except Exception as exc:
        # A failed save must never leave a stale "ready" claim behind.  The
        # previous successful file/metadata remains under last_success.
        store.mark_offline_failed(book_id, exc)
        raise
    saved = store.mark_offline_done(book_id, result["path"], result)
    return {"ok": True, "source": "local_bookshelf", "entry": saved,
            "download": {"path": result.get("path"), "chapters": result.get("chapters"),
                         "chars": result.get("chars"), "missing": result.get("missing") or []}}


def tool_download_book(args):
    _check_args(args, ("book_id", "output_dir", "start_chapter", "end_chapter",
                       "indent", "overwrite", "preview_chars"))
    book_id = _arg_scalar_text(args, "book_id", default=None)
    if not book_id or not re.fullmatch(r"\d{6,}", book_id):
        raise ToolInputError("book_id 必须是至少 6 位的数字书号")
    output_dir = _arg_text(args, "output_dir", default=None)
    out_path = _download_dir(output_dir)
    start = _arg_int(args, "start_chapter", default=None, minimum=1)
    end = _arg_int(args, "end_chapter", default=None, minimum=1)
    if start is not None and end is not None and start > end:
        raise ToolInputError("start_chapter 不能大于 end_chapter")
    indent = _arg_bool(args, "indent", True)
    overwrite = _arg_bool(args, "overwrite", False)
    preview_chars = _arg_int(args, "preview_chars", default=0, minimum=0, maximum=2000)
    client = get_client()
    result = client.download_book(
        book_id, str(out_path), start=start, end=end,
        indent=indent, overwrite=overwrite,
    )
    file_path = Path(result["path"])
    out = {
        "source": "download_book",
        "book_id": result.get("book_id"), "title": result.get("title"),
        "author": result.get("author"), "path": str(file_path.resolve()),
        "chapters": result.get("chapters"), "chars": result.get("chars"),
        "missing": result.get("missing") or [],
        "bytes": file_path.stat().st_size if file_path.exists() else None,
        "requested_range": {"start": start, "end": end},
    }
    if preview_chars:
        try:
            with file_path.open("r", encoding="utf-8", errors="replace") as fh:
                out["preview"] = fh.read(preview_chars)
        except OSError as exc:
            out["preview_error"] = public_diagnostic_text(exc, "读取预览失败")
    return out


# ---------------------------------------------------------------------------
# MCP 工具定义（schema 可被直接序列化为 tools/list 结果）
# ---------------------------------------------------------------------------
SCALAR = {"anyOf": [{"type": "string"}, {"type": "integer"}]}
DETAIL_PROP = {"type": "string", "enum": ["brief", "full"], "default": "brief",
               "description": "brief 只返回核心字段；full 返回归一化后的全部字段"}
PREPARE_EXPORT_PROP = {"type": "boolean", "default": False,
                       "description": "Create an in-memory metadata snapshot for export_books; does not write a file"}
PAGES_PROP = {"type": "integer", "minimum": 1, "maximum": 10, "default": 1,
              "description": "Continuous pages; strict JSON integer"}

DETAIL_FIELDS_PROP = {
    "type": "array", "minItems": 1, "uniqueItems": True,
    "items": {"type": "string", "enum": sorted(DP.ALLOWED_FIELDS)},
    "description": "Non-empty ordered subset of the P2 detail field whitelist; book_id is always retained",
}

TOOLS = [
    {
        "name": "catalog",
        "description": (
            "Discover this server: the current 7.5.1.32 novel baseline (complete_rank novel 11), "
            "the legacy 65 App ranking keys/groups, Web rank types, category maps, community_square "
            "tabs and book_circle feed parameters, plus pagination hints. Call this first when you "
            "need a rank key or want to confirm which layer is authoritative."
        ),
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "app_rank",
        "description": (
            "Legacy App 65-ranking layer (extension/research; not the current novel baseline). "
            "For the 7.5.1.32 authoritative novel ranking use complete_rank instead. "
            "`rank` takes a key from catalog (e.g. app_recommend, app_completed, classic_classics, "
            "category_new_108). Use pages>1 or offset+session_id from the previous result to paginate; "
            "for lossless pagination keep limit=30 (the server page size) because a smaller limit "
            "only truncates a page while next_offset still advances by the server page. "
            "category_id filters main categories where supported; default depends on rank "
            "(0 normally, 37 for category sub-ranks). Gift/other groups work by key."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "rank": {"type": "string", "description": "Rank key or unique label, e.g. app_recommend, category_new_108"},
                "group": {"type": "string", "enum": ["male", "female", "pub", "gift", "audio_male", "audio_female", "knowledge", "classic", "special", "category"]},
                "offset": {"type": "integer", "minimum": 0, "default": 0},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 30,
                          "description": "Keep 30 for lossless pagination; smaller values only truncate the displayed server page while next_offset advances by 30."},
                "pages": {"type": "integer", "minimum": 1, "maximum": 10, "default": 1,
                          "description": "Sequential pages to fetch (up to 10) and merge/dedupe; default 1. Gift ranks use page_index."},
                "page_index": {"type": "integer", "minimum": 0, "default": 0, "description": "Gift ranks only (0-based)"},
                "category_id": {"type": "integer", "minimum": 0, "description": "Main category ID; omit for rank default (37 for category sub-ranks); 0=all"},
                "session_id": SCALAR,
                "detail": DETAIL_PROP,
                "prepare_export": PREPARE_EXPORT_PROP,
                "include_categories": {"type": "boolean", "default": True},
            },
            "required": ["rank"],
            "additionalProperties": False,
        },
    },
    {
        "name": "web_rank",
        "description": (
            "Legacy Web ranking layer (extension/research; not the default novel ranking). "
            "Fetch a Web ranking: gender male/female, rank_type reading or new, within one main "
            "category (numeric category_id or Chinese name). Returns total and next_offset. "
            "Use categories(source=web) for Web category IDs."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "category": SCALAR | {"description": "Main category ID (e.g. 1140) or Chinese name (e.g. 古风世情)"},
                "gender": {"type": "string", "enum": ["male", "female"], "default": "male"},
                "rank_type": {"type": "string", "enum": ["reading", "new"], "default": "reading"},
                "offset": {"type": "integer", "minimum": 0, "default": 0},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 20},
                "rank_version": {"type": "string", "default": ""},
                "detail": DETAIL_PROP,
                "prepare_export": PREPARE_EXPORT_PROP,
            },
            "required": ["category"],
            "additionalProperties": False,
        },
    },
    {
        "name": "categories",
        "description": (
            "List categories. source=app_new is the default (7.5.1.32 new category page): "
            "6 current channel tabs (男生/女生/听书/出版/短剧/漫画); 男生 has 4 dimensions "
            "(热门/主题/角色/情节). The request matches the captured 7.5.1.32 app request "
            "(category_new_page_715=0, new_category_tab=-1, category_tab_v2=0, "
            "last_choose_tab_v2=0, distinct_style=1). Set legacy=true for the older 7.1.5+ "
            "8-tab/9-dimension config (category_new_page_715=1). Specify tab (name or ID) "
            "and dimension to get atoms, or include_atoms=true for all. "
            "source=web is the legacy full Web tree (male 155 / female 182; filter with "
            "label='主分类' etc). source=app_legacy is the 194 legacy App category cards."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string", "enum": ["web", "app_legacy", "app_new"], "default": "app_new",
                           "description": "app_new = 7.5.1.32 新分类页（默认，6 tab/4 维）；web / app_legacy = 扩展/历史层"},
                "gender": {"type": "string", "enum": ["male", "female"], "default": "male", "description": "source=web only"},
                "label": {"type": "string", "description": "source=web: filter by tag label, e.g. 主分类"},
                "tab": SCALAR | {"description": "app_new: 7.5.1.32 current 0女生 1男生 2出版 3听书/有声 5漫画 6短剧; legacy 4视频 8全部 9经典 10知识 11漫剧"},
                "dimension": {"type": "string", "description": "app_new 7.5.1.32: 热门(热门标签)/主题/角色/情节; legacy may include 口碑/口味/状态/篇幅/时间; app_legacy filters by dim too"},
                "include_atoms": {"type": "boolean", "default": False},
                "include_urls": {"type": "boolean", "default": False},
                "need_hot": {"type": "boolean", "default": False},
                "include_descriptions": {"type": "boolean", "default": False},
                "legacy": {"type": "boolean", "default": False, "description": "app_new: request the older 7.1.5+ 8-tab/9-dim config; default false = 7.5.1.32 6-tab/4-dim"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "app_category_books",
        "description": (
            "Fetch books from App category landing pages. New 7.5.1.32 category page mode is the "
            "default: pass a numeric category from categories(source=app_new), plus genre_type / "
            "gender and selected_items from the atom. category_type is optional: 7.5.1.32 "
            "responses may omit new_category_type (older 7.1.5+ atoms included it). Legacy mode "
            "(old App IDs or Web category IDs/names) is still available with new_page=false. "
            "Supports offset/limit pagination; pass session_id if returned."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "category": SCALAR | {"description": "Numeric category ID; Chinese name allowed only for legacy mode with male/female"},
                "gender": {"type": "string", "enum": ["male", "female", "neutral"], "description": "Default neutral for new_page (now default), otherwise male"},
                "new_page": {"type": "boolean", "default": True, "description": "Default true: 7.5.1.32 new category page; false: legacy App/Web category mode"},
                "category_type": {"type": "integer", "minimum": 0, "description": "new_page: optional; 7.5.1.32 may omit new_category_type. Old mapping: 7男生,8女生,2经典,3知识,4有声,5短剧,6漫画,9漫剧"},
                "selected_items": SCALAR | {"description": "new_page: atom selected_items or filter token(s); defaults to category ID"},
                "selected_item_from_front_page": SCALAR,
                "front_source": {"type": "string", "default": "front_category"},
                "genre_type": {"type": "integer", "minimum": 0, "maximum": 1000, "default": 0, "description": "0=小说；1=听书；160=出版；取自 categories 原子的 genre_type"},
                "offset": {"type": "integer", "minimum": 0, "default": 0},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 20},
                "sort": SCALAR | {"description": "App sort: default/0, hot/24, new/76, score/12 (Chinese names accepted)"},
                "status": SCALAR | {"description": "App status: all/2, completed/0, ongoing/1, updated/3"},
                "word_number": SCALAR | {"description": "App word filter: all/0, u100/1, 100-300/2, 300plus/3"},
                "sub_category": SCALAR,
                "algo_type": {"type": "integer", "minimum": 0},
                "session_id": SCALAR,
                "detail": DETAIL_PROP,
                "prepare_export": PREPARE_EXPORT_PROP,
            },
            "required": ["category"],
            "additionalProperties": False,
        },
    },
    {
        "name": "web_category_books",
        "description": (
            "Fetch books from a Web library category. category accepts numeric ID or Chinese main "
            "category name; returns has_more/total_count and supports page_index pagination."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "category": SCALAR | {"description": "Main category ID or Chinese name, e.g. 1140 / 东方仙侠"},
                "gender": {"type": "string", "enum": ["male", "female"], "default": "male"},
                "page_index": {"type": "integer", "minimum": 0, "default": 0},
                "limit": {"type": "integer", "minimum": 1, "maximum": 50, "default": 18},
                "sort": SCALAR | {"description": "Web sort: hot/0, new/1, word/2"},
                "creation_status": {"type": "integer", "default": -1, "description": "-1=all, others passed through"},
                "word_count": {"type": "integer", "default": -1},
                "book_type": {"type": "integer", "default": -1},
                "detail": DETAIL_PROP,
                "prepare_export": PREPARE_EXPORT_PROP,
            },
            "required": ["category"],
            "additionalProperties": False,
        },
    },
    {
        "name": "recommend",
        "description": (
            "Fetch recommendations. source=home: bookstore home modules; source=tab: bottom tab "
            "(optional tab_type such as 推荐/小说/经典); source=plan: 新书首秀; source=book: "
            "recommendations by book_id with offset/limit pagination."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string", "enum": ["home", "tab", "plan", "book"], "default": "home"},
                "tab_type": SCALAR | {"description": "source=tab: name or number, e.g. 推荐(2), 小说(25), 经典(11), 知识(12), 听书(5)"},
                "book_id": SCALAR | {"description": "source=book: base book ID"},
                "offset": {"type": "integer", "minimum": 0, "description": "source=book only"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 50, "description": "source=book only; default 10"},
                "session_id": SCALAR,
                "detail": DETAIL_PROP,
                "prepare_export": PREPARE_EXPORT_PROP,
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "search",
        "description": (
            "App search. mode=books searches books (tab_type default 3; returns books, has_more, "
            "next_offset, search_id, passback). For the next page pass offset=next_offset plus "
            "the previous search_id and passback; pages=1..10 (default 1) fetches sequential "
            "pages and prepare_export=true creates a snapshot for export_books. mode=suggest "
            "returns 10 keyword suggestions and is single-page only: pages must be omitted or 1 "
            "(pages>1 and prepare_export=true are rejected before any upstream call). When "
            "prepare_export=true or pages>1, a mismatched actual tab is rejected as "
            "identity_mismatch; ordinary single-page search may fall back to the first tab. "
            "selected_items adds selector filters (rows from selector_rows; comma-separated IDs); "
            "category boards are not a separate rank route: get category_suggestions[].search_source_id "
            "from mode=suggest, then call mode=books with search_source_id+clicked_content=auto."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search keyword, e.g. 斗破"},
                "mode": {"type": "string", "enum": ["books", "suggest"], "default": "books"},
                "tab_type": SCALAR | {"description": "Default 3=书籍; accepts numeric or 综合/听书/书籍/社区/全文/用户/漫画/短剧/买书/漫剧"},
                "offset": {"type": "integer", "minimum": 0, "default": 0},
                "search_id": SCALAR | {"description": "From previous search result; required for real pagination"},
                "passback": SCALAR | {"description": "From previous search result; required for real pagination"},
                "selected_items": SCALAR | {"description": "Comma-separated selector_item_id values from selector_rows (e.g. creation_status_loading,word_num_gte100,sort_score); mode=books only; keep on pagination"},
                "search_source_id": SCALAR | {"description": "Category suggestion search_source_id from mode=suggest category_suggestions; App category boards use this instead of a separate rank route"},
                "clicked_content": SCALAR | {"description": "With search_source_id, pass auto to mimic tapping the category suggestion; default auto when search_source_id is set"},
                "detail": DETAIL_PROP,
                "pages": {
                    "type": "integer", "minimum": 1, "maximum": 10, "default": 1,
                    "description": "Continuous pages for mode=books (1-10, default 1); mode=suggest accepts only omitted or 1. Strict JSON integer",
                },
                "prepare_export": {
                    "type": "boolean", "default": False,
                    "description": "mode=books only: create an in-memory metadata snapshot for export_books without writing a file; requires strict actual-tab identity (ordinary single-page search may fall back); mode=suggest rejects true",
                },
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "book_detail",
        "description": (
            "Get normalized book details by book_id: author, score, abstract, word count, "
            "chapters, first/last chapter, related IDs, created_at, updated_at "
            "(last_publish_time), last_chapter_update_at, first_online_at, finished_at. "
            "By default also fetches the anonymous book-review summary: score_count (点评人数), "
            "score_text (e.g. 8.1万人点评) and comment_count (书评条数); set include_comments=false "
            "to skip that extra request. include_raw=true adds the raw 218-field detail response; "
            "include_recommendations=true adds reader recommendations. When fields is supplied, "
            "only book_id/fields/include_comments are allowed and review statistics are requested "
            "only when the selected fields need them; the include_comments default=true applies "
            "only when fields is omitted."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "book_id": SCALAR | {"description": "Book ID"},
                "fields": DETAIL_FIELDS_PROP,
                "include_raw": {"type": "boolean", "default": False},
                "include_comments": {"type": "boolean", "default": True,
                                     "description": "Include score_count/score_text/comment_count from the anonymous book-review list"},
                "include_recommendations": {"type": "boolean", "default": False},
                "rec_limit": {"type": "integer", "minimum": 1, "maximum": 50, "default": 5},
                "rec_offset": {"type": "integer", "minimum": 0, "default": 0},
                "detail": DETAIL_PROP,
            },
            "required": ["book_id"],
            "additionalProperties": False,
            "oneOf": [
                {
                    "required": ["fields"],
                    "not": {"anyOf": [
                        {"required": ["include_raw"]},
                        {"required": ["include_recommendations"]},
                        {"required": ["rec_limit"]},
                        {"required": ["rec_offset"]},
                        {"required": ["detail"]},
                    ]},
                },
                {"not": {"required": ["fields"]}},
            ],
        },
    },
    {
        "name": "batch_book_detail",
        "description": (
            "Fetch normalized details for 1--20 book IDs with strict validation, first-occurrence "
            "deduplication and the shared P2 field projection. Returns per-item status, original "
            "input indices, counts and optional export snapshot; all-failed batches remain parseable JSON."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "book_ids": {"type": "array", "minItems": 1, "maxItems": 20,
                             "items": {"type": "string", "pattern": "^[0-9]{6,}$"},
                             "description": "Book IDs; length is checked before deduplication"},
                "fields": DETAIL_FIELDS_PROP,
                "include_comments": {"type": "boolean",
                                     "description": "Omit to infer from selected statistics; false conflicts with selected score_count/comment_count"},
                "prepare_export": PREPARE_EXPORT_PROP,
            },
            "required": ["book_ids"],
            "additionalProperties": False,
        },
    },
    {
        "name": "book_comments",
        "description": (
            "Fetch anonymous book reviews (书评) for a book. Returns score_count (点评人数, "
            "extra.score_cnt), score_text (e.g. 8.1万人点评), comment_count/total (书评条数, "
            "common_list_info.total, not deduplicated unique users), and concrete comments "
            "with text, user_name, score, score_suffix_text, created_at, digg_count, "
            "reply_count and reading time. sort=smart (default) includes counts; paginate by "
            "passing the previous next_cursor as cursor. sort=latest returns newest reviews "
            "but the upstream omits counts (score_count/comment_count are null)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "book_id": SCALAR | {"description": "Book ID"},
                "sort": {"type": "string", "enum": ["smart", "latest"], "default": "smart",
                         "description": "smart=SmartHot, includes counts; latest=TimeDesc, no counts"},
                "count": {"type": "integer", "minimum": 1, "maximum": 50, "default": 10,
                          "description": "Reviews per page"},
                "cursor": SCALAR | {"description": "Pagination cursor; omit/0 for the first page, then pass next_cursor"},
                "include_raw": {"type": "boolean", "default": False,
                                "description": "Include raw data object from upstream (single-page only; incompatible with pages>1)"},
                "pages": PAGES_PROP,
            },
            "required": ["book_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "export_books",
        "description": (
            "Export a prepared in-memory metadata snapshot as JSON or CSV. Writes only whitelisted "
            "book metadata columns; never fetches network data or exports abstracts/chapters/reviews."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "snapshot_id": {"type": "string"},
                "format": {"type": "string", "enum": ["json", "csv"]},
                "filename": {"type": "string", "description": "Single safe filename with matching .json/.csv extension"},
                "overwrite": {"type": "boolean", "default": False},
                "allow_partial": {"type": "boolean", "default": False},
            },
            "required": ["snapshot_id", "format", "filename"],
            "additionalProperties": False,
        },
    },
    {
        "name": "local_bookshelf",
        "description": (
            "Manage the local persistent bookshelf (本地书架). Locations follow explicit startup config > "
            "FANQIE_BOOKSHELF_DIR > default bookshelf/ beside the service; relative env values resolve against "
            "process cwd. action=list returns saved entries plus an accurate storage hint and storage_id; add saves "
            "a full metadata snapshot via the anonymous detail API; get returns the local snapshot even if upstream "
            "is later unavailable; remove deletes the entry/snapshot (already downloaded TXT files remain in place); "
            "save_offline downloads the full TXT using output_dir > FANQIE_DOWNLOAD_DIR > default downloads/ "
            "(default overwrite=true). status reflects the latest attempt; last_success keeps the last verified "
            "TXT metadata/path association downloadable after a failed retry, without exposing private "
            "paths in public results. Metadata snapshot and offline TXT are separate saves. This is a local "
            "personal library, not someone else's shelf and not a way to fetch unpublished/delisted content; only "
            "use for personal backup/study."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["list", "add", "get", "remove", "save_offline"],
                            "default": "list"},
                "book_id": SCALAR | {"description": "Book ID; required for add/get/remove/save_offline"},
                "query": {"type": "string", "description": "Optional local search for action=list (title/author/category/abstract)"},
                "output_dir": {"type": "string", "description": "save_offline TXT target directory; explicit relative values resolve against the server/package directory; fallback is FANQIE_DOWNLOAD_DIR then the server's downloads/ default"},
                "overwrite": {"type": "boolean", "default": True, "description": "save_offline overwrite existing TXT"},
            },
            "required": [],
            "additionalProperties": False,
        },
    },
    {
        "name": "download_book",
        "description": (
            "Download a whole book as UTF-8 TXT locally using the verified anonymous official "
            "reading chain. May take from seconds to minutes for long books; limit with "
            "start_chapter/end_chapter for partial downloads. Writes a file under output_dir "
            "(default: FANQIE_DOWNLOAD_DIR when set, else the server's downloads/ directory). Only for personal "
            "backup/study; respect copyright. Default overwrite=false; set overwrite=true only "
            "when replacing an existing file is explicitly allowed."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "book_id": SCALAR | {"description": "Book ID"},
                "output_dir": {"type": "string", "description": "Directory path; explicit relative values resolve against the server/package directory; default FANQIE_DOWNLOAD_DIR or the server's downloads/ directory"},
                "start_chapter": {"type": "integer", "minimum": 1},
                "end_chapter": {"type": "integer", "minimum": 1},
                "indent": {"type": "boolean", "default": True},
                "overwrite": {"type": "boolean", "default": False},
                "preview_chars": {"type": "integer", "minimum": 0, "maximum": 2000, "default": 0,
                                  "description": "Optionally include the first N characters of the saved TXT"},
            },
            "required": ["book_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "download_job",
        "description": (
            "Submit, inspect, list or cancel a background single-book TXT download. Submission is "
            "non-blocking; jobs are persisted and interrupted jobs are never auto-resumed. "
            "action is required: submit requires book_id (optional output_dir/start_chapter/"
            "end_chapter/indent/overwrite); get and cancel require job_id; list accepts only "
            "limit; arguments for another action are rejected."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["submit", "get", "list", "cancel"]},
                "job_id": {"type": "string"},
                "book_id": {"type": "string", "pattern": "^[0-9]{6,}$",
                            "description": "Book ID for submit; ASCII decimal string only"},
                "start_chapter": {"type": "integer", "minimum": 1},
                "end_chapter": {"type": "integer", "minimum": 1},
                "indent": {"type": "boolean", "default": True},
                "output_dir": {"type": "string"},
                "overwrite": {"type": "boolean", "default": False},
                "limit": {"type": "integer", "minimum": 1, "maximum": 50, "default": 10},
            },
            "required": ["action"],
            "additionalProperties": False,
        },
    },
    {
        "name": "complete_rank",
        "description": (
            "7.5.1.32 authoritative novel ranking (cell 7098235271900037133): 小说 11 项 "
            "(推荐/完本/新书/书友/追更/黑马/巅峰/书荒/礼物/阅读/作者). The 7 出版 entries "
            "remain available as extension/compatibility, not as part of the network-novel baseline. "
            "mode=catalog lists all 18 keys with baseline/scope; mode=rank fetches a page. "
            "authors/topics ranks return authors/topics (not books). "
            "Old 65 ranks stay in app_rank as the extension/research layer; Web ranks stay in "
            "web_rank as the Web legacy layer; do not mix them with this baseline. "
            "巅峰榜 is nested (月榜/男生榜/女生榜; sub_cell selects) and 书荒榜 is 14 topics. "
            "Use pages>1 or offset+session_id for book ranks; keep limit=30 for lossless paging; "
            "author/topic ranks return the full 50/14 and ignore limit truncation."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "mode": {"type": "string", "enum": ["catalog", "rank"], "default": "rank"},
                "rank": {"type": "string", "description": "complete_* key or unique label; required for mode=rank"},
                "section": {"type": "string", "enum": ["novel", "pub"], "description": "Optional disambiguation for labels"},
                "offset": {"type": "integer", "minimum": 0, "default": 0},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 30,
                          "description": "Book ranks: keep 30 for lossless pagination. Author/topic ranks always return the full 50/14."},
                "pages": {"type": "integer", "minimum": 1, "maximum": 10, "default": 1},
                "sub_cell": {"type": "string", "description": "巅峰榜 sub-cell: 月榜 (default), 男生榜, 女生榜"},
                "session_id": SCALAR,
                "detail": DETAIL_PROP,
                "prepare_export": PREPARE_EXPORT_PROP,
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "author_works",
        "description": (
            "Fetch all works of an author via /reading/user/author_book/get/v:version/. "
            "author_id accepts the numeric AuthorId from complete_rank author cards (or 2_<AuthorId>); "
            "the server requires user_id=2_<AuthorId> (raw numeric returns total=0). "
            "offset/limit paginate; total and has_more are returned. Read-only, anonymous."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "author_id": SCALAR | {"description": "Numeric AuthorId from complete_rank authors, or 2_<AuthorId>"},
                "offset": {"type": "integer", "minimum": 0, "default": 0},
                "limit": {"type": "integer", "minimum": 1, "maximum": 50, "default": 10},
                "detail": DETAIL_PROP,
                "prepare_export": PREPARE_EXPORT_PROP,
            },
            "required": ["author_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "book_topics",
        "description": (
            "旧书荒榜/话题模块 (anonymous): action=rank returns the 14-topic 书荒榜 (no paging); "
            "action=detail returns topic title/content/counts + 10 hottest books (hot_books); "
            "action=posts returns topic posts with comment_count, has_more, next_offset and session_id; "
            "pass previous next_offset+session_id for the next page. This is the legacy 书荒 topic "
            "module; the 7.5.1.32 four-tab 广场 is community_square, and 书圈 is book_circle. "
            "User profile data is not exposed."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["rank", "detail", "posts"], "default": "rank"},
                "topic_id": SCALAR | {"description": "Required for action=detail|posts; numeric topic ID"},
                "offset": {"type": "integer", "minimum": 0, "default": 0},
                "count": {"type": "integer", "minimum": 1, "maximum": 50, "default": 10},
                "sort": {"type": "string", "enum": ["smart_hot", "latest"], "default": "smart_hot"},
                "session_id": SCALAR,
                "detail": DETAIL_PROP,
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "community_square",
        "description": (
            "7.5.1.32 广场（社区广场）四 tab：综合/书荒/讨论/创作 "
            "(bookmall/tab?from=community_square，tab_type 40-43)。"
            "Returns normalized posts/topics/book_groups/modules. "
            "This is NOT the book-circle forum/square circle list; use book_circle for that. "
            "The square tabs are server-curated pages; has_more/next_offset are passed through. "
            "Only public anonymous UGC is returned; user profile details are not exposed."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "tab": SCALAR | {"description": "综合(40)/书荒(41)/讨论(42)/创作(43) or numeric; default 综合"},
                "offset": {"type": "integer", "minimum": 0, "default": 0},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 20},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "book_circle",
        "description": (
            "7.5.1.32 书圈。action=square: 书圈广场 (forum/square; 全部圈子/最近浏览/我订阅); "
            "action=square_cell: 一个圈子的分页 (tab_type+cell_id+cell_name); "
            "action=desc: 按 book_id 找书圈 (forum/desc); "
            "action=detail: 按 forum_id 取书圈详情; "
            "action=feed: 单本书书圈帖子流 (bookmall/cell/change?from=forum_double_col). "
            "IMPORTANT: 7.5.1.32 书圈帖子流不是 forum/get_mixed；"
            "tab=推荐/创作/作者下场 (tab_type 54/50/51)；"
            "推荐下 sort=综合/最热/最新 对应 selected_items=recommend_common/hot/create_time，"
            "请求没有单独的 sort 字段。User profile data is not exposed."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["square", "square_cell", "desc", "detail", "feed"], "default": "square"},
                "book_id": SCALAR | {"description": "desc/feed: book ID"},
                "forum_id": SCALAR | {"description": "detail/feed: forum ID"},
                "tab": SCALAR | {"description": "square: 1/全部圈子, 3/最近浏览, 2/我订阅的; feed: recommend/creation/author or 推荐/创作/作者下场"},
                "sort": SCALAR | {"description": "feed 推荐下: common/hot/new or 综合/最热/最新"},
                "tab_type": {"type": "integer", "minimum": 1, "description": "square_cell: 1/3/2"},
                "cell_id": {"type": "integer", "minimum": 0, "description": "square_cell: cell_id from action=square"},
                "cell_name": {"type": "string", "description": "square_cell: cell name from action=square"},
                "offset": {"type": "integer", "minimum": 0, "default": 0},
                "limit": {"type": "integer", "minimum": 1, "maximum": 50, "default": 10,
                          "description": "feed default 10; square_cell can pass 20"},
            },
            "additionalProperties": False,
        },
    },
]

TOOL_HANDLERS = {
    "catalog": tool_catalog,
    "app_rank": tool_app_rank,
    "web_rank": tool_web_rank,
    "categories": tool_categories,
    "app_category_books": tool_app_category_books,
    "web_category_books": tool_web_category_books,
    "recommend": tool_recommend,
    "search": tool_search,
    "book_detail": tool_book_detail,
    "batch_book_detail": tool_batch_book_detail,
    "book_comments": tool_book_comments,
    "local_bookshelf": tool_local_bookshelf,
    "download_book": tool_download_book,
    "export_books": tool_export_books,
    "download_job": tool_download_job,
    "complete_rank": tool_complete_rank,
    "author_works": tool_author_works,
    "book_topics": tool_book_topics,
    "community_square": tool_community_square,
    "book_circle": tool_book_circle,
}


def _tool_annotations(name):
    if name == "download_book":
        return {"readOnlyHint": False, "destructiveHint": True,
                "idempotentHint": False, "openWorldHint": True}
    if name in ("local_bookshelf", "download_job"):
        return {"readOnlyHint": False, "destructiveHint": True,
                "idempotentHint": False, "openWorldHint": True}
    if name == "export_books":
        return {"readOnlyHint": False, "destructiveHint": True,
                "idempotentHint": False, "openWorldHint": False}
    return {"readOnlyHint": True, "destructiveHint": False,
            "idempotentHint": False, "openWorldHint": True}


def _tool_specs():
    specs = []
    for tool in TOOLS:
        item = dict(tool)
        item["annotations"] = _tool_annotations(tool["name"])
        specs.append(item)
    return specs


# ---------------------------------------------------------------------------
# JSON-RPC / MCP stdio 循环
# ---------------------------------------------------------------------------
class RpcError(Exception):
    def __init__(self, code, message, data=None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.data = data


def _send(message):
    data = json.dumps(message, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    sys.stdout.buffer.write(data + b"\n")
    sys.stdout.buffer.flush()


def _rpc_error(req_id, code, message, data=None):
    err = {"code": code, "message": message}
    if data is not None:
        err["data"] = data
    return {"jsonrpc": "2.0", "id": req_id, "error": err}


def _handle_initialize(params):
    if not isinstance(params, dict):
        raise RpcError(-32602, "initialize 参数必须是对象")
    requested = params.get("protocolVersion")
    protocol = requested if requested in SUPPORTED_PROTOCOLS else DEFAULT_PROTOCOL
    return {
        "protocolVersion": protocol,
        "capabilities": {"tools": {"listChanged": False}},
        "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
        "instructions": INSTRUCTIONS,
    }


def _tool_error_operation(name, arguments):
    if name == "local_bookshelf":
        action = arguments.get("action")
        return {
            "save_offline": "保存失败", "add": "加入书架失败",
            "remove": "移出书架失败", "list": "读取书架失败",
            "get": "读取书架失败",
        }.get(action, "书架操作失败")
    if name == "download_book":
        return "下载失败"
    if name == "export_books":
        return "导出失败"
    if name == "download_job":
        return "任务操作失败"
    if name == "batch_book_detail":
        return "批量详情失败"
    return "工具执行失败"


def _handle_tools_call(params):
    if not isinstance(params, dict):
        raise RpcError(-32602, "tools/call 参数必须是对象")
    name = params.get("name")
    if not isinstance(name, str) or name not in TOOL_HANDLERS:
        raise RpcError(-32602, "未知工具：%s；可用：%s" % (
            name, "、".join(TOOL_HANDLERS)))
    arguments = params.get("arguments")
    if arguments is None:
        arguments = {}
    if not isinstance(arguments, dict):
        raise RpcError(-32602, "arguments 必须是对象")
    handler = TOOL_HANDLERS[name]
    try:
        payload = handler(arguments)
    except ToolResultError as exc:
        return {"content": [{"type": "text",
                             "text": json.dumps(exc.payload, ensure_ascii=False)}],
                "isError": True}
    except ToolInputError as exc:
        text = public_diagnostic_text(exc, "参数错误")
        return {"content": [{"type": "text", "text": text}], "isError": True}
    except F.FanqieError as exc:
        text = public_diagnostic_text(exc, _tool_error_operation(name, arguments))
        return {"content": [{"type": "text", "text": text}], "isError": True}
    except (OSError, ValueError) as exc:
        text = public_diagnostic_text(exc, _tool_error_operation(name, arguments))
        return {"content": [{"type": "text", "text": text}], "isError": True}
    except Exception as exc:  # noqa: BLE001
        log("tool %s failed:\n%s" % (name, traceback.format_exc()))
        text = public_diagnostic_text(exc, _tool_error_operation(name, arguments))
        return {"content": [{"type": "text", "text": text}], "isError": True}
    return {
        "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}],
        "isError": False,
    }


def _handle_request(message):
    method = message.get("method")
    params = message.get("params")
    if method == "initialize":
        return _handle_initialize(params if params is not None else {})
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": _tool_specs()}
    if method == "tools/call":
        return _handle_tools_call(params)
    raise RpcError(-32601, "Method not found: %s" % method)


def serve_forever():
    stdin = sys.stdin.buffer
    for raw in stdin:
        line = raw.strip()
        if not line:
            continue
        try:
            message = json.loads(line.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            _send(_rpc_error(None, -32700, "Parse error: %s" % exc))
            continue
        if isinstance(message, list):
            _send(_rpc_error(None, -32600, "Batch requests are not supported"))
            continue
        if not isinstance(message, dict):
            _send(_rpc_error(None, -32600, "Invalid Request"))
            continue
        if "method" not in message:
            # 收到客户端发来的 response（本服务不主动发请求），忽略。
            continue
        has_id = "id" in message
        req_id = message.get("id")
        if message.get("jsonrpc") != "2.0" or not isinstance(message.get("method"), str):
            if has_id:
                _send(_rpc_error(req_id, -32600, "Invalid Request"))
            continue
        try:
            result = _handle_request(message)
        except RpcError as exc:
            log("rpc error", exc.code, exc.message)
            if has_id:
                _send(_rpc_error(req_id, exc.code, exc.message, exc.data))
            continue
        except Exception as exc:  # noqa: BLE001
            log("unhandled:\n%s" % traceback.format_exc())
            if has_id:
                _send(_rpc_error(req_id, -32603, public_diagnostic_text(
                    exc, "内部错误")))
            continue
        if has_id:
            _send({"jsonrpc": "2.0", "id": req_id, "result": result})


if __name__ == "__main__":
    try:
        serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if _JOB_MANAGER is not None:
            _JOB_MANAGER.close()
