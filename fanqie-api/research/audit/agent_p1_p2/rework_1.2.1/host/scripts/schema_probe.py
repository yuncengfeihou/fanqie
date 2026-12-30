#!/usr/bin/env python
"""Read the official 1.2.1 MCP tool catalogue/schemas (supporting evidence)."""
from __future__ import annotations

import json
import os
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path

HOST = Path(__file__).resolve().parents[1]
SCRATCH = HOST / "scratch"
OFFICIAL = SCRATCH / "official_121" / "fanqie-agent" / "mcp"
BASE = SCRATCH / "schema_probe"
OUT = HOST / "tools_121.json"


class Client:
    def __init__(self, proc):
        self.proc = proc
        self.q = queue.Queue()
        threading.Thread(target=self._reader, daemon=True).start()
        self.next_id = 0

    def _reader(self):
        try:
            for line in self.proc.stdout:
                self.q.put(line)
        finally:
            self.q.put(None)

    def request(self, method, params=None, timeout=40.0):
        self.next_id += 1
        msg = {"jsonrpc": "2.0", "id": self.next_id, "method": method, "params": params or {}}
        self.proc.stdin.write((json.dumps(msg, ensure_ascii=False) + "\n").encode("utf-8"))
        self.proc.stdin.flush()
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                line = self.q.get(timeout=max(0.05, deadline - time.time()))
            except queue.Empty:
                break
            if line is None:
                break
            resp = json.loads(line.decode("utf-8"))
            if resp.get("id") == self.next_id:
                return resp
        raise TimeoutError(method)


def main():
    import shutil
    if BASE.exists():
        shutil.rmtree(BASE)
    BASE.mkdir(parents=True)
    env = dict(os.environ)
    env.update({"FANQIE_EXPORT_DIR": str(BASE / "exports"), "FANQIE_JOB_DIR": str(BASE / "jobs"),
                "FANQIE_DOWNLOAD_DIR": str(BASE / "downloads"), "FANQIE_BOOKSHELF_DIR": str(BASE / "bookshelf")})
    proc = subprocess.Popen([sys.executable, "-X", "utf8", "fanqie_mcp.py"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, env=env, cwd=str(OFFICIAL))
    c = Client(proc)
    out = {"official_sha256": __import__("hashlib").sha256((OFFICIAL / "fanqie_mcp.py").read_bytes()).hexdigest()}
    try:
        init = c.request("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "r04-schema", "version": "1"}})
        out["serverInfo"] = init["result"].get("serverInfo")
        tools = c.request("tools/list")["result"]["tools"]
        OUT.write_text(json.dumps({"serverInfo": out["serverInfo"], "tool_count": len(tools), "tools": tools}, ensure_ascii=False, indent=2), encoding="utf-8")
        out["tool_count"] = len(tools)
        for name in ("app_rank", "batch_book_detail", "download_job", "export_books", "search", "book_comments"):
            t = next((x for x in tools if x["name"] == name), None)
            print("=====", name, "=====")
            print(json.dumps(t, ensure_ascii=False)[:1600])
        # cheap fixture probe: 2-page recommend snapshot + batch with duplicate/invalid
        r = c.request("tools/call", {"name": "app_rank", "arguments": {"rank": "app_recommend", "pages": 2, "limit": 30, "prepare_export": True}}, timeout=90)
        txt = r["result"]["content"][0]["text"]
        try:
            data = json.loads(txt)
        except Exception:
            print("app_rank raw:", txt[:500])
            data = {}
        books = data.get("books") or []
        out["app_rank"] = {"keys": sorted(data.keys()), "book_count": len(books), "stop": (data.get("page_summary") or {}).get("stop_reason"),
                           "top": [{"book_id": b.get("book_id"), "title": b.get("title"), "score": b.get("score")} for b in books[:6]],
                           "has_export_snapshot": bool(data.get("export_snapshot"))}
        print("app_rank summary:", json.dumps(out["app_rank"], ensure_ascii=False))
        if len(books) >= 3:
            ids = [str(b["book_id"]) for b in books[:3]]
            batch_ids = [ids[0], ids[1], ids[2], "9999999999999999999", ids[0]]
            r2 = c.request("tools/call", {"name": "batch_book_detail", "arguments": {"book_ids": batch_ids, "fields": ["book_id", "title", "score"], "include_comments": False}}, timeout=120)
            txt2 = r2["result"]["content"][0]["text"]
            try:
                bd = json.loads(txt2)
            except Exception:
                print("batch raw:", txt2[:800])
                bd = {}
            out["batch_probe"] = {"input": batch_ids, "isError": r2["result"].get("isError"), "keys": sorted(bd.keys()) if isinstance(bd, dict) else None,
                                  "summary": {k: v for k, v in bd.items() if k not in ("items", "results")} if isinstance(bd, dict) else None,
                                  "items": [{k: it.get(k) for k in ("book_id", "status", "input_indices", "error", "title", "score")} for it in (bd.get("items") or bd.get("results") or [])] if isinstance(bd, dict) else None}
            print("batch probe:", json.dumps(out["batch_probe"], ensure_ascii=False)[:1500])
    finally:
        try:
            proc.stdin.close()
        except Exception:
            pass
        try:
            proc.wait(timeout=12)
        except Exception:
            proc.kill()
        out["stderr_excerpt"] = (proc.stderr.read().decode("utf-8", "replace") if proc.stderr else "")[:1000]
    (HOST / "schema_probe.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
