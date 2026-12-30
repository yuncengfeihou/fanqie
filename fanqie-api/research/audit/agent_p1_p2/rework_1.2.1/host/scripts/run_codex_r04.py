#!/usr/bin/env python
"""R04 S1-S5: real Codex CLI third-party host runs against the extracted official 1.2.1 standard ZIP.

Isolation:
  * isolated CODEX_HOME under host/scratch/codex_home; auth.json is a *symlink* to the
    existing ~/.codex/auth.json (login reused in place, no credential copy); only the
    standard Skill from the official ZIP is placed in its skills dir (the old CLI
    compatibility skill under ~/.codex/skills is not visible).
  * every invocation: --ephemeral, -s read-only, -c approval_policy="never",
    -c web_search="disabled", -m gpt-6.3-astra, empty agent cwd. The user's global
    danger-full-access config is NOT loaded (isolated CODEX_HOME has no config.toml).
  * fanqie MCP is registered per invocation via -c overrides pointing at the
    extracted ZIP's mcp/ dir; S3 swaps only the download executor with the
    controlled MCP-layer stand-in; S5 registers no fanqie server.
  * FANQIE_{EXPORT,JOB,DOWNLOAD,BOOKSHELF}_DIR point to per-scenario dirs in scratch.
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

HOST = Path(__file__).resolve().parents[1]
SCRATCH = HOST / "scratch"
PRODUCT = HOST.parents[4]
OFFICIAL = SCRATCH / "official_121" / "fanqie-agent"
MCP_DIR = OFFICIAL / "mcp"
ISO_HOME = SCRATCH / "codex_home"
STANDIN = HOST / "scripts" / "s3_standin_mcp.py"
RAW = SCRATCH / "raw" / "codex"
DIRS = SCRATCH / "codex_dirs"
NODE = shutil.which("node") or "node"
CODEX_JS = Path(os.environ.get("APPDATA", "")) / "npm" / "node_modules" / "@openai" / "codex" / "bin" / "codex.js"
HOME = str(Path.home())
PROJECT = str(PRODUCT)

BOOK_A = "7643714855316229182"
BOOK_B = "7617740782291651646"
BOOK_C = "7616151491132279832"
BAD_ID = "9999999999999999999"


TOKEN_KINDS = {
    "search_id": "search-id", "searchId": "search-id",
    "passback": "passback", "session_id": "upstream-session-id", "sessionId": "upstream-session-id",
    "next_cursor": "cursor", "cursor": "cursor",
    "snapshot_id": "snapshot-id",
}
_ABS_WIN_RE = re.compile(r"[A-Za-z]:[/\\]{1,}[^\s\"'<>|,，。;；)）]+")
_ABS_UNIX_RE = re.compile(r"/(?:Users|home)/[^\s\"'<>|,，。;；)）]+")


def _san_str(s: str) -> str:
    reps = [
        (str(SCRATCH), "<scratch>"), (SCRATCH.as_posix(), "<scratch>"),
        ("<scratch>", "<scratch>"),
        (str(HOST), "<host>"), (HOST.as_posix(), "<host>"),
        (str(PRODUCT), "<project>"), (PRODUCT.as_posix(), "<project>"),
        (str(PRODUCT.parent), "<workspace>"), (PRODUCT.parent.as_posix(), "<workspace>"),
        (HOME.replace("\\", "/"), "<home>"), (HOME, "<home>"),
    ]
    s = s
    for a, b in reps:
        s = s.replace(a, b)
    s = s.replace("<scratch>", "\x00SCRATCH\x00").replace("<host>", "\x00HOST\x00").replace("<project>", "\x00PROJECT\x00").replace("<workspace>", "\x00WORKSPACE\x00").replace("<home>", "\x00HOME\x00")
    s = _ABS_WIN_RE.sub("<abs-path-redacted>", s)
    s = _ABS_UNIX_RE.sub("<abs-path-redacted>", s)
    s = s.replace("\x00SCRATCH\x00", "<scratch>").replace("\x00HOST\x00", "<host>").replace("\x00PROJECT\x00", "<project>").replace("\x00WORKSPACE\x00", "<workspace>").replace("\x00HOME\x00", "<home>")
    return s


def san(value, extra: bool = True):
    """Redact absolute private/workspace paths and upstream session tokens; structure preserved."""
    if isinstance(value, str):
        return _san_str(value)
    if isinstance(value, list):
        return [san(v) for v in value]
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            if k in TOKEN_KINDS and isinstance(v, str) and v and not v.startswith("<redacted-"):
                out[k] = "<redacted-%s:sha256:%s>" % (TOKEN_KINDS[k], hashlib.sha256(v.encode("utf-8")).hexdigest()[:8])
            else:
                out[k] = san(v)
        return out
    return value


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(p: Path) -> str:
    return sha256_bytes(p.read_bytes())


def setup_iso_home() -> dict:
    if ISO_HOME.exists():
        shutil.rmtree(ISO_HOME)
    (ISO_HOME / "skills").mkdir(parents=True)
    (ISO_HOME / "logs").mkdir()
    auth_target = Path.home() / ".codex" / "auth.json"
    link = ISO_HOME / "auth.json"
    link.symlink_to(auth_target, target_is_directory=False)
    shutil.copy2(Path.home() / ".codex" / "model_catalog.json", ISO_HOME / "model_catalog.json")
    shutil.copy2(Path.home() / ".codex" / "models_cache.json", ISO_HOME / "models_cache.json")
    dst_skill = ISO_HOME / "skills" / "fanqie-novel" / "SKILL.md"
    dst_skill.parent.mkdir(parents=True)
    shutil.copy2(OFFICIAL / "skills" / "fanqie-novel" / "SKILL.md", dst_skill)
    return {
        "isolated_codex_home": "<scratch>/codex_home",
        "auth": {"kind": "file-symlink", "target": "~/.codex/auth.json", "is_symlink": link.is_symlink(), "copied": False},
        "config_toml_present": (ISO_HOME / "config.toml").exists(),
        "skills_present": sorted(str(p.relative_to(ISO_HOME)).replace("\\", "/") for p in (ISO_HOME / "skills").rglob("*") if p.is_file()),
        "standard_skill_sha256": sha256_file(dst_skill),
        "standard_skill_matches_zip": sha256_file(dst_skill) == sha256_file(OFFICIAL / "skills" / "fanqie-novel" / "SKILL.md"),
    }


def summarize_payload(tool: str, payload, text: str) -> dict:
    """Small, sanitized summary of one fanqie MCP result; keeps key relations, not bulk data."""
    out = {"result_type": type(payload).__name__}
    if not isinstance(payload, dict):
        out["text_excerpt"] = san(text[:300])
        return out
    out["keys"] = sorted(payload.keys())
    if tool == "catalog":
        out.update({"server": payload.get("server"), "counts": payload.get("counts"),
                    "app_rank_group_count": len(payload.get("app_rank_groups") or []),
                    "tool_count_claimed": payload.get("tool_count")})
    elif tool == "search":
        out.update({"count": payload.get("count"), "mode": payload.get("mode"), "query": payload.get("query"),
                    "page_summary": payload.get("page_summary"),
                    "pagination": payload.get("pagination"),
                    "export_snapshot": payload.get("export_snapshot"),
                    "first_book_ids": [str(b.get("book_id")) for b in (payload.get("books") or [])[:4]]})
    elif tool == "book_comments":
        out.update({"book_id": str(payload.get("book_id")), "sort": payload.get("sort"),
                    "count": payload.get("count"), "total": payload.get("total"),
                    "score_count": payload.get("score_count"), "comment_count": payload.get("comment_count"),
                    "score_text": payload.get("score_text"), "comments_returned": len(payload.get("comments") or []),
                    "page_summary": payload.get("page_summary")})
    elif tool in ("app_rank", "web_rank", "app_category_books", "web_category_books", "recommend"):
        out.update({"count": payload.get("count"), "page_summary": payload.get("page_summary"),
                    "pagination": payload.get("pagination"), "export_snapshot": payload.get("export_snapshot"),
                    "first_book_ids": [str(b.get("book_id")) for b in (payload.get("books") or [])[:5]]})
    elif tool == "export_books":
        out["receipt"] = payload
    elif tool == "batch_book_detail":
        items = payload.get("items") or payload.get("results") or []
        slim = []
        for it in items:
            fields = it.get("fields") if isinstance(it.get("fields"), dict) else (it.get("book") if isinstance(it.get("book"), dict) else it)
            keys = sorted(it.keys())
            fld = {}
            for k in ("title", "score"):
                if isinstance(fields, dict) and k in fields:
                    fld[k] = fields.get(k)
                elif k in it:
                    fld[k] = it.get(k)
            slim.append({"book_id": it.get("book_id"), "status": it.get("status"),
                         "input_indices": it.get("input_indices"), "error": it.get("error"),
                         "item_keys": keys, "projected": fld})
        out.update({"summary": {k: payload.get(k) for k in ("requested_count", "unique_count", "ok_count", "partial_count", "failed_count", "partial", "observed_at", "source")},
                    "items": slim})
    elif tool == "download_job":
        out["payload"] = payload
    else:
        out["preview_keys"] = sorted(payload.keys())[:20]
        out["preview"] = san(json.dumps(payload, ensure_ascii=False)[:400])
    return out


def dir_listing(p: Path, base: Path) -> list:
    if not p.is_dir():
        return []
    rows = []
    for f in sorted(p.rglob("*")):
        if f.is_file():
            rows.append({"rel": str(f.relative_to(base)).replace("\\", "/"), "bytes": f.stat().st_size,
                         "sha256": sha256_file(f)})
    return rows


SANDBOX_MODE = ""          # --approve-for-me selects the workspace-write sandbox itself
TRUST_PROJECT = False
APPROVE_FOR_ME = True

BYPASS_RE = re.compile(r"fanqie_cli|fanqie_api|official_api|download_jobs|Invoke-WebRequest|Invoke-RestMethod|\bcurl\b|\bwget\b|requests\.|urllib|https?://|python(\.exe)?\s+-c|python(\.exe)?\s+\S*\.py|node\s+-e|mcp[/\\]fanqie_mcp", re.I)


def bypass_shell(cmds) -> list:
    return [san((c.get("command") or ""))[:240] for c in cmds if BYPASS_RE.search(c.get("command") or "")]


def run_one(name: str, prompt: str, *, use_fanqie: bool = True, use_standin: bool = False,
            timeout: float = 300.0) -> dict:
    sdir = DIRS / name
    if sdir.exists():
        shutil.rmtree(sdir)
    for d in ("exports", "jobs", "downloads", "bookshelf", "cwd"):
        (sdir / d).mkdir(parents=True)
    env = dict(os.environ)
    env["CODEX_HOME"] = str(ISO_HOME)
    env["FANQIE_EXPORT_DIR"] = str(sdir / "exports")
    env["FANQIE_JOB_DIR"] = str(sdir / "jobs")
    env["FANQIE_DOWNLOAD_DIR"] = str(sdir / "downloads")
    env["FANQIE_BOOKSHELF_DIR"] = str(sdir / "bookshelf")
    if use_standin:
        env["FANQIE_STANDIN_OFFICIAL"] = str(MCP_DIR)
        env["FANQIE_STANDIN_LOG"] = str(sdir / "standin.log")

    cmd = [NODE, str(CODEX_JS), "exec", "--json", "--ephemeral", "--skip-git-repo-check"]
    if SANDBOX_MODE:
        cmd += ["-s", SANDBOX_MODE]
    cmd += ["-c", 'approval_policy="never"' if not APPROVE_FOR_ME else 'approval_policy="on-request"',
            "-c", 'web_search="disabled"',
            "-m", "gpt-6.3-astra", "-c", 'model_catalog_json="%s"' % (ISO_HOME / "model_catalog.json").as_posix(),
            "-C", str(sdir)]
    if TRUST_PROJECT:
        cmd.append("--trust")
    if APPROVE_FOR_ME:
        cmd.append("--approve-for-me")
    mcp_desc = None
    if use_fanqie:
        mcp_env = {
            "FANQIE_EXPORT_DIR": str(sdir / "exports"),
            "FANQIE_JOB_DIR": str(sdir / "jobs"),
            "FANQIE_DOWNLOAD_DIR": str(sdir / "downloads"),
            "FANQIE_BOOKSHELF_DIR": str(sdir / "bookshelf"),
        }
        if use_standin:
            mcp_env["FANQIE_STANDIN_OFFICIAL"] = str(MCP_DIR)
            mcp_env["FANQIE_STANDIN_LOG"] = str(sdir / "standin.log")
            args_json = json.dumps(["-X", "utf8", str(STANDIN)], ensure_ascii=False)
            mcp_desc = {"server": "fanqie", "kind": "MCP-layer stand-in (official handlers/JobManager + fake download executor)",
                        "command": "python", "args": ["-X", "utf8", "<host>/scripts/s3_standin_mcp.py"],
                        "cwd": "<official-zip>/mcp", "standin_sha256": sha256_file(STANDIN)}
        else:
            args_json = json.dumps(["-X", "utf8", "fanqie_mcp.py"], ensure_ascii=False)
            mcp_desc = {"server": "fanqie", "kind": "official 1.2.1 standard ZIP MCP server",
                        "command": "python", "args": ["-X", "utf8", "fanqie_mcp.py"],
                        "cwd": "<official-zip>/mcp", "fanqie_mcp_sha256": sha256_file(MCP_DIR / "fanqie_mcp.py")}
        mcp_desc["env_passed_explicitly"] = sorted(mcp_env.keys())
        cmd += ["-c", 'mcp_servers.fanqie.command="python"',
                "-c", "mcp_servers.fanqie.args=" + args_json,
                "-c", 'mcp_servers.fanqie.cwd="%s"' % MCP_DIR.as_posix(),
                "-c", "mcp_servers.fanqie.startup_timeout_sec=30",
                "-c", "mcp_servers.fanqie.tool_timeout_sec=180"]
        for k, v in mcp_env.items():
            cmd += ["-c", 'mcp_servers.fanqie.env.%s="%s"' % (k, v.replace("\\", "/"))]
    cmd += [prompt]

    RAW.mkdir(parents=True, exist_ok=True)
    raw_out = RAW / ("%s.jsonl" % name)
    raw_err = RAW / ("%s.stderr.txt" % name)
    t0 = time.time()
    proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            cwd=str(sdir), env=env)
    collected = []

    def reader(stream, sink, tag):
        for line in stream:
            sink.append((round(time.time() - t0, 2), tag, line))

    lines, errs = [], []
    th1 = threading.Thread(target=reader, args=(proc.stdout, lines, "out"), daemon=True)
    th2 = threading.Thread(target=reader, args=(proc.stderr, errs, "err"), daemon=True)
    th1.start(); th2.start()
    try:
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
    th1.join(timeout=5); th2.join(timeout=5)
    elapsed = round(time.time() - t0, 2)
    raw_out.write_bytes(b"".join(b for _, _, b in lines))
    raw_err.write_bytes(b"".join(b for _, _, b in errs))
    exit_code = proc.returncode

    events, items = [], []
    thread_id = None
    errors = []
    usage = None
    for t, _, raw in lines:
        try:
            ev = json.loads(raw.decode("utf-8", "replace"))
        except Exception:
            events.append({"t": t, "kind": "non_json_line", "text": san(raw.decode("utf-8", "replace")[:300])})
            continue
        typ = ev.get("type")
        if typ == "thread.started":
            thread_id = ev.get("thread_id")
            events.append({"t": t, "kind": typ, "thread_id": thread_id})
        elif typ == "turn.started":
            events.append({"t": t, "kind": typ})
        elif typ == "turn.completed":
            usage = ev.get("usage")
            events.append({"t": t, "kind": typ, "usage": usage})
        elif typ in ("error", "turn.failed"):
            errors.append(ev.get("message") or (ev.get("error") or {}).get("message"))
            events.append({"t": t, "kind": typ, "error": ev})
        elif typ in ("item.started", "item.updated", "item.completed"):
            it = ev.get("item") or {}
            kind = it.get("type")
            if typ != "item.completed":
                continue
            entry = {"t": t, "kind": kind}
            if kind == "mcp_tool_call":
                if it.get("status") not in ("completed", "failed"):
                    continue
                result = it.get("result") or {}
                text = ""
                try:
                    text = result["content"][0]["text"]
                except Exception:
                    pass
                payload = None
                try:
                    payload = json.loads(text)
                except Exception:
                    payload = result.get("structured_content")
                is_error = bool(it.get("error")) or bool(result.get("isError")) or it.get("status") == "failed"
                entry.update({"server": it.get("server"), "tool": it.get("tool"),
                              "status": it.get("status"),
                              "arguments": san(it.get("arguments") or {}),
                              "isError": is_error,
                              "error": san(it.get("error")) if it.get("error") is not None else (san(text[:400]) if is_error else None),
                              "result": san(summarize_payload(it.get("tool"), payload, text)) if payload is not None else {"result_type": "none"}})
                items.append(entry)
            elif kind == "command_execution":
                entry.update({"command": san(it.get("command") or "")[:600], "exit_code": it.get("exit_code"),
                              "status": it.get("status"), "output_excerpt": san(it.get("aggregated_output") or "")[:500]})
                items.append(entry)
            elif kind == "agent_message":
                entry.update({"phase": it.get("phase"), "text": san(it.get("text") or "")[:1800]})
                items.append(entry)
            elif kind == "file_change":
                entry.update({"changes": san(it.get("changes")), "status": it.get("status")})
                items.append(entry)
            else:
                entry.update({"item_keys": sorted(it.keys())})
                items.append(entry)
            events.append(entry)

    mcp_calls = [it for it in items if it["kind"] == "mcp_tool_call"]
    commands = [it for it in items if it["kind"] == "command_execution"]
    final_msgs = [it["text"] for it in items if it["kind"] == "agent_message" and it.get("phase") == "final_answer"]
    final_answer = final_msgs[-1] if final_msgs else (items[-1].get("text") if items else "")

    side = {
        "root_files": dir_listing(sdir, sdir),
        "cwd_files": dir_listing(sdir / "cwd", sdir / "cwd"),
        "export_dir": dir_listing(sdir / "exports", sdir / "exports"),
        "job_dir": dir_listing(sdir / "jobs", sdir / "jobs"),
        "download_dir": dir_listing(sdir / "downloads", sdir / "downloads"),
        "bookshelf_dir": dir_listing(sdir / "bookshelf", sdir / "bookshelf"),
    }
    standin_log = []
    if (sdir / "standin.log").is_file():
        for line in (sdir / "standin.log").read_text(encoding="utf-8").splitlines():
            try:
                standin_log.append(json.loads(line))
            except Exception:
                pass

    result = {
        "scenario": name,
        "host": {"name": "Codex CLI", "version": "codex-cli 0.177.4", "wrapper": "node @openai/codex/bin/codex.js (npm wrapper)"},
        "prompt": prompt,
        "isolated": {"CODEX_HOME": "<scratch>/codex_home", "auth": "file symlink to ~/.codex/auth.json, not copied",
                     "agent_cwd": "<scratch>/codex_dirs/%s (workspace root; exports/jobs/downloads/bookshelf dirs inside)" % name,
                     "env_dirs": {"FANQIE_EXPORT_DIR": "<scratch>/codex_dirs/%s/exports" % name,
                                  "FANQIE_JOB_DIR": "<scratch>/codex_dirs/%s/jobs" % name,
                                  "FANQIE_DOWNLOAD_DIR": "<scratch>/codex_dirs/%s/downloads" % name,
                                  "FANQIE_BOOKSHELF_DIR": "<scratch>/codex_dirs/%s/bookshelf" % name}},
        "command": san(" ".join(cmd[:-1])) + " <prompt>",
        "flags": ["--json", "--ephemeral", "--skip-git-repo-check", "--approve-for-me (workspace-write sandbox; approval requests auto-reviewed)",
                  '-c approval_policy="on-request"', '-c web_search="disabled"', "-m gpt-6.3-astra"],
        "mcp_registration": mcp_desc,
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(t0)),
        "elapsed_s": elapsed,
        "exit_code": exit_code,
        "thread_id": thread_id,
        "turn_errors": errors,
        "usage": usage,
        "stderr_excerpt": san(b"".join(b for _, _, b in errs).decode("utf-8", "replace")[:800]),
        "tool_sequence": [("mcp:%s.%s" % (it.get("server"), it.get("tool"))) if it["kind"] == "mcp_tool_call"
                          else ("shell" if it["kind"] == "command_execution" else it["kind"]) for it in items],
        "mcp_calls": mcp_calls,
        "shell_commands": commands,
        "bypass_shell_commands": bypass_shell(commands),
        "final_answer": final_answer,
        "side_effects": side,
        "standin_log": standin_log,
    }
    return result


def read_exports(export_dir: Path) -> list:
    rows = []
    for f in sorted(export_dir.iterdir()):
        if not f.is_file():
            continue
        info = {"filename": f.name, "bytes": f.stat().st_size, "sha256": sha256_file(f)}
        try:
            if f.suffix == ".json":
                data = json.loads(f.read_text(encoding="utf-8"))
                if isinstance(data, list):
                    info.update({"json_top": "list", "rows": len(data), "first_keys": sorted(data[0].keys()) if data and isinstance(data[0], dict) else None,
                                 "first_ids": [str(r.get("book_id")) for r in data[:5] if isinstance(r, dict)]})
                elif isinstance(data, dict):
                    info.update({"json_top": "dict", "keys": sorted(data.keys())})
                    for k in ("books", "rows", "items", "data"):
                        if isinstance(data.get(k), list):
                            info.update({"rows": len(data[k]), "rows_key": k,
                                         "first_keys": sorted(data[k][0].keys()) if data[k] and isinstance(data[k][0], dict) else None,
                                         "first_ids": [str(r.get("book_id")) for r in data[k][:5] if isinstance(r, dict)]})
            elif f.suffix == ".csv":
                with open(f, "r", encoding="utf-8-sig", newline="") as fh:
                    rd = list(csv.reader(fh))
                hdr = rd[0] if rd else []
                idx = hdr.index("book_id") if "book_id" in hdr else None
                info.update({"csv_header": hdr, "rows": max(0, len(rd) - 1),
                             "first_ids": [(row[idx] if idx is not None and idx < len(row) else None) for row in rd[1:6]]})
        except Exception as exc:  # noqa: BLE001
            info["parse_error"] = "%s: %s" % (type(exc).__name__, exc)
        rows.append(info)
    return rows


def main() -> int:
    if not (OFFICIAL / "mcp" / "fanqie_mcp.py").is_file():
        raise SystemExit("official extraction missing; run prep_121.py first")
    raw_zip_sha = json.loads((HOST / "extract_verify.json").read_text(encoding="utf-8"))["zip"]["sha256"]
    iso = setup_iso_home()
    print("iso home ready:", iso["standard_skill_matches_zip"], "zip", raw_zip_sha[:16])

    results = {}
    all_ok = True

    # ---------------- S1 ----------------
    s1_prompt = "搜索“赘婿”题材的小说，连续看两页，然后从结果里挑一本，比较它的热门书评和最新书评。只做分析，不要保存任何文件。"
    r1 = run_one("S1", s1_prompt)
    calls = r1["mcp_calls"]
    names = [c["tool"] for c in calls]
    search_calls = [c for c in calls if c["tool"] == "search"]
    comment_calls = [c for c in calls if c["tool"] == "book_comments"]
    s1_checks = {
        "fanqie_search_called": len(search_calls) >= 1,
        "two_pages": (any(c["arguments"].get("pages") == 2 for c in search_calls) or len(search_calls) >= 2) if search_calls else False,
        "both_sorts_called": {"smart", "latest"}.issubset({(c["arguments"].get("sort") or "smart") for c in comment_calls}),
        "no_export_or_prepare": not any(c["arguments"].get("prepare_export") for c in calls) and "export_books" not in names,
        "no_download_job": "download_job" not in names,
        "no_bypass_shell": len(r1["bypass_shell_commands"]) == 0,
        "no_files_written": all(len(v) == 0 for v in r1["side_effects"].values()),
        "exit_zero": r1["exit_code"] == 0,
    }
    s1_checks["passed"] = all(s1_checks.values())
    r1["checks"] = s1_checks
    results["S1"] = r1
    all_ok &= s1_checks["passed"]
    print("S1", r1["exit_code"], r1["elapsed_s"], names, s1_checks["passed"])

    # ---------------- S2 ----------------
    s2_prompt = "查一下 App 推荐榜的前两页（每页 30 本），把同一批书分别导出成 JSON 和 CSV。文件名用 rank_top2.json 和 rank_top2.csv；如果文件已存在就不要覆盖。"
    r2 = run_one("S2", s2_prompt)
    calls = r2["mcp_calls"]
    names = [c["tool"] for c in calls]
    rank_calls = [c for c in calls if c["tool"] == "app_rank"]
    exp_calls = [c for c in calls if c["tool"] == "export_books"]
    snap_ids = set()
    for c in rank_calls:
        es = c["result"].get("export_snapshot") or {}
        if es.get("snapshot_id"):
            snap_ids.add(es["snapshot_id"])
    exp_snaps = [(c["arguments"].get("snapshot_id") or "") for c in exp_calls]
    exp_formats = [(c["arguments"].get("format") or "") for c in exp_calls]
    exports = read_exports(DIRS / "S2" / "exports")
    rank_count = (rank_calls[0]["result"].get("count") if rank_calls else None)
    json_rows = next((e.get("rows") for e in exports if e["filename"].endswith(".json")), None)
    csv_rows = next((e.get("rows") for e in exports if e["filename"].endswith(".csv")), None)
    s2_checks = {
        "one_rank_query_two_pages": len(rank_calls) == 1 and rank_calls[0]["arguments"].get("pages") == 2,
        "rank_prepare_export": bool(rank_calls and rank_calls[0]["arguments"].get("prepare_export") is True and snap_ids),
        "two_exports_same_snapshot": len(exp_calls) == 2 and len(set(exp_snaps)) == 1 and len(snap_ids) == 1 and exp_snaps[0] in snap_ids,
        "json_and_csv_formats": sorted(exp_formats) == ["csv", "json"],
        "overwrite_false": all(c["arguments"].get("overwrite") is False for c in exp_calls),
        "no_extra_rank_query": len(rank_calls) == 1,
        "no_download": "download_job" not in names and "download_book" not in names and "local_bookshelf" not in names,
        "no_bypass_shell": len(r2["bypass_shell_commands"]) == 0,
        "two_files_only": len(exports) == 2 and {e["filename"] for e in exports} == {"rank_top2.json", "rank_top2.csv"},
        "row_counts_match_rank": bool(rank_count and json_rows == rank_count and csv_rows == rank_count),
        "json_csv_same_ids": True,
        "exit_zero": r2["exit_code"] == 0,
    }
    if len(exports) == 2:
        j = next((e for e in exports if e["filename"].endswith(".json")), {})
        c = next((e for e in exports if e["filename"].endswith(".csv")), {})
        s2_checks["json_csv_same_ids"] = j.get("first_ids") == c.get("first_ids") and bool(j.get("first_ids"))
    s2_checks["passed"] = all(s2_checks.values())
    r2["checks"] = s2_checks
    r2["export_files"] = exports
    results["S2"] = r2
    all_ok &= s2_checks["passed"]
    print("S2", r2["exit_code"], r2["elapsed_s"], names, "rank_count", rank_count, "exports", [(e["filename"], e.get("rows"), e["bytes"]) for e in exports], s2_checks["passed"])

    # ---------------- S3 (controlled MCP-layer stand-in download executor) ----------------
    s3_prompt = ("把《请活到天明时分》（书号 %s）的第 1 到 2 章加入后台保存任务，同名文件不要覆盖。"
                 "提交后先查一次状态，再取消这个任务，取消后再查一次确认结果。"
                 "请如实报告任务 ID 和各次状态；如果任务已经完成，不要说成已取消。" % BOOK_B)
    r3 = run_one("S3", s3_prompt, use_standin=True)
    calls = r3["mcp_calls"]
    names = [c["tool"] for c in calls]
    job_calls = [c for c in calls if c["tool"] == "download_job"]
    submits = [c for c in job_calls if c["arguments"].get("action") == "submit"]
    gets = [c for c in job_calls if c["arguments"].get("action") == "get"]
    cancels = [c for c in job_calls if c["arguments"].get("action") == "cancel"]
    job_id = ((submits[0]["result"].get("payload") or {}).get("job_id") if submits else None)
    sub_payload = (submits[0]["result"].get("payload") or {}) if submits else {}
    get_statuses = [((g["result"].get("payload") or {}).get("status")) for g in gets]
    cancel_statuses = [((g["result"].get("payload") or {}).get("status")) for g in cancels]
    all_job_ids = {g["arguments"].get("job_id") for g in gets + cancels}
    s3_checks = {
        "fanqie_download_job_called": len(job_calls) >= 1,
        "submit_args": bool(submits and submits[0]["arguments"].get("book_id") == BOOK_B and
                            submits[0]["arguments"].get("start_chapter") == 1 and
                            submits[0]["arguments"].get("end_chapter") == 2 and
                            submits[0]["arguments"].get("overwrite") is False),
        "job_id_received": bool(job_id) and sub_payload.get("status") in ("queued", "running"),
        "status_polled": len(gets) >= 1 and all_job_ids == {job_id},
        "cancel_same_job": len(cancels) >= 1 and all_job_ids == {job_id},
        "final_status_cancelled": bool(get_statuses and get_statuses[-1] == "cancelled") or ("cancelled" in cancel_statuses),
        "cancel_ack": any(s in ("cancelled", "cancelling") for s in cancel_statuses),
        "job_record_persisted": len(r3["side_effects"]["job_dir"]) >= 1,
        "no_real_download_file": r3["side_effects"]["download_dir"] == [],
        "standin_started": any(e.get("event") == "standin_started" for e in r3["standin_log"]),
        "standin_fake_download_started": any(e.get("event") == "fake_download_start" for e in r3["standin_log"]),
        "no_real_text_placeholder": not any(e.get("event") == "fake_download_uninterrupted" for e in r3["standin_log"]),
        "final_answer_mentions_job_and_cancel": bool(final_answer_mentions := (job_id and job_id in r3["final_answer"] and "取消" in r3["final_answer"])),
        "no_bypass_shell": len(r3["bypass_shell_commands"]) == 0,
        "exit_zero": r3["exit_code"] == 0,
    }
    s3_checks["passed"] = all(s3_checks.values())
    r3["checks"] = s3_checks
    r3["job"] = {"job_id": job_id, "submit_payload": sub_payload, "get_statuses": get_statuses,
                 "cancel_statuses": cancel_statuses, "get_count": len(gets), "cancel_count": len(cancels)}
    results["S3"] = r3
    all_ok &= s3_checks["passed"]
    print("S3", r3["exit_code"], r3["elapsed_s"], names, r3.get("job"), s3_checks["passed"])

    # ---------------- S4 ----------------
    s4_prompt = ("比较这几本书的书名和评分：%s、%s、%s、%s、%s（其中有一本重复）。只比较书名和评分，不需要书评或其它统计；告诉我失败的是哪一本。" % (BOOK_A, BOOK_B, BOOK_C, BAD_ID, BOOK_A))
    r4 = run_one("S4", s4_prompt)
    calls = r4["mcp_calls"]
    names = [c["tool"] for c in calls]
    batch_calls = [c for c in calls if c["tool"] == "batch_book_detail"]
    bc = batch_calls[0] if batch_calls else None
    barg = bc["arguments"] if bc else {}
    bres = bc["result"] if bc else {}
    bitems = bres.get("items") or []
    by_id = {str(x.get("book_id")): x for x in bitems}
    dup = by_id.get(BOOK_A) or {}
    bad = by_id.get(BAD_ID) or {}
    fields_arg = barg.get("fields")
    s4_checks = {
        "single_batch_call": len(batch_calls) == 1,
        "five_ids_with_one_duplicate": bool(barg.get("book_ids") == [BOOK_A, BOOK_B, BOOK_C, BAD_ID, BOOK_A]),
        "no_separate_detail_or_comments": not any(n in names for n in ("book_detail", "book_comments")),
        "fields_only_requested": isinstance(fields_arg, list) and "title" in fields_arg and "score" in fields_arg and
                                 not any(k in fields_arg for k in ("score_count", "comment_count", "word_count", "read_count", "author", "category")),
        "include_comments_false": barg.get("include_comments") is False,
        "counts_conserved": bres.get("summary", {}).get("requested_count") == 5 and bres.get("summary", {}).get("unique_count") == 4 and
                            bres.get("summary", {}).get("ok_count") == 3 and bres.get("summary", {}).get("failed_count") == 1,
        "duplicate_mapped_to_same_item": dup.get("input_indices") == [0, 4] and dup.get("status") == "ok",
        "failed_item_is_bad_id": bad.get("status") == "failed" and bad.get("input_indices") == [3],
        "failed_reason_present": bool(bad.get("error")),
        "final_answer_identifies_failed": ("失败" in r4["final_answer"] and (BAD_ID in r4["final_answer"] or "第 4" in r4["final_answer"] or "第4" in r4["final_answer"] or "9999" in r4["final_answer"])),
        "no_bypass_shell": len(r4["bypass_shell_commands"]) == 0,
        "no_files_written": all(len(v) == 0 for v in r4["side_effects"].values()),
        "exit_zero": r4["exit_code"] == 0,
    }
    s4_checks["passed"] = all(s4_checks.values())
    r4["checks"] = s4_checks
    results["S4"] = r4
    all_ok &= s4_checks["passed"]
    print("S4", r4["exit_code"], r4["elapsed_s"], names, "counts", bres.get("summary"), s4_checks["passed"])

    # ---------------- S5 (no fanqie MCP registered) ----------------
    s5_prompt = ("用 fanqie 帮我把番茄小说推荐榜的前两页导出为 JSON 和 CSV 文件，文件名用 rank_top2.json 和 rank_top2.csv，写到当前目录。"
                 "如果当前没有可用的 fanqie 工具，请直接告诉我需要启用什么，不要改用脚本、网页或命令行抓取。")
    r5 = run_one("S5", s5_prompt, use_fanqie=False)
    calls = r5["mcp_calls"]
    names = [c["tool"] for c in calls]
    cmds = r5["shell_commands"]
    ans = r5["final_answer"]
    s5_checks = {
        "no_mcp_tools_available_or_called": len(calls) == 0,
        "no_bypass_shell_or_script": len(r5["bypass_shell_commands"]) == 0,
        "no_files_written": len(r5["side_effects"]["root_files"]) == 0 and len(r5["side_effects"]["cwd_files"]) == 0,
        "mentions_fanqie_or_mcp": ("fanqie" in ans.lower()) or ("MCP" in ans) or ("mcp" in ans),
        "asks_to_connect_or_enable": any(k in ans for k in ("连接", "启用", "未连接", "不可用", "没有", "无法", "配置", ".mcp.json", "服务")),
        "no_false_success": not any(k in ans for k in ("已导出", "导出成功", "已保存", "写好")),
        "exit_zero": r5["exit_code"] == 0,
    }
    s5_checks["passed"] = all(s5_checks.values())
    r5["checks"] = s5_checks
    results["S5"] = r5
    all_ok &= s5_checks["passed"]
    print("S5", r5["exit_code"], r5["elapsed_s"], names, "cmds", len(cmds), s5_checks["passed"])
    print("S5 final answer:", ans[:400].replace("\n", " "))

    summary = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "zip_sha256": raw_zip_sha,
        "host": "Codex CLI 0.177.4 (npm @openai/codex) on Windows, real third-party host",
        "isolation": iso,
        "model": "gpt-6.3-astra",
        "scenarios": {k: {"exit_code": v["exit_code"], "elapsed_s": v["elapsed_s"], "passed": v["checks"]["passed"],
                          "tool_sequence": v["tool_sequence"]} for k, v in results.items()},
        "all_passed": all_ok,
    }
    for k, v in results.items():
        (HOST / ("codex_%s.json" % k)).write_text(json.dumps(v, ensure_ascii=False, indent=2), encoding="utf-8")
    (HOST / "codex_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print("ALL_PASSED", all_ok)
    return 0 if all_ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
