#!/usr/bin/env python3
"""Shared bookshelf / TXT download directory resolution.

All entry points (MCP, CLI, Web, compatibility Skill) resolve their writable
directories through this module so the priority rules cannot drift:

1. an explicit argument of the entry point;
2. the shared environment variable (``FANQIE_BOOKSHELF_DIR`` /
   ``FANQIE_DOWNLOAD_DIR``);
3. the entry point's historical default.

Relative explicit arguments keep the entry point's historical meaning.  A
relative environment value is resolved against the current process working
directory (README documents that base).  Defaults are passed as absolute
paths by Web/MCP (next to their scripts) and as ``bookshelf``/``downloads``
by the CLI (current working directory), preserving the old behaviour.

Only the Python standard library is used.
"""
from __future__ import annotations

import errno
import os
import re
from pathlib import Path

BOOKSHELF_ENV = "FANQIE_BOOKSHELF_DIR"
DOWNLOAD_ENV = "FANQIE_DOWNLOAD_DIR"

__all__ = [
    "BOOKSHELF_ENV", "DOWNLOAD_ENV", "resolve_dir",
    "resolve_bookshelf_dir", "resolve_download_dir", "public_location",
    "redact_absolute_paths", "public_diagnostic_text",
]

# Public bookshelf errors are free-form exception text.  Redact filesystem
# locations only inside diagnostic fields; ordinary business metadata is not
# passed through this function.  HTTP(S) URLs stay intact, while standalone
# slash-prefixed strings are treated as paths because a local file such as
# /api/data.txt is otherwise indistinguishable from an application route.
#
# Parentheses/brackets/braces are legal path characters.  They are therefore
# included in the match, with unmatched closing delimiters preserved by the
# replacement callback so surrounding prose remains readable.
_PATH_CHARS = r"[^\r\n<>\"'`;；|，。！？、：]"
_PATH_STOP = _PATH_CHARS + "*"
_PATH_BODY = _PATH_CHARS + "+"
_UNC_SEGMENT = r"[^/\r\n<>\"'`;；|，。！？、：]+"
_PATH_CLOSE_PAIRS = {
    ")": "(", "）": "（", "]": "[", "】": "【", "}": "{",
}
_WINDOWS_ABSOLUTE_PATH = re.compile(
    r"(?i)(?<![A-Za-z0-9])(?:[A-Za-z]:[\\/]|\\\\[^\\/\r\n]+[\\/])"
    + _PATH_STOP
)
_FILE_URL_ABSOLUTE_PATH = re.compile(
    r"(?i)(?<![A-Za-z0-9])file://" + _PATH_BODY
)
_UNC_FORWARD_ABSOLUTE_PATH = re.compile(
    r"(?i)(?<![:/A-Za-z0-9_])//" + _UNC_SEGMENT + r"/" + _PATH_STOP
)
_POSIX_ABSOLUTE_PATH = re.compile(
    r"(?i)(?<![/A-Za-z0-9_])/(?!/)" + _PATH_BODY
)


def _boundary_follows(text, index):
    """Return whether text[index] can start prose after a path."""
    if index >= len(text):
        return True
    char = text[index]
    return char.isspace() or ord(char) > 127 or char in ",;:!?()[]{}（）【】"


def _suffix_has_path_separator(text, index):
    """Return whether prose-looking suffix still continues a path."""
    suffix = text[index + 1:]
    return "/" in suffix or "\\" in suffix


def _split_path_prose(text):
    """Split a matched path from trailing punctuation/explanatory prose."""
    opening_counts = {value: 0 for value in _PATH_CLOSE_PAIRS.values()}
    closing_counts = {key: 0 for key in _PATH_CLOSE_PAIRS}
    for index, char in enumerate(text):
        if char in opening_counts:
            opening_counts[char] += 1
            continue
        if char in closing_counts:
            closing_counts[char] += 1
            opening = _PATH_CLOSE_PAIRS[char]
            if (closing_counts[char] > opening_counts[opening]
                    and _boundary_follows(text, index + 1)
                    and not _suffix_has_path_separator(text, index)):
                return text[:index], text[index:]
        if (index > 0 and char in ",.!?:"
                and _boundary_follows(text, index + 1)
                and not _suffix_has_path_separator(text, index)):
            return text[:index], text[index:]
    return text, ""


def _replace_path(match):
    text, suffix = _split_path_prose(match.group(0))
    while text and text[-1] in _PATH_CLOSE_PAIRS:
        closing = text[-1]
        opening = _PATH_CLOSE_PAIRS[closing]
        if text.count(closing) <= text.count(opening):
            break
        suffix = closing + suffix
        text = text[:-1]
    return "<local-path>" + suffix


def redact_absolute_paths(value):
    """Return readable diagnostic text with local absolute paths removed.

    This is intentionally applied to error/exception/history fields, not to
    ordinary book metadata, the explicit ``download_book`` result path
    contract, or private index paths.
    """
    text = str(value)
    text = _WINDOWS_ABSOLUTE_PATH.sub(_replace_path, text)
    text = _FILE_URL_ABSOLUTE_PATH.sub(_replace_path, text)
    text = _UNC_FORWARD_ABSOLUTE_PATH.sub(_replace_path, text)
    return _POSIX_ABSOLUTE_PATH.sub(_replace_path, text)


_HTTP_URL_RE = re.compile(r"(?i)https?://[^\s<>\"'`]+")
_OPERATION_PREFIXES = (
    "保存失败", "提交离线任务失败", "下载失败", "读取失败", "写入失败",
    "历史失败", "接口错误", "执行错误", "内部错误", "参数错误",
)


def _may_contain_local_path(text):
    """Coarse privacy gate; never try to locate a path's exact end here."""
    text = str(text)
    if "\\" in text or "file:" in text.lower():
        return True
    return "/" in _HTTP_URL_RE.sub("", text)


def _operation_label(text, default):
    for prefix in _OPERATION_PREFIXES:
        if text.startswith(prefix):
            return prefix
    return default


def _exception_reason(exc):
    """Translate system exceptions without echoing their path-bearing text."""
    if isinstance(exc, FileNotFoundError):
        return "文件不存在，请检查保存位置"
    if isinstance(exc, FileExistsError):
        return "目标文件已存在，请确认是否允许覆盖"
    if isinstance(exc, PermissionError):
        return "没有写入权限，请检查保存目录"
    if isinstance(exc, IsADirectoryError):
        return "保存位置是目录，请检查路径"
    if isinstance(exc, NotADirectoryError):
        return "保存路径无效，请检查目录"
    if isinstance(exc, TimeoutError):
        return "操作超时，请稍后重试"
    if isinstance(exc, ConnectionError):
        return "网络连接失败，请稍后重试"
    reasons = {
        errno.ENOENT: "文件不存在，请检查保存位置",
        errno.EEXIST: "目标文件已存在，请确认是否允许覆盖",
        errno.EACCES: "没有写入权限，请检查保存目录",
        errno.EPERM: "没有写入权限，请检查保存目录",
        errno.ENOSPC: "磁盘空间不足，请清理空间后重试",
        errno.EROFS: "保存位置只读，请更换目录",
        errno.EISDIR: "保存位置是目录，请检查路径",
        errno.ENOTDIR: "保存路径无效，请检查目录",
        errno.ETIMEDOUT: "操作超时，请稍后重试",
        errno.ECONNREFUSED: "网络连接失败，请稍后重试",
        errno.ECONNRESET: "网络连接失败，请稍后重试",
        errno.ENETUNREACH: "网络连接失败，请稍后重试",
        errno.EHOSTUNREACH: "网络连接失败，请稍后重试",
    }
    code = getattr(exc, "errno", None)
    if code in reasons:
        return reasons[code]
    if isinstance(exc, OSError):
        return "系统文件或网络操作失败"
    return str(exc) or exc.__class__.__name__


def public_diagnostic_text(value, operation=None):
    """Return safe public diagnostics without guessing path boundaries.

    New exceptions are translated by type/errno before stringification.
    Legacy free-form diagnostics that may contain a path are replaced as a
    whole with a readable safe hint, so punctuation inside a directory name
    can never leave a private suffix behind.
    """
    default_operation = operation or "诊断信息"
    if isinstance(value, BaseException):
        reason = _exception_reason(value)
        has_path = (_may_contain_local_path(str(value))
                    or bool(getattr(value, "filename", None)))
        if has_path:
            if _may_contain_local_path(reason):
                reason = "参数或路径无效" if isinstance(value, ValueError) else "操作失败"
            return ("%s：%s；本地路径已隐藏（<local-path>）。请检查后重试。"
                    % (default_operation, reason))
        if isinstance(value, OSError):
            return "%s：%s。请检查后重试。" % (default_operation, reason)
        return "%s：%s" % (default_operation, reason)
    text = str(value)
    if not _may_contain_local_path(text):
        return text
    label = _operation_label(text, default_operation)
    return "%s：<local-path>（本地路径已隐藏，请重试或查看当前状态）" % label


def _provided(value):
    return value is not None and str(value).strip() != ""


def resolve_dir(explicit=None, env_name=None, default=None, *,
                explicit_base=None, env=None, cwd=None):
    """Return an absolute Path following explicit > env > default.

    ``explicit_base`` controls where a *relative explicit* value is anchored.
    When omitted it is the current working directory.  Relative environment
    values and relative defaults are always anchored at ``cwd`` (default:
    ``os.getcwd()``).  A missing/blank value at a level is treated as absent;
    an explicitly supplied default name such as ``"downloads"`` still wins
    over the environment because it is a concrete ``explicit`` argument.
    """
    env_map = os.environ if env is None else env
    cwd_path = Path(cwd if cwd is not None else os.getcwd()).expanduser().resolve()

    if _provided(explicit):
        path = Path(str(explicit)).expanduser()
        if path.is_absolute():
            return path.resolve()
        base = (Path(explicit_base).expanduser().resolve()
                if explicit_base is not None else cwd_path)
        return (base / path).resolve()

    if env_name:
        env_value = env_map.get(env_name)
        if _provided(env_value):
            path = Path(str(env_value)).expanduser()
            if path.is_absolute():
                return path.resolve()
            return (cwd_path / path).resolve()

    if default is None:
        raise ValueError("directory is not configured")
    path = Path(default).expanduser()
    if path.is_absolute():
        return path.resolve()
    return (cwd_path / path).resolve()


def resolve_bookshelf_dir(explicit=None, *, default, explicit_base=None,
                          env=None, cwd=None):
    """Resolve the local bookshelf directory (see :func:`resolve_dir`)."""
    return resolve_dir(explicit, BOOKSHELF_ENV, default,
                       explicit_base=explicit_base, env=env, cwd=cwd)


def resolve_download_dir(explicit=None, *, default, explicit_base=None,
                         env=None, cwd=None):
    """Resolve the TXT download directory (see :func:`resolve_dir`)."""
    return resolve_dir(explicit, DOWNLOAD_ENV, default,
                       explicit_base=explicit_base, env=env, cwd=cwd)


def public_location(path, *, base=None):
    """Return a privacy-conscious path label for tool/UI messages.

    Prefer a POSIX path relative to ``base`` (the current working directory by
    default) when the directory is inside it.  For an external directory only
    its final name is shown, avoiding absolute home/user paths in responses.
    Callers use this only for hints; authoritative filesystem paths stay in
    server-side variables and are never written into public bookshelf entries.
    """
    p = Path(path).expanduser().resolve()
    anchor = Path(base).expanduser().resolve() if base is not None else Path.cwd().resolve()
    try:
        rel = p.relative_to(anchor)
        return rel.as_posix() if rel.parts else "."
    except ValueError:
        return p.name
