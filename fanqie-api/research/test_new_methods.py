#!/usr/bin/env python3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import fanqie_api as F  # noqa: E402

c = F.FanqieClient(timeout=30, retries=4)

print("== rank pages app_recommend ==")
r = c.app_rank_pages("app_recommend", pages=3, limit=30)
print("books", len(r["books"]), "pages_fetched", r["pages_fetched"], "has_more", r["has_more"],
      "next", r["next_offset"], "session", bool(r.get("session_id")))
print("first", r["books"][0]["title"], "book30", r["books"][29]["title"],
      "book60", r["books"][60]["title"] if len(r["books"]) > 60 else None)

print("\n== rank page manual ==")
r0 = c.app_rank_books("app_recommend", offset=0, limit=30, client_req_type=1)
r1 = c.app_rank_books("app_recommend", offset=r0["next_offset"], limit=30,
                      session_id=r0.get("session_id"), client_req_type=2)
print("n0", len(r0["books"]), "n1", len(r1["books"]), "session", bool(r0.get("session_id")),
      "overlap", len({b["book_id"] for b in r0["books"]} & {b["book_id"] for b in r1["books"]}))

print("\n== new category front ==")
front = c.app_category_front_new(tab=0)
print("selected", front["selected_tab"], "tabs", [(t["tab_name"], t["category_tab"], t["new_category_type"]) for t in front["tabs"]])
print("dims", [(d["name"], len(d["atoms"])) for d in front["dimensions"]])
first_atom = front["dimensions"][0]["atoms"][0] if front["dimensions"] else {}
print("first_atom", {k: first_atom.get(k) for k in ("name", "category_id", "selected_items", "category_type", "category_new_page_715")})

print("\n== new landing ==")
cat = c.category_books(
    first_atom.get("category_id"), gender="male", category_new_page=True,
    category_type=front["selected_tab"]["new_category_type"],
    selected_items=first_atom.get("selected_items") or str(first_atom.get("category_id")),
    selected_item_from_front_page=first_atom.get("selected_item_from_front_page") or first_atom.get("selected_items"),
    source="front_category", offset=0, limit=20)
print("mode", cat["mode"], "books", len(cat["books"]), "has_more", cat["has_more"],
      "next", cat["next_offset"], "keys", sorted(cat.keys()))

print("\n== detail ==")
d = c.book_detail("7297316760233970688")
print("title", d.get("title"), "author", d.get("author"), "status", d.get("status"),
      "score", d.get("score"), "word", d.get("word_count_text"), "chapters", d.get("chapter_count"),
      "raw_keys", len(d.get("raw") or {}))

print("\n== search suggest ==")
s = c.search_suggest("斗破")
print("n", len(s["suggestions"]), s["suggestions"][:2])

print("\n== search books ==")
sb = c.search_books("斗破", tab_type=3, offset=0)
print("n", len(sb["books"]), "more", sb["has_more"], "next", sb["next_offset"],
      "titles", [b.get("title") for b in sb["books"][:3]])
