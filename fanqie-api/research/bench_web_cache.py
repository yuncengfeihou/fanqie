#!/usr/bin/env python3
"""量化本机 Web 服务的冷/热缓存与弹窗聚合接口耗时（仅标准库）。

用法：
  python -X utf8 research/bench_web_cache.py
  python -X utf8 research/bench_web_cache.py --base http://127.0.0.1:8766 \
      --out research/audit/new_apk/web_cache_bench_round2.json

每个端点先用 refresh=1 强制走上游量一次“冷”（绕过 TTL 缓存），再发普通请求
取 3 次中位数作为“热”。数字是本机回环的单次观测，不是 SLA；上游负载、网络和
动态数据都会影响结果。请和同一天的证据一起引用。

说明：脚本与浏览器一样复用同一条 HTTP/1.1 keep-alive 连接。每次新建 TCP 连接
时 Windows 回环偶尔会出现约 14ms 的连接开销，与缓存命中本身的耗时无关。
"""
from __future__ import annotations

import argparse
import http.client
import json
import platform
import statistics
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
BOOK = "7297316760233970688"

ENDPOINTS = [
    ("App 推荐榜", "/api/ranks/app", {"rank": "app_recommend", "limit": 20}),
    ("书籍详情", "/api/book", {"bookId": BOOK}),
    ("书评 smart", "/api/book/comments", {"bookId": BOOK, "sort": "smart", "count": 10}),
    ("搜索 斗破", "/api/search", {"q": "斗破", "tabType": "3"}),
    ("书城首页推荐", "/api/recommend", {"source": "home"}),
    ("弹窗聚合 overview", "/api/book/overview", {"bookId": BOOK, "sort": "smart", "count": 10}),
]


class Client:
    """Browser-like keep-alive client (reuses one HTTP/1.1 connection)."""

    def __init__(self, base, timeout=120):
        parts = urlsplit(base)
        self.host = parts.hostname or "127.0.0.1"
        self.port = parts.port or (443 if parts.scheme == "https" else 80)
        self.timeout = timeout
        self.conn = None

    def _connect(self):
        self.conn = http.client.HTTPConnection(self.host, self.port, timeout=self.timeout)

    def get(self, path, params):
        url = path + "?" + urllib.parse.urlencode(params)
        for attempt in (0, 1):
            if self.conn is None:
                self._connect()
            started = time.perf_counter()
            try:
                self.conn.request("GET", url)
                response = self.conn.getresponse()
                body = response.read()
                elapsed = time.perf_counter() - started
                if response.status != 200:
                    raise SystemExit("GET %s -> HTTP %s" % (url, response.status))
                return body, elapsed
            except (http.client.RemoteDisconnected, ConnectionResetError, BrokenPipeError):
                self.conn.close()
                self.conn = None
                if attempt:
                    raise
        raise AssertionError("unreachable")

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None


def one_request(client, path, params):
    body, elapsed = client.get(path, params)
    return 200, elapsed, len(body)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="http://127.0.0.1:8766")
    parser.add_argument("--out", default="research/audit/new_apk/web_cache_bench_round2.json")
    parser.add_argument("--warm-runs", type=int, default=3)
    args = parser.parse_args()
    base = args.base.rstrip("/")
    out = Path(args.out)
    if not out.is_absolute():
        out = ROOT / out
    client = Client(base)
    try:
        rows = []
        for label, path, params in ENDPOINTS:
            cold_status, cold, cold_bytes = one_request(
                client, path, {**params, "refresh": 1})
            one_request(client, path, params)  # fill the cache (not measured)
            warm = []
            warm_bytes = 0
            for _ in range(max(1, args.warm_runs)):
                status, elapsed, size = one_request(client, path, params)
                warm.append(elapsed)
                warm_bytes = size
            rows.append({
                "label": label,
                "path": path,
                "params": params,
                "cold_status": cold_status,
                "cold_s": round(cold, 4),
                "warm_median_s": round(statistics.median(warm), 4),
                "warm_min_s": round(min(warm), 4),
                "warm_max_s": round(max(warm), 4),
                "cold_bytes": cold_bytes,
                "warm_bytes": warm_bytes,
                "warm_runs": args.warm_runs,
            })
            print("%-24s cold=%7.4fs  warm(median)=%7.4fs  bytes=%d" % (
                label, cold, statistics.median(warm), warm_bytes))

        # Compare the old sequential 2-request modal open with the new single request.
        detail_params = {"bookId": BOOK}
        comment_params = {"bookId": BOOK, "sort": "smart", "count": 10}
        overview_params = {"bookId": BOOK, "sort": "smart", "count": 10}
        # Make sure both legacy endpoints are cached before measuring "hot".
        one_request(client, "/api/book", detail_params)
        one_request(client, "/api/book/comments", comment_params)
        hot_legacy = []
        for _ in range(max(1, args.warm_runs)):
            a = one_request(client, "/api/book", detail_params)[1]
            b = one_request(client, "/api/book/comments", comment_params)[1]
            hot_legacy.append(a + b)
        hot_overview = []
        for _ in range(max(1, args.warm_runs)):
            hot_overview.append(one_request(client, "/api/book/overview", overview_params)[1])
        cold_legacy = (one_request(client, "/api/book", {**detail_params, "refresh": 1})[1] +
                       one_request(client, "/api/book/comments", {**comment_params, "refresh": 1})[1])
        cold_overview = one_request(client, "/api/book/overview", {**overview_params, "refresh": 1})[1]
    finally:
        client.close()

    modal = {
        "legacy_requests": "GET /api/book 然后 GET /api/book/comments（串行）",
        "overview_requests": "GET /api/book/overview（服务端并行加载 detail+comments）",
        "cold_legacy_sum_s": round(cold_legacy, 4),
        "cold_overview_s": round(cold_overview, 4),
        "warm_legacy_sum_median_s": round(statistics.median(hot_legacy), 4),
        "warm_overview_median_s": round(statistics.median(hot_overview), 4),
        "warm_runs": args.warm_runs,
    }
    print("弹窗冷路径 old=%.4fs new=%.4fs；热路径 old=%.4fs new=%.4fs" % (
        modal["cold_legacy_sum_s"], modal["cold_overview_s"],
        modal["warm_legacy_sum_median_s"], modal["warm_overview_median_s"]))

    tz = timezone(timedelta(hours=8))
    record = {
        "observed_at": datetime.now(tz).isoformat(timespec="seconds"),
        "base": base,
        "book_id": BOOK,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "client": "http.client.HTTPConnection keep-alive (same connection, browser-like)",
        "note": "本机回环观测；冷=refresh=1 绕过缓存，热=同一服务进程内 TTL 命中。",
        "rows": rows,
        "modal": modal,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    print("已写入 %s" % out)


if __name__ == "__main__":
    main()
