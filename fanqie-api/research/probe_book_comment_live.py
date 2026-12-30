#!/usr/bin/env python3
"""Probe the anonymous book comment API found in the new APK.

Usage:
  python research/probe_book_comment_live.py [--book-id ID] [--host HOST] [--body JSON-FILE]
Reads/complements the shared anonymous device cache via fanqie_api.FanqieClient.
Saves the last raw response under research/audit/new_apk/raw/.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
import fanqie_api as F  # noqa: E402
import official_api as OA  # noqa: E402

RAW_DIR = HERE / "audit" / "new_apk" / "raw"


def post_json(client, path, body, host=None, sign_body=False):
    did, iid = client.device()
    query = OA.OfficialClient.common_query(did, iid, int(time.time() * 1000))
    payload = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    headers = OA.sign_headers(query, payload if sign_body else b"", did, iid)
    headers += [("Content-Type", "application/json; charset=utf-8")]
    status, hd, resp = OA._http("POST", path + "?" + query, payload, headers,
                                host=host or client.host, timeout=client.timeout)
    return status, resp


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--book-id", default="7297316760233970688")
    ap.add_argument("--host", default=None)
    ap.add_argument("--body", default=None, help="JSON file with request body(s)")
    ap.add_argument("--mode", default="list", choices=["list", "get", "post"])
    ap.add_argument("--sign-body", action="store_true")
    ap.add_argument("--out", default=None)
    ap.add_argument("--tag", default=None, help="save each response as <tag>_<candidate>.json under raw/")
    args = ap.parse_args()
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    c = F.FanqieClient(timeout=20, retries=1, delay=0.3)
    book_id = args.book_id
    if args.body:
        given = json.loads(Path(args.body).read_text(encoding="utf-8"))
        bodies = given if isinstance(given, list) else [given]
    else:
        bodies = [{}]
    path = "/novel/commentapi/comment/list/%s/v1/" % book_id
    for i, body in enumerate(bodies):
        try:
            if args.mode == "get":
                did, iid = c.device()
                query = OA.OfficialClient.common_query(did, iid, int(time.time() * 1000))
                from urllib.parse import urlencode
                query += "&" + urlencode(body)
                status, hd, resp = OA._http("GET", path + "?" + query, b"",
                                            OA.sign_headers(query, b"", did, iid),
                                            host=args.host or c.host, timeout=c.timeout)
            else:
                status, resp = post_json(c, path, body, host=args.host, sign_body=args.sign_body)
            print("=== candidate", i, "body=", json.dumps(body, ensure_ascii=False)[:500])
            print("STATUS", status, "LEN", len(resp))
            text = resp.decode("utf-8", "replace")
            print(text[:3500])
            if args.tag:
                target = RAW_DIR / ("%s_%d.json" % (args.tag, i))
                target.write_text(text, encoding="utf-8")
                print("SAVED", target)
            if args.out or len(bodies) == 1:
                target = Path(args.out) if args.out else RAW_DIR / ("comment_list_probe_%d.json" % i)
                target.write_text(text, encoding="utf-8")
        except Exception as exc:  # noqa: BLE001
            print("ERROR", type(exc).__name__, exc)
        time.sleep(1.0)


if __name__ == "__main__":
    main()
