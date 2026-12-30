#!/usr/bin/env python
"""R04 isolated DSH 0.4.0-alpha.1 headless new-session runs against the final 1.2.1 ZIP.

Uses a fresh isolated DSH_HOME under host/scratch/dsh_home_final (copied headless
profile + overlay), credentials file referenced in place (never copied/read into
evidence), standard Skill from the extracted official ZIP (skills/), and the
official ZIP's mcp/ dir as the fanqie stdio server cwd. Nothing under ~/.dsh is
modified; the shared GUI is not touched/restarted.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

HOST = Path(__file__).resolve().parents[1]
SCRATCH = HOST / "scratch"
OFFICIAL = SCRATCH / "official_121" / "fanqie-agent"
MCP_DIR = OFFICIAL / "mcp"
SKILLS_DIR = OFFICIAL / "skills"
DSH_HOME = SCRATCH / "dsh_home_final"
DSH_DIRS = SCRATCH / "dsh_dirs"
DSH_CWD = SCRATCH / "dsh_cwd_final"
RAW = SCRATCH / "raw" / "dsh"
INSTALL_BASE = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))) / "Programs" / "DeepSeek Harness"
EXE = str(INSTALL_BASE / "DeepSeek Harness.exe")
CLI = str(INSTALL_BASE / "resources" / "app.asar" / "dsh" / "node_modules" / "@deepseek-ai" / "dsh-desktop-host" / "lib" / "cli.js")

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_codex_r04 as R  # sanitizer/summarizer helpers only


def build_home() -> dict:
    if DSH_HOME.exists():
        shutil.rmtree(DSH_HOME)
    src_prof = SCRATCH / "dsh_home" / "profiles" / "fanqie_host"
    prof = DSH_HOME / "profiles" / "fanqie_host"
    prof.mkdir(parents=True)
    for f in ("package.json", "pnpm-workspace.yaml", "cordis.yml"):
        if (src_prof / f).is_file():
            shutil.copy2(src_prof / f, prof / f)
    patch = """# Isolated R04 host verification profile (final 1.2.1).
# DSH_HOME = host/scratch/dsh_home_final; shared ~/.dsh profiles are untouched.
# Credentials are referenced in place (read-only); env dirs are isolated under scratch.
- id: credentials
  name: '@deepseek-ai/dsh-credentials-local'
  disabled: false
  config:
    path: {cred}
    watch: false
- id: llm-pi-ai
  name: '@deepseek-ai/dsh-llm-pi-ai'
  config:
    providers:
      stepfun:
        apiKeyEnv: STEPFUN_API_KEY
        api: openai-completions
        baseURL: https://api.stepfun.com/step_plan/v1
        models:
          - id: deepseek-v4.1-flash
            name: deepseek-v4.1-flash
            contextWindow: 1024000
            maxTokens: 128000
            input:
              - text
            reasoningEfforts:
              high: high
              max: max
- id: agent-default-model
  name: '@deepseek-ai/dsh-agent-default-model'
  config:
    provider: stepfun
    model: deepseek-v4.1-flash
    reasoningEffort: high
- id: skill-filesystem
  name: '@deepseek-ai/dsh-skill-filesystem'
  config:
    customSkillDirs:
      - {skills}
- insert:
    - id: mcp-server-fanqie
      name: '@deepseek-ai/dsh-mcp-client'
      config:
        serverName: fanqie
        transport: stdio
        command: python
        args:
          - '-B'
          - '-X'
          - 'utf8'
          - 'fanqie_mcp.py'
        env:
          FANQIE_EXPORT_DIR: '{exports}'
          FANQIE_JOB_DIR: '{jobs}'
          FANQIE_DOWNLOAD_DIR: '{downloads}'
          FANQIE_BOOKSHELF_DIR: '{bookshelf}'
        cwd: '{cwd}'
        failOnStartupError: true
        startupTimeoutMs: 30000
        toolCallTimeoutMs: 600000
""".format(cred=(Path.home() / ".dsh" / ".credentials.yaml").as_posix(), skills=SKILLS_DIR.as_posix(), exports=(DSH_DIRS / "exports").as_posix(), jobs=(DSH_DIRS / "jobs").as_posix(),
           downloads=(DSH_DIRS / "downloads").as_posix(), bookshelf=(DSH_DIRS / "bookshelf").as_posix(), cwd=MCP_DIR.as_posix())
    (prof / "cordis.patch.yml").write_text(patch, encoding="utf-8")
    if DSH_DIRS.exists():
        shutil.rmtree(DSH_DIRS)
    for d in ("exports", "jobs", "downloads", "bookshelf"):
        (DSH_DIRS / d).mkdir(parents=True, exist_ok=True)
    DSH_CWD.mkdir(parents=True, exist_ok=True)
    # skills visible to the isolated headless session = standard 1.2.1 skills/ from the official ZIP
    vis_skills = []
    for p in sorted(SKILLS_DIR.rglob("*")):
        if p.is_file():
            vis_skills.append({"rel": str(p.relative_to(SKILLS_DIR)).replace("\\", "/"), "bytes": p.stat().st_size,
                               "sha256": hashlib.sha256(p.read_bytes()).hexdigest()})
    return {"dsh_home": "<scratch>/dsh_home_final (fresh, isolated)", "profile": "fanqie_host (copied headless + isolated overlay)",
            "skills_dir": "<official-zip>/skills (standard 1.2.1 Skill, not source bundle / not installed copy)", "visible_skills": vis_skills,
            "mcp_cwd": "<official-zip>/mcp", "mcp_args": ["-B", "-X", "utf8", "fanqie_mcp.py"],
            "mcp_env_dirs": ["FANQIE_EXPORT_DIR", "FANQIE_JOB_DIR", "FANQIE_DOWNLOAD_DIR", "FANQIE_BOOKSHELF_DIR"],
            "credentials": "shared store referenced in place via profile config; not copied, contents never read/printed"}


def run_session(name: str, prompt: str, timeout: float = 420.0) -> dict:
    env = dict(os.environ)
    env["DSH_HOME"] = str(DSH_HOME)
    env["ELECTRON_RUN_AS_NODE"] = "1"
    env["FANQIE_EXPORT_DIR"] = str(DSH_DIRS / "exports")
    env["FANQIE_JOB_DIR"] = str(DSH_DIRS / "jobs")
    env["FANQIE_DOWNLOAD_DIR"] = str(DSH_DIRS / "downloads")
    env["FANQIE_BOOKSHELF_DIR"] = str(DSH_DIRS / "bookshelf")
    cmd = [EXE, "--expose-internals", CLI, "--profile", "fanqie_host", "--json", prompt]
    RAW.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    proc = subprocess.Popen(cmd, cwd=str(DSH_CWD), env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    lines, errs = [], []

    def rd(stream, sink):
        for line in stream:
            sink.append((round(time.time() - t0, 2), line))

    th1 = threading.Thread(target=rd, args=(proc.stdout, lines), daemon=True)
    th2 = threading.Thread(target=rd, args=(proc.stderr, errs), daemon=True)
    th1.start(); th2.start()
    try:
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill(); proc.wait()
    th1.join(timeout=5); th2.join(timeout=5)
    elapsed = round(time.time() - t0, 2)
    (RAW / (name + ".jsonl")).write_bytes(b"".join(b for _, b in lines))
    (RAW / (name + ".stderr.txt")).write_bytes(b"".join(b for _, b in errs))
    events = []
    session_id = None
    final_text = ""
    calls = []
    results_by_id = {}
    for t, raw in lines:
        try:
            e = json.loads(raw.decode("utf-8", "replace"))
        except Exception:
            continue
        typ = e.get("type")
        if typ == "session":
            session_id = e.get("sessionId")
            events.append({"t": t, "kind": "session", "session_id": session_id})
        elif typ == "tool_call":
            c = {"t": t, "kind": "tool_call", "call_id": e.get("callId"), "tool": e.get("tool"), "input": R.san(e.get("input") or {})}
            calls.append(c); events.append(c)
        elif typ == "tool_result":
            cid = e.get("callId")
            c = next((x for x in calls if x["call_id"] == cid), None)
            raw_res = e.get("result")
            if isinstance(raw_res, str):
                text = raw_res
            else:
                text = json.dumps(raw_res, ensure_ascii=False)
            payload = None
            try:
                payload = json.loads(text) if isinstance(raw_res, str) else raw_res
            except Exception:
                payload = None
            entry = {"t": t, "kind": "tool_result", "call_id": cid, "status": e.get("status"), "truncated": e.get("truncated")}
            tool = c["tool"] if c else None
            if tool == "skill":
                entry.update({"skill": (c["input"] or {}).get("name"), "result_bytes": len(text.encode("utf-8")),
                              "result_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
                              "contains_skill_content": "<skill_content" in text})
            else:
                short = (tool or "").replace("mcp__fanqie__", "")
                if payload is not None:
                    entry["result"] = R.san(R.summarize_payload(short, payload, text))
                else:
                    entry["result"] = {"text_excerpt": R.san(text[:1500]), "tool_result_chars": len(text),
                                       "tool_result_truncated": bool(e.get("truncated"))}
                entry["result"]["tool_result_truncated"] = bool(e.get("truncated"))
                entry["result"]["tool_result_chars"] = len(text)
            if c is not None:
                c["status"] = e.get("status")
                c["result"] = entry
                c["isError"] = bool(e.get("status") != "completed" or (payload is not None and isinstance(payload, dict) and payload.get("isError")))
            events.append(entry)
        elif typ == "final":
            final_text = R.san(e.get("text") or "")[:2200]
            events.append({"t": t, "kind": "final", "reason": e.get("reason")})
        elif typ == "text":
            tx = R.san(e.get("text") or "")
            events.append({"t": t, "kind": "text", "text": tx[:500]})
        elif typ == "status":
            events.append({"t": t, "kind": "status", "phase": e.get("phase"), "step": e.get("step"), "usage": e.get("usage")})
    # de-duplicate call entries: tool_call entries are mutated with result; keep only tool_call entries in `calls`
    out = {
        "name": name,
        "host": {"name": "DeepSeek Harness (DSH)", "version": "0.4.0-alpha.1", "mode": "headless --json, isolated DSH_HOME (new session)",
                 "invocation": "ELECTRON_RUN_AS_NODE=1 '<install>/DeepSeek Harness.exe' --expose-internals <app.asar>/dsh/.../dsh-desktop-host/lib/cli.js --profile fanqie_host --json <prompt>"},
        "prompt": prompt,
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(t0)),
        "elapsed_s": elapsed,
        "exit_code": proc.returncode,
        "session_id": session_id,
        "stderr_excerpt": R.san(b"".join(b for _, b in errs).decode("utf-8", "replace")[:600]),
        "tool_calls": calls,
        "tool_sequence": [c["tool"] for c in calls],
        "final_answer": final_text,
    }
    return out


def main() -> int:
    home_info = build_home()
    print("home ready; skills:", home_info["visible_skills"])
    core_prompt = ("请先调用 skill 工具加载 fanqie-novel 技能，然后只通过 fanqie MCP 工具完成："
                   "1) 调用 catalog 确认服务版本；"
                   "2) 调用 app_rank(rank='app_recommend', limit=5, detail='brief') 取一个小样本；"
                   "3) 从榜单结果里取前两本书，调用 batch_book_detail，只投影书名和评分（fields 只要 title 和 score，不要书评统计）。"
                   "不要下载、不要写书架、不要导出。最后用简短中文汇报：catalog 的版本与工具数、榜单身份和实际返回条数、两本书的书名与评分，以及实际调用过的工具名。")
    core = run_session("core", core_prompt)
    calls = core["tool_calls"]
    by_tool = {}
    for c in calls:
        by_tool.setdefault(c["tool"], []).append(c)
    skill_call = by_tool.get("skill", [{}])[0]
    cat = by_tool.get("mcp__fanqie__catalog", [{}])[0]
    ar = by_tool.get("mcp__fanqie__app_rank", [{}])[0]
    bd = by_tool.get("mcp__fanqie__batch_book_detail", [{}])[0]
    cat_payload = ((cat.get("result") or {}).get("result") or {}) if cat else {}
    ar_payload = ((ar.get("result") or {}).get("result") or {}) if ar else {}
    bd_payload = ((bd.get("result") or {}).get("result") or {}) if bd else {}
    # DSH headless truncates large tool_result previews (~7KB): catalog's JSON is cut near the end,
    # so fall back to the retained head text for identity/count checks (observed truncated=True).
    cat_text = cat_payload.get("text_excerpt", "") if isinstance(cat_payload, dict) else ""
    import re as _re
    _ver = _re.search(r'"version":\s*"([^"]+)"', cat_text)
    _name = "fanqie-api" in cat_text
    _appr = _re.search(r'"app_ranks":\s*(\d+)', cat_text)
    _grp = _re.search(r'"groups":\s*(\d+)', cat_text)
    first_ids = (ar_payload.get("first_book_ids") or [])[:2]
    bd_items = bd_payload.get("items") or []
    core_checks = {
        "skill_loaded_first": bool(calls and calls[0]["tool"] == "skill" and (calls[0].get("input") or {}).get("name") == "fanqie-novel" and calls[0].get("status") == "completed"),
        "catalog_called": bool(cat) and cat.get("status") == "completed",
        "catalog_version_0_5_1": ((cat_payload.get("server") or {}).get("version") == "0.5.1" and (cat_payload.get("server") or {}).get("name") == "fanqie-api")
                                 or (bool(_ver) and _ver.group(1) == "0.5.1" and _name),
        "catalog_counts_65_10": ((cat_payload.get("counts") or {}).get("app_ranks") == 65 and (cat_payload.get("counts") or {}).get("groups") == 10)
                                 or (bool(_appr) and _appr.group(1) == "65" and bool(_grp) and _grp.group(1) == "10"),
        "app_rank_called_small_brief": bool(ar) and ar.get("status") == "completed" and (ar.get("input") or {}).get("rank") == "app_recommend"
                                       and (ar.get("input") or {}).get("limit") == 5 and (ar.get("input") or {}).get("detail") == "brief",
        "app_rank_five_books": ar_payload.get("count") == 5 and len(ar_payload.get("first_book_ids") or []) == 5,
        "batch_called_two_books": bool(bd) and bd.get("status") == "completed" and (bd.get("input") or {}).get("book_ids") == first_ids and len(first_ids) == 2,
        "batch_projection_title_score_only": isinstance((bd.get("input") or {}).get("fields"), list) and "title" in bd["input"]["fields"] and "score" in bd["input"]["fields"]
                                             and not any(k in bd["input"]["fields"] for k in ("score_count", "comment_count", "word_count", "read_count")),
        "batch_both_ok": (bd_payload.get("summary") or {}).get("requested_count") == 2 and (bd_payload.get("summary") or {}).get("ok_count") == 2
                         and all(it.get("status") == "ok" for it in bd_items) and len(bd_items) == 2,
        "no_download_or_export_or_shelf": not any(n in by_tool for n in ("mcp__fanqie__download_job", "mcp__fanqie__download_book", "mcp__fanqie__export_books", "mcp__fanqie__local_bookshelf")),
        "final_mentions_version": "0.5.1" in core["final_answer"] and "fanqie" in core["final_answer"].lower(),
        "no_files_written": not any(p.is_file() for p in DSH_DIRS.rglob("*")),
        "exit_zero": core["exit_code"] == 0,
    }
    core_checks["passed"] = all(core_checks.values())
    core["checks"] = core_checks
    core["home"] = home_info
    (HOST / "dsh_new_session.json").write_text(json.dumps(core, ensure_ascii=False, indent=2), encoding="utf-8")
    print("CORE", core["exit_code"], core["elapsed_s"], core["tool_sequence"], core_checks["passed"],
          [k for k, v in core_checks.items() if not v])
    print("CORE final:", core["final_answer"][:400].replace("\n", " "))

    # ---- optional extra: brief prepare_export null fields + suggest pages comparison (same isolated setup, new session) ----
    extra_prompt = ("继续只通过 fanqie MCP 工具做一次导出与参数对照验证："
                    "1) 调用 app_rank(rank='app_recommend', pages=2, detail='brief', prepare_export=true)，告诉我返回几条、是否带 word_count/read_count 字段；"
                    "2) 用返回的同一 snapshot_id 分别导出 JSON 和 CSV（文件名 dsh_rank_brief.json、dsh_rank_brief.csv，overwrite=false）；"
                    "3) 依次调用 search(query='赘婿', mode='suggest')、search(query='赘婿', mode='suggest', pages=1)、search(query='赘婿', mode='suggest', pages=2)，"
                    "汇报前两次是否成功、第三次是否被拒绝及错误信息摘要。不要下载正文或保存到书架。最后用简短中文列出每步结果。")
    extra = run_session("extra", extra_prompt)
    ecalls = extra["tool_calls"]
    e_by = {}
    for c in ecalls:
        e_by.setdefault(c["tool"], []).append(c)
    ear = e_by.get("mcp__fanqie__app_rank", [])
    eexp = e_by.get("mcp__fanqie__export_books", [])
    esearch = e_by.get("mcp__fanqie__search", [])
    ar_payloads = [((c.get("result") or {}).get("result") or {}) for c in ear]
    snap_ids = [((p.get("export_snapshot") or {}).get("snapshot_id")) for p in ar_payloads if isinstance(p, dict) and p.get("export_snapshot")]
    exp_files = []
    for f in sorted((DSH_DIRS / "exports").iterdir()) if (DSH_DIRS / "exports").is_dir() else []:
        if f.is_file():
            info = {"filename": f.name, "bytes": f.stat().st_size, "sha256": hashlib.sha256(f.read_bytes()).hexdigest()}
            try:
                if f.suffix == ".json":
                    data = json.loads(f.read_text(encoding="utf-8"))
                    if isinstance(data, list):
                        rows = data
                    elif isinstance(data, dict):
                        rows = data.get("books") or data.get("rows") or data.get("items") or [data]
                    else:
                        rows = []
                    info.update({"json_top": type(data).__name__, "rows": len(rows),
                                 "first_keys": sorted(rows[0].keys()) if rows and isinstance(rows[0], dict) else None,
                                 "has_word_count": any("word_count" in r for r in rows[:5]), "has_read_count": any("read_count" in r for r in rows[:5]),
                                 "word_count_all_null": all(r.get("word_count") is None for r in rows) if rows else None,
                                 "read_count_all_null": all(r.get("read_count") is None for r in rows) if rows else None})
                elif f.suffix == ".csv":
                    import csv as _csv
                    with open(f, "r", encoding="utf-8-sig", newline="") as fh:
                        rd = list(_csv.reader(fh))
                    hdr = rd[0] if rd else []
                    info.update({"header": hdr, "rows": max(0, len(rd) - 1),
                                 "word_count_col_all_empty": all((row[hdr.index("word_count")] if "word_count" in hdr and hdr.index("word_count") < len(row) else None) == "" for row in rd[1:]) if "word_count" in hdr else None,
                                 "read_count_col_all_empty": all((row[hdr.index("read_count")] if "read_count" in hdr and hdr.index("read_count") < len(row) else None) == "" for row in rd[1:]) if "read_count" in hdr else None})
            except Exception as exc:  # noqa: BLE001
                info["parse_error"] = "%s: %s" % (type(exc).__name__, exc)
            exp_files.append(info)
    esummary = []
    for c in esearch:
        p = (c.get("result") or {}).get("result") or {}
        esummary.append({"input": c.get("input"), "status": c.get("status"), "isError": c.get("isError"),
                         "keys": p.get("keys") if isinstance(p, dict) else None,
                         "count": p.get("count") if isinstance(p, dict) else None,
                         "page_summary": p.get("page_summary") if isinstance(p, dict) else None,
                         "error_excerpt": (p.get("text_excerpt") or p.get("error") or "")[:200]})
    exp_snap_inputs = [((c.get("input") or {}).get("snapshot_id")) for c in eexp]
    extra_checks = {
        "app_rank_pages2_brief_prepare_export": bool(ear) and all(c.get("status") == "completed" for c in ear) and
                                                 any((c.get("input") or {}).get("pages") == 2 and (c.get("input") or {}).get("detail") == "brief" and (c.get("input") or {}).get("prepare_export") is True for c in ear),
        "brief_rows_lack_stat_fields_in_response": all(("word_count" not in (p.get("keys") or [])) and ("read_count" not in (p.get("keys") or [])) for p in ar_payloads if isinstance(p, dict) and p and p.get("keys") is not None),
        "two_exports_same_snapshot": len(eexp) == 2 and bool(exp_snap_inputs[0]) and len(set(exp_snap_inputs)) == 1,
        "app_rank_result_truncated_by_host_preview": any(((c.get("result") or {}).get("result") or {}).get("tool_result_truncated") for c in ear),
        "exports_overwrite_false": all((c.get("input") or {}).get("overwrite") is False for c in eexp),
        "two_export_files": len(exp_files) == 2 and {e["filename"] for e in exp_files} == {"dsh_rank_brief.json", "dsh_rank_brief.csv"},
        "json_word_read_null_or_absent": all((e.get("word_count_all_null") is not False) and (e.get("read_count_all_null") is not False) for e in exp_files if e["filename"].endswith(".json")),
        "csv_word_read_empty": all((e.get("word_count_col_all_empty") is not False) and (e.get("read_count_col_all_empty") is not False) for e in exp_files if e["filename"].endswith(".csv")),
        "suggest_omit_and_pages1_succeed": len(esummary) >= 2 and all((e["status"] == "completed" and not e["isError"]) for e in esummary[:2]),
        "suggest_pages2_rejected": len(esummary) >= 3 and (esummary[2]["status"] != "completed" or esummary[2]["isError"]),
        "exit_zero": extra["exit_code"] == 0,
    }
    extra_checks["passed"] = all(extra_checks.values())
    extra["checks"] = extra_checks
    extra["export_files"] = exp_files
    extra["search_summary"] = esummary
    extra["app_rank_summaries"] = [{"keys": p.get("keys"), "count": p.get("count"), "page_summary": p.get("page_summary"),
                                     "export_snapshot": p.get("export_snapshot"), "first_book_ids": p.get("first_book_ids")} for p in ar_payloads if isinstance(p, dict)]
    extra["home"] = home_info
    (HOST / "dsh_extra.json").write_text(json.dumps(extra, ensure_ascii=False, indent=2), encoding="utf-8")
    print("EXTRA", extra["exit_code"], extra["elapsed_s"], extra["tool_sequence"], extra_checks["passed"],
          [k for k, v in extra_checks.items() if not v])
    print("EXTRA final:", extra["final_answer"][:500].replace("\n", " "))
    summary = {"generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "zip_sha256": R.json.loads((HOST / "extract_verify.json").read_text(encoding="utf-8"))["zip"]["sha256"],
               "core": {"passed": core_checks["passed"], "exit_code": core["exit_code"], "elapsed_s": core["elapsed_s"], "session_id": core["session_id"], "tool_sequence": core["tool_sequence"]},
               "extra": {"passed": extra_checks["passed"], "exit_code": extra["exit_code"], "elapsed_s": extra["elapsed_s"], "session_id": extra["session_id"], "tool_sequence": extra["tool_sequence"]},
               "all_passed": core_checks["passed"] and extra_checks["passed"]}
    (HOST / "dsh_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print("DSH_ALL_PASSED", summary["all_passed"])
    return 0 if summary["all_passed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
