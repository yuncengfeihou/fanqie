#!/usr/bin/env python3
"""Search every APK entry (resources/assets/dex) for Chinese labels."""
import re
import sys
import zipfile
from pathlib import Path

APK = sys.argv[1]
LABELS = ["综合", "书荒", "讨论", "创作", "广场", "社区", "话题", "完整榜单",
          "排行榜", "推荐榜", "完本榜", "新书榜", "书友榜", "追更榜", "黑马榜",
          "巅峰榜", "礼物榜", "阅读榜", "作者榜"]
PAT = re.compile("|".join(re.escape(x) for x in LABELS))

with zipfile.ZipFile(APK) as z:
    for info in z.infolist():
        if info.is_dir():
            continue
        name = info.filename
        if name.endswith((".png", ".jpg", ".jpeg", ".webp", ".so", ".ttf", ".otf")):
            continue
        try:
            data = z.read(info)
        except Exception:
            continue
        # try utf-8 and utf-16le
        for enc in ("utf-8", "utf-16le"):
            try:
                text = data.decode(enc, "ignore")
            except Exception:
                continue
            found = sorted(set(PAT.findall(text)))
            if found:
                print(f"{name}\t{','.join(found)}")
                break
