#!/usr/bin/env python3
"""Persistent, single-worker background jobs for one-book TXT downloads.

This module deliberately knows nothing about the MCP or Web entry points.  The
caller resolves ``output_dir`` and supplies a factory that returns an isolated
``FanqieClient``-compatible object for each job.  The client must implement the
cooperative cancellation/commit contract described in ``JobManager``.

Only the Python standard library is used.  Job records contain metadata only:
no novel text, device identifiers, exception strings, paging state or private
output paths.
"""
from __future__ import annotations

import atexit
import copy
import datetime as _datetime
import errno
import hashlib
import json
import math
import os
import queue
import re
import secrets
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

__all__ = ["JobError", "JobManager"]

_BOOK_ID_RE = re.compile(r"^[0-9]{6,}$")
_JOB_FILE_RE = re.compile(r"^job-([A-Za-z0-9_-]+)\.json$")
_SAFE_CODE_RE = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
_TERMINAL = frozenset({
    "succeeded", "partial", "cancelled", "failed", "interrupted",
})
_NON_TERMINAL = frozenset({"queued", "running", "cancelling"})
_PUBLIC_FIELDS = (
    "job_id", "book_id", "status", "created_at", "started_at",
    "finished_at", "progress", "result", "error",
)
_RESULT_FIELDS = ("filename", "requested_range", "chapters", "missing", "bytes")
_MAX_QUEUED = 5
_MAX_TERMINAL_RECORDS = 100
_LOCK_FILE_NAME = ".scheduler.lock"


class JobError(Exception):
    """A safe, stable error suitable for returning through a tool boundary."""

    def __init__(self, code: str, message: str):
        self.code = str(code)
        self.message = str(message)
        super().__init__(self.message)

    def to_dict(self) -> Dict[str, str]:
        return {"code": self.code, "message": self.message}


class _JobCancelled(Exception):
    """Internal signal raised by ``should_cancel``."""

    code = "cancelled"


@dataclass
class _JobState:
    record: Dict[str, Any]
    lock: threading.RLock = field(default_factory=threading.RLock)
    commit_lock: threading.RLock = field(default_factory=threading.RLock)
    options: Dict[str, Any] = field(default_factory=dict)
    cancel_requested: bool = False


# ``flock``/``msvcrt.locking`` provide the cross-process guarantee.  This
# in-process set also covers platforms whose byte-range locks are per-process
# and therefore would otherwise allow two handles in one process to coexist.
_LOCAL_LOCK_KEYS: set[str] = set()
_LOCAL_LOCK_KEYS_GUARD = threading.Lock()


def _utc_now() -> str:
    return _datetime.datetime.now(_datetime.timezone.utc).isoformat(
        timespec="microseconds").replace("+00:00", "Z")


def _new_job_id() -> str:
    # 192 bits from the OS CSPRNG; not derived from a book id or timestamp.
    return "job-" + secrets.token_urlsafe(24)


def _safe_error(code: str, message: str) -> Dict[str, str]:
    return {"code": code, "message": message}


def _safe_int_or_none(value: Any) -> Optional[int]:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    return None


def _safe_filename(value: Any) -> Optional[str]:
    if not isinstance(value, str) or not value:
        return None
    # Job records never store paths.  Normalise defensively if a record was
    # edited or damaged outside this module.
    return value.replace("\\", "/").rsplit("/", 1)[-1] or None


def _safe_timestamp(value: Any) -> Optional[str]:
    if not isinstance(value, str):
        return None
    try:
        parsed = _datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return value


def _public_record(record: Dict[str, Any]) -> Dict[str, Any]:
    """Return only the documented public schema, even for damaged input."""
    out = {key: copy.deepcopy(record.get(key)) for key in _PUBLIC_FIELDS}
    for key in ("created_at", "started_at", "finished_at"):
        out[key] = _safe_timestamp(out.get(key))
    progress = out.get("progress")
    if isinstance(progress, dict):
        out["progress"] = {
            "processed": _safe_int_or_none(progress.get("processed")),
            "total": _safe_int_or_none(progress.get("total")),
        }
        if any(value is None for value in out["progress"].values()):
            out["progress"] = None
    else:
        out["progress"] = None
    result = out.get("result")
    if isinstance(result, dict):
        requested = result.get("requested_range")
        if isinstance(requested, dict):
            requested_range = {
                "start": _safe_int_or_none(requested.get("start")),
                "end": _safe_int_or_none(requested.get("end")),
            }
        else:
            requested_range = None
        out["result"] = {
            "filename": _safe_filename(result.get("filename")),
            "requested_range": requested_range,
            "chapters": _safe_int_or_none(result.get("chapters")),
            "missing": _safe_int_or_none(result.get("missing")),
            "bytes": _safe_int_or_none(result.get("bytes")),
        }
    else:
        out["result"] = None
    error = out.get("error")
    if isinstance(error, dict):
        code = error.get("code")
        code = code if isinstance(code, str) and _SAFE_CODE_RE.fullmatch(code) else "download_failed"
        out["error"] = _safe_error(code, _error_message(code))
    else:
        out["error"] = None
    return out


def _atomic_write_json(path: Path, payload: Dict[str, Any]) -> None:
    """Durably replace one JSON record without exposing a partial file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(payload, ensure_ascii=False,
                     separators=(",", ":")).encode("utf-8")
    fd, tmp_name = tempfile.mkstemp(
        prefix="." + path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(raw)
            fh.flush()
            os.fsync(fh.fileno())
        # Windows: a concurrent read-only get/list opens the tiny JSON record
        # without FILE_SHARE_DELETE, so an overlapping os.replace can fail
        # transiently with PermissionError (WinError 5/32).  Bounded retries
        # let a short reader finish without turning progress persistence into
        # a bogus cancellation or permanently poisoning storage state.
        last_error: Optional[PermissionError] = None
        for attempt in range(50):
            try:
                os.replace(tmp_name, path)
                last_error = None
                break
            except PermissionError as exc:
                last_error = exc
                time.sleep(0.01 if attempt < 10 else 0.04)
        if last_error is not None:
            raise last_error
        # Directory fsync is valuable on POSIX and harmless where unavailable.
        try:
            dir_fd = os.open(str(path.parent), os.O_RDONLY)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        except OSError:
            pass
    finally:
        try:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
        except OSError:
            pass


def _validate_book_id(book_id: Any) -> str:
    if not isinstance(book_id, str) or not _BOOK_ID_RE.fullmatch(book_id):
        raise JobError("invalid_book_id", "book_id 必须是至少 6 位的 ASCII 十进制字符串")
    return book_id


def _validate_chapter(value: Any, name: str) -> Optional[int]:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise JobError("invalid_chapter_range", "%s 必须是大于等于 1 的整数" % name)
    return value


def _validate_bool(value: Any, name: str) -> bool:
    if not isinstance(value, bool):
        raise JobError("invalid_argument", "%s 必须是布尔值" % name)
    return value


def _resolve_output_dir(output_dir: Any) -> Path:
    if output_dir is None or isinstance(output_dir, bool):
        raise JobError("invalid_output_dir", "output_dir 必须由调用方解析后传入")
    try:
        text = os.fspath(output_dir)
    except TypeError:
        raise JobError("invalid_output_dir", "output_dir 必须是有效目录路径") from None
    if isinstance(text, bytes):
        try:
            text = os.fsdecode(text)
        except Exception:
            raise JobError("invalid_output_dir", "output_dir 必须是有效目录路径") from None
    if not str(text).strip():
        raise JobError("invalid_output_dir", "output_dir 不能为空")
    try:
        path = Path(text).expanduser().resolve()
    except (OSError, RuntimeError, ValueError):
        raise JobError("invalid_output_dir", "output_dir 必须是有效目录路径") from None
    if path.exists() and not path.is_dir():
        raise JobError("invalid_output_dir", "output_dir 指向的不是目录")
    return path


def _request_key(book_id: str, start: Optional[int], end: Optional[int],
                 indent: bool, overwrite: bool, output_dir: Path) -> str:
    semantic = [
        book_id, start, end, indent, overwrite,
        os.path.normcase(str(output_dir)),
    ]
    raw = json.dumps(semantic, ensure_ascii=False,
                     separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _exception_code(exc: BaseException) -> str:
    """Map exceptions to stable codes without retaining exception text."""
    if isinstance(exc, _JobCancelled):
        return "cancelled"
    if isinstance(exc, JobError) and _SAFE_CODE_RE.fullmatch(exc.code):
        return exc.code
    if exc.__class__.__name__ == "DownloadCancelled":
        return "cancelled"
    code = getattr(exc, "code", None)
    if isinstance(code, str) and _SAFE_CODE_RE.fullmatch(code):
        if code in {"cancelled", "canceled"}:
            return "cancelled"
        return code
    if isinstance(exc, FileExistsError):
        return "target_exists"
    if isinstance(exc, PermissionError):
        return "write_failed"
    if isinstance(exc, TimeoutError):
        return "upstream_timeout"
    if isinstance(exc, ConnectionError):
        return "upstream_error"
    if isinstance(exc, OSError):
        if getattr(exc, "errno", None) == errno.ENOSPC:
            return "disk_full"
        if getattr(exc, "errno", None) in {
            errno.EACCES, errno.EROFS, errno.EISDIR, errno.ENOTDIR,
        }:
            return "write_failed"
        return "download_failed"
    # A few existing client errors have no code attribute.  Match only safe
    # category phrases; never persist the free-form exception message.
    text = str(exc).lower()
    if "文件已存在" in text or "already exists" in text:
        return "target_exists"
    if "没有取到任何章节" in text or "no chapters" in text:
        return "empty_result"
    return "download_failed"


def _error_message(code: str) -> str:
    return {
        "cancelled": "任务已取消",
        "target_exists": "目标文件已存在，未覆盖原文件",
        "write_failed": "写入失败，请检查目标目录",
        "disk_full": "磁盘空间不足，写入失败",
        "upstream_timeout": "上游请求超时，下载失败",
        "upstream_error": "上游请求失败，下载失败",
        "empty_result": "没有取到任何章节正文",
        "client_error": "创建下载客户端失败",
        "invalid_download_result": "下载结果无效，无法确认已提交文件",
        "storage_unwritable": "任务目录不可写，无法保存任务状态",
        "interrupted": "任务进程已结束，结果未知；请核对文件后手动处理",
        "download_failed": "下载失败，请稍后重试",
    }.get(code, "下载失败，请稍后重试")


class JobManager:
    """Manage persistent single-book download jobs.

    ``client_factory`` is called once in the worker thread for each job and
    must return an isolated client implementing::

        download_book(book_id, output_dir, start=None, end=None,
                      indent=True, overwrite=False, on_progress=None,
                      should_cancel=None, commit_lock=None)

    ``on_progress(processed, total)`` reports known counts.  ``should_cancel``
    takes no arguments and raises when cancellation has won.  ``commit_lock``
    is a per-job ``threading.RLock``; the client must hold it across the final
    cancellation check and atomic file commit.  It is deliberately separate
    from the record lock so cancellation and bounded close never wait on a
    blocked filesystem commit.  A successful return means the file commit
    already happened and must include ``path``, ``chapters`` and ``missing``
    (``chars`` is accepted for compatibility).
    """

    def __init__(self, root: Any, client_factory: Callable[[], Any],
                 closing_timeout: float = 5.0):
        if not callable(client_factory):
            raise JobError("invalid_argument", "client_factory 必须可调用")
        if (isinstance(closing_timeout, bool)
                or not isinstance(closing_timeout, (int, float))
                or not math.isfinite(closing_timeout)
                or closing_timeout < 0):
            raise JobError("invalid_argument", "closing_timeout 必须是非负数")
        try:
            self.root = Path(root).expanduser().resolve()
        except (OSError, RuntimeError, TypeError, ValueError):
            raise JobError("invalid_job_dir", "任务目录路径无效") from None
        self.client_factory = client_factory
        self.closing_timeout = float(closing_timeout)
        self._state_lock = threading.RLock()
        self._submit_lock = threading.Lock()
        self._jobs: Dict[str, _JobState] = {}
        self._queue: "queue.Queue[Optional[str]]" = queue.Queue()
        self._thread: Optional[threading.Thread] = None
        self._lock_fd: Optional[int] = None
        self._owns_lock = False
        self._closed = False
        self._closing = False
        self._close_owner_thread: Optional[int] = None
        self._close_returned = threading.Event()
        self._close_complete = threading.Event()
        self._storage_error: Optional[JobError] = None
        self._atexit_registered = False

        self._load_from_disk()
        try:
            self._acquire_directory_lock()
        except JobError as exc:
            if exc.code == "directory_busy":
                # Read-only observers must not interpret another live owner's
                # queued/running records as interrupted.
                self._load_from_disk()
                return
            self._storage_error = exc
            self._load_from_disk()
            return

        self._owns_lock = True
        try:
            self._check_storage_writable()
        except JobError as exc:
            self._storage_error = exc
            self._release_directory_lock()
            self._load_from_disk()
            return

        # Ownership proves that any leftover non-terminal record belongs to a
        # previous scheduler which is no longer running.  Never resume it.
        try:
            self._interrupt_leftovers()
            self._cleanup_terminal()
            self._thread = threading.Thread(
                target=self._worker_loop, name="fanqie-download-jobs", daemon=True)
            self._thread.start()
        except (JobError, RuntimeError) as exc:
            self._release_directory_lock()
            if isinstance(exc, JobError):
                self._storage_error = exc
            else:
                self._storage_error = JobError(
                    "storage_unwritable", "任务目录不可写，无法保存任务状态")
            self._load_from_disk()
            return
        try:
            atexit.register(self.close)
            self._atexit_registered = True
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Directory ownership and persistence
    # ------------------------------------------------------------------
    def _acquire_directory_lock(self) -> None:
        try:
            self.root.mkdir(parents=True, exist_ok=True)
        except OSError:
            raise JobError("storage_unwritable", "任务目录不可写，无法保存任务状态") from None
        lock_path = self.root / _LOCK_FILE_NAME
        key = os.path.normcase(str(self.root))
        fd: Optional[int] = None
        local_added = False
        try:
            fd = os.open(str(lock_path), os.O_RDWR | os.O_CREAT, 0o600)
            if os.name == "nt":
                import msvcrt
                # Windows permits locking beyond EOF, but a one-byte file makes
                # the locked range explicit and works on every supported OS.
                if os.fstat(fd).st_size == 0:
                    os.write(fd, b"\0")
                    os.fsync(fd)
                os.lseek(fd, 0, os.SEEK_SET)
                try:
                    msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                except OSError:
                    raise JobError("directory_busy", "任务目录已被其他调度者占用") from None
            else:
                import fcntl
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except OSError:
                    raise JobError("directory_busy", "任务目录已被其他调度者占用") from None
            with _LOCAL_LOCK_KEYS_GUARD:
                if key in _LOCAL_LOCK_KEYS:
                    raise JobError("directory_busy", "任务目录已被其他调度者占用")
                _LOCAL_LOCK_KEYS.add(key)
                local_added = True
            payload = json.dumps({
                "pid": os.getpid(),
                "owner": secrets.token_hex(12),
                "acquired_at": _utc_now(),
            }, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            os.ftruncate(fd, 0)
            os.lseek(fd, 0, os.SEEK_SET)
            os.write(fd, payload)
            os.fsync(fd)
            self._lock_fd = fd
            fd = None
        except JobError:
            raise
        except OSError:
            raise JobError("storage_unwritable", "任务目录不可写，无法保存任务状态") from None
        finally:
            if fd is not None:
                try:
                    os.close(fd)
                except OSError:
                    pass
            if local_added and self._lock_fd is None:
                with _LOCAL_LOCK_KEYS_GUARD:
                    _LOCAL_LOCK_KEYS.discard(key)

    def _release_directory_lock(self) -> None:
        fd = self._lock_fd
        self._lock_fd = None
        key = os.path.normcase(str(self.root))
        with _LOCAL_LOCK_KEYS_GUARD:
            _LOCAL_LOCK_KEYS.discard(key)
        if fd is None:
            self._owns_lock = False
            return
        try:
            if os.name == "nt":
                import msvcrt
                os.lseek(fd, 0, os.SEEK_SET)
                try:
                    msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
                except OSError:
                    pass
            else:
                import fcntl
                try:
                    fcntl.flock(fd, fcntl.LOCK_UN)
                except OSError:
                    pass
        finally:
            try:
                os.close(fd)
            except OSError:
                pass
            self._owns_lock = False

    def _check_storage_writable(self) -> None:
        fd = None
        tmp_name = None
        try:
            fd, tmp_name = tempfile.mkstemp(prefix=".job-write-test-", dir=str(self.root))
            with os.fdopen(fd, "wb") as fh:
                fd = None
                fh.write(b"ok")
                fh.flush()
                os.fsync(fh.fileno())
            os.unlink(tmp_name)
            tmp_name = None
        except OSError:
            raise JobError("storage_unwritable", "任务目录不可写，无法保存任务状态") from None
        finally:
            if fd is not None:
                try:
                    os.close(fd)
                except OSError:
                    pass
            if tmp_name is not None:
                try:
                    os.unlink(tmp_name)
                except OSError:
                    pass

    def _job_path(self, job_id: str) -> Path:
        return self.root / (job_id + ".json")

    def _load_from_disk(self) -> None:
        loaded: Dict[str, _JobState] = {}
        try:
            names = sorted(os.listdir(self.root))
        except OSError:
            names = []
        for name in names:
            match = _JOB_FILE_RE.fullmatch(name)
            if not match:
                continue
            job_id = "job-" + match.group(1)
            record = None
            for attempt in range(20):
                try:
                    with (self.root / name).open("r", encoding="utf-8") as fh:
                        record = json.load(fh)
                    break
                except OSError:
                    # Windows: the owner may be replacing this record at the
                    # same instant open() is called; a short retry observes
                    # either the old or the new complete record, never a
                    # transiently "missing" job.
                    time.sleep(0.005 if attempt < 10 else 0.02)
                except (ValueError, TypeError):
                    break
            if record is None:
                # Do not let a transient read failure erase an already known
                # state (or report an existing job as unknown).
                with self._state_lock:
                    previous = self._jobs.get(job_id)
                if previous is not None:
                    loaded[job_id] = previous
                continue
            if not isinstance(record, dict) or record.get("job_id") != job_id:
                continue
            if record.get("status") not in _TERMINAL | _NON_TERMINAL:
                continue
            if not isinstance(record.get("book_id"), str):
                continue
            if not _BOOK_ID_RE.fullmatch(record["book_id"]):
                continue
            if _safe_timestamp(record.get("created_at")) is None:
                continue
            # Normalise through the public schema so malformed/private fields
            # cannot survive a reload.
            clean = _public_record(record)
            loaded[job_id] = _JobState(record=clean)
        with self._state_lock:
            self._jobs = loaded

    def _persist(self, state: _JobState) -> None:
        try:
            _atomic_write_json(self._job_path(state.record["job_id"]), state.record)
        except PermissionError:
            # Sharing conflicts are transient and must not permanently lock
            # out future submissions; genuine ACL/mkdir failures surface as
            # storage_unwritable on this call and are retried next time.
            raise JobError(
                "storage_unwritable", "任务目录不可写，无法保存任务状态") from None
        except OSError:
            self._storage_error = JobError(
                "storage_unwritable", "任务目录不可写，无法保存任务状态")
            raise self._storage_error from None
        except (ValueError, TypeError):
            self._storage_error = JobError(
                "storage_unwritable", "任务状态无法序列化")
            raise self._storage_error from None

    def _interrupt_leftovers(self) -> None:
        with self._state_lock:
            states = list(self._jobs.values())
        for state in states:
            with state.lock:
                if state.record.get("status") not in _NON_TERMINAL:
                    continue
                state.cancel_requested = True
                state.record["status"] = "interrupted"
                state.record["finished_at"] = _utc_now()
                state.record["result"] = None
                state.record["error"] = _safe_error(
                    "interrupted", "任务进程已结束，结果未知；请核对文件后手动处理")
                self._persist(state)

    def _cleanup_terminal(self) -> None:
        """Keep every non-terminal record and the newest 100 terminal ones."""
        with self._state_lock:
            terminal = [state for state in self._jobs.values()
                        if state.record.get("status") in _TERMINAL]
            terminal.sort(key=lambda state: (
                str(state.record.get("created_at") or ""),
                str(state.record.get("job_id") or ""),
            ), reverse=True)
            for state in terminal[_MAX_TERMINAL_RECORDS:]:
                job_id = state.record["job_id"]
                try:
                    os.unlink(self._job_path(job_id))
                except OSError:
                    continue
                self._jobs.pop(job_id, None)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def submit(self, book_id: str, start: Optional[int] = None,
               end: Optional[int] = None, indent: bool = True,
               output_dir: Any = None, overwrite: bool = False) -> Dict[str, Any]:
        book_id = _validate_book_id(book_id)
        start = _validate_chapter(start, "start")
        end = _validate_chapter(end, "end")
        if start is not None and end is not None and start > end:
            raise JobError("invalid_chapter_range", "start 不能大于 end")
        indent = _validate_bool(indent, "indent")
        overwrite = _validate_bool(overwrite, "overwrite")
        output_path = _resolve_output_dir(output_dir)
        semantic_key = _request_key(book_id, start, end, indent, overwrite, output_path)

        # Submissions are serialized separately from foreground controls.  The
        # durable write may fsync and must not hold _state_lock, otherwise a
        # slow disk would block get/list/cancel for unrelated jobs.
        with self._state_lock:
            if self._closed or self._closing:
                raise JobError("manager_closed", "任务管理器已关闭")
        with self._submit_lock:
            with self._state_lock:
                if self._closed or self._closing:
                    raise JobError("manager_closed", "任务管理器已关闭")
                if not self._owns_lock:
                    if self._storage_error is not None:
                        raise self._storage_error
                    raise JobError("directory_busy", "任务目录已被其他调度者占用")
                if self._storage_error is not None:
                    raise self._storage_error

                for state in self._jobs.values():
                    record = state.record
                    if record.get("book_id") != book_id:
                        continue
                    if record.get("status") not in _NON_TERMINAL:
                        continue
                    state_key = state.options.get("request_key")
                    if state_key == semantic_key:
                        return _public_record(record)
                    raise JobError(
                        "duplicate_conflict",
                        "同一书号已有非终态任务，但请求参数或输出目录不同")

                queued = sum(1 for state in self._jobs.values()
                             if state.record.get("status") == "queued")
                if queued >= _MAX_QUEUED:
                    raise JobError("queue_full", "等待队列已满（最多 5 个任务）")

                job_id = _new_job_id()
                while job_id in self._jobs or self._job_path(job_id).exists():
                    job_id = _new_job_id()
                record = {
                    "job_id": job_id,
                    "book_id": book_id,
                    "status": "queued",
                    "created_at": _utc_now(),
                    "started_at": None,
                    "finished_at": None,
                    "progress": None,
                    "result": None,
                    "error": None,
                }
                state = _JobState(record=record, options={
                    "request_key": semantic_key,
                    "output_dir": output_path,
                    "start": start,
                    "end": end,
                    "indent": indent,
                    "overwrite": overwrite,
                })

            # Persist before making the job observable to the worker or caller.
            # close() sets _closing before waiting for this lock, so a submit
            # already past admission may finish and will then be cancelled by
            # the close cleanup.  New submits are rejected at admission above.
            self._persist(state)

            with self._state_lock:
                if self._closed or not self._owns_lock or self._storage_error is not None:
                    try:
                        os.unlink(self._job_path(job_id))
                    except OSError:
                        pass
                    if self._closed:
                        raise JobError("manager_closed", "任务管理器已关闭")
                    if self._storage_error is not None:
                        raise self._storage_error
                    raise JobError("directory_busy", "任务目录已被其他调度者占用")
                self._jobs[job_id] = state
                try:
                    self._queue.put(job_id)
                except Exception:
                    self._jobs.pop(job_id, None)
                    try:
                        os.unlink(self._job_path(job_id))
                    except OSError:
                        pass
                    raise
                return _public_record(record)

    def get(self, job_id: str) -> Dict[str, Any]:
        if not isinstance(job_id, str) or not job_id:
            raise JobError("unknown_job", "任务不存在")
        if not self._owns_lock or (self._closed and self._close_complete.is_set()):
            self._load_from_disk()
        with self._state_lock:
            state = self._jobs.get(job_id)
        if state is None:
            raise JobError("unknown_job", "任务不存在")
        with state.lock:
            return _public_record(state.record)

    def list(self, limit: int = 10) -> List[Dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 50:
            raise JobError("invalid_limit", "limit 必须是 1 到 50 的整数")
        if not self._owns_lock or (self._closed and self._close_complete.is_set()):
            self._load_from_disk()
        with self._state_lock:
            states = list(self._jobs.values())
        states.sort(key=lambda state: (
            str(state.record.get("created_at") or ""),
            str(state.record.get("job_id") or ""),
        ), reverse=True)
        out = []
        for state in states[:limit]:
            with state.lock:
                out.append(_public_record(state.record))
        return out

    def cancel(self, job_id: str) -> Dict[str, Any]:
        if not isinstance(job_id, str) or not job_id:
            raise JobError("unknown_job", "任务不存在")
        with self._state_lock:
            if self._closed:
                raise JobError("manager_closed", "任务管理器已关闭")
            if not self._owns_lock:
                if self._storage_error is not None:
                    raise self._storage_error
                raise JobError("directory_busy", "任务目录已被其他调度者占用")
            state = self._jobs.get(job_id)
        if state is None:
            raise JobError("unknown_job", "任务不存在")
        with state.lock:
            status = state.record.get("status")
            if status in _TERMINAL:
                return _public_record(state.record)
            if status == "cancelling":
                return _public_record(state.record)
            state.cancel_requested = True
            if status == "queued":
                state.record["status"] = "cancelled"
                state.record["finished_at"] = _utc_now()
                state.record["error"] = _safe_error("cancelled", "任务已取消")
                self._persist(state)
                self._cleanup_terminal()
            else:
                state.record["status"] = "cancelling"
                self._persist(state)
            return _public_record(state.record)

    def close(self) -> None:
        # Publish the closing state before waiting for an in-flight submit.
        # This rejects new work and keeps the worker from starting a job that
        # submit is still persisting.  The submit already past admission is
        # allowed to finish; the cleanup below then records its cancellation
        # before the directory lock is released.
        current_thread = threading.get_ident()
        with self._state_lock:
            if self._closed or self._closing:
                wait_for_close = (
                    self._close_owner_thread != current_thread
                    and threading.current_thread() is not self._thread
                )
            else:
                self._closing = True
                self._close_owner_thread = current_thread
                wait_for_close = False
        if wait_for_close:
            self._close_returned.wait()
            return
        with self._submit_lock:
            with self._state_lock:
                if self._closed:
                    close_owner = False
                    states = []
                    worker = None
                else:
                    close_owner = True
                    self._closed = True
                    states = list(self._jobs.values())
                    worker = self._thread
        if not close_owner:
            if (self._close_owner_thread != current_thread
                    and threading.current_thread() is not self._thread):
                self._close_returned.wait()
            return
        if not self._owns_lock:
            self._close_complete.set()
            self._close_returned.set()
            return

        try:
            self._finish_close(states, worker)
        finally:
            self._close_returned.set()

    def _finish_close(self, states: List[_JobState],
                      worker: Optional[threading.Thread]) -> None:
        # Stop accepting first (above), cancel queued work, then request a
        # cooperative stop from the one running job.
        for state in states:
            with state.lock:
                status = state.record.get("status")
                if status == "queued":
                    state.cancel_requested = True
                    state.record["status"] = "cancelled"
                    state.record["finished_at"] = _utc_now()
                    state.record["error"] = _safe_error("cancelled", "任务已取消")
                    try:
                        self._persist(state)
                    except JobError:
                        pass
                elif status == "running":
                    state.cancel_requested = True
                    state.record["status"] = "cancelling"
                    try:
                        self._persist(state)
                    except JobError:
                        pass

        try:
            self._queue.put(None)
        except Exception:
            pass
        if (worker is not None and worker.is_alive()
                and worker is not threading.current_thread()):
            worker.join(self.closing_timeout)

        # A client which ignores cooperative cancellation must not keep the
        # directory lock forever.  Any still-nonterminal outcome is uncertain;
        # the worker's terminal-state guard prevents a later false update.
        for state in states:
            with state.lock:
                if state.record.get("status") not in _NON_TERMINAL:
                    continue
                state.cancel_requested = True
                state.record["status"] = "interrupted"
                state.record["finished_at"] = _utc_now()
                state.record["result"] = None
                state.record["error"] = _safe_error(
                    "interrupted",
                    "任务管理器关闭时仍未退出，结果未知；请核对文件后手动处理")
                try:
                    self._persist(state)
                except JobError:
                    pass
        self._cleanup_terminal()
        commit_in_progress = False
        for state in states:
            if state.commit_lock.acquire(blocking=False):
                state.commit_lock.release()
            else:
                commit_in_progress = True
                break
        if commit_in_progress and worker is not None and worker.is_alive():
            threading.Thread(
                target=self._release_after_worker, args=(worker,),
                name="fanqie-download-jobs-close", daemon=True).start()
        elif commit_in_progress:
            # No live worker owns the commit lock.  Keep the directory lock
            # rather than permit a cross-instance target-file race; process
            # exit will release it and a later explicit close can be extended
            # by the maintainer if a foreign thread is suspected.
            pass
        else:
            self._release_directory_lock()
            self._close_complete.set()

    def _release_after_worker(self, worker: threading.Thread) -> None:
        """Release directory ownership only after a timed-out worker is done."""
        try:
            worker.join()
            self._cleanup_terminal()
            self._release_directory_lock()
            self._close_complete.set()
        except Exception:
            # Leaving the directory lock held is safer than allowing a second
            # scheduler to race a still-running commit.  Process exit releases
            # the OS lock even if this cleanup thread cannot finish.
            pass

    # ------------------------------------------------------------------
    # Worker
    # ------------------------------------------------------------------
    def _worker_loop(self) -> None:
        while True:
            job_id = self._queue.get()
            try:
                if job_id is None:
                    return
                self._run_one(job_id)
            except Exception:
                # _run_one owns per-job error handling.  Keep the scheduler
                # alive even if an unexpected integration bug escapes it.
                if job_id is not None:
                    self._fail_unexpected(job_id)
            finally:
                self._queue.task_done()

    def _run_one(self, job_id: str) -> None:
        with self._state_lock:
            state = self._jobs.get(job_id)
        if state is None:
            return
        with state.lock:
            if state.record.get("status") in _TERMINAL:
                return
            if state.cancel_requested or self._closing or self._closed:
                if state.record.get("status") == "queued":
                    state.record["status"] = "cancelled"
                    state.record["finished_at"] = _utc_now()
                    state.record["error"] = _safe_error("cancelled", "任务已取消")
                    try:
                        self._persist(state)
                    except JobError:
                        pass
                return
            state.record["status"] = "running"
            state.record["started_at"] = _utc_now()
            try:
                self._persist(state)
            except JobError:
                state.record["status"] = "failed"
                state.record["finished_at"] = _utc_now()
                state.record["error"] = _safe_error(
                    "storage_unwritable", "任务目录不可写，无法保存任务状态")
                return

        options = dict(state.options)
        output_dir = options["output_dir"]

        def on_progress(processed: Any, total: Any) -> None:
            if (isinstance(processed, bool) or not isinstance(processed, int)
                    or isinstance(total, bool) or not isinstance(total, int)
                    or processed < 0 or total < 0 or processed > total):
                return
            with state.lock:
                if state.record.get("status") not in {"running", "cancelling"}:
                    return
                state.record["progress"] = {
                    "processed": processed,
                    "total": total,
                }
                try:
                    self._persist(state)
                except JobError:
                    # Progress persistence is best effort.  A transient write
                    # problem must not turn the job into a user cancellation;
                    # the next progress callback (or terminal write) retries.
                    pass

        def should_cancel() -> None:
            with state.lock:
                if (self._closing or self._closed or state.cancel_requested
                        or state.record.get("status") in {
                            "cancelling", "cancelled", "interrupted",
                        }):
                    raise _JobCancelled()

        try:
            client = self.client_factory()
        except Exception:
            with state.lock:
                if state.record.get("status") in _TERMINAL:
                    return
                if state.cancel_requested:
                    self._finish_cancelled(state)
                else:
                    self._finish_failed(state, "client_error")
            return
        try:
            result = client.download_book(
                state.record["book_id"], str(output_dir),
                start=options["start"], end=options["end"],
                indent=options["indent"], overwrite=options["overwrite"],
                on_progress=on_progress, should_cancel=should_cancel,
                commit_lock=state.commit_lock,
            )
        except Exception as exc:
            code = _exception_code(exc)
            with state.lock:
                if state.record.get("status") in _TERMINAL:
                    return
                if code == "cancelled" or state.cancel_requested:
                    self._finish_cancelled(state)
                else:
                    self._finish_failed(state, code)
            return

        # A successful return is proof that the client committed the file.
        # Therefore it wins over a cancellation that arrived after that commit.
        with state.lock:
            if state.record.get("status") in _TERMINAL:
                return
            self._finish_success(state, result, options)

    def _finish_cancelled(self, state: _JobState) -> None:
        state.record["status"] = "cancelled"
        state.record["finished_at"] = _utc_now()
        state.record["result"] = None
        state.record["error"] = _safe_error("cancelled", "任务已取消")
        try:
            self._persist(state)
        except JobError:
            pass
        self._cleanup_terminal()

    def _finish_failed(self, state: _JobState, code: str) -> None:
        state.record["status"] = "failed"
        state.record["finished_at"] = _utc_now()
        state.record["result"] = None
        state.record["error"] = _safe_error(code, _error_message(code))
        try:
            self._persist(state)
        except JobError:
            pass
        self._cleanup_terminal()

    def _finish_success(self, state: _JobState, result: Any,
                        options: Dict[str, Any]) -> None:
        if not isinstance(result, dict):
            self._finish_failed(state, "invalid_download_result")
            return
        path_text = result.get("path")
        if not isinstance(path_text, (str, os.PathLike)) or not str(path_text):
            self._finish_failed(state, "invalid_download_result")
            return
        try:
            file_path = Path(path_text)
            if not file_path.is_file():
                self._finish_failed(state, "invalid_download_result")
                return
            filename = file_path.name
            size = file_path.stat().st_size
        except OSError:
            self._finish_failed(state, "invalid_download_result")
            return
        chapters_value = result.get("chapters")
        if isinstance(chapters_value, bool) or not isinstance(chapters_value, int):
            self._finish_failed(state, "invalid_download_result")
            return
        chapters = chapters_value
        missing_value = result.get("missing")
        if missing_value is None:
            missing = 0
        elif isinstance(missing_value, (list, tuple, set)):
            missing = len(missing_value)
        elif isinstance(missing_value, bool):
            self._finish_failed(state, "invalid_download_result")
            return
        else:
            try:
                missing = int(missing_value)
            except (TypeError, ValueError):
                self._finish_failed(state, "invalid_download_result")
                return
        if chapters < 0 or missing < 0:
            self._finish_failed(state, "invalid_download_result")
            return
        if chapters == 0:
            self._finish_failed(state, "empty_result")
            return
        state.record["status"] = "partial" if missing else "succeeded"
        state.record["finished_at"] = _utc_now()
        state.record["progress"] = {
            "processed": chapters,
            "total": chapters + missing,
        }
        state.record["result"] = {
            "filename": filename,
            "requested_range": {
                "start": options.get("start"),
                "end": options.get("end"),
            },
            "chapters": chapters,
            "missing": missing,
            "bytes": size,
        }
        state.record["error"] = None
        try:
            self._persist(state)
        except JobError:
            pass
        self._cleanup_terminal()

    def _fail_unexpected(self, job_id: str) -> None:
        with self._state_lock:
            state = self._jobs.get(job_id)
        if state is None:
            return
        with state.lock:
            if state.record.get("status") in _TERMINAL:
                return
            self._finish_failed(state, "download_failed")
