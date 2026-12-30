#!/usr/bin/env python3
"""Web 界面端到端冒烟测试：自动启服务、测 API、测 1 章下载、清理。

运行：
  python tests/web_smoke.py

会启动临时端口和一个临时下载目录，不依赖已运行的 8765 服务。
"""
import gzip
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def request(base, path, params=None, body=None, timeout=90, method=None):
    url = base + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    headers = {"Accept": "application/json"}
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return response.status, response.headers, response.read()


def get_json(base, path, params=None):
    status, _, raw = request(base, path, params)
    return status, json.loads(raw.decode("utf-8"))


def delete_json(base, path):
    status, _, raw = request(base, path, method="DELETE")
    return status, json.loads(raw.decode("utf-8"))


def http_status(base, path, params=None, body=None, method=None):
    try:
        status, _, _ = request(base, path, params, body=body, method=method)
        return status
    except urllib.error.HTTPError as exc:
        return exc.code


def post_json(base, path, body):
    status, _, raw = request(base, path, body=body)
    return status, json.loads(raw.decode("utf-8"))


def check(label, condition, detail=""):
    if not condition:
        raise AssertionError("%s 失败 %s" % (label, detail))
    print("[PASS] %s %s" % (label, detail))


def main():
    port = free_port()
    base = "http://127.0.0.1:%d" % port
    with tempfile.TemporaryDirectory(prefix="fanqie_web_smoke_") as tmp:
        tmp_path = Path(tmp)
        downloads = tmp_path / "downloads"
        bookshelf = tmp_path / "bookshelf"
        log_path = tmp_path / "server.log"
        env = dict(os.environ)
        env["PYTHONIOENCODING"] = "utf-8"
        proc = None
        try:
            with log_path.open("wb") as log:
                proc = subprocess.Popen(
                    [sys.executable, "-X", "utf8", str(ROOT / "web_server.py"),
                     "--port", str(port), "--downloads", str(downloads),
                     "--bookshelf", str(bookshelf)],
                    cwd=str(ROOT), stdout=log, stderr=log, env=env)
            deadline = time.time() + 45
            last_error = None
            while time.time() < deadline:
                if proc.poll() is not None:
                    raise AssertionError("服务提前退出：%s" % log_path.read_text(
                        encoding="utf-8", errors="replace")[-1500:])
                try:
                    status, health = get_json(base, "/api/health")
                    if status == 200 and health.get("ok"):
                        break
                except Exception as exc:
                    last_error = exc
                    time.sleep(0.4)
            else:
                raise AssertionError("等待服务启动超时：%s" % last_error)

            status, _, index = request(base, "/")
            check("静态首页", status == 200 and b"<html" in index.lower(), "bytes=%d" % len(index))
            check("Web 搜索/App 新分类导航",
                  b'data-view="search"' in index and b'data-view="app-cats"' in index)
            status, _, js = request(base, "/static/app.js")
            check("前端脚本", status == 200 and b"handleActionClick" in js)
            check("新版 UI 与书架前端",
                  b'data-view="bookshelf"' in index and b"theme.css" in index and
                  b"shelfCardHtml" in js and b"offlineLabel" in js and b"shelfModalBarHtml" in js)
            status, _, css = request(base, "/static/theme.css")
            check("新版主题样式", status == 200 and b".shelf-card" in css and b".modal-card" in css)

            # ---- round-2 performance: ETag / gzip / versioned immutable cache ----
            req = urllib.request.Request(base + "/static/app.js?v=smoke",
                                         headers={"Accept-Encoding": "gzip"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                gz_status = resp.status
                gz_headers = resp.headers
                gz_body = resp.read()
            check("静态资源 gzip",
                  gz_status == 200 and gz_headers.get("Content-Encoding") == "gzip" and
                  gzip.decompress(gz_body) == js and
                  "immutable" in (gz_headers.get("Cache-Control") or "") and
                  bool(gz_headers.get("ETag")),
                  "gz=%d raw=%d" % (len(gz_body), len(js)))
            etag = gz_headers.get("ETag")
            req = urllib.request.Request(base + "/static/app.js?v=smoke", headers={
                "Accept-Encoding": "gzip", "If-None-Match": etag})
            try:
                urllib.request.urlopen(req, timeout=30).close()
                not_modified = 200
            except urllib.error.HTTPError as exc:
                not_modified = exc.code
                exc.close()
            check("静态资源 ETag 304", not_modified == 304, "status=%s" % not_modified)
            _, plain_headers, _ = request(base, "/static/app.js")
            check("未版本化静态资源每次重验",
                  plain_headers.get("Cache-Control") == "no-cache" and
                  plain_headers.get("Content-Encoding") is None)
            req = urllib.request.Request(base + "/api/meta", headers={"Accept-Encoding": "gzip"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                meta_gz_headers = resp.headers
                meta_gz = resp.read()
            check("JSON 响应 gzip", meta_gz_headers.get("Content-Encoding") == "gzip" and
                  json.loads(gzip.decompress(meta_gz).decode("utf-8")).get("version") == "7.4.9.32 (74932)")

            _, meta = get_json(base, "/api/meta")
            rank_groups = {item.get("group") for item in meta.get("app_ranks") or []}
            check("meta", len(meta.get("app_ranks") or []) == 65 and
                  len(meta.get("tab_types") or []) == 11 and
                  {"male", "female", "pub", "gift", "audio_male", "audio_female",
                   "knowledge", "classic", "special", "category"} <= rank_groups)
            check("meta 目标 APK 版本与书评排序",
                  meta.get("version") == "7.4.9.32 (74932)" and
                  {x.get("value") for x in meta.get("comment_sorts") or []} == {"smart", "latest"})

            _, cats = get_json(base, "/api/categories", {
                "source": "web", "gender": "female", "label": "主分类"})
            check("分类树", cats.get("total") == 21 and
                  any(c.get("category_id") == 748 for c in cats.get("categories") or []))

            _, app = get_json(base, "/api/ranks/app", {
                "rank": "app_peak", "limit": 2})
            check("App 榜单", len(app.get("books") or []) == 2 and
                  app.get("rank", {}).get("label") == "巅峰榜")
            _, app_female = get_json(base, "/api/ranks/app", {
                "rank": "female_reading", "limit": 2})
            check("App 女频榜单", len(app_female.get("books") or []) == 2 and
                  app_female.get("rank", {}).get("group") == "female")

            _, app_page0 = get_json(base, "/api/ranks/app", {
                "rank": "app_recommend", "limit": 30})
            page1_params = {
                "rank": "app_recommend", "limit": 30,
                "offset": app_page0.get("next_offset", 30), "clientReqType": 2,
            }
            if app_page0.get("session_id"):
                page1_params["sessionId"] = app_page0["session_id"]
            _, app_page1 = get_json(base, "/api/ranks/app", page1_params)
            ids0 = {b.get("book_id") for b in app_page0.get("books") or []}
            ids1 = {b.get("book_id") for b in app_page1.get("books") or []}
            check("App 榜单翻页", len(ids0) > 0 and len((ids0 | ids1) - {None}) > 30,
                  "unique=%d" % len((ids0 | ids1) - {None}))

            _, app_new = get_json(base, "/api/categories", {
                "source": "app", "mode": "new", "tab": 0})
            check("App 新分类页", app_new.get("selected_tab", {}).get("tab_name") == "女生" and
                  len(app_new.get("dimensions") or []) == 9)
            first_dim = (app_new.get("dimensions") or [{}])[0]
            first_atom = (first_dim.get("atoms") or [{}])[0] if first_dim else {}
            check("App 新分类原子", bool(first_atom.get("category_id")) and
                  first_atom.get("category_type") is not None)
            _, cat_new = get_json(base, "/api/category/books", {
                "source": "app", "category": str(first_atom.get("category_id")),
                "gender": "neutral", "categoryNewPage": "1",
                "categoryType": first_atom.get("category_type"),
                "selectedItems": first_atom.get("selected_items"),
                "selectedItemFromFrontPage": first_atom.get("selected_item_from_front_page"),
                "frontSource": "front_category", "offset": 0, "limit": 2})
            check("App 新分类落地页 API", cat_new.get("mode") == "new_715" and
                  len(cat_new.get("books") or []) == 2)

            _, detail = get_json(base, "/api/book", {"book_id": "7297316760233970688"})
            check("App 书籍详情 API", bool(detail.get("title")) and
                  len(detail.get("raw") or {}) > 50)
            check("详情时间字段 API",
                  bool(detail.get("created_at")) and bool(detail.get("updated_at")) and
                  detail.get("updated_at_source") in ("last_publish_time", "last_chapter_update_time") and
                  "score_count" not in detail,
                  "created=%s updated=%s" % (detail.get("created_at"), detail.get("updated_at")))

            _, detail_counts = get_json(base, "/api/book", {
                "bookId": "7297316760233970688", "includeComments": "1"})
            check("详情附带书评统计 API",
                  isinstance(detail_counts.get("score_count"), int) and
                  detail_counts.get("score_count") > 0 and
                  isinstance(detail_counts.get("comment_count"), int) and
                  detail_counts.get("comment_count") > 0 and
                  bool(detail_counts.get("score_text")) and
                  detail_counts.get("comments_source") == "app_book_comments",
                  "score_count=%s score_text=%s comment_count=%s" % (
                      detail_counts.get("score_count"), detail_counts.get("score_text"),
                      detail_counts.get("comment_count")))

            _, comments = get_json(base, "/api/book/comments", {
                "bookId": "7297316760233970688", "count": 3, "sort": "smart"})
            first_comment = (comments.get("comments") or [{}])[0]
            check("书评列表 API",
                  len(comments.get("comments") or []) == 3 and
                  comments.get("stats_available") is True and
                  comments.get("comment_count") == comments.get("total") and
                  isinstance(comments.get("score_count"), int) and comments.get("score_count") > 0 and
                  bool(comments.get("score_text")) and bool(comments.get("next_cursor")) and
                  bool(first_comment.get("comment_id")) and bool(first_comment.get("text")) and
                  bool(first_comment.get("user_name")) and bool(first_comment.get("created_at")),
                  "score_count=%s(%s) comments=%s" % (
                      comments.get("score_count"), comments.get("score_text"), comments.get("comment_count")))
            _, comments_next = get_json(base, "/api/book/comments", {
                "bookId": "7297316760233970688", "count": 3, "sort": "smart",
                "cursor": comments.get("next_cursor")})
            cids1 = {c.get("comment_id") for c in comments.get("comments") or []}
            cids2 = {c.get("comment_id") for c in comments_next.get("comments") or []}
            check("书评游标翻页 API", len(cids2) >= 1 and len(cids1 & cids2) == 0,
                  "first=%d second=%d" % (len(cids1), len(cids2)))
            _, latest = get_json(base, "/api/book/comments", {
                "bookId": "7297316760233970688", "count": 2, "sort": "latest"})
            latest_times = [c.get("created_ts") for c in latest.get("comments") or []]
            check("最新书评 API（统计为空）",
                  len(latest.get("comments") or []) == 2 and
                  latest.get("stats_available") is False and
                  latest.get("score_count") is None and latest.get("comment_count") is None and
                  latest_times == sorted(latest_times, reverse=True))
            status_bad = http_status(
                base, "/api/book/comments", {"bookId": "7297316760233970688", "sort": "time_asc"})
            check("书评排序参数校验", status_bad == 400, "status=%d" % status_bad)
            status_bad = http_status(
                base, "/api/book/comments", {"bookId": "abc", "sort": "smart"})
            check("书评书号参数校验", status_bad == 400, "status=%d" % status_bad)
            status, _, js_live = request(base, "/static/app.js")
            for marker in (b"reviewsSectionHtml", b"loadModalComments", b"/api/book/comments"):
                check("前端含书评实现 " + marker.decode(), marker in js_live)
            for marker in (b"/api/book/overview", b"modalShellHtml", b"updateModalRegions"):
                check("前端含弹窗聚合/增量更新实现 " + marker.decode(), marker in js_live)

            _, overview = get_json(base, "/api/book/overview", {
                "bookId": "7297316760233970688", "count": 3, "sort": "smart"})
            od = overview.get("detail") or {}
            oc = overview.get("comments") or {}
            check("详情弹窗聚合接口",
                  overview.get("source") == "book_overview" and
                  od.get("book_id") == "7297316760233970688" and
                  len(oc.get("comments") or []) == 3 and
                  oc.get("stats_available") is True and
                  overview.get("detail_error") is None and overview.get("comments_error") is None and
                  overview.get("shelf_entry") is None,
                  "detail=%s reviews=%d" % (bool(od), len(oc.get("comments") or [])))
            check("聚合接口参数校验",
                  http_status(base, "/api/book/overview", {"bookId": "abc"}) == 400)

            _, search = get_json(base, "/api/search", {
                "q": "斗破", "tabType": "3", "offset": 0})
            check("App 搜索 API", len(search.get("books") or []) >= 1,
                  "n=%d" % len(search.get("books") or []))
            search2 = {}
            if search.get("search_id"):
                _, search2 = get_json(base, "/api/search", {
                    "q": "斗破", "tabType": "3",
                    "offset": search.get("next_offset") or 10,
                    "searchId": search.get("search_id"),
                    "passback": search.get("passback")})
            s1 = {b.get("book_id") for b in search.get("books") or []}
            s2 = {b.get("book_id") for b in search2.get("books") or []}
            check("App 搜索翻页 API", bool(search2.get("books")) and
                  len(s1 & s2) == 0, "first=%d second=%d" % (len(s1), len(s2)))

            _, cat_rank = get_json(base, "/api/ranks/app", {
                "rank": "category_new_108", "limit": 2})
            check("分类子榜默认分类", cat_rank.get("category_id") == 37 and
                  len(cat_rank.get("books") or []) == 2)

            _, web = get_json(base, "/api/ranks/web", {
                "gender": "female", "rankType": "reading",
                "category": "古风世情", "limit": 2})
            check("Web 榜单", len(web.get("books") or []) == 2 and
                  web.get("total") == 100)

            _, cat_app = get_json(base, "/api/category/books", {
                "source": "app", "category": "豪门总裁", "gender": "female",
                "limit": 2, "sort": "0"})
            check("App 分类落地页", len(cat_app.get("books") or []) == 2)

            _, cat_web = get_json(base, "/api/category/books", {
                "source": "web", "category": "1140", "gender": "male",
                "pageIndex": 0, "pageSize": 2, "sort": "hot"})
            check("Web 书库", len(cat_web.get("books") or []) == 2)

            _, home = get_json(base, "/api/recommend", {"source": "home"})
            check("书城首页推荐", len(home.get("modules") or []) >= 1)
            _, tab = get_json(base, "/api/recommend", {"source": "tab", "tabType": "25"})
            check("Tab 推荐", any(t.get("modules") for t in tab.get("tabs") or []))
            _, plan = get_json(base, "/api/recommend", {"source": "plan"})
            check("新书首秀推荐", any(m.get("books") for m in plan.get("modules") or []))
            _, book_rec = get_json(base, "/api/recommend", {
                "source": "book", "bookId": "7297316760233970688",
                "limit": 2, "offset": 0})
            check("按书推荐 API", len(book_rec.get("books") or []) >= 1)

            # ---------------- local bookshelf ----------------
            short_book = "7350599113370520638"  # 最后一篇日记, 8 chapters (fast full offline test)
            _, empty_shelf = get_json(base, "/api/bookshelf")
            check("本地书架初始为空", empty_shelf.get("source") == "local_bookshelf" and
                  empty_shelf.get("books") == [] and empty_shelf.get("count") == 0)
            status, added = post_json(base, "/api/bookshelf", {"book_id": short_book})
            entry = added.get("entry") or {}
            check("加入书架并保存本地快照",
                  status == 200 and added.get("ok") and added.get("source") == "live_detail" and
                  entry.get("book_id") == short_book and entry.get("title") and
                  entry.get("has_snapshot") is True and entry.get("snapshot_updated_at") and
                  (bookshelf / "shelf.json").is_file() and
                  (bookshelf / "snapshots" / (short_book + ".json")).is_file(),
                  "title=%s source=%s" % (entry.get("title"), added.get("source")))
            _, local_detail = get_json(base, "/api/bookshelf/" + short_book)
            check("书架本地详情源",
                  local_detail.get("source") == "local_bookshelf_snapshot" and
                  local_detail.get("book", {}).get("title") == entry.get("title") and
                  local_detail.get("book", {}).get("raw") is not None and
                  local_detail.get("entry", {}).get("offline", {}).get("status") == "none")
            _, overview_shelf = get_json(base, "/api/book/overview", {
                "bookId": short_book, "count": 2})
            check("聚合接口携带本地书架状态",
                  (overview_shelf.get("shelf_entry") or {}).get("book_id") == short_book and
                  bool((overview_shelf.get("detail") or {}).get("title")) and
                  len(((overview_shelf.get("comments") or {}).get("comments")) or []) == 2,
                  "shelf=%s" % bool(overview_shelf.get("shelf_entry")))
            _, filtered = get_json(base, "/api/bookshelf", {"q": "最后一篇"})
            check("书架本地搜索", len(filtered.get("books") or []) == 1 and
                  filtered.get("books")[0].get("book_id") == short_book)
            _, no_match = get_json(base, "/api/bookshelf", {"q": "不存在的书名xyz"})
            check("书架搜索无结果", no_match.get("books") == [])
            status_off, submitted_off = post_json(
                base, "/api/bookshelf/%s/offline" % short_book, {"force": False})
            off_job_id = (submitted_off.get("job") or {}).get("id")
            check("提交书架离线全文任务", status_off == 202 and
                  submitted_off.get("ok") and off_job_id and
                  (submitted_off.get("entry") or {}).get("offline", {}).get("status") == "queued",
                  "job=%s" % str(off_job_id)[:8])
            offline_entry = None
            deadline = time.time() + 120
            while time.time() < deadline:
                _, shelf_now = get_json(base, "/api/bookshelf/" + short_book)
                offline_entry = (shelf_now.get("entry") or {}).get("offline") or {}
                if offline_entry.get("status") in ("ready", "failed"):
                    break
                time.sleep(0.8)
            check("书架离线全文回调落盘",
                  offline_entry and offline_entry.get("status") == "ready" and
                  offline_entry.get("chapters") == 8 and offline_entry.get("bytes", 0) > 1000,
                  "status=%s error=%s" % ((offline_entry or {}).get("status"),
                                          (offline_entry or {}).get("error")))
            status, headers, shelf_txt = request(base, "/api/bookshelf/%s/file" % short_book)
            shelf_text = shelf_txt.decode("utf-8", "replace")
            check("书架离线 TXT 取回", status == 200 and "书名：" in shelf_text and
                  "第1章" in shelf_text and "attachment" in (headers.get("Content-Disposition") or ""),
                  "bytes=%d" % len(shelf_txt))
            _, again = post_json(base, "/api/bookshelf/%s/offline" % short_book, {"force": False})
            check("重复离线请求复用已保存文件", again.get("already") is True and again.get("job") is None)
            _, refreshed = get_json(base, "/api/bookshelf/" + short_book, {"refresh": 1})
            check("更新书架本地快照", refreshed.get("refreshed") is True and
                  refreshed.get("book", {}).get("title") == entry.get("title") and
                  (refreshed.get("entry", {}).get("offline") or {}).get("status") == "ready")
            status_del, removed = delete_json(base, "/api/bookshelf/" + short_book)
            _, after_del = get_json(base, "/api/bookshelf")
            check("移出书架并清理快照索引",
                  status_del == 200 and removed.get("ok") and after_del.get("books") == [] and
                  not (bookshelf / "snapshots" / (short_book + ".json")).exists() and
                  any(downloads.glob("*" + short_book + "*.txt")),
                  "offline TXT kept in downloads")
            check("移出不存在书籍返回 404",
                  http_status(base, "/api/bookshelf/" + short_book) == 404)
            check("加入书架参数校验",
                  http_status(base, "/api/bookshelf", body={"book_id": "abc"}, method="POST") == 400)

            status, submitted = post_json(base, "/api/downloads", {
                "bookIds": ["7297316760233970688"],
                "start": 1, "end": 1, "overwrite": True, "indent": True,
                "delay": 0.3,
            })
            check("提交下载", status == 202 and submitted.get("job", {}).get("id"))
            job_id = submitted["job"]["id"]
            job = None
            deadline = time.time() + 150
            while time.time() < deadline:
                _, item = get_json(base, "/api/downloads/" + job_id)
                job = item.get("job")
                if job and job.get("status") in ("done", "partial", "failed"):
                    break
                time.sleep(1.0)
            check("下载任务完成", job and job.get("status") == "done",
                  "status=%s error=%s" % (
                      job.get("status") if job else None,
                      (job or {}).get("items", [{}])[0].get("error")))
            status, headers, txt = request(base, "/api/downloads/%s/file/0" % job_id)
            text = txt.decode("utf-8", "replace")
            check("TXT 文件取回", status == 200 and "第1章" in text and "书名：" in text,
                  "bytes=%d" % len(txt))
            check("附件响应头", "attachment" in (headers.get("Content-Disposition") or ""))
            print("ALL WEB SMOKE TESTS PASSED")
        finally:
            if proc is not None and proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=12)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=5)


if __name__ == "__main__":
    main()
