"""Independent R04 review driver: start the extracted standard package over stdio."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ZIP = Path(sys.argv[1])
BASE = Path(tempfile.gettempdir()) / "fanqie-r04-review" / "中文 路径 标准包"
if BASE.exists():
    import shutil
    shutil.rmtree(BASE)
BASE.mkdir(parents=True)
with zipfile.ZipFile(ZIP) as z:
    z.extractall(BASE)
PKG = BASE / "fanqie-agent"
print("EXTRACTED", PKG)
print("FILES", len(list(PKG.rglob("*"))))

env = {k: v for k, v in os.environ.items()
       if not k.startswith("FANQIE_") and k != "PYTHONPATH"}
work = BASE / "run"
work.mkdir()
for k in ("BOOKSHELF", "DOWNLOAD", "EXPORT", "JOB"):
    env["FANQIE_" + k + "_DIR"] = str(work / k)

proc = subprocess.Popen(
    [sys.executable, "-B", "-X", "utf8", "mcp/fanqie_mcp.py"],
    cwd=str(PKG), env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
    stderr=subprocess.PIPE, text=True, encoding="utf-8")

next_id = 0


def request(method, params=None):
    global next_id
    next_id += 1
    msg = {"jsonrpc": "2.0", "id": next_id, "method": method}
    if params is not None:
        msg["params"] = params
    proc.stdin.write(json.dumps(msg, ensure_ascii=False) + "\n")
    proc.stdin.flush()
    while True:
        line = proc.stdout.readline()
        if not line:
            raise SystemExit("EOF from MCP server; stderr=" + proc.stderr.read()[-2000:])
        line = line.strip()
        if not line:
            continue
        data = json.loads(line)
        if data.get("id") == next_id:
            return data


def tool(name, args=None):
    resp = request("tools/call", {"name": name, "arguments": args or {}})
    result = resp.get("result") or {}
    text = ""
    for item in result.get("content") or []:
        if item.get("type") == "text":
            text += item.get("text") or ""
    is_error = bool(result.get("isError"))
    try:
        payload = json.loads(text)
    except Exception:
        payload = {"_raw": text[:500]}
    return is_error, payload


def show(label, cond, detail=""):
    print(("[PASS] " if cond else "[FAIL] ") + label + (" " + str(detail) if detail else ""))


try:
    init = request("initialize", {
        "protocolVersion": "2025-06-18", "capabilities": {},
        "clientInfo": {"name": "independent-review", "version": "1.0"}})
    print("INIT", json.dumps(init.get("result", {}).get("serverInfo", {}), ensure_ascii=False))
    proc.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
    proc.stdin.flush()

    tl = request("tools/list")
    tools = tl["result"]["tools"]
    names = [t["name"] for t in tools]
    show("tools/list 18 tools", len(names) == 18, names)

    err, cat = tool("catalog")
    show("catalog version 0.6.0", cat.get("server", {}).get("version") == "0.6.0",
         cat.get("server", {}))
    show("catalog app_ranks 65 / groups 10",
         cat.get("counts", {}).get("app_ranks") == 65 and cat.get("counts", {}).get("groups") == 10,
         cat.get("counts"))
    show("catalog hints 15", len(cat.get("hints") or []) == 15, len(cat.get("hints") or []))

    err, cc = tool("complete_rank", {"mode": "catalog"})
    ranks = cc.get("ranks") or cc.get("items") or []
    keys = [r.get("key") for r in ranks]
    show("complete_rank catalog 18 keys", len(ranks) == 18,
         "keys=%s" % keys)
    show("complete rank sections 11/7",
         sum(1 for r in ranks if r.get("section") == "novel") == 11
         and sum(1 for r in ranks if r.get("section") == "pub") == 7,
         [(r.get("key"), r.get("section")) for r in ranks])

    err, r1 = tool("complete_rank", {"rank": "complete_recommend", "limit": 30, "offset": 0})
    b1 = r1.get("books") or []
    pg1 = r1.get("pagination") or {}
    show("complete_recommend page1 30 books", len(b1) == 30 and pg1.get("has_more"),
         "n=%d pagination=%s" % (len(b1), pg1))
    err, r2 = tool("complete_rank", {"rank": "complete_recommend", "limit": 30,
                                     "offset": pg1.get("next_offset"),
                                     "session_id": pg1.get("session_id")})
    b2 = r2.get("books") or []
    ids1 = {str(b.get("book_id")) for b in b1}
    ids2 = {str(b.get("book_id")) for b in b2}
    show("complete_recommend page2 no overlap", len(ids2) > 0 and len(ids1 & ids2) == 0,
         "p1=%d p2=%d overlap=%d" % (len(ids1), len(ids2), len(ids1 & ids2)))

    err, pr = tool("complete_rank", {"rank": "complete_pub_hot", "limit": 30, "offset": 0})
    pb1 = pr.get("books") or []
    ppg = pr.get("pagination") or {}
    show("complete_pub_hot single page (upstream has_more=false)",
         len(pb1) == 30 and ppg.get("has_more") is False,
         "p1=%d pagination=%s" % (len(pb1), ppg))

    err, peak = tool("complete_rank", {"rank": "complete_peak", "limit": 30})
    subs = peak.get("sub_cells") or []
    show("peak sub_cells 3", [s.get("name") for s in subs] == ["月榜", "男生榜", "女生榜"],
         subs)
    show("peak month 30 books", len(peak.get("books") or []) == 30,
         len(peak.get("books") or []))
    show("peak unselected sub count null",
         all(s.get("count") is None for s in subs if s.get("name") != "月榜"),
         [(s.get("name"), s.get("count")) for s in subs])
    err, male = tool("complete_rank", {"rank": "complete_peak", "sub_cell": "男生榜", "limit": 30})
    err2, female = tool("complete_rank", {"rank": "complete_peak", "sub_cell": "女生榜", "limit": 30})
    m_ids = {str(b.get("book_id")) for b in male.get("books") or []}
    f_ids = {str(b.get("book_id")) for b in female.get("books") or []}
    mo_ids = {str(b.get("book_id")) for b in peak.get("books") or []}
    show("peak male/female have books", len(m_ids) >= 20 and len(f_ids) >= 20,
         "male=%d female=%d" % (len(m_ids), len(f_ids)))
    show("peak 3 lists distinct", mo_ids != m_ids and m_ids != f_ids and mo_ids != f_ids,
         "month=%d male=%d female=%d" % (len(mo_ids), len(m_ids), len(f_ids)))
    err, male2 = tool("complete_rank", {"rank": "complete_peak", "sub_cell": "男生榜",
                                        "limit": 30, "offset": 30})
    mpg2 = male2.get("pagination") or {}
    show("peak male offset=30 single page (same list, has_more false)",
         mpg2.get("has_more") is False and
         {str(b.get("book_id")) for b in male2.get("books") or []} == m_ids,
         "pagination=%s n=%d" % (mpg2, len(male2.get("books") or [])))

    err, ar = tool("complete_rank", {"rank": "complete_author"})
    authors = ar.get("authors") or []
    show("author rank 50 authors", len(authors) == 50, len(authors))
    aid = authors[0].get("author_id") if authors else None
    err, w1 = tool("author_works", {"author_id": str(aid)})
    show("author_works accepts numeric AuthorId", not err and (w1.get("total") or 0) >= 1,
         "total=%s user_id=%s" % (w1.get("total"), (w1.get("author") or {}).get("user_id")))
    err, w2 = tool("author_works", {"author_id": "2_" + str(aid)})
    show("author_works accepts 2_ prefix", not err and (w2.get("total") or 0) == (w1.get("total") or 0),
         "total=%s user_id=%s" % (w2.get("total"), (w2.get("author") or {}).get("user_id")))
    show("author_works user_id 2_<AuthorId>",
         (w1.get("author") or {}).get("user_id") == "2_" + str(aid),
         (w1.get("author") or {}).get("user_id"))

    err, tr = tool("book_topics", {"action": "rank"})
    topics = tr.get("topics") or []
    show("book_topics rank topics present", len(topics) >= 14, "count=%d" % len(topics))
    tid = topics[0].get("topic_id") if topics else None
    err, td = tool("book_topics", {"action": "detail", "topic_id": str(tid)})
    show("book_topics detail hot_books 10", len(td.get("hot_books") or []) == 10,
         len(td.get("hot_books") or []))
    err, tp = tool("book_topics", {"action": "posts", "topic_id": str(tid), "count": 10})
    posts1 = tp.get("posts") or []
    tpg = tp.get("pagination") or {}
    show("book_topics posts page1", len(posts1) >= 1 and tp.get("comment_count") is not None,
         "posts=%d count=%s pagination=%s" % (len(posts1), tp.get("comment_count"), tpg))
    err, tp2 = tool("book_topics", {"action": "posts", "topic_id": str(tid), "count": 10,
                                    "offset": tpg.get("next_offset"),
                                    "session_id": tpg.get("session_id")})
    posts2 = tp2.get("posts") or []
    pid1 = {str(p.get("comment_id")) for p in posts1}
    pid2 = {str(p.get("comment_id")) for p in posts2}
    show("book_topics posts page2 no overlap",
         len(posts2) > 0 and len(pid1 & pid2) == 0,
         "p1=%d p2=%d overlap=%d" % (len(pid1), len(pid2), len(pid1 & pid2)))

    err, sr = tool("search", {"query": "女强", "selected_items": "creation_status_end,word_num_gte100"})
    show("search selected_items applied",
         sr.get("selected_items") == "creation_status_end,word_num_gte100" and len(sr.get("books") or []) >= 1,
         "count=%s rows=%d keys=%s" % (sr.get("count"), len(sr.get("books") or []),
                                       sorted(sr.keys())))
    err, su = tool("search", {"query": "女强", "mode": "suggest"})
    cats = [x for x in (su.get("category_suggestions") or []) if x.get("search_source_id")]
    show("suggest category_suggestions search_source_id", bool(cats),
         "cats=%d keys=%s" % (len(cats), sorted(su.keys())))
    sid = cats[0]["search_source_id"] if cats else ""
    err, board = tool("search", {"query": "女强", "search_source_id": sid, "clicked_content": "auto"})
    books = board.get("books") or []
    show("category board via search_source_id returns books", len(books) >= 1,
         "books=%d source_id=%s" % (len(books), sid[:24]))
    err, sp1 = tool("search", {"query": "女强", "pages": 1})
    err, sp2 = tool("search", {"query": "女强", "offset": sp1.get("next_offset"),
                               "search_id": sp1.get("search_id"),
                               "passback": sp1.get("passback")})
    sids1 = {str(b.get("book_id")) for b in sp1.get("books") or []}
    sids2 = {str(b.get("book_id")) for b in sp2.get("books") or []}
    show("search pagination token page2 no overlap",
         len(sids2) > 0 and len(sids1 & sids2) == 0,
         "p1=%d p2=%d overlap=%d" % (len(sids1), len(sids2), len(sids1 & sids2)))

    err, old = tool("app_rank", {"rank": "app_recommend", "limit": 5, "pages": 1, "detail": "brief"})
    show("old app_rank app_recommend still works",
         not err and old.get("source") == "app_rank" and len(old.get("books") or []) == 5,
         "source=%s n=%d" % (old.get("source"), len(old.get("books") or [])))
finally:
    try:
        proc.stdin.close()
    except Exception:
        pass
    try:
        proc.wait(timeout=10)
    except Exception:
        proc.kill()
    stderr = proc.stderr.read() if proc.stderr else ""
    print("STDERR_LEN", len(stderr))
    if stderr.strip():
        print("STDERR_TAIL", stderr[-800:])
