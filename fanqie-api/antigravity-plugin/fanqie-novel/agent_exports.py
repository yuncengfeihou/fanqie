#!/usr/bin/env python3
"""In-memory query snapshots and atomic JSON/CSV metadata exports.

This module implements the export half of FQ-AGENT-002 section 3.  It has no
network or bookshelf dependencies and uses only the Python standard library.

A snapshot contains only projected, whitelisted book metadata.  Snapshots are
process-local, expire after ten minutes, and are never written to disk.  An
export serialises the captured rows in their original order (including
duplicates) and commits a same-directory temporary file atomically.

Public failures use :class:`SnapshotError` with a stable ``code`` and a safe,
path-free ``message``.  ``create_snapshot`` is the one tuple-returning API:
expected validation/limit failures are returned as ``{"code", "message"}``.
"""
from __future__ import annotations

import csv
import io
import json
import math
import os
import re
import secrets
import tempfile
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional


EXPORT_COLUMNS = (
    "source",
    "observed_at",
    "book_id",
    "title",
    "author",
    "category",
    "status",
    "rank",
    "score",
    "score_count",
    "comment_count",
    "word_count",
    "word_count_text",
    "read_count",
    "read_count_text",
    "read_count_all",
    "all_bookshelf_count",
    "chapter_count",
    "updated_at",
)

EXPORT_DIR_ENV = "FANQIE_EXPORT_DIR"
SNAPSHOT_TTL_SECONDS = 10 * 60
MAX_SNAPSHOTS = 8
MAX_SNAPSHOT_ROWS = 1000
MAX_SNAPSHOT_BYTES = 4 * 1024 * 1024

_FORMULA_PREFIXES = "=+-@"
_WINDOWS_INVALID_CHARS = frozenset('<>:"/\\|?*')
_WINDOWS_DEVICE_RE = re.compile(
    r"^(?:CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|CLOCK\$|"
    r"COM[1-9¹²³]|LPT[1-9¹²³])$",
    re.IGNORECASE,
)
_BOOK_ID_RE = re.compile(r"^[0-9]+$")


class SnapshotError(Exception):
    """Expected snapshot/export failure with safe public diagnostics."""

    def __init__(self, code: str, message: str):
        self.code = str(code)
        self.message = str(message)
        super().__init__(self.message)

    def as_dict(self) -> dict[str, str]:
        return {"code": self.code, "message": self.message}

    # A convenient alias for callers that use the more explicit name.
    to_dict = as_dict


@dataclass
class _Snapshot:
    snapshot_id: str
    source: str
    observed_at: str
    rows: list[dict[str, Any]]
    partial: bool
    failed_pages: int
    failed_items: int
    partial_items: int
    unknown_remaining: Optional[int]
    created_at: str
    expires_at: str
    created_monotonic: float
    expires_monotonic: float

    def summary(self) -> dict[str, Any]:
        return {
            "snapshot_id": self.snapshot_id,
            "source": self.source,
            "observed_at": self.observed_at,
            "rows": len(self.rows),
            "row_count": len(self.rows),
            "partial": self.partial,
            "failed_pages": self.failed_pages,
            "failed_items": self.failed_items,
            "partial_items": self.partial_items,
            "unknown_remaining": self.unknown_remaining,
            "created_at": self.created_at,
            "expires_at": self.expires_at,
        }


def _validate_source(source: Any) -> str:
    if not isinstance(source, str) or not source.strip():
        raise SnapshotError("invalid_source", "source 必须是非空字符串")
    return source


def _validate_observed_at(observed_at: Any) -> str:
    if not isinstance(observed_at, str) or not observed_at.strip():
        raise SnapshotError("invalid_observed_at", "observed_at 必须是非空字符串")
    text = observed_at
    parse_text = text[:-1] + "+00:00" if text.endswith(("Z", "z")) else text
    try:
        parsed = datetime.fromisoformat(parse_text)
    except (TypeError, ValueError):
        raise SnapshotError(
            "invalid_observed_at", "observed_at 必须是带时区的 ISO 8601 时间"
        ) from None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise SnapshotError(
            "invalid_observed_at", "observed_at 必须是带时区的 ISO 8601 时间"
        )
    return text


def _validate_count(value: Any, name: str) -> int:
    if value is None:
        return 0
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise SnapshotError("invalid_count", "%s 必须是非负整数或 null" % name)
    return value


def _validate_unknown_remaining(value: Any) -> Optional[int]:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise SnapshotError(
            "invalid_count", "unknown_remaining 必须是非负整数或 null"
        )
    return value


def _normalise_book_id(value: Any, row_index: int) -> str:
    # Normalised Fanqie rows already carry string IDs.  Accepting an integer is
    # convenient for synthetic callers, but the exported value is always text.
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise SnapshotError(
            "invalid_book_id", "第 %d 行 book_id 必须是十进制字符串" % row_index
        )
    text = str(value)
    if not text or _BOOK_ID_RE.fullmatch(text) is None:
        raise SnapshotError(
            "invalid_book_id", "第 %d 行 book_id 必须是十进制字符串" % row_index
        )
    return text


def _normalise_scalar(value: Any, column: str, row_index: int) -> Any:
    # Empty strings are the upstream normaliser's missing-value marker.  Keep
    # genuine numeric zero, but do not confuse it with absence via truthiness.
    if value is None or value == "":
        return None
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        raise SnapshotError(
            "invalid_row",
            "第 %d 行字段 %s 必须是字符串、数值或 null" % (row_index, column),
        )
    if isinstance(value, float) and not math.isfinite(value):
        raise SnapshotError(
            "invalid_row", "第 %d 行字段 %s 必须是有限数值" % (row_index, column)
        )
    return value


def _project_rows(
    rows: Any, source: str, observed_at: str
) -> list[dict[str, Any]]:
    if not isinstance(rows, list):
        raise SnapshotError("invalid_rows", "rows 必须是对象数组")
    if len(rows) > MAX_SNAPSHOT_ROWS:
        raise SnapshotError(
            "snapshot_too_many_rows",
            "快照最多支持 %d 行，未生成或截断快照" % MAX_SNAPSHOT_ROWS,
        )

    projected: list[dict[str, Any]] = []
    for index, row in enumerate(rows, start=1):
        if not isinstance(row, dict):
            raise SnapshotError(
                "invalid_row", "第 %d 行必须是 JSON 对象" % index
            )
        item: dict[str, Any] = {}
        for column in EXPORT_COLUMNS:
            if column == "source":
                value = source
            elif column == "observed_at":
                value = observed_at
            elif column == "book_id":
                value = _normalise_book_id(row.get(column), index)
            else:
                value = _normalise_scalar(row.get(column), column, index)
            item[column] = value
        projected.append(item)
    return projected


def _compact_json_bytes(value: Any) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def _resolve_export_dir(export_dir: Any) -> Path:
    if export_dir is None:
        configured = os.environ.get(EXPORT_DIR_ENV)
        if configured is not None and configured.strip():
            path = Path(configured).expanduser()
            if not path.is_absolute():
                path = Path.cwd() / path
        else:
            path = Path(__file__).resolve().parent / "exports"
    else:
        if not isinstance(export_dir, (str, os.PathLike)):
            raise SnapshotError("invalid_export_dir", "导出目录配置无效")
        text = os.fspath(export_dir)
        if not isinstance(text, str) or not text.strip():
            raise SnapshotError("invalid_export_dir", "导出目录配置无效")
        path = Path(text).expanduser()
        if not path.is_absolute():
            path = Path.cwd() / path
    try:
        # Keep the lexical absolute path.  Resolving here would erase the
        # evidence that the configured root itself is a symlink/junction.
        return Path(os.path.abspath(path))
    except (OSError, RuntimeError, ValueError):
        raise SnapshotError("invalid_export_dir", "导出目录配置无效") from None


def _validate_format(value: Any) -> str:
    if not isinstance(value, str) or value not in ("json", "csv"):
        raise SnapshotError("invalid_format", "format 必须是 json 或 csv")
    return value


def _validate_filename(filename: Any, format_name: str) -> str:
    if not isinstance(filename, str) or not filename:
        raise SnapshotError("invalid_filename", "filename 必须是非空单文件名")
    # Do not silently trim user input: trailing dots/spaces are specifically
    # unsafe on Windows, and leading whitespace makes the requested name
    # ambiguous in diagnostics.
    if filename != filename.strip():
        raise SnapshotError("unsafe_filename", "filename 不能以空白开头或结尾")
    if filename in (".", ".."):
        raise SnapshotError("unsafe_filename", "filename 不是合法单文件名")
    try:
        filename_length = len(filename.encode("utf-8"))
    except UnicodeEncodeError:
        raise SnapshotError("unsafe_filename", "filename 含无效字符") from None
    if filename_length > 255:
        raise SnapshotError("unsafe_filename", "filename 过长")
    if any(ord(char) < 32 or ord(char) == 127 for char in filename):
        raise SnapshotError("unsafe_filename", "filename 含控制字符")
    if any(char in _WINDOWS_INVALID_CHARS for char in filename):
        raise SnapshotError(
            "unsafe_filename", "filename 不能含路径分隔符、通配符或备用数据流"
        )

    path = Path(filename)
    if path.is_absolute() or path.name != filename or len(path.parts) != 1:
        raise SnapshotError("unsafe_filename", "filename 必须是单文件名")
    if filename.endswith((".", " ")):
        raise SnapshotError("unsafe_filename", "filename 不能以点或空格结尾")
    device_stem = filename.split(".", 1)[0].rstrip(" ")
    if _WINDOWS_DEVICE_RE.fullmatch(device_stem):
        raise SnapshotError("unsafe_filename", "filename 使用了设备保留名")
    if path.suffix.lower() != "." + format_name:
        raise SnapshotError(
            "filename_extension_mismatch", "filename 扩展名必须匹配 format"
        )
    return filename


def _csv_formula_guard(value: str) -> tuple[str, bool]:
    if not value:
        return value, False
    if value[0] in "\t\r\n":
        return "'" + value, True
    stripped = value.lstrip()
    if stripped and stripped[0] in _FORMULA_PREFIXES:
        return "'" + value, True
    return value, False


def _serialise_rows(
    rows: list[dict[str, Any]], format_name: str
) -> tuple[bytes, int]:
    if format_name == "json":
        return _compact_json_bytes(rows), 0

    buffer = io.StringIO(newline="")
    writer = csv.writer(
        buffer,
        delimiter=",",
        quotechar='"',
        doublequote=True,
        quoting=csv.QUOTE_MINIMAL,
        lineterminator="\r\n",
    )
    writer.writerow(EXPORT_COLUMNS)
    escaped_cells = 0
    for row in rows:
        values: list[str] = []
        for column in EXPORT_COLUMNS:
            value = row[column]
            if column == "book_id":
                # Book IDs are validated decimal text and are never formula
                # escaped.  csv.writer still applies ordinary quoting if ever
                # needed.
                values.append(value if value is not None else "")
            elif value is None:
                values.append("")
            elif isinstance(value, str):
                safe, escaped = _csv_formula_guard(value)
                escaped_cells += int(escaped)
                values.append(safe)
            else:
                values.append(str(value))
        writer.writerow(values)
    return b"\xef\xbb\xbf" + buffer.getvalue().encode("utf-8"), escaped_cells


class ExportStore:
    """Process-local snapshot store and atomic metadata exporter.

    ``export_dir`` may be an explicit path or ``None``.  ``None`` follows
    ``FANQIE_EXPORT_DIR`` (relative to process cwd), then falls back to the
    ``exports/`` directory beside this module.  Construction and snapshot
    creation do not create directories or files.
    """

    def __init__(
        self,
        export_dir: Any = None,
        *,
        clock: Optional[Callable[[], float]] = None,
    ):
        self.export_dir = _resolve_export_dir(export_dir)
        self._clock = clock or time.monotonic
        self._snapshots: "OrderedDict[str, _Snapshot]" = OrderedDict()
        self._lock = threading.RLock()

    def _purge_expired_locked(self, now: float) -> None:
        expired = [
            snapshot_id
            for snapshot_id, snapshot in self._snapshots.items()
            if now >= snapshot.expires_monotonic
        ]
        for snapshot_id in expired:
            self._snapshots.pop(snapshot_id, None)

    def create_snapshot(
        self,
        source: Any,
        observed_at: Any,
        rows: Any,
        partial: bool = False,
        failed_pages: Any = None,
        failed_items: Any = None,
        partial_items: Any = None,
        unknown_remaining: Any = None,
    ) -> tuple[Optional[dict[str, Any]], Optional[dict[str, str]]]:
        """Capture a whitelisted in-memory copy of ``rows``.

        Returns ``(snapshot_summary, None)`` on success and
        ``(None, {"code": ..., "message": ...})`` on expected failure.  The
        caller's rows are never mutated or truncated.
        """
        try:
            source_text = _validate_source(source)
            observed_text = _validate_observed_at(observed_at)
            if not isinstance(partial, bool):
                raise SnapshotError("invalid_partial", "partial 必须是布尔值")
            failed_pages_count = _validate_count(failed_pages, "failed_pages")
            failed_items_count = _validate_count(failed_items, "failed_items")
            partial_items_count = _validate_count(partial_items, "partial_items")
            unknown_count = _validate_unknown_remaining(unknown_remaining)

            projected = _project_rows(rows, source_text, observed_text)
            effective_partial = bool(
                partial
                or failed_pages_count
                or failed_items_count
                or partial_items_count
                or unknown_count
            )
            if effective_partial and not projected:
                raise SnapshotError(
                    "no_valid_rows", "部分结果没有可导出的有效书目，未生成快照"
                )

            try:
                size = len(_compact_json_bytes(projected))
            except (TypeError, ValueError, OverflowError):
                raise SnapshotError(
                    "invalid_data", "快照包含无法序列化的 JSON 数据"
                ) from None
            if size > MAX_SNAPSHOT_BYTES:
                raise SnapshotError(
                    "snapshot_too_large",
                    "快照紧凑 UTF-8 JSON 超过 %d MiB，未生成或截断快照"
                    % (MAX_SNAPSHOT_BYTES // (1024 * 1024)),
                )

            now_monotonic = self._clock()
            now_wall = datetime.now(timezone.utc)
            expires_wall = now_wall.timestamp() + SNAPSHOT_TTL_SECONDS
            snapshot_id = secrets.token_urlsafe(32)
            while snapshot_id in self._snapshots:
                snapshot_id = secrets.token_urlsafe(32)
            snapshot = _Snapshot(
                snapshot_id=snapshot_id,
                source=source_text,
                observed_at=observed_text,
                rows=projected,
                partial=effective_partial,
                failed_pages=failed_pages_count,
                failed_items=failed_items_count,
                partial_items=partial_items_count,
                unknown_remaining=unknown_count,
                created_at=now_wall.isoformat(timespec="seconds"),
                expires_at=datetime.fromtimestamp(
                    expires_wall, timezone.utc
                ).isoformat(timespec="seconds"),
                created_monotonic=now_monotonic,
                expires_monotonic=now_monotonic + SNAPSHOT_TTL_SECONDS,
            )
            with self._lock:
                self._purge_expired_locked(now_monotonic)
                while len(self._snapshots) >= MAX_SNAPSHOTS:
                    self._snapshots.popitem(last=False)
                self._snapshots[snapshot_id] = snapshot
            return snapshot.summary(), None
        except SnapshotError as exc:
            return None, exc.as_dict()

    def _lookup_snapshot(self, snapshot_id: Any) -> _Snapshot:
        if (
            isinstance(snapshot_id, bool)
            or not isinstance(snapshot_id, str)
            or not snapshot_id
            or len(snapshot_id) > 128
        ):
            raise SnapshotError("invalid_snapshot_id", "snapshot_id 必须是非空字符串")
        with self._lock:
            snapshot = self._snapshots.get(snapshot_id)
            if snapshot is None:
                raise SnapshotError(
                    "unknown_snapshot", "导出快照不存在、已过期或已被淘汰"
                )
            now = self._clock()
            if now >= snapshot.expires_monotonic:
                self._snapshots.pop(snapshot_id, None)
                raise SnapshotError("snapshot_expired", "导出快照已过期")
            self._purge_expired_locked(now)
            return snapshot

    def get_snapshot(self, snapshot_id: Any) -> Optional[dict[str, Any]]:
        """Return a copy of the public snapshot summary, or ``None``."""
        try:
            return self._lookup_snapshot(snapshot_id).summary()
        except SnapshotError:
            return None

    def _ensure_snapshot_valid(self, snapshot: _Snapshot) -> None:
        with self._lock:
            # Export may have started before another request evicted this
            # snapshot (8-entry LRU).  An evicted snapshot must never write a
            # file after the fact, even if its original expiry is in the future.
            if self._snapshots.get(snapshot.snapshot_id) is not snapshot:
                raise SnapshotError(
                    "unknown_snapshot", "导出快照不存在、已过期或已被淘汰")
            if self._clock() >= snapshot.expires_monotonic:
                self._snapshots.pop(snapshot.snapshot_id, None)
                raise SnapshotError("snapshot_expired", "导出快照已过期")

    def _ensure_export_dir(self) -> Path:
        def is_link(path: Path) -> bool:
            return bool(path.is_symlink()
                        or (hasattr(path, "is_junction") and path.is_junction()))

        try:
            cursor = self.export_dir
            while True:
                if is_link(cursor):
                    raise SnapshotError("unsafe_export_dir", "导出目录不能是符号链接或联接")
                if cursor.parent == cursor:
                    break
                cursor = cursor.parent
            self.export_dir.mkdir(parents=True, exist_ok=True)
            resolved = self.export_dir.resolve(strict=True)
        except SnapshotError:
            raise
        except (OSError, RuntimeError, ValueError):
            raise SnapshotError(
                "export_dir_unavailable", "导出目录不可用或不可写"
            ) from None
        if (
            os.path.normcase(str(resolved)) != os.path.normcase(str(self.export_dir))
            or is_link(self.export_dir)
            or not resolved.is_dir()
        ):
            raise SnapshotError("unsafe_export_dir", "导出目录解析结果不安全")
        return resolved

    def _validate_target(
        self, root: Path, filename: str, overwrite: bool
    ) -> Path:
        target = root / filename
        try:
            resolved = target.resolve(strict=False)
            resolved.relative_to(root)
            if resolved.parent != root:
                raise SnapshotError("unsafe_target", "导出目标越过配置目录")
            if target.is_symlink():
                raise SnapshotError("unsafe_target", "导出目标不能是符号链接")
            if not overwrite and target.exists():
                raise SnapshotError(
                    "target_exists", "目标文件已存在，未允许覆盖"
                )
        except SnapshotError:
            raise
        except (OSError, RuntimeError, ValueError):
            raise SnapshotError("unsafe_target", "导出目标路径无效") from None
        return target

    @staticmethod
    def _remove_temp(temp_name: Optional[str]) -> None:
        if not temp_name:
            return
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass
        except OSError:
            # Cleanup is best effort after a failed operation.  Normal commit
            # paths remove the temporary name before returning.
            pass

    def _write_atomic(
        self,
        target: Path,
        payload: bytes,
        overwrite: bool,
        before_commit: Optional[Callable[[], None]] = None,
    ) -> None:
        temp_name: Optional[str] = None
        fd = -1
        try:
            try:
                fd, temp_name = tempfile.mkstemp(
                    prefix=".fanqie-export-", suffix=".tmp", dir=str(target.parent)
                )
            except OSError:
                raise SnapshotError("write_failed", "无法创建导出临时文件") from None

            try:
                stream = os.fdopen(fd, "wb")
            except OSError:
                os.close(fd)
                fd = -1
                raise SnapshotError("write_failed", "无法打开导出临时文件") from None
            fd = -1
            with stream:
                written = stream.write(payload)
                if written != len(payload):
                    raise OSError("short write")
                stream.flush()
                os.fsync(stream.fileno())

            # Re-check after the potentially slow write.  os.link additionally
            # provides the race-safe no-overwrite guarantee at commit time.
            if before_commit is not None:
                before_commit()
            self._validate_target(target.parent, target.name, overwrite)
            if overwrite:
                try:
                    os.replace(temp_name, target)
                except OSError:
                    raise SnapshotError("commit_failed", "导出提交失败，原文件未改变") from None
                temp_name = None
            else:
                try:
                    os.link(temp_name, target)
                except FileExistsError:
                    raise SnapshotError(
                        "target_exists", "目标文件已存在，未允许覆盖"
                    ) from None
                except OSError:
                    raise SnapshotError("commit_failed", "导出提交失败，原文件未改变") from None
        except SnapshotError:
            raise
        except (OSError, ValueError):
            raise SnapshotError("write_failed", "导出写入失败，原文件未改变") from None
        finally:
            if fd >= 0:
                try:
                    os.close(fd)
                except OSError:
                    pass
            self._remove_temp(temp_name)

    @staticmethod
    def _public_location(target: Path) -> str:
        try:
            return target.relative_to(Path.cwd().resolve()).as_posix()
        except (OSError, RuntimeError, ValueError):
            return target.name

    def export_books(
        self,
        snapshot_id: Any,
        format: Any,
        filename: Any,
        overwrite: bool = False,
        allow_partial: bool = False,
    ) -> dict[str, Any]:
        """Atomically export a snapshot and return a path-free receipt."""
        format_name = _validate_format(format)
        filename_text = _validate_filename(filename, format_name)
        if not isinstance(overwrite, bool):
            raise SnapshotError("invalid_overwrite", "overwrite 必须是布尔值")
        if not isinstance(allow_partial, bool):
            raise SnapshotError(
                "invalid_allow_partial", "allow_partial 必须是布尔值"
            )

        snapshot = self._lookup_snapshot(snapshot_id)
        if snapshot.partial and not allow_partial:
            raise SnapshotError(
                "partial_not_allowed", "快照包含部分结果，需要显式允许后导出"
            )

        self._ensure_snapshot_valid(snapshot)
        root = self._ensure_export_dir()
        target = self._validate_target(root, filename_text, overwrite)
        payload, escaped_cells = _serialise_rows(snapshot.rows, format_name)
        self._write_atomic(
            target,
            payload,
            overwrite,
            before_commit=lambda: self._ensure_snapshot_valid(snapshot),
        )

        return {
            "filename": filename_text,
            "format": format_name,
            "rows_written": len(snapshot.rows),
            "bytes": len(payload),
            "source": snapshot.source,
            "observed_at": snapshot.observed_at,
            "partial": snapshot.partial,
            "escaped_cells": escaped_cells,
            "failed_pages": snapshot.failed_pages,
            "failed_items": snapshot.failed_items,
            "partial_items": snapshot.partial_items,
            "unknown_remaining": snapshot.unknown_remaining,
            "location": self._public_location(target),
        }


__all__ = [
    "EXPORT_COLUMNS",
    "EXPORT_DIR_ENV",
    "SNAPSHOT_TTL_SECONDS",
    "MAX_SNAPSHOTS",
    "MAX_SNAPSHOT_ROWS",
    "MAX_SNAPSHOT_BYTES",
    "SnapshotError",
    "ExportStore",
]
