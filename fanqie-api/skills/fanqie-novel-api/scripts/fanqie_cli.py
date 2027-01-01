#!/usr/bin/env python3
"""番茄小说接口命令行：榜单、分类、推荐与整本下载。

示例：
  python fanqie_cli.py ranks
  python fanqie_cli.py rank --source app --rank app_completed
  python fanqie_cli.py rank --source web --gender female --type reading --category 古风世情
  python fanqie_cli.py categories --gender female
  python fanqie_cli.py category-books --category 豪门总裁 --gender female --limit 20
  python fanqie_cli.py recommend --source home
  python fanqie_cli.py download 7143038691944959011 --out downloads
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import re
import sys
import time
from pathlib import Path

import fanqie_api as F
import official_api as OA
from bookshelf_store import BookshelfStore


def eprint(*args, **kwargs):
    print(*args, file=sys.stderr, **kwargs)


def configure_stdio():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


# ---------------------------------------------------------------------------
# 表格 / CSV / JSON 输出
# ---------------------------------------------------------------------------
BOOK_COLUMNS = [
    ("rank", "名次"), ("book_id", "book_id"), ("title", "书名"),
    ("author", "作者"), ("category", "分类"), ("status", "状态"),
    ("score", "评分"), ("word_count_text", "字数"),
    ("read_count_text", "在读"), ("cover", "封面"),
]
WEB_CATEGORY_COLUMNS = [
    ("category_id", "category_id"), ("label", "标签"),
    ("name", "分类"), ("description", "说明"), ("cover", "封面"),
]
APP_CATEGORY_COLUMNS = [
    ("category_id", "category_id"), ("name", "分类"),
    ("dim_name", "维度"), ("dim", "dim"),
    ("genre_type", "genre_type"), ("book_type", "book_type"),
    ("description", "说明"), ("cover", "封面"),
]
APP_NEW_CATEGORY_COLUMNS = [
    ("dimension", "维度"), ("name", "名称"), ("category_id", "category_id"),
    ("selected_items", "selected_items"), ("category_type", "category_type"),
]
APP_NEW_TAB_IDS = {
    "女生": 0, "男生": 1, "出版": 2, "有声": 3, "视频": 4, "漫画": 5,
    "短剧": 6, "全部": 8, "经典": 9, "知识": 10, "漫剧": 11,
}
SEARCH_TAB_TYPES = {
    "综合": 1, "听书": 2, "书籍": 3, "社区": 4, "全文": 5, "用户": 6,
    "漫画": 8, "短剧": 11, "买书": 13, "漫剧": 19,
}
INFO_COLUMNS = BOOK_COLUMNS + [
    ("chapter_count", "章节数"), ("first_chapter_title", "首章"),
    ("last_chapter_title", "末章"), ("publisher", "出版社"),
    ("isbn", "ISBN"), ("last_chapter_update_time", "末章更新时间"),
    ("created_at", "创建时间"), ("updated_at", "最近更新"),
    ("last_chapter_update_at", "末章更新时间(可读)"), ("first_online_at", "最早上线"),
    ("finished_at", "完结时间"), ("score_count", "点评人数"),
    ("score_text", "点评文案"), ("comment_count", "书评条数"),
    ("read_count_all", "累计阅读"), ("all_bookshelf_count", "书架收藏"),
    ("listen_count", "听书人数"),
]
COMMENT_COLUMNS = [
    ("comment_id", "comment_id"), ("user_name", "用户"), ("user_id", "user_id"),
    ("score", "评分"), ("score_suffix_text", "评分说明"), ("created_at", "时间"),
    ("digg_count", "点赞"), ("reply_count", "回复"), ("read_duration_ms", "阅读时长ms"),
    ("text", "书评内容"),
]


def _cell(value):
    if value is None:
        return ""
    return re.sub(r"[\t\r\n]+", " ", str(value)).strip()


def _word_text(book):
    return _cell(book.get("word_count_text") or (
        book.get("word_count") if book.get("word_count") is not None else ""))


def format_books_table(books):
    lines = ["名次\tbook_id\t书名\t作者\t分类\t状态\t评分\t字数\t在读"]
    if not books:
        lines.append("（没有书籍）")
    for i, book in enumerate(books, 1):
        rank = book.get("rank", i)
        lines.append("\t".join([
            _cell(rank), _cell(book.get("book_id")), _cell(book.get("title")),
            _cell(book.get("author")), _cell(book.get("category")),
            _cell(book.get("status")), _cell(book.get("score")),
            _word_text(book), _cell(book.get("read_count_text")),
        ]))
    return lines


def format_categories_table(categories, source):
    if source == "web":
        lines = ["category_id\t标签\t分类\t说明"]
        for c in categories:
            lines.append("\t".join([
                _cell(c.get("category_id")), _cell(c.get("label")),
                _cell(c.get("name")), _cell(c.get("description")),
            ]))
    else:
        lines = ["category_id\t分类\t维度\tdim\tgenre_type\tbook_type"]
        for c in categories:
            lines.append("\t".join([
                _cell(c.get("category_id")), _cell(c.get("name")),
                _cell(c.get("dim_name")), _cell(c.get("dim")),
                _cell(c.get("genre_type")), _cell(c.get("book_type")),
            ]))
    return lines


def make_csv(rows, columns):
    buf = io.StringIO(newline="")
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow([label for _, label in columns])
    for row in rows:
        writer.writerow(["" if row.get(key) is None else row.get(key) for key, _ in columns])
    return buf.getvalue().rstrip("\n")


def choose_format(args):
    if args.format:
        return args.format
    if args.out:
        suffix = Path(args.out).suffix.lower()
        if suffix == ".json":
            return "json"
        if suffix == ".csv":
            return "csv"
    return "table"


def emit(payload, table_lines, args, csv_rows=None, csv_columns=None):
    fmt = choose_format(args)
    if fmt == "json":
        text = json.dumps(payload, ensure_ascii=False, indent=2)
    elif fmt == "csv":
        text = make_csv(csv_rows if csv_rows is not None else [],
                        csv_columns if csv_columns is not None else [])
    else:
        text = "\n".join(table_lines)
    if args.out:
        path = Path(args.out)
        if path.parent and str(path.parent) != ".":
            path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text + "\n", encoding="utf-8", newline="\n")
        eprint("已写入：%s（%s）" % (path, fmt))
    else:
        print(text)


def _csv_books(books, module=None):
    rows = []
    for i, book in enumerate(books, 1):
        row = dict(book)
        if module is not None:
            row["module"] = module
        if "rank" not in row:
            row["rank"] = i
        rows.append(row)
    return rows


# ---------------------------------------------------------------------------
# 下载
# ---------------------------------------------------------------------------
def parse_book_id(value):
    text = str(value).strip()
    for pattern in (
        r"/page/(\d{6,})", r"/reader/(\d{6,})", r"bookId=(\d{6,})",
        r"^\s*(\d{6,})\s*$",
    ):
        match = re.search(pattern, text)
        if match:
            return match.group(1)
    match = re.search(r"(\d{6,})", text)
    return match.group(1) if match else None


def collect_book_ids(node, out, seen):
    if isinstance(node, dict):
        bid = node.get("book_id") or node.get("bookId")
        if bid and (node.get("title") or node.get("book_name") or node.get("bookName")):
            bid = str(bid)
            if re.fullmatch(r"\d{6,}", bid) and bid not in seen:
                seen.add(bid)
                out.append(bid)
            return
        for value in node.values():
            collect_book_ids(value, out, seen)
    elif isinstance(node, list):
        for value in node:
            collect_book_ids(value, out, seen)


def _collect_ids_from_payload(payload):
    ids, seen = [], set()
    collect_book_ids(payload, ids, seen)
    return ids


def resolve_cli_download_dir(args, explicit=None):
    """Directory for this CLI call: explicit > FANQIE_DOWNLOAD_DIR > downloads/.

    ``explicit`` is an already-selected --out/--download value.  ``None``
    means the user did not pass one (argparse default is None), so the
    shared environment variable is consulted.  Passing the literal
    ``downloads`` is an explicit choice and still beats the environment.
    """
    import fanqie_paths as FP
    selected = explicit
    if selected is None:
        selected = getattr(args, "download", None)
    return FP.resolve_download_dir(selected, default="downloads")


def download_ids(client, ids, args, limit=0, outdir=None):
    if not ids:
        return 0
    if limit and limit > 0:
        ids = ids[:limit]
    total = len(ids)
    failed = 0
    outdir = str(resolve_cli_download_dir(args, outdir))
    for index, book_id in enumerate(ids, 1):
        eprint("[%d/%d] 下载 %s ..." % (index, total, book_id))
        try:
            result = client.download_book(
                book_id, outdir, start=args.start, end=args.end,
                indent=not args.no_indent, overwrite=args.overwrite)
            msg = "  -> %s（%d 章" % (result["path"], result["chapters"])
            if result["missing"]:
                msg += "，缺失 %d 章：%s" % (
                    len(result["missing"]), ",".join(map(str, result["missing"][:12])))
            msg += "）"
            eprint(msg)
        except Exception as exc:  # 单本失败不应中断批量任务
            failed += 1
            eprint("  失败：%s" % exc)
    eprint("下载完成：成功 %d，失败 %d" % (total - failed, failed))
    return failed


# ---------------------------------------------------------------------------
# 命令实现
# ---------------------------------------------------------------------------
def cmd_ranks(client, args):
    lines = []
    if args.source in ("all", "complete"):
        lines.append("App 7.5.1.32 完整榜单（--source complete --rank <key>；新 cell 7098235271900037133）")
        lines.append("key\tsection\t榜单\tkind\t参数")
        for row in F.FanqieClient.app_complete_rank_catalog():
            lines.append("%s\t%s\t%s\t%s\talgo_type=%s" % (
                row["key"], row["section_label"], row["label"], row["kind"], row["algo_type"]))
        lines.append("  小说 11 项 + 出版 7 项；作者榜返回 authors，书荒榜返回 topics（不是书籍）。")
        lines.append("  巅峰榜为嵌套子榜，加 --sub-cell 月榜|男生榜|女生榜（默认月榜）。")
        lines.append("  旧 65 榜保留为扩展研究层：--source app；两层不得混用。")
        lines.append("")
    if args.source in ("all", "app"):
        lines.append("App 扩展/历史研究榜（--source app --rank <key>；旧 65 榜，另一套 cell）")
        lines.append("key\tgroup\t榜单\t参数")
        for row in F.FanqieClient.app_rank_catalog():
            param = ("algo_type=%s" % row["algo_type"]) if "algo_type" in row else (
                "rank_type=%s" % row["rank_type"])
            lines.append("%s\t%s\t%s\t%s" % (
                row["key"], row["group"], row["label"], param))
        lines.append("")
        lines.append("App 书城推荐（单独命令）：")
        lines.append("  recommend --source home   # 书城首页模块")
        lines.append("  recommend --source tab    # 底部 tab 推荐流")
        lines.append("")
    if args.source in ("all", "web"):
        lines.append("Web 分类榜（--source web）：")
        lines.append("  rank --source web --gender male|female --type reading|new --category <分类ID或名称>")
        lines.append("  分类 ID/名称：先用 categories --gender male|female 查看。")
        lines.append("  每页最多 100 本；翻页时把上一次输出的 rank_version 传给 --rank-version。")
    print("\n".join(lines))


def _render_rank_table(result):
    lines = []
    lines.append("来源：%s" % result.get("source"))
    if result.get("source") == "web_rank":
        resolved = result.get("resolved_category") or {}
        category_text = resolved.get("name") or result.get("query", {}).get("category_id")
        type_text = "新书榜" if result.get("query", {}).get("rankMold") == 1 else "阅读榜"
        gender_text = "男频" if result.get("query", {}).get("gender") == "male" else "女频"
        lines.append("榜单：%s / %s / %s" % (gender_text, type_text, category_text))
        if result.get("rank_name"):
            lines.append("榜名：%s" % result.get("rank_name"))
        lines.append("总数：%s；本页：%d；rank_version：%s；下一页 offset：%s" % (
            result.get("total"), len(result.get("books", [])),
            result.get("rank_version"), result.get("next_offset")))
    else:
        rank = result.get("rank") or {}
        if result.get("source") == "app_complete_rank":
            lines.append("榜单：%s（%s / %s / %s）" % (
                rank.get("label"), rank.get("section_label"), rank.get("kind"),
                rank.get("key")))
            lines.append("cell=%s；名称=%s；%s" % (
                rank.get("cell_id"), rank.get("cell_name"), rank.get("operation")))
            if result.get("sub_cell"):
                cells = "、".join("%s(%s)" % (
                    s.get("name"), "—" if s.get("count") is None else s.get("count"))
                    for s in result.get("sub_cells") or [])
                lines.append("巅峰子榜：%s；当前=%s" % (cells, result.get("sub_cell")))
            if result.get("pages_fetched"):
                lines.append("已抓取 %s 页，共 %d 项（去重后）；下一页 offset=%s" % (
                    result.get("pages_fetched"),
                    len(result.get("books", [])) + len(result.get("authors", [])) + len(result.get("topics", [])),
                    result.get("next_offset")))
            elif result.get("next_offset") is not None:
                lines.append("next_offset=%s；继续翻页可加 --pages N 或 --offset" %
                             result.get("next_offset"))
            if result.get("warning"):
                lines.append("提示：%s" % result.get("warning"))
            lines.append("")
            if result.get("kind") == "authors":
                lines.append("名次\tauthor_id\t作者\t代表作\t标签")
                for a in result.get("authors") or []:
                    lines.append("\t".join([
                        _cell(a.get("rank")), _cell(a.get("author_id")),
                        _cell(a.get("author_name")), _cell(a.get("representative_book")),
                        _cell("、".join(a.get("tags") or [])),
                    ]))
                if not result.get("authors"):
                    lines.append("（没有作者）")
            elif result.get("kind") == "topics":
                lines.append("名次\ttopic_id\t话题\t评论数\t带书数\t访问量")
                for t in result.get("topics") or []:
                    lines.append("\t".join([
                        _cell(t.get("rank")), _cell(t.get("topic_id")),
                        _cell(t.get("title")), _cell(t.get("comment_count")),
                        _cell(t.get("with_book_count")), _cell(t.get("visit_count")),
                    ]))
                if not result.get("topics"):
                    lines.append("（没有话题）")
            else:
                lines.extend(format_books_table(result.get("books", [])))
            return lines
        lines.append("榜单：%s（%s / %s）" % (
            rank.get("label"), rank.get("group"), rank.get("key")))
        if result.get("cell_alias"):
            lines.append("说明：%s" % result.get("cell_alias"))
        cats = result.get("categories") or []
        if cats:
            lines.append("可选主分类：%s" % "、".join(
                "%s=%s" % (c.get("name"), c.get("category_id")) for c in cats))
        if result.get("category_id"):
            lines.append("分类过滤 category_id=%s" % result.get("category_id"))
        if result.get("pages_fetched"):
            lines.append("已抓取 %s 页，共 %d 本（去重后）；下一页 offset=%s" % (
                result.get("pages_fetched"), len(result.get("books", [])),
                result.get("next_offset")))
        elif result.get("next_offset") is not None:
            lines.append("next_offset=%s；继续翻页可加 --pages N 或 --offset；部分榜后页可能重复。" %
                         result.get("next_offset"))
    lines.append("")
    lines.extend(format_books_table(result.get("books", [])))
    return lines


def cmd_rank(client, args):
    if not args.rank:
        args.rank = "complete_recommend" if args.source == "complete" else "app_recommend"
    if args.source == "complete":
        limit = args.limit if args.limit is not None else 30
        if args.offset < 0 or limit < 1:
            raise F.FanqieError("--offset 必须 >= 0，--limit 必须 >= 1")
        if args.pages < 0:
            raise F.FanqieError("--pages 必须 >= 0（0 表示翻到无更多）")
        try:
            spec = client.resolve_complete_rank(args.rank, section=args.section)
        except F.FanqieError as exc:
            raise F.FanqieError(str(exc)) from None
        if args.pages == 1:
            try:
                result = client.app_complete_rank_books(
                    spec["key"], offset=args.offset, limit=limit,
                    sub_cell=args.sub_cell)
            except F.FanqieError as exc:
                raise F.FanqieError(str(exc)) from None
        else:
            try:
                result = client.app_complete_rank_pages(
                    spec["key"], pages=args.pages, offset=args.offset,
                    limit=limit, sub_cell=args.sub_cell)
            except F.PartialPageError as exc:
                result = exc.result
            except F.FanqieError as exc:
                raise F.FanqieError(str(exc)) from None
    elif args.source == "app":
        limit = args.limit if args.limit is not None else 30
        if args.offset < 0 or limit < 1:
            raise F.FanqieError("--offset 必须 >= 0，--limit 必须 >= 1")
        if args.offset < 0 or args.page_index < 0:
            raise F.FanqieError("--offset 和 --page-index 必须 >= 0")
        if args.pages < 0:
            raise F.FanqieError("--pages 必须 >= 0（0 表示翻到无新书）")
        if args.pages == 1:
            result = client.app_rank_books(
                args.rank, group=args.group, offset=args.offset, limit=limit,
                page_index=args.page_index, category_id=args.category_id)
        else:
            result = client.app_rank_pages(
                args.rank, group=args.group, pages=args.pages, offset=args.offset,
                limit=limit, page_index=args.page_index, category_id=args.category_id)
    else:
        if args.pages != 1:
            raise F.FanqieError("--pages 目前只用于 App 榜单；Web 榜单请用 --offset/--limit 翻页")
        if not args.category:
            raise F.FanqieError(
                "Web 榜单必须提供 --category（分类ID或名称）。先用 categories 查看。")
        limit = args.limit if args.limit is not None else 20
        if args.offset < 0 or limit < 1 or limit > 100:
            raise F.FanqieError("Web 榜单 --offset 必须 >= 0，--limit 应在 1..100")
        resolved = client.resolve_web_category(
            args.gender, args.category, label="主分类")
        result = client.web_rank_books(
            resolved["category_id"], gender=args.gender, rank_type=args.type,
            offset=args.offset, limit=limit, rank_version=args.rank_version)
        result["resolved_category"] = resolved
        result["query"]["gender"] = "male" if result["query"].get("gender") == 1 else "female"
    emit(result, _render_rank_table(result), args,
         csv_rows=_csv_books(result.get("books", [])), csv_columns=BOOK_COLUMNS)
    if args.download:
        failed = download_ids(client, _collect_ids_from_payload(result), args,
                              limit=args.max_download, outdir=args.download)
        return 1 if failed else 0
    return 0


def _flatten_app_new_categories(payload):
    rows = []
    for dim in payload.get("dimensions") or []:
        name = dim.get("name") or ""
        for atom in dim.get("atoms") or []:
            row = dict(atom)
            row["dimension"] = name
            rows.append(row)
    return rows


def _render_app_new_categories(payload):
    lines = ["来源：App 新分类页（category_new_page_715=1）"]
    selected = payload.get("selected_tab") or {}
    lines.append("当前 tab：%s（category_tab=%s，new_category_type=%s）" % (
        selected.get("tab_name"), selected.get("category_tab"),
        selected.get("new_category_type")))
    tabs = payload.get("tabs") or []
    if tabs:
        lines.append("可用 tab：" + "、".join("%s(%s,type=%s)" % (
            t.get("tab_name"), t.get("category_tab"), t.get("new_category_type"))
            for t in tabs))
    for dim in payload.get("dimensions") or []:
        atoms = dim.get("atoms") or []
        lines.append("")
        lines.append("## %s（%d 项）" % (dim.get("name"), len(atoms)))
        lines.append("名称\tcategory_id\tselected_items\tcategory_type")
        for atom in atoms:
            lines.append("\t".join([
                _cell(atom.get("name")), _cell(atom.get("category_id")),
                _cell(atom.get("selected_items")), _cell(atom.get("category_type")),
            ]))
    if not payload.get("dimensions"):
        lines.append("（没有筛选维度）")
    return lines


def cmd_categories(client, args):
    if args.source == "web":
        if args.all or args.label == "all":
            rows = client.web_category_tree(args.gender)
        else:
            rows = [c for c in client.web_category_tree(args.gender)
                    if c.get("label") == args.label]
        payload = {
            "source": "web_category_tree",
            "gender": ("male" if F.parse_gender(args.gender, False) == 1 else "female"),
            "label_filter": "all" if (args.all or args.label == "all") else args.label,
            "categories": rows,
            "total": len(rows),
        }
        table = format_categories_table(rows, "web")
        emit(payload, table, args, csv_rows=rows, csv_columns=WEB_CATEGORY_COLUMNS)
    else:
        if args.app_mode == "new":
            tab_id = None
            if args.tab not in (None, ""):
                text = str(args.tab).strip()
                if text.isdigit():
                    tab_id = int(text)
                elif text in APP_NEW_TAB_IDS:
                    tab_id = APP_NEW_TAB_IDS[text]
                else:
                    raise F.FanqieError(
                        "未知 App 新分类 tab：%s（可用：数字，或 %s）" % (
                            text, "、".join(APP_NEW_TAB_IDS)))
            payload = client.app_category_front_new(
                tab=tab_id, need_hot=bool(args.need_hot), legacy=bool(args.legacy))
            if args.dim:
                wanted = str(args.dim).strip()
                dims = [d for d in payload.get("dimensions") or []
                        if str(d.get("name")) == wanted]
                payload = dict(payload)
                payload["dimensions"] = dims
                payload["dim_filter"] = wanted
            rows = _flatten_app_new_categories(payload)
            emit(payload, _render_app_new_categories(payload), args,
                 csv_rows=rows, csv_columns=APP_NEW_CATEGORY_COLUMNS)
            return 0
        payload = client.app_category_front()
        rows = payload.get("categories") or []
        if args.dim:
            wanted = str(args.dim).strip()
            rows = [c for c in rows if str(c.get("dim")) == wanted or c.get("dim_name") == wanted]
            payload = dict(payload)
            payload["categories"] = rows
            payload["dim_filter"] = wanted
            payload["total"] = len(rows)
        table = format_categories_table(rows, "app")
        emit(payload, table, args, csv_rows=rows, csv_columns=APP_CATEGORY_COLUMNS)
    return 0


def _resolve_category_arg(client, args):
    if args.category.isdigit():
        return {"category_id": int(args.category)}
    if args.gender == "neutral" or F.parse_gender(args.gender, allow_neutral=True) == 2:
        raise F.FanqieError("按分类名称查询时 --gender 只能是 male 或 female；或直接给数字 ID。")
    return client.resolve_web_category(args.gender, args.category)


def cmd_category_books(client, args):
    if args.source == "app":
        if args.gender not in ("male", "female", "neutral"):
            raise F.FanqieError("--gender 只能是 male、female 或 neutral")
        if args.app_new_page and args.legacy_page:
            raise F.FanqieError("--app-new-page 与 --legacy-page 不能同时使用")
        use_new_page = not args.legacy_page
        if use_new_page:
            if not args.category.isdigit():
                raise F.FanqieError(
                    "App 新分类页必须提供数字 category_id（先用 categories 查看 7.5.1.32 分类）。")
            resolved = {"category_id": int(args.category), "name": "", "source": "app_new"}
        else:
            resolved = _resolve_category_arg(client, args)
        g = F.parse_gender(args.gender, allow_neutral=True)
        sort_by = F.parse_tagged_enum(args.sort, F.APP_SORTS, "--sort") if args.sort else 0
        book_status = (
            F.parse_tagged_enum(args.status, F.APP_BOOK_STATUS, "--status")
            if args.status else None)
        word_number = (
            F.parse_tagged_enum(args.word_number, F.APP_WORD_NUMBER, "--word-number")
            if args.word_number else None)
        limit = args.limit if args.limit is not None else 20
        offset = args.offset if args.offset is not None else 0
        if offset < 0 or limit < 1:
            raise F.FanqieError("--offset 必须 >= 0，--limit 必须 >= 1")
        new_kwargs = {}
        if use_new_page:
            selected_items = args.selected_items or args.category
            selected_front = (args.selected_item_from_front_page
                              or selected_items)
            new_kwargs.update({
                "category_new_page": True,
                "category_type": args.category_type,
                "selected_items": selected_items,
                "selected_item_from_front_page": selected_front,
                "source": args.front_source or "front_category",
                "algo_type": args.algo_type,
            })
        else:
            if args.selected_items is not None:
                new_kwargs["selected_items"] = args.selected_items
            if args.selected_item_from_front_page is not None:
                new_kwargs["selected_item_from_front_page"] = args.selected_item_from_front_page
            if args.category_type is not None:
                new_kwargs["category_type"] = args.category_type
            if args.algo_type is not None:
                new_kwargs["algo_type"] = args.algo_type
            if args.front_source:
                new_kwargs["source"] = args.front_source
        result = client.category_books(
            resolved["category_id"], gender=args.gender,
            genre_type=args.genre_type, offset=offset, limit=limit,
            sort_by=sort_by, book_status=book_status, word_number=word_number,
            sub_category_id=args.sub_category, **new_kwargs)
        result["resolved_category"] = resolved
    else:
        if args.gender == "neutral":
            raise F.FanqieError("Web 分类书库只支持 male 或 female")
        resolved = _resolve_category_arg(client, args)
        page_index = args.page_index if args.page_index is not None else 0
        page_size = args.page_size if args.page_size is not None else 18
        if page_index < 0 or page_size < 1:
            raise F.FanqieError("--page-index 必须 >= 0，--page-size 必须 >= 1")
        web_sort = F.parse_tagged_enum(args.web_sort, F.WEB_SORTS, "--web-sort")
        result = client.web_library_books(
            resolved["category_id"], gender=args.gender,
            page_index=page_index, page_count=page_size,
            creation_status=args.creation_status, word_count=args.word_count,
            book_type=args.web_book_type, sort=web_sort)
        result["resolved_category"] = resolved
    if result.get("source") == "web_library":
        result["query"]["gender"] = (
            "male" if result["query"].get("gender") == 1 else "female")
    emit(result, _render_category_table(result), args,
         csv_rows=_csv_books(result.get("books", [])), csv_columns=BOOK_COLUMNS)
    if args.download:
        failed = download_ids(client, _collect_ids_from_payload(result), args,
                              limit=args.max_download, outdir=args.download)
        return 1 if failed else 0
    return 0


def _render_category_table(result):
    lines = []
    cat = result.get("category") or {}
    if result.get("source") == "app_category":
        if result.get("mode") == "new_715":
            q = result.get("query") or {}
            lines.append("分类：App 新分类页 id=%s；category_type=%s；selected_items=%s" % (
                cat.get("category_id"), q.get("category_type"), q.get("selected_items")))
            lines.append("本页 %d 本；has_more=%s；next_offset=%s" % (
                len(result.get("books", [])), result.get("has_more"),
                result.get("next_offset")))
        else:
            lines.append("分类：%s（id=%s，query_gender=%s，genre_type=%s）" % (
                cat.get("name"), cat.get("category_id"),
                result.get("query", {}).get("query_gender"),
                result.get("query", {}).get("genre_type")))
            if cat.get("description"):
                lines.append("简介：%s" % cat.get("description"))
            lines.append("本页 %d 本；has_more=%s；next_offset=%s" % (
                len(result.get("books", [])), result.get("has_more"),
                result.get("next_offset")))
    else:
        lines.append("分类：id=%s；page_index=%s；page_size=%s；total=%s；has_more=%s" % (
            result.get("query", {}).get("category_id"),
            result.get("page_index"), result.get("page_count"),
            result.get("total_count"), result.get("has_more")))
    lines.append("")
    lines.extend(format_books_table(result.get("books", [])))
    return lines


def _recommend_modules(result):
    if result.get("source") == "app_bookmall_home":
        return result.get("modules") or []
    return []


def _all_recommend_modules(result):
    if result.get("source") in ("app_bookmall_home", "app_plan"):
        return result.get("modules") or []
    if result.get("source") == "app_book_recommend":
        return [{"name": "按书推荐", "books": result.get("books") or []}]
    modules = []
    for tab in result.get("tabs") or []:
        for module in tab.get("modules") or []:
            modules.append(module)
    return modules


def _render_modules_table(modules, source):
    lines = []
    lines.append("来源：%s" % source)
    if not modules:
        lines.append("（本次响应没有下发书籍模块）")
        return lines
    for module in modules:
        name = module.get("name") or "(未命名模块)"
        lines.append("")
        lines.append("## %s（%d 本%s）" % (
            name, len(module.get("books") or []),
            ("，子模块：" + "、".join(
                s.get("name") or "" for s in module.get("submodules") or []
            )) if module.get("submodules") else ""))
        lines.extend(format_books_table(module.get("books") or []))
    return lines


def _render_recommend(result):
    if result.get("source") == "app_bookmall_home":
        return _render_modules_table(result.get("modules") or [], "App 书城首页")
    if result.get("source") == "app_plan":
        return _render_modules_table(
            result.get("modules") or [], "App 新书首秀（plan/v1）")
    if result.get("source") == "app_book_recommend":
        lines = [
            "来源：App 按书推荐（/reading/reader/recommend/book/）",
            "基准书号：%s；本页 %d 本；has_more=%s；next_offset=%s" % (
                result.get("book_id"), len(result.get("books") or []),
                result.get("has_more"), result.get("next_offset")),
            "",
        ]
        lines.extend(format_books_table(result.get("books") or []))
        return lines
    lines = ["来源：App 底部 tab 推荐流"]
    tabs = result.get("tabs") or []
    if result.get("requested_tab_type") is not None:
        lines.append("请求 tab_type：%s" % result.get("requested_tab_type"))
    if not tabs:
        lines.append("（没有 tab 数据）")
        return lines
    nonempty = [t for t in tabs if t.get("modules")]
    for tab in (nonempty or tabs[:1]):
        lines.append("")
        lines.append("# %s（tab_type=%s，%d 个模块）" % (
            tab.get("title"), tab.get("tab_type"), len(tab.get("modules") or [])))
        modules = tab.get("modules") or []
        if not modules:
            lines.append("（本次响应未下发模块）")
            continue
        lines.extend(_render_modules_table(modules, "tab")[1:])
    return lines


def cmd_recommend(client, args):
    if args.source == "home":
        if args.tab_type is not None or args.book_id:
            raise F.FanqieError("--tab-type/--book-id 只能与对应 --source 一起使用")
        result = client.bookmall_home()
        rows = []
        for module in result.get("modules") or []:
            rows.extend(_csv_books(module.get("books") or [], module.get("name") or ""))
    elif args.source == "plan":
        if args.tab_type is not None or args.book_id:
            raise F.FanqieError("--tab-type/--book-id 只能与对应 --source 一起使用")
        result = client.plan_books()
        rows = []
        for module in result.get("modules") or []:
            rows.extend(_csv_books(module.get("books") or [], module.get("name") or ""))
    elif args.source == "book":
        if not args.book_id:
            raise F.FanqieError("--source book 需要 --book-id")
        if args.tab_type is not None:
            raise F.FanqieError("--tab-type 只能与 --source tab 一起使用")
        if args.limit is not None and args.limit < 1:
            raise F.FanqieError("--limit 必须 >= 1")
        result = client.book_recommendations(
            args.book_id, offset=args.offset,
            limit=args.limit if args.limit is not None else 10)
        rows = _csv_books(result.get("books") or [], "book_recommend")
    else:
        tab_type = None
        if args.tab_type is not None:
            tab_type = F.parse_tagged_enum(
                args.tab_type, F.APP_TAB_TYPES, "--tab-type")
        if args.book_id:
            raise F.FanqieError("--book-id 只能与 --source book 一起使用")
        result = client.bookmall_tabs(tab_type=tab_type)
        rows = []
        for tab in result.get("tabs") or []:
            for module in tab.get("modules") or []:
                rows.extend(_csv_books(
                    module.get("books") or [],
                    "%s / %s" % (tab.get("title") or "", module.get("name") or "")))
    columns = [("module", "模块")] + BOOK_COLUMNS
    emit(result, _render_recommend(result), args, csv_rows=rows, csv_columns=columns)
    if args.download:
        ids = []
        for module in _all_recommend_modules(result):
            for book in module.get("books") or []:
                ids.append(book.get("book_id"))
        seen, unique = set(), []
        for bid in ids:
            bid = str(bid or "")
            if re.fullmatch(r"\d{6,}", bid) and bid not in seen:
                seen.add(bid)
                unique.append(bid)
        failed = download_ids(client, unique, args, limit=args.max_download,
                              outdir=args.download)
        return 1 if failed else 0
    return 0


def _fmt_int(value):
    try:
        return "{:,}".format(int(value))
    except (TypeError, ValueError):
        return ""


def _render_info(book):
    def line(label, key, formatter=None):
        value = book.get(key)
        if value not in (None, "", []):
            return "%s：%s" % (label, formatter(value) if formatter else value)
        return None
    if book.get("score_count") is not None:
        text = _fmt_int(book.get("score_count"))
        if book.get("score_text"):
            text += "（%s）" % book.get("score_text")
        score_line = "点评人数：%s" % text
    else:
        score_line = None
    updated_source = book.get("updated_at_source") or ""
    lines = [
        line("书名", "title"), line("作者", "author"), line("书号", "book_id"),
        line("短名", "book_short_name"),
        line("分类", "category"), line("状态", "status"), line("评分", "score"),
        score_line,
        line("书评条数", "comment_count", _fmt_int),
        line("字数", "word_count_text"), line("章节数", "chapter_count"),
        line("在读", "read_count_text"), _fmt_line("累计阅读", book.get("read_count_all")),
        _fmt_line("书架收藏", book.get("all_bookshelf_count")),
        _fmt_line("听书人数", book.get("listen_count")),
        line("首章", "first_chapter_title"),
        line("末章", "last_chapter_title"),
        line("创建时间", "created_at"),
        (("%s：%s" % ("最近更新", book.get("updated_at"))) if book.get("updated_at") else None),
        (("%s：%s（字段 %s）" % ("最近更新时间来源", book.get("updated_at"), updated_source))
         if book.get("updated_at") and updated_source else None),
        line("末章更新时间", "last_chapter_update_at"),
        line("最早上线时间", "first_online_at"),
        line("完结时间", "finished_at"),
        line("出版社", "publisher"),
        line("ISBN", "isbn"), line("相关书号", "related_bookids"),
        line("简介", "abstract"),
    ]
    if book.get("comments_error"):
        lines.append("书评统计获取失败：%s" % book.get("comments_error"))
    lines = [x for x in lines if x]
    if not lines:
        lines = ["（空：没有返回详情）"]
    return "\n".join(lines)


def _fmt_line(label, value):
    if value in (None, "", []):
        return None
    return "%s：%s" % (label, _fmt_int(value) if isinstance(value, int) else value)


def cmd_info(client, args):
    book = client.book_detail(args.book_id, include_comment_summary=not args.no_comments)
    emit(book, _render_info(book).splitlines(), args,
         csv_rows=[book], csv_columns=INFO_COLUMNS)
    return 0


def _render_comments(result):
    lines = [
        "来源：App 书评（%s；排序 %s）" % (result.get("source"), result.get("sort")),
        "书名：%s（%s）" % (result.get("book_name") or "—", result.get("book_id")),
    ]
    if result.get("stats_available"):
        score_text = result.get("score_text") or ""
        lines.append("点评人数：%s%s" % (
            _fmt_int(result.get("score_count")) or "未下发",
            "（%s）" % score_text if score_text else ""))
        lines.append("书评条数：%s" % (_fmt_int(result.get("comment_count")) or "未下发"))
    else:
        lines.append("统计：%s" % (result.get("stats_note") or "该排序不返回统计"))
    lines.append("本页返回：%d 条；has_more=%s；next_cursor=%s%s" % (
        len(result.get("comments") or []), result.get("has_more"),
        result.get("next_cursor") or "（无）",
        "；pages_fetched=%s" % result["pages_fetched"]
        if result.get("pages_fetched") not in (None, 1) else ""))
    lines.append("")
    lines.append("#\t用户\t评分\t时间\t赞/回复\t书评")
    for index, item in enumerate(result.get("comments") or [], 1):
        lines.append("\t".join([
            str(index), _cell(item.get("user_name")), _cell(item.get("score")),
            _cell(item.get("created_at")),
            "%s/%s" % (_cell(item.get("digg_count")), _cell(item.get("reply_count"))),
            _cell(item.get("text")),
        ]))
    return lines


def cmd_comments(client, args):
    if not (1 <= args.limit <= 50):
        raise F.FanqieError("--limit 必须在 1..50 之间")
    if args.pages < 0:
        raise F.FanqieError("--pages 必须 >= 0（0 表示翻到无更多，最多 100 页）")
    sort = args.sort
    cursor = args.cursor or "0"
    max_pages = 1 if args.pages == 1 else (100 if args.pages == 0 else int(args.pages))
    result = None
    merged = []
    seen = set()
    pages_fetched = 0
    if max_pages == 1:
        result = client.book_comments(
            args.book_id, count=args.limit, cursor=cursor, sort=sort)
    else:
        for _ in range(max_pages):
            current = client.book_comments(
                args.book_id, count=args.limit, cursor=cursor, sort=sort)
            pages_fetched += 1
            if result is None:
                result = dict(current)
            new_count = 0
            for item in current.get("comments") or []:
                cid = item.get("comment_id")
                if cid and cid not in seen:
                    seen.add(cid)
                    merged.append(item)
                    new_count += 1
            if not current.get("has_more") or not current.get("next_cursor"):
                break
            next_cursor = current.get("next_cursor")
            if next_cursor == cursor:
                break
            cursor = next_cursor
            if new_count == 0:
                # 容忍尾部空页/重复页，但连续两页无新书评就停，避免死循环
                break
        result["comments"] = merged
        result["count"] = len(merged)
        result["pages_fetched"] = pages_fetched
    emit(result, _render_comments(result), args,
         csv_rows=result.get("comments") or [], csv_columns=COMMENT_COLUMNS)
    return 0


def _render_search(result):
    if result.get("source") == "app_search_suggest":
        lines = ["来源：App 搜索联想", "查询：%s" % result.get("query"), "",
                 "建议\t关键词\t类型"]
        for item in result.get("suggestions") or []:
            lines.append("\t".join([
                _cell(item.get("name")), _cell(item.get("keyword")),
                _cell(item.get("word_type_str") or item.get("word_type")),
            ]))
        return lines
    lines = [
        "来源：App 搜索（tab_type=%s，%s）" % (
            result.get("tab_type"), result.get("tab_title") or ""),
        "查询：%s" % result.get("query"),
        "本页/累计 %d 本；has_more=%s；next_offset=%s%s" % (
            len(result.get("books") or []), result.get("has_more"),
            result.get("next_offset"),
            ("；pages_fetched=%s" % result["pages_fetched"])
            if result.get("pages_fetched") not in (None, 1) else ""),
        "",
    ]
    lines.extend(format_books_table(result.get("books") or []))
    return lines


def cmd_search(client, args):
    if args.limit is not None and args.limit < 1:
        raise F.FanqieError("--limit 必须 >= 1")
    if args.pages < 0:
        raise F.FanqieError("--pages 必须 >= 0（0 表示翻到无更多/无新书，最多 100 页）")
    if args.suggest:
        if args.download:
            raise F.FanqieError("--suggest 不能和 --download 一起使用")
        if args.pages != 1:
            raise F.FanqieError("--suggest 不能和 --pages 一起使用")
        result = client.search_suggest(args.query)
        if args.limit is not None:
            result["suggestions"] = (result.get("suggestions") or [])[:args.limit]
        emit(result, _render_search(result), args)
        return 0
    raw_tab = str(args.tab_type).strip()
    if raw_tab.isdigit():
        tab_type = int(raw_tab)
    elif raw_tab in SEARCH_TAB_TYPES:
        tab_type = SEARCH_TAB_TYPES[raw_tab]
    else:
        raise F.FanqieError("未知搜索 tab：%s（用数字或 综合/听书/书籍/社区/全文/用户/漫画/短剧/买书/漫剧）" % raw_tab)
    if args.pages == 1:
        result = client.search_books(
            args.query, tab_type=tab_type, offset=args.offset,
            search_id=args.search_id, passback=args.passback,
            selected_items=args.selected_items,
            search_source_id=args.search_source_id,
            clicked_content=args.clicked_content)
    else:
        max_pages = 100 if args.pages == 0 else int(args.pages)
        result = None
        merged = []
        seen = set()
        offset = int(args.offset)
        search_id = args.search_id
        passback = args.passback
        zero_streak = 0
        fetched = 0
        has_next = False
        for index in range(max_pages):
            current = client.search_books(
                args.query, tab_type=tab_type, offset=offset,
                search_id=search_id, passback=passback,
                selected_items=args.selected_items,
                search_source_id=args.search_source_id,
                clicked_content=args.clicked_content)
            if result is None:
                result = current
            fetched = index + 1
            if current.get("search_id"):
                search_id = current.get("search_id")
            if current.get("passback") is not None:
                passback = current.get("passback")
            new_count = 0
            for book in current.get("books") or []:
                if book["book_id"] not in seen:
                    seen.add(book["book_id"])
                    merged.append(book)
                    new_count += 1
            has_next = False
            next_offset = current.get("next_offset")
            if not current.get("books") or next_offset is None:
                break
            if int(next_offset) <= offset:
                break
            if new_count == 0:
                zero_streak += 1
                if zero_streak >= 2:
                    break
            else:
                zero_streak = 0
            offset = int(next_offset)
            has_next = True
        if result is None:
            result = client.search_books(args.query, tab_type=tab_type, offset=args.offset)
            merged = list(result.get("books") or [])
            fetched = 1
        result["books"] = merged
        result["pages_fetched"] = fetched
        result["has_more"] = has_next and bool(merged)
        result["next_offset"] = offset
        if search_id is not None:
            result["search_id"] = search_id
        if passback is not None:
            result["passback"] = passback
    if args.limit is not None:
        result["books"] = (result.get("books") or [])[:args.limit]
    emit(result, _render_search(result), args,
         csv_rows=_csv_books(result.get("books") or []), csv_columns=BOOK_COLUMNS)
    if args.download:
        failed = download_ids(client, _collect_ids_from_payload(result), args,
                              limit=args.max_download, outdir=args.download)
        return 1 if failed else 0
    return 0


def _render_author_works(result):
    author = result.get("author") or {}
    lines = [
        "来源：App 作者作品（author_book/get）",
        "作者：%s（AuthorId=%s；请求 user_id=%s）" % (
            author.get("user_id"), author.get("author_id"), author.get("user_id")),
        "总数：%s；本页 %d 本；has_more=%s；next_offset=%s" % (
            result.get("total"), len(result.get("books") or []),
            result.get("has_more"), result.get("next_offset")),
        "",
    ]
    lines.extend(format_books_table(result.get("books") or []))
    return lines


def cmd_author(client, args):
    if args.offset < 0 or args.limit < 1:
        raise F.FanqieError("--offset 必须 >= 0，--limit 必须 >= 1")
    result = client.author_works(args.author_id, offset=args.offset, count=args.limit)
    emit(result, _render_author_works(result), args,
         csv_rows=_csv_books(result.get("books") or []), csv_columns=BOOK_COLUMNS)
    if args.download:
        failed = download_ids(client, _collect_ids_from_payload(result), args,
                              limit=args.max_download, outdir=args.download)
        return 1 if failed else 0
    return 0


def _render_topics(result):
    source = result.get("source")
    if source == "app_book_topics_rank":
        lines = ["来源：书荒榜（14 个话题，不是书籍榜）",
                 "本页/全部 %d 个话题；has_more=%s" % (
                     len(result.get("topics") or []), result.get("has_more")), "",
                 "名次\ttopic_id\t话题\t评论数\t带书数\t访问量"]
        for t in result.get("topics") or []:
            lines.append("\t".join([
                _cell(t.get("rank")), _cell(t.get("topic_id")), _cell(t.get("title")),
                _cell(t.get("comment_count")), _cell(t.get("with_book_count")),
                _cell(t.get("visit_count")),
            ]))
        if not result.get("topics"):
            lines.append("（没有话题）")
        return lines
    if source == "app_book_topic_posts":
        lines = ["来源：书荒话题帖子", "话题：%s；评论计数=%s；本页 %d 条；has_more=%s；next_offset=%s" % (
            result.get("topic_id"), result.get("comment_count"),
            len(result.get("posts") or []), result.get("has_more"), result.get("next_offset")), ""]
        for p in result.get("posts") or []:
            text = str(p.get("text") or "").replace("\n", " ")
            related = "、".join(b.get("title") or "" for b in p.get("related_books") or [])
            lines.append("%s\t%s\t赞%s\t回复%s\t%s%s" % (
                _cell(p.get("comment_id")), _cell(p.get("user_name")),
                _cell(p.get("digg_count")), _cell(p.get("reply_count")),
                text, ("\t书：" + related) if related else ""))
        if not result.get("posts"):
            lines.append("（没有帖子）")
        return lines
    topic = result.get("topic") or {}
    lines = [
        "来源：书荒话题详情",
        "话题：%s（%s）" % (topic.get("title"), topic.get("topic_id")),
        "正文：%s" % (topic.get("content") or ""),
        "评论计数：%s；转发：%s；发布时间：%s" % (
            topic.get("comment_count"), topic.get("forwarded_count"), topic.get("created_at")),
        "", "书友热读榜（%s 本）：" % len(result.get("hot_books") or []),
    ]
    lines.extend(format_books_table(result.get("hot_books") or []))
    return lines


def cmd_topics(client, args):
    if args.action == "rank":
        result = client.book_topics_rank()
        emit(result, _render_topics(result), args)
        return 0
    if not args.topic_id:
        raise F.FanqieError("topics %s 需要 --topic-id" % args.action)
    if args.action == "detail":
        result = client.book_topic_detail(args.topic_id)
        emit(result, _render_topics(result), args)
        return 0
    result = client.book_topic_posts(
        args.topic_id, offset=args.offset, count=args.count,
        sort=args.sort, session_id=args.session_id)
    emit(result, _render_topics(result), args)
    return 0


def _render_square(result):
    lines = [
        "来源：7.5.1.32 广场（bookmall/tab?from=community_square）",
        "Tab：%s（tab_type=%s）；帖子 %d；话题 %d；书单 %d" % (
            result.get("tab_title"), result.get("tab_type"),
            len(result.get("posts") or []), len(result.get("topics") or []),
            len(result.get("book_groups") or [])),
        "",
    ]
    for post in result.get("posts") or []:
        author = (post.get("author") or {}).get("name") or ""
        lines.append("帖子：%s | %s | 赞=%s 评=%s | post_id=%s" % (
            post.get("title") or "（无标题）", author,
            post.get("digg_count"), post.get("reply_count"), post.get("post_id")))
    for topic in result.get("topics") or []:
        lines.append("话题：%s | 评论=%s 浏览=%s | topic_id=%s" % (
            topic.get("title"), topic.get("comment_count"),
            topic.get("visit_count"), topic.get("topic_id")))
    for group in result.get("book_groups") or []:
        lines.append("书单：%s | %d 本 | booklist_id=%s" % (
            group.get("title"), len(group.get("books") or []),
            group.get("booklist_id")))
    if not (result.get("posts") or result.get("topics") or result.get("book_groups")):
        lines.append("这个 tab 暂无内容。")
    return lines


def cmd_square(client, args):
    tab_raw = str(args.tab).strip()
    if tab_raw not in F.COMMUNITY_SQUARE_TAB_MAP:
        raise F.FanqieError(
            "--tab 只支持 综合/书荒/讨论/创作 或 40/41/42/43")
    tab = F.COMMUNITY_SQUARE_TAB_MAP[tab_raw]
    if args.offset < 0 or args.limit < 1:
        raise F.FanqieError("--offset 必须 >= 0，--limit 必须 >= 1")
    result = client.community_square(tab=tab, offset=args.offset, limit=args.limit)
    emit(result, _render_square(result), args)
    return 0


def _render_forum(result):
    source = result.get("source") or ""
    lines = ["来源：7.5.1.32 书圈（%s）" % source, ""]
    if source == "app_forum_square":
        lines.append("书圈广场 tab_type=%s；tabs=%s" % (
            result.get("tab_type"),
            "、".join("%s(%s)" % (t.get("name"), t.get("tab_type"))
                     for t in result.get("tabs") or [])))
        for cell in result.get("cells") or []:
            lines.append("分类 cell：%s（tab_type=%s，cell_id=%s）" % (
                cell.get("cell_name") or cell.get("name")
                or ("tab %s" % cell.get("tab_type") if cell.get("tab_type") is not None else "未命名"),
                cell.get("tab_type"), cell.get("cell_id")))
            for category in cell.get("categories") or []:
                lines.append("  圈子：%s（cell_id=%s，has_more=%s，已有=%d）" % (
                    category.get("name"), category.get("cell_id"),
                    category.get("has_more"), len(category.get("forums") or [])))
                for forum in category.get("forums") or []:
                    lines.append("    %s | forum_id=%s | relative_id=%s | 加入=%s" % (
                        forum.get("title"), forum.get("forum_id"),
                        forum.get("relative_id"), forum.get("join_count")))
        return lines
    if source == "app_forum_square_cell":
        lines.append("圈子：%s；cell_id=%s；tab_type=%s；本页 %d 个；has_more=%s；next_offset=%s" % (
            result.get("cell_name"), result.get("cell_id"),
            result.get("tab_type"), len(result.get("forums") or []),
            result.get("has_more"), result.get("next_offset")))
        for forum in result.get("forums") or []:
            lines.append("  %s | forum_id=%s | relative_id=%s | 加入=%s" % (
                forum.get("title"), forum.get("forum_id"),
                forum.get("relative_id"), forum.get("join_count")))
        return lines
    if source in ("app_forum_desc", "app_forum_detail"):
        forum = result.get("forum") or {}
        lines.append("has_forum=%s；forum_id=%s；title=%s；relative_id=%s" % (
            result.get("has_forum"), forum.get("forum_id"), forum.get("title"),
            forum.get("relative_id")))
        book = result.get("book")
        if book:
            lines.append("书籍：%s（book_id=%s，作者=%s）" % (
                book.get("title"), book.get("book_id"), book.get("author")))
        author = result.get("author")
        if author and author.get("name"):
            lines.append("作者：%s（user_id=%s）" % (
                author.get("name"), author.get("user_id")))
        extra = ""
        if forum.get("total_count") is not None:
            extra = "；total_count=%s" % forum.get("total_count")
        lines.append("加入=%s；帖子=%s；话题=%s%s" % (
            forum.get("join_count"), forum.get("post_count"),
            forum.get("topic_count"), extra))
        for other in result.get("other_forums") or []:
            lines.append("相关书圈：%s | forum_id=%s | relative_id=%s" % (
                other.get("title"), other.get("forum_id"), other.get("relative_id")))
        return lines
    if source in ("app_forum_feed", "app_book_circle_feed"):
        lines.append("帖子流：tab=%s；sort=%s；selected_items=%s；cell=%s；本页 %d 条；has_more=%s；next_offset=%s" % (
            result.get("tab"), result.get("sort"), result.get("selected_items"),
            result.get("cell_name"), len(result.get("posts") or []),
            result.get("has_more"), result.get("next_offset")))
        for post in result.get("posts") or []:
            author = (post.get("author") or {}).get("name") or ""
            text = (post.get("text") or "").replace("\n", " ")[:80]
            lines.append("  %s | %s | 赞=%s 评=%s | %s | post_id=%s" % (
                post.get("title") or "（无标题）", author,
                post.get("digg_count"), post.get("reply_count"), text,
                post.get("post_id")))
        return lines
    return lines


def cmd_forum(client, args):
    if args.action == "square":
        tab_type = args.tab_type
        if tab_type is None and args.tab not in (None, ""):
            tab_type = F.BOOK_CIRCLE_SQUARE_TAB_MAP.get(str(args.tab).strip())
            if tab_type is None:
                raise F.FanqieError(
                    "forum square --tab 只支持 1/全部圈子、3/最近浏览、2/我订阅的")
        if tab_type is None:
            tab_type = 1
        result = client.book_circle_square(tab_type=tab_type)
        result = dict(result)
        result["tab_type"] = tab_type
        result["cells"] = [
            cell for cell in result.get("cells") or []
            if str(cell.get("tab_type")) == str(tab_type)
        ]
        emit(result, _render_forum(result), args)
        return 0
    if args.action == "square-cell":
        tab_type = args.tab_type
        if tab_type is None and args.tab not in (None, ""):
            tab_type = F.BOOK_CIRCLE_SQUARE_TAB_MAP.get(str(args.tab).strip())
        if tab_type is None:
            raise F.FanqieError("forum square-cell 需要 --tab-type 或 --tab")
        if args.cell_id is None or not args.cell_name:
            raise F.FanqieError("forum square-cell 需要 --cell-id 和 --cell-name")
        if args.offset < 0 or (args.limit is not None and args.limit < 1):
            raise F.FanqieError("--offset 必须 >= 0，--limit 必须 >= 1")
        result = client.book_circle_square_cell(
            tab_type, args.cell_id, args.cell_name,
            offset=args.offset, limit=args.limit or 20)
        emit(result, _render_forum(result), args)
        return 0
    if args.action == "desc":
        if not args.book_id:
            raise F.FanqieError("forum desc 需要 --book-id")
        result = client.book_circle_desc(args.book_id)
        emit(result, _render_forum(result), args)
        return 0
    if args.action == "detail":
        if not args.forum_id:
            raise F.FanqieError("forum detail 需要 --forum-id")
        result = client.book_circle_detail(args.forum_id)
        emit(result, _render_forum(result), args)
        return 0
    if args.action == "feed":
        if not args.book_id and not args.forum_id:
            raise F.FanqieError("forum feed 需要 --book-id 或 --forum-id")
        tab_raw = str(args.tab or "recommend").strip()
        if tab_raw not in F.BOOK_CIRCLE_TAB_MAP:
            raise F.FanqieError(
                "forum feed --tab 只支持 recommend/creation/author 或 推荐/创作/作者下场")
        sort_raw = str(args.sort or "common").strip()
        if sort_raw not in F.BOOK_CIRCLE_SORT_MAP:
            raise F.FanqieError("forum feed --sort 只支持 common/hot/new 或 综合/最热/最新")
        if args.offset < 0 or (args.limit is not None and args.limit < 1):
            raise F.FanqieError("--offset 必须 >= 0，--limit 必须 >= 1")
        result = client.book_circle_feed(
            book_id=args.book_id, forum_id=args.forum_id,
            tab=F.BOOK_CIRCLE_TAB_MAP[tab_raw],
            sort=F.BOOK_CIRCLE_SORT_MAP[sort_raw],
            offset=args.offset, limit=args.limit or 10)
        emit(result, _render_forum(result), args)
        return 0
    raise F.FanqieError("forum action 只支持 square、square-cell、desc、detail、feed")


def cmd_category_board(client, args):
    if args.limit is not None and args.limit < 1:
        raise F.FanqieError("--limit 必须 >= 1")
    result = client.category_board(
        args.query, offset=args.offset, search_source_id=args.search_source_id,
        selected_items=args.selected_items, clicked_content=args.clicked_content)
    if args.limit is not None:
        result["books"] = (result.get("books") or [])[:args.limit]
    lines = [
        "来源：搜索分类联想 → 标签书单（非独立名次榜）",
        "分类：%s；search_source_id=%s；clicked_content=%s" % (
            (result.get("category") or {}).get("name"),
            (result.get("category") or {}).get("search_source_id"),
            (result.get("category") or {}).get("clicked_content")),
        "本页 %d 本；has_more=%s；next_offset=%s" % (
            len(result.get("books") or []), result.get("has_more"), result.get("next_offset")),
        "",
    ]
    lines.extend(format_books_table(result.get("books") or []))
    emit(result, lines, args,
         csv_rows=_csv_books(result.get("books") or []), csv_columns=BOOK_COLUMNS)
    if args.download:
        failed = download_ids(client, _collect_ids_from_payload(result), args,
                              limit=args.max_download, outdir=args.download)
        return 1 if failed else 0
    return 0


def cmd_download(client, args):
    ids, seen = [], set()
    for value in args.book_ids:
        parsed = parse_book_id(value)
        if not parsed:
            eprint("忽略无法解析的书号：%s" % value)
            continue
        if parsed not in seen:
            seen.add(parsed)
            ids.append(parsed)
    if args.input_json:
        try:
            payload = json.loads(Path(args.input_json).read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise F.FanqieError("读取 JSON 失败：%s" % exc)
        collect_book_ids(payload, ids, seen)
    if not ids:
        raise F.FanqieError("没有可下载的书号。传入书号/URL，或用 --input-json 指定导出的 JSON。")
    if args.limit > 0:
        ids = ids[:args.limit]
    failed = download_ids(client, ids, args, limit=0, outdir=args.out)
    return 1 if failed else 0


def _fmt_local_ts(ts):
    try:
        return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(int(ts)))
    except (TypeError, ValueError, OSError):
        return "-"


def cmd_shelf(client, args):
    """本地书架 CLI：list/add/get/remove（与 Web 共用 BookshelfStore 格式）。"""
    import fanqie_paths as FP
    resolved_dir = FP.resolve_bookshelf_dir(args.shelf_dir, default="bookshelf")
    store = BookshelfStore(resolved_dir)
    action = args.shelf_action
    if action == "list":
        entries = store.list_books(args.query or "")
        if args.json:
            print(json.dumps({"source": "local_bookshelf", "count": len(entries),
                              "books": entries}, ensure_ascii=False, indent=2))
        else:
            print("本地书架（%d 本）：%s" % (len(entries), store.root))
            for entry in entries:
                offline = entry.get("offline") or {}
                state = {"ready": "离线全文已保存", "queued": "离线保存排队中",
                         "saving": "离线保存中", "failed": "离线保存失败",
                         "stale": "离线文件已丢失"}.get(offline.get("status"), "仅元数据快照")
                if offline.get("status") == "failed" and offline.get("last_success"):
                    state = "本次重存失败 · 旧 TXT 可用"
                raw_words = entry.get("word_count_text") or entry.get("word_count")
                word_text = ("%s字" % raw_words) if isinstance(raw_words, (int, float)) and raw_words else (raw_words or "-")
                print("- %s [%s] %s / %s | 评分 %s | %s | %s" % (
                    entry.get("title") or "未命名", entry.get("book_id"),
                    entry.get("author") or "未知作者", entry.get("category") or "",
                    entry.get("score") or "-", word_text, state))
        return 0
    book_id = str(args.book_id or "").strip()
    if action == "add":
        detail = client.book_detail(book_id)
        entry = store.snapshot_book(detail, raw=detail.get("raw"), source="live_detail")
        print(json.dumps(entry, ensure_ascii=False, indent=2) if args.json else
              "已加入书架：%s（%s）· 本地元数据快照已保存至 %s" % (
                  entry.get("title"), book_id, store.snapshots_dir / (book_id + ".json")))
        return 0
    if action == "get":
        detail = store.get_detail(book_id)
        if not detail:
            raise F.FanqieError("书架中没有这本书：%s" % book_id)
        if args.json:
            print(json.dumps(detail, ensure_ascii=False, indent=2))
        else:
            entry = detail.get("entry") or {}
            book = detail.get("book") or {}
            print("书名：%s（%s）" % (book.get("title") or entry.get("title"), book_id))
            print("作者：%s；分类：%s；状态：%s" % (
                book.get("author") or "未知", book.get("category") or "-", book.get("status") or "-"))
            print("评分：%s；字数：%s；在读：%s" % (
                book.get("score") or "-", book.get("word_count_text") or "-", book.get("read_count_text") or "-"))
            print("创建时间：%s；最近更新：%s" % (book.get("created_at") or "-", book.get("updated_at") or "-"))
            offline = entry.get("offline") or {}
            print("书架状态：%s；本地快照保存于 %s" % (
                offline.get("status") or "none", _fmt_local_ts(entry.get("snapshot_updated_at"))))
            print("来源：%s" % detail.get("source"))
        return 0
    if action == "remove":
        removed = store.remove(book_id)
        if not removed:
            raise F.FanqieError("书架中没有这本书：%s" % book_id)
        print("已移出书架：%s（%s）；已下载的离线 TXT 仍保留在原位置。" % (
            removed.get("title"), book_id))
        return 0
    raise F.FanqieError("未知的 shelf 操作：%s" % action)


# ---------------------------------------------------------------------------
# 参数解析
# ---------------------------------------------------------------------------
def add_common(parser):
    parser.add_argument("--timeout", type=float, default=30.0, help="单次请求超时秒数")
    parser.add_argument("--retries", type=int, default=3, help="请求重试次数")
    parser.add_argument("--verbose", action="store_true", help="打印请求诊断信息")


def add_download_options(parser, direct=False):
    parser.add_argument("--download", metavar="DIR", help="同时下载列出的书籍到该目录（显式指定，优先于 FANQIE_DOWNLOAD_DIR）")
    parser.add_argument("--max-download", type=int, default=0, help="配合 --download 的最多下载本数（0=不限）")
    parser.add_argument("--delay", type=float, default=0.4, help="章节批取间隔秒数")
    parser.add_argument("--start", type=int, default=None, help="起始章节序号（1 起）")
    parser.add_argument("--end", type=int, default=None, help="结束章节序号（含）")
    parser.add_argument("--no-indent", action="store_true", help="正文段落不加全角缩进")
    parser.add_argument("--overwrite", action="store_true", help="覆盖已有 TXT")


def add_output_options(parser):
    parser.add_argument("--format", choices=["table", "json", "csv"], default=None,
                        help="stdout/文件格式；不给 --out 时默认 table，给 --out 时按扩展名")
    parser.add_argument("--out", help="输出文件；.json / .csv 自动选择格式")


def build_parser():
    parser = argparse.ArgumentParser(
        description="番茄小说（com.dragon.read）榜单/分类/推荐/整本下载工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例：\n"
            "  python fanqie_cli.py ranks\n"
            "  python fanqie_cli.py rank --source app --rank app_completed --limit 10\n"
            "  python fanqie_cli.py rank --source web --gender female --type reading --category 古风世情\n"
            "  python fanqie_cli.py categories --gender female\n"
            "  python fanqie_cli.py category-books --category 豪门总裁 --gender female --limit 20\n"
            "  python fanqie_cli.py recommend --source home\n"
            "  python fanqie_cli.py download 7143038691944959011 --out downloads\n"
        ))
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("ranks", help="列出 App 7.5.1.32 小说 11 榜/旧 65 榜 key 和 Web 榜单用法")
    add_common(p)
    p.add_argument("--source", choices=["complete", "app", "web", "all"], default="all")
    p.set_defaults(func=cmd_ranks)

    p = sub.add_parser("rank", help="按榜单抓取：App 完整榜单/旧 65 榜/Web 榜")
    add_common(p)
    add_output_options(p)
    add_download_options(p)
    p.add_argument("--source", choices=["complete", "app", "web"], default="complete",
                   help="complete=App 7.5.1.32 完整榜单（小说 11 项，默认）；app=旧 65 扩展研究榜；web=Web 分类榜")
    p.add_argument("--rank", default=None, help="榜单 key 或榜单中文名；不传时 complete=complete_recommend，app=app_recommend")
    p.add_argument("--section", choices=["novel", "pub"], default=None,
                   help="--source complete：小说/出版分组（中文榜名歧义时使用）")
    p.add_argument("--sub-cell", default=None,
                   help="--source complete：巅峰榜子榜 月榜|男生榜|女生榜（默认月榜）")
    p.add_argument("--group", choices=[
        "male", "female", "pub", "gift", "audio_male", "audio_female",
        "knowledge", "classic", "special", "category",
    ], default=None, help="App 榜单名称有歧义时指定分组（精确 key 可不传）")
    p.add_argument("--gender", default="male", help="Web 榜单频道：male/female")
    p.add_argument("--type", choices=["reading", "new"], default="reading",
                   help="Web 榜单类型：reading=阅读榜，new=新书榜")
    p.add_argument("--category", help="Web 榜单分类 ID 或中文名（必填）")
    p.add_argument("--rank-version", default="", help="Web 榜单翻页版本号，取上一页输出")
    p.add_argument("--offset", type=int, default=0)
    p.add_argument("--page-index", type=int, default=0,
                   help="App 礼物榜页码（0 起）；其它 App 榜单忽略")
    p.add_argument("--pages", type=int, default=1,
                   help="App：连续抓取页数（1=单页；0=一直翻到无新书/无更多，最多100页）")
    p.add_argument("--category-id", type=int, default=None,
                   help="App 榜单：按主分类 ID 过滤（0=全部；可用 ID 见输出/JSON 的 categories；"
                        "不传时普通榜=0，分类子榜=37）")
    p.add_argument("--limit", type=int, default=None)
    p.set_defaults(func=cmd_rank)

    p = sub.add_parser("categories", help="列出分类（默认 7.5.1.32 新分类页）")
    add_common(p)
    add_output_options(p)
    p.add_argument("--source", choices=["web", "app"], default="app")
    p.add_argument("--gender", default="male", help="Web 分类频道：male/female")
    p.add_argument("--label", default="主分类", help="Web 分类标签：主分类/主题/角色/情节，all=全部")
    p.add_argument("--all", action="store_true", help="Web：显示全部标签（等同 --label all）")
    p.add_argument("--dim", help="App：按维度名称或 dim 数字过滤，如 主题/1048576")
    p.add_argument("--app-mode", choices=["legacy", "new"], default="new",
                   help="App 分类页：legacy=旧 194 卡；new=7.5.1.32 新分类页（6 tab/4 维，默认）")
    p.add_argument("--tab", default=None,
                   help="App 新分类页 tab：数字或 男生/女生/听书/出版/短剧/漫画；--legacy 时兼容旧 8 tab")
    p.add_argument("--need-hot", action="store_true", help="App 新分类页同时请求热门分类")
    p.add_argument("--legacy", action="store_true",
                   help="App 新分类页：取旧 7.1.5+ 8 tab/9 维配置（category_new_page_715=1）")
    p.set_defaults(func=cmd_categories)

    p = sub.add_parser("category-books", aliases=["category"], help="按分类抓取书籍列表（App 分页落地页 / Web 书库）")
    add_common(p)
    add_output_options(p)
    add_download_options(p)
    p.add_argument("--source", choices=["app", "web"], default="app")
    p.add_argument("--category", required=True, help="分类 ID 或中文名")
    p.add_argument("--gender", default="male", help="male/female；App 还支持 neutral")
    p.add_argument("--genre-type", type=int, default=0, help="App：0=小说，1=听书，160=出版")
    p.add_argument("--sort", default="0",
                   help="App：0=综合，24=热门，76=最新，12=评分（也接受 default/hot/new/score）")
    p.add_argument("--status", default=None,
                   help="App：2=全部，0=完结，1=连载中，3=今日更新")
    p.add_argument("--word-number", default=None,
                   help="App：0=全部，1=100万字以下，2=100万-300万，3=300万以上")
    p.add_argument("--sub-category", default=None, help="App：次级分类数字 ID（规则由接口 rule 给出）")
    p.add_argument("--offset", type=int, default=0, help="App：记录偏移，默认 0")
    p.add_argument("--limit", type=int, default=None, help="App：每页数量，默认 20")
    p.add_argument("--page-index", type=int, default=None, help="Web：页索引（0 起）")
    p.add_argument("--page-size", type=int, default=None, help="Web：每页数量，默认 18")
    p.add_argument("--web-sort", default="hot",
                   help="Web：hot/0=最热，new/1=最新，word/2=字数")
    p.add_argument("--creation-status", type=int, default=-1,
                   help="Web：-1=全部，其他取值按接口原样传入")
    p.add_argument("--word-count", type=int, default=-1, help="Web：字数筛选，-1=不限")
    p.add_argument("--web-book-type", type=int, default=-1, help="Web：书籍类型，-1=不限")
    p.add_argument("--app-new-page", action="store_true",
                   help="兼容旧参数；7.5.1.32 新分类页已默认启用（与 --legacy-page 互斥）")
    p.add_argument("--legacy-page", action="store_true",
                   help="App：改用旧分类落地页（非 7.5.1.32 新分类页）")
    p.add_argument("--category-type", type=int, default=None,
                   help="App 新分类页：category_type（7.5.1.32 响应可能不返回；旧版男生=7/女生=8 等）")
    p.add_argument("--selected-items", default=None,
                   help="App 新分类页：selected_items（分类 ID 或过滤 token，可用逗号拼接）")
    p.add_argument("--selected-item-from-front-page", default=None,
                   help="App 新分类页：selected_item_from_front_page")
    p.add_argument("--front-source", default=None, help="App 新分类页 source，默认 front_category")
    p.add_argument("--algo-type", type=int, default=None, help="App 分类落地页：algo_type")
    p.set_defaults(func=cmd_category_books)

    p = sub.add_parser("recommend", help="抓取 App 书城推荐首页或底部 tab 推荐流")
    add_common(p)
    add_output_options(p)
    add_download_options(p)
    p.add_argument("--source", choices=["home", "tab", "plan", "book"], default="home",
                   help="home=书城首页；tab=底部 Tab；plan=新书首秀；book=按书籍推荐")
    p.add_argument("--tab-type", default=None,
                   help="tab 推荐流的类型：推荐/小说/经典/知识/听书/看剧/视频/短篇/漫画/新书/商城，或对应数字")
    p.add_argument("--book-id", default=None, help="--source book 时的基准书号")
    p.add_argument("--offset", type=int, default=0, help="--source book 时按书推荐的偏移")
    p.add_argument("--limit", type=int, default=None, help="--source book 时返回数量（默认 10）")
    p.set_defaults(func=cmd_recommend)

    p = sub.add_parser("info", help="获取单本书的完整 App 详情（含创建/更新时间、点评人数、书评条数）")
    add_common(p)
    add_output_options(p)
    p.add_argument("book_id", help="书号")
    p.add_argument("--no-comments", action="store_true",
                   help="不额外请求匿名书评接口（默认附带点评人数/书评条数）")
    p.set_defaults(func=cmd_info)

    p = sub.add_parser("comments", aliases=["reviews", "book-comments"],
                       help="查看作品点评人数、书评条数与具体书评（匿名 App 接口）")
    add_common(p)
    add_output_options(p)
    p.add_argument("book_id", help="书号")
    p.add_argument("--sort", choices=["smart", "latest"], default="smart",
                   help="smart=智能热门（默认，含点评人数/书评总数统计）；latest=最新书评（不返回统计）")
    p.add_argument("--limit", type=int, default=10,
                   help="每页书评数量，1..50，默认 10")
    p.add_argument("--cursor", default="0", help="续页游标（取上次输出的 next_cursor；默认 0 为第一页）")
    p.add_argument("--pages", type=int, default=1,
                   help="抓取页数：1=单页；2+=连续多页去重合并；0=翻到无更多，最多 100 页")
    p.set_defaults(func=cmd_comments)

    p = sub.add_parser("search", help="App 搜索书籍或搜索联想")
    add_common(p)
    add_output_options(p)
    add_download_options(p)
    p.add_argument("query", help="搜索关键词")
    p.add_argument("--suggest", action="store_true", help="返回搜索联想而不是书籍")
    p.add_argument("--tab-type", default="3", help="搜索 tab：书籍=3（默认），其它可用整数")
    p.add_argument("--offset", type=int, default=0, help="书籍搜索偏移（每页约 10 本）")
    p.add_argument("--search-id", default=None,
                   help="搜索翻页用：上一页 JSON 的 search_id（不传时服务端会忽略 offset 重复第一页）")
    p.add_argument("--passback", default=None, help="搜索翻页用：上一页 JSON 的 passback")
    p.add_argument("--pages", type=int, default=1,
                   help="搜索连续翻页数（1=单页；0=翻到无更多/无新书，最多100页）")
    p.add_argument("--limit", type=int, default=None, help="最多显示多少本结果/联想（默认全部返回）")
    p.add_argument("--selected-items", default=None,
                   help="筛选：逗号分隔 selector_item_id（如 creation_status_loading,word_num_gte100,sort_score）；翻页时请保持")
    p.add_argument("--search-source-id", default=None,
                   help="分类书单：搜索联想分类项的 search_source_id（先 search --suggest 查看）")
    p.add_argument("--clicked-content", default=None,
                   help="与 --search-source-id 搭配，通常为 auto；不传时自动补 auto")
    p.set_defaults(func=cmd_search)

    p = sub.add_parser("category-board", help="App 分类标签书单：搜索联想分类项 → search/tab（非独立名次榜）")
    add_common(p)
    add_output_options(p)
    add_download_options(p)
    p.add_argument("query", help="分类名，例如 女强（对应搜索联想里的「分类」标签项）")
    p.add_argument("--offset", type=int, default=0)
    p.add_argument("--limit", type=int, default=None, help="最多显示多少本（默认全部返回）")
    p.add_argument("--selected-items", default=None, help="可选：逗号分隔筛选 selector_item_id")
    p.add_argument("--search-source-id", default=None, help="直接传分类联想 search_source_id（跳过联想）")
    p.add_argument("--clicked-content", default="auto")
    p.set_defaults(func=cmd_category_board)

    p = sub.add_parser("author", help="作者全部作品（author_book/get；user_id=2_<AuthorId>）")
    add_common(p)
    add_output_options(p)
    add_download_options(p)
    p.add_argument("author_id", help="作者榜返回的数字 AuthorId，或 2_<AuthorId>")
    p.add_argument("--offset", type=int, default=0)
    p.add_argument("--limit", type=int, default=10, help="每页数量 1..50")
    p.set_defaults(func=cmd_author)

    p = sub.add_parser("topics", help="书荒：书荒榜 / 话题详情+热读榜 / 帖子")
    add_common(p)
    add_output_options(p)
    p.add_argument("action", choices=["rank", "detail", "posts"], nargs="?", default="rank")
    p.add_argument("--topic-id", default=None, help="detail/posts 必填")
    p.add_argument("--offset", type=int, default=0, help="posts 偏移")
    p.add_argument("--count", type=int, default=10, help="posts 每页数量 1..50")
    p.add_argument("--sort", choices=["smart_hot", "latest"], default="smart_hot")
    p.add_argument("--session-id", default=None, help="posts 翻页会话游标")
    p.set_defaults(func=cmd_topics)

    p = sub.add_parser("square", help="7.5.1.32 广场四 tab：综合/书荒/讨论/创作")
    add_common(p)
    add_output_options(p)
    p.add_argument("--tab", default="综合", help="综合/书荒/讨论/创作 或 40/41/42/43")
    p.add_argument("--offset", type=int, default=0)
    p.add_argument("--limit", type=int, default=20, help="每页数量 1..100")
    p.set_defaults(func=cmd_square)

    p = sub.add_parser("forum", help="7.5.1.32 书圈：广场/圈子/单本书/帖子流")
    add_common(p)
    add_output_options(p)
    p.add_argument("action", choices=["square", "square-cell", "desc", "detail", "feed"],
                   nargs="?", default="square")
    p.add_argument("--tab", default=None,
                   help="square: 1/全部圈子、3/最近浏览、2/我订阅的；feed: recommend/creation/author 或 推荐/创作/作者下场")
    p.add_argument("--tab-type", type=int, default=None, help="square/square-cell 的 tab_type")
    p.add_argument("--sort", default="common", help="feed：common/hot/new 或 综合/最热/最新")
    p.add_argument("--book-id", default=None, help="desc/feed 的书号")
    p.add_argument("--forum-id", default=None, help="detail/feed 的书圈 ID")
    p.add_argument("--cell-id", type=int, default=None, help="square-cell 的圈子分类 cell_id")
    p.add_argument("--cell-name", default=None, help="square-cell 的圈子分类名称")
    p.add_argument("--offset", type=int, default=0)
    p.add_argument("--limit", type=int, default=None, help="square-cell/feed 每页数量")
    p.set_defaults(func=cmd_forum)

    p = sub.add_parser("download", help="按书号/URL/导出 JSON 下载整本 TXT")
    add_common(p)
    p.add_argument("book_ids", nargs="*", help="书号、书页 URL 或 reader URL")
    p.add_argument("--input-json", help="从 rank/category/recommend 导出的 JSON 中提取书号")
    p.add_argument("--out", default=None, help="TXT 输出目录（未传时用 FANQIE_DOWNLOAD_DIR，否则当前目录下 downloads/）")
    p.add_argument("--limit", type=int, default=0, help="最多下载几本（0=不限）")
    p.add_argument("--delay", type=float, default=0.4, help="章节批取间隔秒数")
    p.add_argument("--start", type=int, default=None, help="起始章节序号（1 起）")
    p.add_argument("--end", type=int, default=None, help="结束章节序号（含）")
    p.add_argument("--no-indent", action="store_true", help="正文段落不加全角缩进")
    p.add_argument("--overwrite", action="store_true", help="覆盖已有 TXT")
    p.set_defaults(func=cmd_download)

    p = sub.add_parser("shelf", help="本地持久化书架：list/add/get/remove（与 Web 共用 bookshelf/ 格式）")
    shelf_sub = p.add_subparsers(dest="shelf_action", required=True)
    shelf_list = shelf_sub.add_parser("list", help="列出本地书架")
    shelf_list.add_argument("--query", default="", help="按书名/作者/分类/简介本地过滤")
    shelf_list.add_argument("--json", action="store_true", help="输出 JSON")
    shelf_list.add_argument("--shelf-dir", default=None, help="书架目录（显式优先）；未传时用 FANQIE_BOOKSHELF_DIR，否则 cwd 下 bookshelf/")
    for name, help_text in (("add", "从匿名详情保存元数据快照并加入书架"),
                            ("get", "查看本地快照（不联网）"),
                            ("remove", "移出书架并删除元数据快照")):
        sp = shelf_sub.add_parser(name, help=help_text)
        sp.add_argument("book_id", help="至少 6 位数字书号")
        sp.add_argument("--json", action="store_true", help="输出 JSON")
        sp.add_argument("--shelf-dir", default=None, help="书架目录（显式优先）；未传时用 FANQIE_BOOKSHELF_DIR，否则 cwd 下 bookshelf/")
    p.set_defaults(func=cmd_shelf)
    return parser


def main(argv=None):
    configure_stdio()
    parser = build_parser()
    args = parser.parse_args(argv)
    client = F.FanqieClient(
        timeout=getattr(args, "timeout", 30.0), retries=getattr(args, "retries", 3),
        delay=getattr(args, "delay", 0.4), verbose=getattr(args, "verbose", False))
    try:
        return int(args.func(client, args) or 0)
    except (F.FanqieError, OA.OfficialError, ValueError) as exc:
        eprint("错误：%s" % exc)
        return 2
    except KeyboardInterrupt:
        eprint("已中断")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
