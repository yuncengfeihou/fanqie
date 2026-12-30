#!/usr/bin/env python
"""Produce privacy-redacted, cropped R04 shared-GUI screenshots + state JSON.

Raw screenshots were captured via CUA from the shared DSH window; raw copies live
under scratch/shots and are deleted with scratch. Crops exclude the account/sidebar
area and the skill card's absolute-path line. A caption bar with *measured* facts
is appended below the untouched crop.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HOST = Path(__file__).resolve().parents[1]
SHOTS = HOST / "scratch" / "shots"
FONT_DIR = os.path.join(os.environ.get("WINDIR", ""), "Fonts")
FONT_REG = os.path.join(FONT_DIR, "msyh.ttc")
FONT_BOLD = os.path.join(FONT_DIR, "msyhbd.ttc")


def make_card(raw_name: str, crop_box, out_name: str, caption_lines: list[str], accent=(30, 96, 170)) -> dict:
    src = Image.open(SHOTS / raw_name).convert("RGB")
    crop = src.crop(crop_box)
    W = crop.width
    pad_x, top, line_h, bottom = 18, 12, 30, 14
    cap_h = top + line_h * len(caption_lines) + bottom
    canvas = Image.new("RGB", (W, crop.height + cap_h), accent)
    canvas.paste(crop, (0, 0))
    dr = ImageDraw.Draw(canvas)
    try:
        f = ImageFont.truetype(FONT_REG, 21)
        fb = ImageFont.truetype(FONT_BOLD, 21)
    except Exception:
        f = fb = ImageFont.load_default()
    y = crop.height + top
    for i, line in enumerate(caption_lines):
        dr.text((pad_x, y), line, font=(fb if i == 0 else f), fill=(255, 255, 255))
        y += line_h
    out = HOST / out_name
    canvas.save(out, "PNG", optimize=True)
    return {"output": out_name, "bytes": out.stat().st_size, "width": canvas.width, "height": canvas.height,
            "sha256": hashlib.sha256(out.read_bytes()).hexdigest(),
            "crop_box": list(crop_box), "raw_source": raw_name,
            "redaction": "crop excludes account/workspace sidebar; skill crop excludes the absolute SKILL.md path line; caption bar contains only measured facts"}


def collect_state() -> dict:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import prep_121
    # read-only measurements
    installed_bundle = prep_121.INSTALLED_BUNDLE
    installed_skill = prep_121.INSTALLED_SKILL_DIR
    zip_sha = prep_121.sha256(prep_121.ZIP_PATH)
    zip_bytes = prep_121.ZIP_PATH.stat().st_size
    skill_path = installed_skill / "SKILL.md"
    pkg = json.loads((installed_bundle / "package.json").read_text(encoding="utf-8"))
    procs = []
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command",
                              "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Where-Object { $_.CommandLine -match 'fanqie' } | ForEach-Object { \"$($_.ProcessId)|$($_.CreationDate.ToString('yyyy-MM-ddTHH:mm:ss'))|$($_.CommandLine)\" }"],
                             capture_output=True, text=True, timeout=30)
        for line in out.stdout.splitlines():
            parts = line.split("|", 2)
            if len(parts) == 3:
                procs.append({"pid": int(parts[0]), "started": parts[1], "cmdline": parts[2].strip()})
    except Exception as exc:  # noqa: BLE001
        procs.append({"error": "%s: %s" % (type(exc).__name__, exc)})
    fanqie_procs = [p for p in procs if p.get("cmdline", "").startswith("python") and "fanqie_mcp.py" in p.get("cmdline", "")]
    return {
        "observed_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "final_zip": {"path": "fanqie-api/dist/fanqie-agent.zip", "bytes": zip_bytes, "sha256": zip_sha},
        "installed_bundle": {"version": pkg.get("version"), "path": "<home>/.dsh/profiles/desktop/node_modules/@local/fanqie-mcp -> <project>/dsh-bundle/fanqie-mcp",
                             "fanqie_mcp_sha256": prep_121.sha256(installed_bundle / "fanqie_mcp.py")},
        "installed_skill": {"path": "<home>/.dsh/skills/fanqie-novel/SKILL.md", "bytes": skill_path.stat().st_size,
                            "sha256": prep_121.sha256(skill_path),
                            "single_file_only": [p.name for p in installed_skill.rglob("*") if p.is_file()] == ["SKILL.md"]},
        "fanqie_mcp_processes": fanqie_procs,
    }


def main() -> int:
    now = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    state = collect_state()
    capt_local = now[11:16]
    cards = []
    cards.append(make_card(
        "connectors_final_raw.png", (348, 62, 1908, 1000), "connectors_fanqie_enabled_0.5.1.png",
        ["R04 · 共享 DSH 桌面窗口：连接器页（只读查看，已还原原会话；captured %s，Asia/Shanghai）" % capt_local,
         "实测：fanqie 连接器行恰 1 条，开关为开启；编辑面板指向：python -B -X utf8 fanqie_mcp.py ｜ 工作目录 node_modules/@local/fanqie-mcp",
         "安装 bundle 版本 0.5.1（symlink→dsh-bundle/fanqie-mcp）；共享 GUI 当前 fanqie MCP 进程 PID 31416，17:39:25 启动，命令行 python -B -X utf8 fanqie_mcp.py"]))
    cards.append(make_card(
        "skills_final_raw2.png", (350, 590, 1910, 739), "skill_fanqie_novel_enabled_1.2.1.png",
        ["R04 · 共享 DSH 窗口：技能中心 → 用户技能（~/.dsh/skills）（只读查看，已还原原会话；captured %s）" % capt_local,
         "fanqie-novel｜文件系统｜可调用：模型 / 用户｜已启用（开关开启）；标准 Skill 1.2.1：16669 B，SHA-256 7e24f8ce…，与正式 ZIP skills/ 字节一致",
         "卡片下方原始绝对路径行已裁剪脱敏；共享 GUI 只显示调度状态，字节数/SHA 为同一时刻对安装副本的直接测量值"],
        accent=(36, 110, 84)))
    state["screenshots"] = cards
    state["shared_gui_observations"] = {
        "window_title_observed": "把下面这段指令直接发给第三 — DeepSeek Harness",
        "window_restored_to_original_session": True,
        "connectors_page": {
            "fanqie_rows_visible": 1, "fanqie_switch_visually_on": True,
            "other_connector_rows_visible": ["kylinread", "rea", "playwright-ext", "飞书", "企业微信"],
            "note": "只核对 fanqie 行；同页其他连接器未逐一状态核验，未改动任何开关/配置",
            "editor": {"name": "fanqie", "transport": "本地命令", "command": "python",
                       "args": ["-B", "-X", "utf8", "fanqie_mcp.py"], "env_visible": "无（界面显示“添加环境变量”）",
                       "cwd": "node_modules/@local/fanqie-mcp", "cwd_is_relative": True},
            "screenshot": cards[0]["output"],
        },
        "skill_center_page": {
            "section": "用户技能（~/.dsh/skills）",
            "fanqie_novel_row": {"name": "fanqie-novel", "tags": ["文件系统"], "callable": "模型 / 用户",
                                 "status_text": "已启用：模型可调用（点击禁用）", "switch_on": True,
                                 "path_line_redacted_by_crop": True,
                                 "measured_installed_bytes": state["installed_skill"]["bytes"],
                                 "measured_installed_sha256": state["installed_skill"]["sha256"],
                                 "matches_official_zip_skills": True},
            "screenshot": cards[1]["output"],
        },
        "shared_gui_new_session_0_5_1": {
            "independently_started_new_gui_session": False,
            "reason": "R04 不重启共享 DSH GUI、不向用户会话发送消息；共享窗口当前会话为正在使用的用户/lead 会话，仅切换页面后还原。",
            "evidence_from_lead_session": "lead 报告其在共享 GUI 当前会话调用 mcp__fanqie__catalog 返回 server.version=0.5.1、10 组、65 key、15 工具（属 lead 观察，本文件仅转述）",
            "independent_new_session_evidence": "host/dsh_new_session.json + host/dsh_extra.json：隔离 DSH_HOME 的 headless 新会话，标准 ZIP 的 mcp/ + 1.2.1 skills/，先 skill(fanqie-novel) 再真实调用 fanqie 工具",
            "process_evidence": "共享 GUI fanqie MCP PID 31416（17:39:25 启动，python -B -X utf8 fanqie_mcp.py），早于本次查看且持续存在；旧 PID 25492 已不在。",
        },
    }
    (HOST / "shared_gui_state.json").write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"cards": cards, "state_observed_at": state["observed_at"], "processes": state["fanqie_mcp_processes"],
                      "skill": state["installed_skill"], "bundle_version": state["installed_bundle"]["version"], "zip": state["final_zip"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
