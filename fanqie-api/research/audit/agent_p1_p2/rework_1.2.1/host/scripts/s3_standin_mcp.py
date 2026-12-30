#!/usr/bin/env python
"""S3 controlled MCP-layer stand-in for the official 1.2.1 fanqie MCP server.

Layer: MCP server / tool-handler layer of the *real third-party host* (Codex).
The stdio JSON-RPC loop, tool list, argument validation and the whole
JobManager state machine/persistence come unchanged from the official 1.2.1
standard ZIP (mcp/fanqie_mcp.py + mcp/download_jobs.py).  Only the download
executor (FanqieClient.download_book, the only place that would touch the
network and write novel text) is replaced by a deterministic slow fake so the
S3 "submit -> get status -> cancel -> get again" flow can be exercised without
any real download, real request or real novel text.

Env:
  FANQIE_STANDIN_OFFICIAL  directory containing the extracted official mcp/*.py
  FANQIE_STANDIN_LOG       optional JSONL lifecycle log written by the fake
  FANQIE_JOB_DIR / FANQIE_DOWNLOAD_DIR  isolated dirs (passed through)
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time
from pathlib import Path

OFFICIAL = Path(os.environ["FANQIE_STANDIN_OFFICIAL"]).resolve()
if not (OFFICIAL / "fanqie_mcp.py").is_file():
    raise SystemExit("FANQIE_STANDIN_OFFICIAL missing official fanqie_mcp.py")
sys.path.insert(0, str(OFFICIAL))

import fanqie_mcp as m  # noqa: E402  official 1.2.1 handlers + serve_forever
import download_jobs  # noqa: E402  official 1.2.1 JobManager

_LOG = os.environ.get("FANQIE_STANDIN_LOG")
_LOG_LOCK = threading.Lock()


def _log(event: dict) -> None:
    if not _LOG:
        return
    event = dict(event)
    event["ts"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    with _LOG_LOCK:
        with open(_LOG, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(event, ensure_ascii=False) + "\n")


_REAL_CLIENT = m.F.FanqieClient


class SlowStandInClient(_REAL_CLIENT):
    """FanqieClient subclass: all read-only client behaviour stays official;
    only download_book (the one network + text-writing call) is replaced by a
    deterministic slow stand-in.  Used by the real JobManager worker thread."""

    # deterministic, no network; long enough for the model to poll then cancel
    TOTAL_TICKS = 300
    TICK_SECONDS = 0.5

    def download_book(self, book_id, output_dir, start=None, end=None, indent=True,
                      overwrite=False, on_progress=None, should_cancel=None,
                      commit_lock=None):
        _log({"event": "fake_download_start", "book_id": book_id,
              "start": start, "end": end, "overwrite": bool(overwrite)})
        total = 2
        if start is not None and end is not None:
            total = end - start + 1
        if on_progress:
            on_progress(0, total)
        for tick in range(1, self.TOTAL_TICKS + 1):
            if should_cancel:
                should_cancel()
            time.sleep(self.TICK_SECONDS)
            # report slow deterministic progress: one processed chapter near start/end only
            step = int(tick * total / self.TOTAL_TICKS)
            if tick in (60, 150, 240) and on_progress:
                on_progress(min(step, total - 0), total)
        # Only reached when nothing cancelled during the whole window.
        _log({"event": "fake_download_uninterrupted", "book_id": book_id})
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        p = out / ("S3_STANDIN_PLACEHOLDER_%s.txt" % book_id)
        p.write_text("S3 stand-in placeholder document (not novel text)\n", encoding="utf-8")
        return {"path": str(p), "chapters": total, "missing": []}


# Replace only the download executor; everything else stays official.
m.F.FanqieClient = SlowStandInClient

if __name__ == "__main__":
    _log({"event": "standin_started", "official_dir_sha": __import__("hashlib").sha256(
        (OFFICIAL / "fanqie_mcp.py").read_bytes()).hexdigest()[:16]})
    try:
        m.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if m._JOB_MANAGER is not None:
            m._JOB_MANAGER.close()
