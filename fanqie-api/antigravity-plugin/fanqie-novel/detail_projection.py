#!/usr/bin/env python3
"""P2 详情字段投影与串行批量详情。

本模块只依赖标准库，不直接创建 HTTP 客户端。调用方注入现有
``FanqieClient``（或兼容替身），批量逻辑复用其 ``book_detail``：
需要点评人数/书评条数时打开 ``include_comment_summary``，由客户端走原有
SmartHot 摘要通道。每个唯一书号最多调用一次 ``book_detail``。

``deadline`` 是绝对 ``time.monotonic()`` 时间点，用于在开始下一个书号前
做合作式预算检查；它不会中断已经进入客户端调用的阻塞请求。
"""
from __future__ import annotations

import math
import re
import time
from datetime import datetime, timedelta, timezone


DEFAULT_BATCH_FIELDS = (
    "book_id",
    "title",
    "author",
    "category",
    "status",
    "score",
    "score_count",
    "comment_count",
)

_SCALE_FIELDS = (
    "word_count",
    "word_count_text",
    "read_count",
    "read_count_text",
    "read_count_all",
    "all_bookshelf_count",
    "chapter_count",
)

_TIME_FIELDS = (
    "created_at",
    "updated_at",
    "updated_at_source",
    "last_chapter_update_at",
    "first_online_at",
    "finished_at",
)

ALLOWED_FIELDS = frozenset(DEFAULT_BATCH_FIELDS + _SCALE_FIELDS + _TIME_FIELDS)
STAT_FIELDS = ("score_count", "comment_count")
_CST = timezone(timedelta(hours=8))
_BOOK_ID_RE = re.compile(r"[0-9]{6,}", re.ASCII)

__all__ = [
    "DEFAULT_BATCH_FIELDS",
    "ALLOWED_FIELDS",
    "STAT_FIELDS",
    "validate_book_ids",
    "validate_fields",
    "project_book",
    "fetch_one",
    "batch",
]


def validate_book_ids(value):
    """校验书号数组并按首次出现顺序去重。

    返回 ``(unique_ids, index_map)``。``index_map`` 的键是唯一书号，值是
    该书号在原始输入中的 0 基索引列表。数组长度按去重前计算，严格为
    1--20；书号必须是至少 6 位 ASCII 十进制字符串，不做 strip 或数字转换。
    """
    if not isinstance(value, list):
        raise ValueError("book_ids 必须是数组")
    if not 1 <= len(value) <= 20:
        raise ValueError("book_ids 必须包含 1--20 项，当前为 %d 项" % len(value))

    index_map = {}
    for index, book_id in enumerate(value):
        if not isinstance(book_id, str) or _BOOK_ID_RE.fullmatch(book_id) is None:
            raise ValueError(
                "book_ids[%d] 必须是至少 6 位的 ASCII 十进制字符串" % index)
        index_map.setdefault(book_id, []).append(index)
    return list(index_map), index_map


def validate_fields(fields, default=False):
    """校验并返回投影字段列表。

    指定字段时必须是非空、不重复且全部位于白名单中的数组。``book_id``
    始终保留；调用方未列到它时插入到首位，已列到时保持调用方顺序。
    ``default=True`` 仅在 ``fields is None`` 时返回批量默认组。
    """
    if fields is None:
        if default:
            return list(DEFAULT_BATCH_FIELDS)
        raise ValueError("fields 必须是非空数组")

    if not isinstance(fields, list):
        raise ValueError("fields 必须是数组")
    if not fields:
        raise ValueError("fields 不能为空数组")

    selected = []
    seen = set()
    for index, field in enumerate(fields):
        if not isinstance(field, str) or not field:
            raise ValueError("fields[%d] 必须是非空字段名字符串" % index)
        if field not in ALLOWED_FIELDS:
            raise ValueError("fields[%d] 不在允许字段白名单：%s" % (index, field))
        if field in seen:
            raise ValueError("fields[%d] 重复：%s" % (index, field))
        seen.add(field)
        selected.append(field)

    if "book_id" not in seen:
        selected.insert(0, "book_id")
    return selected


def project_book(book, fields):
    """只返回选中字段；缺失和空字符串转 null，数值 0 原样保留。"""
    selected = validate_fields(fields)
    source = book if isinstance(book, dict) else {}
    projected = {}
    for field in selected:
        value = source.get(field)
        projected[field] = None if value is None or value == "" else value
    return projected


def _validate_include_comments(include_comments):
    if include_comments is not None and not isinstance(include_comments, bool):
        raise ValueError("include_comments 必须是布尔值或 null")


def _validate_deadline(deadline):
    if deadline is None:
        return None
    if isinstance(deadline, bool) or not isinstance(deadline, (int, float)):
        raise ValueError("deadline 必须是 time.monotonic() 绝对秒数或 null")
    value = float(deadline)
    if not math.isfinite(value):
        raise ValueError("deadline 必须是有限数值")
    return value


def _budget_exhausted(deadline):
    return deadline is not None and time.monotonic() >= deadline


def _observed_at():
    return datetime.now(_CST).isoformat(timespec="seconds")


def _safe_exception_text(exc):
    try:
        return str(exc)
    except Exception:
        return ""


def _classify_failure(value, default_code):
    """把异常/客户端错误归类为稳定公开原因，不回显异常原文。"""
    if isinstance(value, BaseException):
        name = type(value).__name__.lower()
        if isinstance(value, TimeoutError) or "timeout" in name:
            return "timeout"
        if "identitymismatch" in name:
            return "identity_mismatch"
    text = _safe_exception_text(value) if isinstance(value, BaseException) else str(value or "")
    lowered = text.lower()
    if any(token in lowered for token in ("timeout", "timed out", "超时")):
        return "timeout"
    if (("identity" in lowered and "mismatch" in lowered)
            or ("书号" in text and "不一致" in text)):
        return "identity_mismatch"
    return default_code


def _error(code, message):
    return {"code": code, "message": message}


def _failed_item(book_id, code, message):
    return {
        "book_id": book_id,
        "input_indices": [],
        "status": "failed",
        "book": None,
        "error": _error(code, message),
    }


def _identity_matches(result, book_id):
    """核对响应身份，不能把客户端回填的请求书号当作独立证据。"""
    if not isinstance(result, dict):
        return False
    response_id = result.get("book_id")
    if not isinstance(response_id, str) or response_id != book_id:
        return False

    raw = result.get("raw")
    if isinstance(raw, dict):
        declared = [raw[key] for key in ("book_id", "bookId")
                    if raw.get(key) not in (None, "")]
        if not declared and raw.get("id") not in (None, ""):
            declared = [raw["id"]]
        if not declared:
            return False
        for value in declared:
            if not isinstance(value, str) or value != book_id:
                return False
    return True


def fetch_one(client, book_id, fields, include_comments=None,
              detail="brief", deadline=None):
    """投影一个书号，返回单项 item（``input_indices`` 由批量层填充）。

    ``include_comments=None`` 时按选中字段推导；显式 false 与统计字段冲突
    会直接拒绝。显式 true 也不会在未选统计字段时请求书评摘要。
    """
    unique_ids, _ = validate_book_ids([book_id])
    requested_id = unique_ids[0]
    selected = validate_fields(fields)
    _validate_include_comments(include_comments)
    if detail not in ("brief", "full"):
        raise ValueError("detail 必须是 brief 或 full")
    deadline = _validate_deadline(deadline)

    needs_stats = any(field in STAT_FIELDS for field in selected)
    if include_comments is False and needs_stats:
        raise ValueError("include_comments=false 与已选统计字段冲突")

    if _budget_exhausted(deadline):
        return _failed_item(
            requested_id, "budget_exhausted", "时间预算已耗尽，未开始详情请求")

    try:
        result = client.book_detail(
            requested_id, include_comment_summary=needs_stats)
    except Exception as exc:
        code = _classify_failure(exc, "upstream_error")
        messages = {
            "timeout": "详情请求超时",
            "identity_mismatch": "响应书号与请求不一致",
        }
        return _failed_item(
            requested_id, code, messages.get(code, "详情请求失败"))

    if not isinstance(result, dict):
        return _failed_item(requested_id, "invalid_response", "详情响应无效")
    if not _identity_matches(result, requested_id):
        return _failed_item(
            requested_id, "identity_mismatch", "响应书号与请求不一致")

    book_data = dict(result)
    status = "ok"
    error = None
    if needs_stats:
        comments_error = result.get("comments_error")
        missing_stats = any(
            field not in result or result.get(field) is None
            for field in selected if field in STAT_FIELDS)
        if comments_error or missing_stats:
            status = "partial"
            if comments_error:
                code = _classify_failure(comments_error, "comment_summary_error")
            else:
                code = "comment_summary_error"
            if code == "timeout":
                message = "书评统计请求超时"
            elif code == "identity_mismatch":
                message = "书评统计响应书号与请求不一致"
            else:
                message = "书评统计获取失败"
            error = _error(code, message)
            # 统计失败时不得从详情对象或旧摘要回填统计值。
            for field in STAT_FIELDS:
                book_data[field] = None

    return {
        "book_id": requested_id,
        "input_indices": [],
        "status": status,
        "book": project_book(book_data, selected),
        "error": error,
    }


def batch(client, book_ids, fields=None, include_comments=None, deadline=None):
    """串行获取唯一书号并返回完整批量结果。

    全批失败时不设置 ``isError``；该协议标记由 MCP 调用方根据失败计数添加。
    预算耗尽只影响尚未开始的书号，所有唯一书号仍各对应一个 item。
    """
    unique_ids, index_map = validate_book_ids(book_ids)
    _validate_include_comments(include_comments)
    deadline = _validate_deadline(deadline)

    if fields is None:
        selected = list(DEFAULT_BATCH_FIELDS)
        if include_comments is False:
            selected = [field for field in selected if field not in STAT_FIELDS]
    else:
        selected = validate_fields(fields)

    needs_stats = any(field in STAT_FIELDS for field in selected)
    if include_comments is False and needs_stats:
        raise ValueError("include_comments=false 与已选统计字段冲突")

    items = []
    ok_count = 0
    partial_count = 0
    failed_count = 0
    for book_id in unique_ids:
        if _budget_exhausted(deadline):
            item = _failed_item(
                book_id, "budget_exhausted", "时间预算已耗尽，未开始详情请求")
        else:
            item = fetch_one(
                client,
                book_id,
                selected,
                include_comments=include_comments,
                deadline=deadline,
            )
        item["input_indices"] = list(index_map[book_id])
        items.append(item)
        if item["status"] == "ok":
            ok_count += 1
        elif item["status"] == "partial":
            partial_count += 1
        else:
            failed_count += 1

    return {
        "source": "app_book_detail",
        "observed_at": _observed_at(),
        "requested_count": len(book_ids),
        "unique_count": len(unique_ids),
        "ok_count": ok_count,
        "partial_count": partial_count,
        "failed_count": failed_count,
        "partial": bool(partial_count or failed_count),
        "items": items,
    }
