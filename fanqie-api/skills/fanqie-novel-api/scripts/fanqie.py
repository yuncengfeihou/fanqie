#!/usr/bin/env python3
"""番茄小说 Skill 的 CLI 入口。

核心库随本 skill 的 scripts/ 目录一起打包，默认全部相对本脚本定位；
不包含任何本机绝对路径。开发时如要改用另一份源码，可把 FANQIE_API_HOME
设为包含 fanqie_cli.py 的目录（相对或绝对路径均可）。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def resolve_core_dir():
    override = os.environ.get("FANQIE_API_HOME")
    if override:
        root = Path(override).expanduser().resolve()
        if not (root / "fanqie_cli.py").is_file():
            raise SystemExit(
                "FANQIE_API_HOME 下找不到 fanqie_cli.py：%s" % root
            )
        return root
    if not (HERE / "fanqie_cli.py").is_file():
        raise SystemExit(
            "skill 脚本不完整：缺少 scripts/fanqie_cli.py（应与本脚本一起分发）"
        )
    return HERE


def main():
    root = resolve_core_dir()
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    import fanqie_cli  # noqa: PLC0415

    return fanqie_cli.main()


if __name__ == "__main__":
    raise SystemExit(main())
