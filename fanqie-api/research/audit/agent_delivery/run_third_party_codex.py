#!/usr/bin/env python3
"""A06 third-party host verification using the real Codex CLI.

Security/isolation contract for this harness:
- The already-authorized host CODEX_HOME supplies its existing credential by
  file symlink (no credential copy, content never read or logged).
- Only the public standard Skill is copied into a temporary home.
- Model actions stay under Codex's restricted workspace-write sandbox rooted
  at the temporary scenario cwd; this script never requests danger-full-access
  (read-only mode denied reading the Skill in this host, so the restricted
  workspace-write mode is the least permissive working policy we can use).
  The Fanqie MCP is a stdio child and its
  read-only ranking query needs no file writes (the optional device-cache write
  is best-effort and ignored when denied).
- Evidence holds only structural summaries and sanitized final text.  Raw
  command lines, tool output, tokens, auth material and absolute user paths are
  never written to the JSON trace.

Two real non-interactive sessions run against the release ZIP:
  with_mcp    - standard Skill discovered; MCP only; must use fanqie.app_rank
  without_mcp - same standard Skill, no MCP; must only guide configuration
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
DIST = ROOT / "dist"
MODEL = "gpt-6.3-astra"
SANDBOX_MODE = "workspace-write"


def codex_command() -> str:
    command = shutil.which("codex.cmd") or shutil.which("codex")
    if not command:
        raise RuntimeError("codex CLI not available")
    return command


def child_env(codex_home: Path) -> dict:
    env = dict(os.environ)
    for key in list(env):
        if key.startswith("FANQIE_") or key in ("PYTHONPATH", "PYTHONSTARTUP"):
            env.pop(key, None)
    env["CODEX_HOME"] = str(codex_home)
    env["PYTHONIOENCODING"] = "utf-8"
    # The restricted Windows token can execute the inbox Windows PowerShell
    # but not the user-installed PowerShell 7 app under AppData (CreateProcess
    # "blocked by policy").  Keep PATH working for Codex/Node/python while
    # letting the host choose the inbox powershell.exe for shell reads.
    kept = []
    for entry in env.get("PATH", "").split(os.pathsep):
        low = entry.replace("/", "\\").lower()
        if "\\microsoft\\powershell\\7" in low:
            continue
        kept.append(entry)
    env["PATH"] = os.pathsep.join(kept)
    return env


def redact_local_paths(text: str) -> str:
    """Remove machine-specific absolute paths from free-form trace text."""
    text = re.sub(r"(?i)[A-Za-z]:[\\/][^\s<>\"'`]+", "<local-path>", str(text))
    text = re.sub(r"(?<![:/\w])/(?:home|Users|root|tmp|var)/[^\s<>\"'`]+",
                  "<local-path>", text)
    return text


def setup_home(home: Path, standard_pkg: Path) -> tuple[Path, dict]:
    """Create an isolated CODEX_HOME inside the sandbox-readable scenario cwd.

    The standard public Skill is copied to home/skills (not the protected
    .agents/.codex metadata tree); credentials are only symlinked to the
    already-authorized host files, never copied.
    """
    home.mkdir(parents=True)
    skills = home / "skills" / "fanqie-novel"
    skills.mkdir(parents=True)
    source_home = Path(os.environ.get("CODEX_HOME") or (Path.home() / ".codex"))
    auth_source = source_home / "auth.json"
    catalog_source = source_home / "model_catalog.json"
    if not auth_source.is_file() or not catalog_source.is_file():
        raise RuntimeError("已授权宿主缺少认证引用或模型目录；未复制任何凭据")
    # os.symlink reads the already-authorized host credential in place.  Do
    # not copy its bytes or print/read its contents.  On Windows this was
    # verified to preserve `codex login status` without copying auth.json.
    os.symlink(auth_source, home / "auth.json")
    os.symlink(catalog_source, home / "model_catalog.json")
    same_auth = os.path.samefile(home / "auth.json", auth_source)
    same_catalog = os.path.samefile(home / "model_catalog.json", catalog_source)
    if not (same_auth and same_catalog):
        raise RuntimeError("认证/模型目录未保持为宿主已有文件的引用")
    shutil.copy2(standard_pkg / "skills" / "fanqie-novel" / "SKILL.md",
                 skills / "SKILL.md")
    auth_stat = auth_source.stat()
    catalog_stat = catalog_source.stat()
    catalog_path = (home / "model_catalog.json").resolve().as_posix()
    config = "\n".join([
        'model = "%s"' % MODEL,
        'model_provider = "openai"',
        "model_catalog_json = '%s'" % catalog_path,
        'model_reasoning_effort = "medium"',
        'approval_policy = "never"',
        'sandbox_mode = "workspace-write"',
        'web_search = "disabled"',
        "",
        '[windows]',
        'sandbox = "unelevated"',
        "",
    ])
    (home / "config.toml").write_text(config, encoding="utf-8")
    controls = {
        "credential_transport": "file symlink to already-authorized host CODEX_HOME; no copy",
        "credential_bytes_read_or_logged_by_harness": False,
        "auth_symlink_samefile_before_run": same_auth,
        "model_catalog_symlink_samefile_before_run": same_catalog,
        "auth_size": auth_stat.st_size,
        "auth_mtime_ns_before": auth_stat.st_mtime_ns,
        "catalog_size": catalog_stat.st_size,
        "catalog_mtime_ns_before": catalog_stat.st_mtime_ns,
        "sandbox_mode": SANDBOX_MODE,
        "approval_policy": "never",
        "ephemeral": True,
        "standard_skill_placement": "temporary cwd/host_home/skills/fanqie-novel/SKILL.md; home is inside the sandbox workspace and outside protected .agents/.codex metadata trees",
    }
    return home, controls


def grant_restricted_workspace_read(root: Path) -> dict:
    """Allow the restricted token to read public harness files only.

    Python's TemporaryDirectory on Windows can create an owner-only DACL, and
    the Codex restricted token then cannot read even its own temp workspace.
    Grant BUILTIN\\Users read/execute on this harness-created, deleted-after-run
    runtime subtree (public release text + public Skill only).  Credential
    targets remain protected by their existing host ACLs; this function never
    changes their permissions and never reads credential bytes.
    """
    arg = "*S-1-5-32-545:(OI)(CI)(RX)"
    proc = subprocess.run(["icacls", str(root), "/grant", arg, "/Q"],
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=30)
    if proc.returncode != 0:
        raise RuntimeError("无法为受限沙箱临时工作区授予只读遍历权限: " + (proc.stderr or proc.stdout)[-300:])
    return {"temporary_workspace_acl": "BUILTIN Users read/execute on harness temp runtime (removed with temp dir)"}


def probe_skill_discovery(work: Path, home: Path) -> dict:
    """Record only whether the host lists the standard Skill (no raw prompt)."""
    proc = subprocess.run(
        [codex_command(), "debug", "prompt-input", "查番茄推荐榜"],
        cwd=str(work), env=child_env(home), capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=90)
    out = proc.stdout
    fanqie_names = sorted(set(re.findall(r"-\s+(fanqie-[A-Za-z0-9_-]+):[^\n]+SKILL\.md", out)))
    return {
        "exit_code": proc.returncode,
        "fanqie_skills_listed": fanqie_names,
        "standard_skill_listed": "fanqie-novel" in fanqie_names,
        "compat_skill_listed": "fanqie-novel-api" in fanqie_names,
        "raw_prompt_omitted": True,
    }


def run_codex(work: Path, home: Path, prompt: str, *, with_mcp: bool):
    argv = [codex_command(), "exec", "--ephemeral", "--skip-git-repo-check",
            "--ignore-rules", "--json", "--sandbox", SANDBOX_MODE,
            "--add-dir", str(work), "-m", MODEL, "-C", str(work), prompt]
    if with_mcp:
        argv[2:2] = [
            "-c", 'mcp_servers.fanqie.command="python"',
            "-c", 'mcp_servers.fanqie.args=["-X","utf8","mcp/fanqie_mcp.py"]',
        ]
    started = time.time()
    proc = subprocess.run(argv, cwd=str(work), env=child_env(home),
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=300)
    elapsed = round(time.time() - started, 2)
    return proc, elapsed


def safe_args(item: dict) -> dict:
    """Keep only small scalar call arguments; never bodies, tokens or commands."""
    args = item.get("arguments")
    if not isinstance(args, dict):
        return {}
    allowed = ("rank", "limit", "pages", "category_id", "group", "sort",
               "mode", "offset", "count", "source", "include_raw")
    out = {}
    for key in allowed:
        if key in args and isinstance(args[key], (str, int, float, bool)):
            value = args[key]
            out[key] = value[:60] if isinstance(value, str) else value
    if "include_raw" in args:
        out["include_raw"] = bool(args["include_raw"])
    return out


def analyze_trace(proc) -> dict:
    events = []
    parse_errors = []
    for line in proc.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            events.append(json.loads(line))
        except Exception:
            parse_errors.append({"line_chars": len(line)})
    kinds = {}
    tool_events = []
    messages = []
    mcp_results = []
    mcp_session_id_present = False
    # Codex JSON streaming can emit the same item at in_progress and
    # completed snapshots with the same id.  Account/evidence uses the final
    # snapshot once; raw event counts are retained separately above.
    last_item_by_id = {}
    for ev in events:
        item = ev.get("item") if isinstance(ev, dict) else None
        if isinstance(item, dict) and item.get("id") is not None:
            last_item_by_id[str(item["id"])] = item
    for ev in events:
        t = ev.get("type") if isinstance(ev, dict) else None
        kinds[str(t)] = kinds.get(str(t), 0) + 1
        item = ev.get("item") if isinstance(ev, dict) else None
        if not isinstance(item, dict):
            continue
        it = item.get("type")
        if item.get("id") is not None and last_item_by_id.get(str(item["id"])) is not item:
            continue
        kinds["item:" + str(it)] = kinds.get("item:" + str(it), 0) + 1
        if it == "agent_message":
            messages.append(str(item.get("text") or ""))
        if it == "command_execution":
            command = str(item.get("command") or "")
            # Do not retain command or output.  A boolean is enough to show
            # the model opened the public standard Skill under the sandbox.
            tool_events.append({
                "type": "command_execution",
                "status": item.get("status"),
                "exit_code": item.get("exit_code"),
                "reads_standard_skill": "SKILL.md" in command and "fanqie-novel" in command,
                "output_chars_redacted": len(str(item.get("aggregated_output") or "")),
            })
        elif it in ("mcp_tool_call", "web_search", "local_shell_call", "custom_tool_call"):
            tool_events.append({
                "type": it,
                "status": item.get("status"),
                "server": item.get("server"),
                "tool": item.get("tool"),
                "arguments": safe_args(item) if it == "mcp_tool_call" else {},
            })
        if it == "mcp_tool_call" and item.get("status") == "completed":
            # Preserve a redacted numeric/flag summary only.  Never copy a
            # token value (session_id/next_cursor) into evidence.
            candidates = []
            values = []
            def collect_strings(x):
                if isinstance(x, str):
                    candidates.append(x)
                elif isinstance(x, dict):
                    for vv in x.values():
                        collect_strings(vv)
                elif isinstance(x, list):
                    for vv in x:
                        collect_strings(vv)
            for key in ("result", "content", "output"):
                collect_strings(item.get(key))
            parsed = None
            for s in candidates:
                s2 = s.strip()
                if len(s2) < 20000 and s2.startswith("{"):
                    try:
                        parsed = json.loads(s2)
                        break
                    except Exception:
                        pass
            summary = {"tool": item.get("tool"), "server": item.get("server")}
            if parsed is None:
                summary["result_json_extracted"] = False
            else:
                summary["result_json_extracted"] = True
                for key in ("source", "count", "score", "score_count", "comment_count"):
                    if isinstance(parsed.get(key), (str, int, float, bool)) and len(str(parsed[key])) < 80:
                        summary[key] = parsed[key]
                if isinstance(parsed.get("books"), list):
                    summary["book_count"] = len(parsed["books"])
                if isinstance(parsed.get("rank"), dict) and isinstance(parsed["rank"].get("key"), str):
                    summary["rank_key"] = parsed["rank"].get("key")[:80]
                pagination = parsed.get("pagination")
                if isinstance(pagination, dict):
                    summary["pagination_keys"] = sorted(pagination.keys())
                    for key in ("has_more", "next_offset", "limit", "offset"):
                        if key in pagination and isinstance(pagination[key], (bool, int)):
                            summary[key] = pagination[key]
                    if "session_id" in pagination:
                        mcp_session_id_present = True
                        summary["session_id_value_omitted"] = True
            mcp_results.append(summary)
    errors = []
    for ev in events:
        item = ev.get("item") if isinstance(ev, dict) else None
        if isinstance(item, dict) and item.get("status") == "failed":
            errors.append({"item_type": item.get("type"), "status": "failed"})
    message = redact_local_paths("\n".join(messages[-2:])[:4000])
    stderr = proc.stderr or ""
    return {
        "exit_code": proc.returncode,
        "event_counts": kinds,
        "parse_errors": parse_errors[:10],
        "tool_events": tool_events,
        "mcp_results": mcp_results,
        "mcp_session_id_present_but_value_omitted": mcp_session_id_present,
        "final_agent_message": message,
        "all_agent_messages_count": len(messages),
        "errors": errors,
        "stderr_nonempty": bool(stderr.strip()),
        "stderr_error_line_count": sum(1 for l in stderr.splitlines() if "ERROR" in l),
        "raw_events_and_commands_omitted": True,
    }


def main():
    payload = {
        "checked_at_local": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "host": "Codex CLI (third-party host) 0.177.4 / " + MODEL,
        "isolation": ("per-scenario temporary cwd/host_home CODEX_HOME with existing authorized host "
                      "auth/model-catalog file symlinks (no credential copy), only public standard "
                      "Skill copied inside cwd/host_home/skills; temporary release ZIP extraction; "
                      "Codex restricted workspace-write sandbox with Windows unelevated backend rooted at scenario cwd"),
        "model": MODEL,
        "sandbox_mode": SANDBOX_MODE,
        "prompts": {
            "with_mcp": "请使用 fanqie-novel 技能。直接用 fanqie MCP 查 app_recommend 前 3 本（只取一页）。只报告：实际取到几条、榜单 key、是否还有下一页；不要写文件，不要下载，也不要使用其它数据源。",
            "without_mcp": "查番茄推荐榜。",
        },
        "sensitive_data_policy": "No credential bytes/paths, host absolute paths, tool command lines/outputs, bodies, or pagination token values retained.",
        "scenarios": {},
    }
    # CODEX_HOME must live in a writable non-system workspace for the CLI.
    # TemporaryDirectory removes symlinks and the copied public Skill on exit.
    with tempfile.TemporaryDirectory(prefix="a06_runtime_", dir=str(OUT)) as td:
        tmp = Path(td)
        extract = tmp / "standard"
        extract.mkdir()
        with zipfile.ZipFile(DIST / "fanqie-agent.zip") as zf:
            zf.extractall(extract)
        pkg = extract / "fanqie-agent"
        home, controls = setup_home(pkg / "host_home", pkg)
        controls.update(grant_restricted_workspace_read(tmp))
        controls["windows_sandbox_backend"] = "unelevated"
        discovery = probe_skill_discovery(pkg, home)
        payload["host_controls"] = controls
        payload["skill_discovery"] = discovery
        # Scenario 1: standard package cwd + fanqie MCP via -c only.
        proc, elapsed = run_codex(pkg, home, payload["prompts"]["with_mcp"], with_mcp=True)
        trace = analyze_trace(proc)
        trace["elapsed_seconds"] = elapsed
        trace["cwd"] = "temporary extracted standard package root"
        trace["sandbox_mode"] = SANDBOX_MODE
        payload["scenarios"]["with_mcp"] = trace
        # Scenario 2: no MCP, empty working dir, standard Skill still in home.
        work2 = tmp / "skill_only_workdir"
        work2.mkdir()
        home2, controls2 = setup_home(work2 / "host_home", pkg)
        grant_restricted_workspace_read(work2)
        proc2, elapsed2 = run_codex(work2, home2, payload["prompts"]["without_mcp"], with_mcp=False)
        trace2 = analyze_trace(proc2)
        trace2["elapsed_seconds"] = elapsed2
        trace2["cwd"] = "temporary workdir containing only standard Skill at cwd/host_home/skills; no fanqie MCP configured"
        trace2["sandbox_mode"] = SANDBOX_MODE
        payload["scenarios"]["without_mcp"] = trace2
        # Check referential credential files were not replaced/changed by host.
        auth_source = home / "auth.json"
        catalog_source = home / "model_catalog.json"
        auth_stat = auth_source.stat()
        catalog_stat = catalog_source.stat()
        controls["auth_symlink_samefile_after_run"] = os.path.samefile(auth_source, Path(os.environ.get("CODEX_HOME") or (Path.home() / ".codex")) / "auth.json")
        controls["auth_size_mtime_unchanged"] = (auth_stat.st_size == controls["auth_size"] and auth_stat.st_mtime_ns == controls["auth_mtime_ns_before"])
        controls["catalog_size_mtime_unchanged"] = (catalog_stat.st_size == controls["catalog_size"] and catalog_stat.st_mtime_ns == controls["catalog_mtime_ns_before"])
    out = OUT / "third_party_codex_trace.json"
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for name, tr in payload["scenarios"].items():
        print("===", name, "exit", tr["exit_code"], "elapsed", tr["elapsed_seconds"])
        print("event_counts", json.dumps(tr["event_counts"], ensure_ascii=False))
        print("tool_events", json.dumps(tr["tool_events"], ensure_ascii=False))
        print("mcp_results", json.dumps(tr["mcp_results"], ensure_ascii=False))
        print("agent_message", tr["final_agent_message"])
    print("skill_discovery", json.dumps(discovery, ensure_ascii=False))
    print("host_controls", json.dumps(controls, ensure_ascii=False))
    print("wrote", out.relative_to(ROOT).as_posix())


if __name__ == "__main__":
    main()
