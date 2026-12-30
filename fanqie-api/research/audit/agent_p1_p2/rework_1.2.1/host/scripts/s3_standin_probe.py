#!/usr/bin/env python
"""Direct stdio protocol self-test for the S3 stand-in (supporting evidence only).

Not a substitute for the real-host S3 run: it proves the MCP-layer stand-in
(real handlers + real JobManager, fake download executor) reaches
submit -> running -> cancel -> cancelled -> idempotent cancel deterministically.
"""
from __future__ import annotations

import hashlib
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
STANDIN = HOST / "scripts" / "s3_standin_mcp.py"
OFFICIAL = SCRATCH / "official_121" / "fanqie-agent" / "mcp"
BASE = SCRATCH / "s3_probe"
OUT = HOST / "s3_standin_probe.json"


class Client:
    def __init__(self, proc):
        self.proc = proc
        self.q: "queue.Queue[str]" = queue.Queue()
        self.t = threading.Thread(target=self._reader, daemon=True)
        self.t.start()
        self.next_id = 0

    def _reader(self):
        try:
            for line in self.proc.stdout:
                self.q.put(line)
        finally:
            self.q.put(None)

    def request(self, method, params=None, timeout=30.0):
        self.next_id += 1
        rid = self.next_id
        msg = {"jsonrpc": "2.0", "id": rid, "method": method}
        if params is not None:
            msg["params"] = params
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
            if resp.get("id") == rid:
                return resp
        raise TimeoutError("no response for %s" % method)

    def call(self, name, arguments, timeout=40.0):
        resp = self.request("tools/call", {"name": name, "arguments": arguments}, timeout=timeout)
        result = resp.get("result", {})
        text = ""
        try:
            text = result["content"][0]["text"]
        except Exception:
            pass
        payload = None
        try:
            payload = json.loads(text)
        except Exception:
            pass
        return {"isError": result.get("isError"), "payload": payload, "text_excerpt": text[:500]}


def main() -> int:
    import shutil

    if BASE.exists():
        shutil.rmtree(BASE)
    for d in ("jobs", "downloads", "bookshelf"):
        (BASE / d).mkdir(parents=True)
    env = dict(os.environ)
    env.update({
        "FANQIE_STANDIN_OFFICIAL": str(OFFICIAL),
        "FANQIE_STANDIN_LOG": str(BASE / "standin.log"),
        "FANQIE_JOB_DIR": str(BASE / "jobs"),
        "FANQIE_DOWNLOAD_DIR": str(BASE / "downloads"),
        "FANQIE_BOOKSHELF_DIR": str(BASE / "bookshelf"),
    })
    proc = subprocess.Popen([sys.executable, "-X", "utf8", str(STANDIN)], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd=str(BASE))
    c = Client(proc)
    out = {"script": "scripts/s3_standin_probe.py", "standin_sha256": hashlib.sha256(STANDIN.read_bytes()).hexdigest(),
           "official_fanqie_mcp_sha256": hashlib.sha256((OFFICIAL / "fanqie_mcp.py").read_bytes()).hexdigest(),
           "official_download_jobs_sha256": hashlib.sha256((OFFICIAL / "download_jobs.py").read_bytes()).hexdigest(),
           "steps": []}
    try:
        r = c.request("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "r04-standin-probe", "version": "1"}})
        out["server_info"] = r.get("result", {}).get("serverInfo")
        tools = c.request("tools/list", {})
        names = [t["name"] for t in tools.get("result", {}).get("tools", [])]
        out["tool_count"] = len(names)
        out["tools"] = names
        out["steps"].append({"step": "tools/list", "count": len(names), "has_download_job": "download_job" in names})

        t0 = time.time()
        sub = c.call("download_job", {"action": "submit", "book_id": "7143038691944959011", "start_chapter": 1,
                                      "end_chapter": 2, "overwrite": False})
        out["steps"].append({"step": "submit", "t": round(time.time() - t0, 2), "isError": sub["isError"], "payload": sub["payload"]})
        job_id = (sub["payload"] or {}).get("job_id")
        out["job_id"] = job_id
        time.sleep(0.8)
        g1 = c.call("download_job", {"action": "get", "job_id": job_id})
        out["steps"].append({"step": "get#1", "t": round(time.time() - t0, 2), "payload": g1["payload"]})
        time.sleep(1.0)
        g2 = c.call("download_job", {"action": "get", "job_id": job_id})
        out["steps"].append({"step": "get#2", "t": round(time.time() - t0, 2), "status": (g2["payload"] or {}).get("status"),
                             "progress": (g2["payload"] or {}).get("progress")})
        can = c.call("download_job", {"action": "cancel", "job_id": job_id})
        out["steps"].append({"step": "cancel#1", "t": round(time.time() - t0, 2), "payload": can["payload"]})
        # wait for terminal state
        final = None
        for i in range(30):
            time.sleep(0.4)
            gg = c.call("download_job", {"action": "get", "job_id": job_id})
            p = gg["payload"] or {}
            if p.get("status") in ("cancelled", "failed", "succeeded", "partial", "interrupted"):
                final = p
                out["steps"].append({"step": "poll-terminal", "t": round(time.time() - t0, 2), "status": p.get("status")})
                break
        out["final_get"] = final
        can2 = c.call("download_job", {"action": "cancel", "job_id": job_id})
        out["steps"].append({"step": "cancel#2 (idempotent)", "t": round(time.time() - t0, 2), "payload": can2["payload"]})
        time.sleep(0.5)
        g3 = c.call("download_job", {"action": "get", "job_id": job_id})
        out["steps"].append({"step": "get-after-repeat-cancel", "status": (g3["payload"] or {}).get("status"),
                             "finished_at": (g3["payload"] or {}).get("finished_at"), "progress": (g3["payload"] or {}).get("progress")})
        lst = c.call("download_job", {"action": "list", "limit": 10})
        out["list_count"] = (lst["payload"] or {}).get("count")
        out["job_files"] = [p.name for p in (BASE / "jobs").iterdir()]
        out["download_files"] = [p.name for p in (BASE / "downloads").iterdir()]
    except Exception as exc:  # noqa: BLE001
        out["error"] = "%s: %s" % (type(exc).__name__, exc)
    finally:
        try:
            proc.stdin.close()
        except Exception:
            pass
        try:
            proc.wait(timeout=12)
        except Exception:
            proc.kill()
        err = proc.stderr.read().decode("utf-8", "replace") if proc.stderr else ""
        out["exit_code"] = proc.returncode
        out["stderr_excerpt"] = err[:1000]
        out["checks"] = {
            "tools_15": out.get("tool_count") == 15,
            "submit_ok": bool(out.get("job_id")),
            "running_observed": any(s.get("status") == "running" for s in out["steps"] if "status" in s),
            "final_cancelled": (out.get("final_get") or {}).get("status") == "cancelled",
            "no_download_file": out.get("download_files") == [],
            "job_record_present": bool(out.get("job_files")),
        }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"server_info": out.get("server_info"), "tool_count": out.get("tool_count"), "job_id": out.get("job_id"),
                      "statuses": [(s["step"], s.get("status") or ((s.get("payload") or {}).get("status") if isinstance(s.get("payload"), dict) else None)) for s in out["steps"]],
                      "checks": out["checks"], "exit_code": out.get("exit_code"), "error": out.get("error")}, ensure_ascii=False, indent=2))
    return 0 if all(out["checks"].values()) else 2


if __name__ == "__main__":
    raise SystemExit(main())
