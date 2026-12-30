"""Check traceability, never infer passing functionality from a table."""
import argparse
from pathlib import Path
import re
import sys


def table(path, kind, columns):
    data = path.read_text(encoding="utf-8-sig")
    start, end = f"<!-- {kind} -->", f"<!-- /{kind} -->"
    if data.count(start) != 1 or data.count(end) != 1 or data.index(start) > data.index(end):
        raise ValueError(f"{path.name} 缺少唯一的 {kind} 表格标记")
    lines = [s.strip() for s in data.split(start)[1].split(end)[0].splitlines() if s.strip()]
    if len(lines) < 3:
        raise ValueError(f"{path.name} 无数据行")
    result = {}
    for i, line in enumerate(lines):
        cells = [x.strip() for x in line[1:-1].split("|")]
        if not (line.startswith("|") and line.endswith("|") and len(cells) == columns):
            raise ValueError(f"{path.name} 表内第 {i+1} 行应有 {columns} 列")
        if i == 0:
            if cells[0] != "ID":
                raise ValueError("首列应为 ID")
            continue
        if i == 1:
            if not all(re.fullmatch(r":?-{3,}:?", x) for x in cells):
                raise ValueError("分隔行格式错误")
            continue
        key = cells[0]
        if not re.fullmatch(r"[A-Z][A-Z0-9_-]*[0-9]", key) or key in result:
            raise ValueError(f"非法或重复 ID {key}")
        if any(x in {"", "TODO", "待填", "TBD"} for x in cells):
            raise ValueError(f"{key} 存在空白或占位项")
        result[key] = cells
    return result


def check(spec, result, root):
    contract = table(spec, "requirements", 5)
    actual = table(result, "results", 7)
    if contract.keys() != actual.keys():
        raise ValueError(f"缺少 {sorted(contract.keys()-actual.keys())}，多出 {sorted(actual.keys()-contract.keys())}")
    statuses = ("通过", "失败", "受阻", "未执行")
    counts = dict.fromkeys(statuses, 0)
    versions = set()
    for key, version, action, observed, status, evidence, next_step in actual.values():
        versions.add(version)
        if status not in counts:
            raise ValueError(f"{key} 未知状态 {status}")
        if status != "通过" and next_step in {"—", "-", "无"}:
            raise ValueError(f"{key} 需要关闭条件")
        if status == "通过" and evidence in {"—", "-", "无"}:
            raise ValueError(f"{key} 缺少证据")
        for name in (x.strip() for x in evidence.split("、")):
            if name in {"—", "-", "无"} and status in {"未执行", "受阻"}:
                continue
            path = Path(name)
            if not name or path.is_absolute() or path.drive or ".." in path.parts or ":" in name or "\\" in name:
                raise ValueError(f"{key} 请使用证据根内的相对路径")
            target = (root / path).resolve()
            if not target.is_relative_to(root) or not target.is_file() or not target.stat().st_size:
                raise ValueError(f"{key} 证据越界、不存在或为空 {name}")
        counts[status] += 1
    if len(versions) != 1:
        raise ValueError("同一张结果表出现多个候选版本")
    print(next(iter(versions)), " ".join(f"{k}={v}" for k, v in counts.items()))
    print("仅核对记录完整性，仍需人工检查证据内容与实际行为。")
    return counts["通过"] == len(contract)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path)
    parser.add_argument("result", type=Path)
    parser.add_argument("--evidence-root", type=Path, help="默认使用结果文件所在目录")
    args = parser.parse_args()
    try:
        ready = check(args.spec, args.result, (args.evidence_root or args.result.parent).resolve())
        return 0 if ready else 2
    except (OSError, ValueError, RuntimeError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
