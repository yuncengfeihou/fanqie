#!/usr/bin/env python3
"""番茄小说（com.dragon.read / 7.4.x）接口客户端（标准库实现）。

能力：
  * App 榜单：男频 11 榜、女频 11 榜、出版物 6 榜、礼物榜 4 项（免登录）
  * App 书城推荐：首页模块、底部 tab 推荐流（匿名 IID 签名）
  * App 分类落地页：按分类/频道分页取书，支持排序与筛选
  * Web 榜单：男/女频 × 新书榜/阅读榜 × 分类（PUA 文本自动还原）
  * Web 分类树与书库列表（PUA 文本自动还原）
  * 整本下载：复用已验证的官方阅读链（目录 -> registerkey -> batch_full）

仅用于个人学习、研究与备份。请遵守目标站点服务条款和版权要求。
"""
from __future__ import annotations

import json
import os
import re
import ssl
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

import official_api as OA
from fanqie_paths import public_diagnostic_text

# 目标 APK：com.dragon.read 7.5.1.32 (75132)。官方阅读链路的请求参数
# （official_api.py 的 74332）仍沿用已验证可用的历史签名材料，二者用途不同。
APP_TARGET_VERSION_NAME = "7.5.1.32"
APP_TARGET_VERSION_CODE = 75132
CST = timezone(timedelta(hours=8))

# 2026-12-24 新 APK 实测匿名可用的书评接口常量（UgcCommentSourceEnum /
# UgcCommentChannelEnum / UgcRelativeType / UgcCommentGroupTypeOutter / UgcSortEnum）
BOOK_COMMENT_PATH = "/novel/commentapi/comment/list/%s/v1/"
BOOK_COMMENT_SOURCE = 1            # NovelBookComment
BOOK_COMMENT_CHANNEL = 6           # NovelBookExposedBookDetail（详情页书评模块）
BOOK_COMMENT_GROUP_TYPE = 1        # UgcRelativeType.Book
BOOK_COMMENT_TYPE = 2              # UgcCommentGroupTypeOutter.Book
BOOK_COMMENT_SORTS = {"smart": 1, "latest": 3}  # 1=SmartHot；3=TimeDesc；2(TimeAsc) 服务端拒绝
APP_AID = 1967

# 新 APK 7.4.9.32 的阅读 API 网关基址（api5-normal-sinfonlinea）。
# 实测 a/c 均可用，a 的详情/书评略快；下载链路的 device/registerkey 仍使用
# official_api.HOST（c），两者分开以避免破坏已验证的签名/下载链路。
APP_HOST = "api5-normal-sinfonlinea.fqnovel.com"
WEB_HOST = "fanqienovel.com"
WEB_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
MOBILE_COVER_CDN = "https://p6-novel.byteimg.com"


class FanqieError(RuntimeError):
    """接口/解析错误。"""

    def __init__(self, message, code=None, path=None):
        super().__init__(message)
        self.code = code
        self.path = path


class IdentityMismatchError(FanqieError):
    """上游响应身份与请求目标不一致。"""


class DownloadCancelled(FanqieError):
    """后台任务在提交前协作取消。"""


class PartialPageError(FanqieError):
    """连续榜单已取得部分结果，后续页失败。"""

    def __init__(self, result, failed_page, cause):
        super().__init__("后续榜单分页失败")
        self.result = result
        self.failed_page = failed_page
        self.cause = cause


# ---------------------------------------------------------------------------
# 元数据目录（端点与算法值先在 APK 中定位，再逐项联网验证）
# ---------------------------------------------------------------------------
APP_RANK_GROUPS = {
    "male": {
        "label": "男频榜单",
        "cell_id": "7012498777642631182",
        "genre_type": 0,
        "gender_list_type": 2,
        "list_type": "daily",
    },
    "female": {
        "label": "女频榜单",
        "cell_id": "7012498777642631182",
        "genre_type": 0,
        "gender_list_type": 0,
        "list_type": "daily",
    },
    "pub": {
        "label": "出版物榜单",
        "cell_id": "6943473182519066661",
        "genre_type": 160,
        "gender_list_type": 1,
        "list_type": "daily",
    },
    "audio_male": {
        "label": "听书榜（男频）",
        "cell_id": "7012498777642631182",
        "genre_type": 1,
        "gender_list_type": 2,
        "list_type": "daily",
    },
    "audio_female": {
        "label": "听书榜（女频）",
        "cell_id": "7012498777642631182",
        "genre_type": 1,
        "gender_list_type": 0,
        "list_type": "daily",
    },
    "knowledge": {
        "label": "知识榜",
        "cell_id": "7012498777642631182",
        "genre_type": 0,
        "gender_list_type": 2,
        "list_type": "daily",
    },
    "classic": {
        "label": "经典榜",
        "cell_id": "7012498777642631182",
        "genre_type": 0,
        "gender_list_type": 2,
        "list_type": "daily",
    },
    "special": {
        "label": "特色榜",
        "cell_id": "7012498777642631182",
        "genre_type": 0,
        "gender_list_type": 2,
        "list_type": "daily",
    },
    "category": {
        "label": "分类子榜",
        "cell_id": "7012498777642631182",
        "genre_type": 0,
        "gender_list_type": 2,
        "list_type": "daily",
    },
}

APP_RANKS = [
    {"key": "app_recommend", "group": "male", "label": "推荐榜", "algo": 101},
    {"key": "app_completed", "group": "male", "label": "完本榜", "algo": 100},
    {"key": "app_chasing", "group": "male", "label": "追更榜", "algo": 109},
    {"key": "app_darkhorse", "group": "male", "label": "黑马榜", "algo": 102},
    {"key": "app_peak", "group": "male", "label": "巅峰榜", "algo": 200},
    {"key": "app_reading", "group": "male", "label": "阅读榜", "algo": 111},
    {"key": "app_reputation", "group": "male", "label": "口碑榜", "algo": 104},
    {"key": "app_highscore", "group": "male", "label": "高分榜", "algo": 115},
    {"key": "app_popular", "group": "male", "label": "人气榜", "algo": 146},
    {"key": "app_comments", "group": "male", "label": "热评榜", "algo": 110},
    {"key": "app_hotsearch", "group": "male", "label": "热搜榜", "algo": 103},
    {"key": "female_recommend", "group": "female", "label": "推荐榜", "algo": 101},
    {"key": "female_completed", "group": "female", "label": "完本榜", "algo": 100},
    {"key": "female_chasing", "group": "female", "label": "追更榜", "algo": 109},
    {"key": "female_darkhorse", "group": "female", "label": "黑马榜", "algo": 102},
    {"key": "female_peak", "group": "female", "label": "巅峰榜", "algo": 200},
    {"key": "female_reading", "group": "female", "label": "阅读榜", "algo": 111},
    {"key": "female_reputation", "group": "female", "label": "口碑榜", "algo": 104},
    {"key": "female_highscore", "group": "female", "label": "高分榜", "algo": 115},
    {"key": "female_popular", "group": "female", "label": "人气榜", "algo": 146},
    {"key": "female_comments", "group": "female", "label": "热评榜", "algo": 110},
    {"key": "female_hotsearch", "group": "female", "label": "热搜榜", "algo": 103},
    {"key": "pub_recommend", "group": "pub", "label": "推荐榜", "algo": 112},
    {"key": "pub_reading", "group": "pub", "label": "阅读榜", "algo": 113},
    {"key": "pub_classics", "group": "pub", "label": "名著榜", "algo": 114},
    {"key": "pub_favorite", "group": "pub", "label": "收藏榜", "algo": 129},
    {"key": "pub_new", "group": "pub", "label": "新书榜", "algo": 131},
    {"key": "pub_collection", "group": "pub", "label": "典藏榜", "algo": 196},
    {"key": "pub_film", "group": "pub", "label": "影视榜", "algo": 165},
    {"key": "pub_highscore", "group": "pub", "label": "出版物·高分榜", "algo": 166,
     "expected_cell_name": "高分榜"},
    {"key": "pub_rising", "group": "pub", "label": "飙升榜", "algo": 197},
    # 以下为同一 cell 上实测可用的扩展榜单（BookAlbumAlgoType 枚举）
    {"key": "audio_male_recommend", "group": "audio_male", "label": "听书·推荐榜", "algo": 105,
     "expected_cell_name": "推荐榜"},
    {"key": "audio_male_popular", "group": "audio_male", "label": "听书·热播榜", "algo": 132,
     "expected_cell_name": "热播榜"},
    {"key": "audio_male_highscore", "group": "audio_male", "label": "听书·高分榜", "algo": 133,
     "expected_cell_name": "高分榜"},
    {"key": "audio_male_completed", "group": "audio_male", "label": "听书·完本榜", "algo": 134,
     "expected_cell_name": "完本榜"},
    {"key": "audio_male_hot", "group": "audio_male", "label": "听书·听书榜", "algo": 201,
     "expected_cell_name": "听书榜"},
    {"key": "audio_female_recommend", "group": "audio_female", "label": "听书·推荐榜", "algo": 105,
     "expected_cell_name": "推荐榜"},
    {"key": "audio_female_popular", "group": "audio_female", "label": "听书·热播榜", "algo": 132,
     "expected_cell_name": "热播榜"},
    {"key": "audio_female_highscore", "group": "audio_female", "label": "听书·高分榜", "algo": 133,
     "expected_cell_name": "高分榜"},
    {"key": "audio_female_completed", "group": "audio_female", "label": "听书·完本榜", "algo": 134,
     "expected_cell_name": "完本榜"},
    {"key": "audio_female_hot", "group": "audio_female", "label": "听书·听书榜", "algo": 201,
     "expected_cell_name": "听书榜"},
    {"key": "knowledge_recommend", "group": "knowledge", "label": "知识·推荐榜", "algo": 123,
     "expected_cell_name": "推荐榜"},
    {"key": "knowledge_highscore", "group": "knowledge", "label": "知识·高分榜", "algo": 124,
     "expected_cell_name": "高分榜"},
    {"key": "knowledge_reading", "group": "knowledge", "label": "知识·阅读榜", "algo": 125,
     "expected_cell_name": "阅读榜"},
    {"key": "knowledge_rising", "group": "knowledge", "label": "知识·飙升榜", "algo": 126,
     "expected_cell_name": "飙升榜"},
    {"key": "knowledge_favorite", "group": "knowledge", "label": "知识·收藏榜", "algo": 127,
     "expected_cell_name": "收藏榜"},
    {"key": "knowledge_hotsearch", "group": "knowledge", "label": "知识·热搜榜", "algo": 128,
     "expected_cell_name": "热搜榜"},
    {"key": "knowledge2_recommend", "group": "knowledge", "label": "知识·推荐榜V2", "algo": 185,
     "expected_cell_name": "推荐榜"},
    {"key": "knowledge2_reading", "group": "knowledge", "label": "知识·阅读榜V2", "algo": 186,
     "expected_cell_name": "阅读榜"},
    {"key": "knowledge2_new", "group": "knowledge", "label": "知识·新书榜V2", "algo": 187,
     "expected_cell_name": "新书榜"},
    {"key": "classic_recommend", "group": "classic", "label": "经典·推荐榜", "algo": 179,
     "expected_cell_name": "推荐榜"},
    {"key": "classic_reading", "group": "classic", "label": "经典·阅读榜", "algo": 180,
     "expected_cell_name": "阅读榜"},
    {"key": "classic_classics", "group": "classic", "label": "经典·名著榜", "algo": 181,
     "expected_cell_name": "名著榜"},
    {"key": "classic_film", "group": "classic", "label": "经典·影视榜", "algo": 182,
     "expected_cell_name": "影视榜"},
    {"key": "classic_highscore", "group": "classic", "label": "经典·高分榜", "algo": 183,
     "expected_cell_name": "高分榜"},
    {"key": "classic_new", "group": "classic", "label": "经典·新书榜", "algo": 184,
     "expected_cell_name": "新书榜"},
    {"key": "classic2_recommend", "group": "classic", "label": "经典·推荐榜V2", "algo": 202,
     "expected_cell_name": "推荐榜"},
    {"key": "special_douyin", "group": "special", "label": "抖音榜", "algo": 156},
    # 分类子榜：108 在 category_id=0 时为空，默认按 37(穿越) 取；116/135 也支持分类过滤
    {"key": "category_new_108", "group": "category", "label": "分类·新书榜", "algo": 108,
     "expected_cell_name": "新书榜", "default_category_id": 37},
    {"key": "category_completed_116", "group": "category", "label": "分类·完本榜", "algo": 116,
     "expected_cell_name": "完本榜", "default_category_id": 37},
    {"key": "category_recommend_135", "group": "category", "label": "分类·推荐榜", "algo": 135,
     "expected_cell_name": "推荐榜", "default_category_id": 37},
]

APP_GIFT_RANKS = [
    {"key": "gift_male", "group": "gift", "label": "男频礼物榜", "rank_type": 0},
    {"key": "gift_female", "group": "gift", "label": "女频礼物榜", "rank_type": 1},
    {"key": "gift_male_book", "group": "gift", "label": "男频礼物·书籍", "rank_type": 9},
    {"key": "gift_female_book", "group": "gift", "label": "女频礼物·书籍", "rank_type": 10},
]

# --- App 7.4.9.32「完整榜单」App 对齐层（与上方旧 65 榜是不同 cell/参数） ----------
# 2026-12-31 匿名抓包 + 直连复测：/reading/bookapi/bookmall/cell/change/v1/
# 新 cell=7098235271900037133、web_page_key=common-rank-list-v1。
# 旧 APP_RANKS/APP_GIFT_RANKS 保留为“扩展/历史研究榜”，不得与新层混用。
COMPLETE_RANK_CELL_ID = "7098235271900037133"
COMPLETE_RANK_WEB_PAGE_KEY = "common-rank-list-v1"
COMPLETE_RANK_TOP_TABS = [
    {"key": "novel", "label": "小说", "genre_tab": 2},
    {"key": "pub", "label": "出版", "genre_tab": 3},
    {"key": "short_play", "label": "短剧", "genre_tab": 4},
    {"key": "comic_play", "label": "漫剧", "genre_tab": 5},
    {"key": "audio", "label": "听书", "genre_tab": 6},
    {"key": "short_story", "label": "短篇", "genre_tab": 7},
]
# 只接入小说与出版；短剧/漫剧/听书/短篇/漫画不进入小说主产品。
COMPLETE_RANK_SECTIONS = {
    "novel": {
        "label": "小说", "genre_tab": 2, "cell_gender": 2,
        "list_gender": 1, "gender_list_type": 1, "rank_sub_info_id": 2,
        "algos": [101, 100, 108, 207, 109, 102, 200, 208, 188, 111, 205],
        "names": ["推荐榜", "完本榜", "新书榜", "书友榜", "追更榜", "黑马榜", "巅峰榜", "书荒榜", "礼物榜", "阅读榜", "作者榜"],
    },
    "pub": {
        "label": "出版", "genre_tab": 3, "cell_gender": 2,
        "list_gender": 1, "gender_list_type": 1, "rank_sub_info_id": 2,
        "algos": [210, 214, 211, 196, 212, 213, 197],
        "names": ["热门榜", "热搜榜", "影视原著榜", "典藏榜", "知识榜", "名家榜", "飙升榜"],
    },
}
COMPLETE_RANKS = [
    {"key": "complete_recommend", "section": "novel", "label": "推荐榜", "algo": 101, "kind": "books"},
    {"key": "complete_completed", "section": "novel", "label": "完本榜", "algo": 100, "kind": "books"},
    {"key": "complete_new", "section": "novel", "label": "新书榜", "algo": 108, "kind": "books"},
    {"key": "complete_friends", "section": "novel", "label": "书友榜", "algo": 207, "kind": "books"},
    {"key": "complete_chasing", "section": "novel", "label": "追更榜", "algo": 109, "kind": "books"},
    {"key": "complete_darkhorse", "section": "novel", "label": "黑马榜", "algo": 102, "kind": "books"},
    {"key": "complete_peak", "section": "novel", "label": "巅峰榜", "algo": 200, "kind": "books", "nested": True},
    {"key": "complete_topic", "section": "novel", "label": "书荒榜", "algo": 208, "kind": "topics"},
    {"key": "complete_gift", "section": "novel", "label": "礼物榜", "algo": 188, "kind": "books"},
    {"key": "complete_reading", "section": "novel", "label": "阅读榜", "algo": 111, "kind": "books"},
    {"key": "complete_author", "section": "novel", "label": "作者榜", "algo": 205, "kind": "authors"},
    {"key": "complete_pub_hot", "section": "pub", "label": "热门榜", "algo": 210, "kind": "books"},
    {"key": "complete_pub_hotsearch", "section": "pub", "label": "热搜榜", "algo": 214, "kind": "books"},
    {"key": "complete_pub_film", "section": "pub", "label": "影视原著榜", "algo": 211, "kind": "books"},
    {"key": "complete_pub_classic", "section": "pub", "label": "典藏榜", "algo": 196, "kind": "books"},
    {"key": "complete_pub_knowledge", "section": "pub", "label": "知识榜", "algo": 212, "kind": "books"},
    {"key": "complete_pub_master", "section": "pub", "label": "名家榜", "algo": 213, "kind": "books"},
    {"key": "complete_pub_rising", "section": "pub", "label": "飙升榜", "algo": 197, "kind": "books"},
]
COMPLETE_RANK_KEYS = {row["key"] for row in COMPLETE_RANKS}
COMPLETE_PEAK_SUB_CELLS = ["月榜", "男生榜", "女生榜"]

# 7.5.1.32 广场（社区广场）四 tab，来自真机 bookmall/tab?from=community_square。
COMMUNITY_SQUARE_TABS = [
    {"tab_type": 40, "title": "综合", "bookstore_id": "7654541261755383870"},
    {"tab_type": 41, "title": "书荒", "bookstore_id": "7654550672733388862"},
    {"tab_type": 42, "title": "讨论", "bookstore_id": "7655600127691735102"},
    {"tab_type": 43, "title": "创作", "bookstore_id": "7655600263234863166"},
]
COMMUNITY_SQUARE_TAB_MAP = {
    str(row["tab_type"]): row["tab_type"] for row in COMMUNITY_SQUARE_TABS
}
COMMUNITY_SQUARE_TAB_MAP.update({row["title"]: row["tab_type"] for row in COMMUNITY_SQUARE_TABS})

# 7.5.1.32 单本书书圈帖子流：bookmall/cell/change?from=forum_double_col。
BOOK_CIRCLE_FEED_CELL = "7011478717935386631"
# 7.5.1.32 书圈广场 tab（forum/square）。
BOOK_CIRCLE_SQUARE_TABS = [
    {"tab_type": 1, "name": "全部圈子"},
    {"tab_type": 3, "name": "最近浏览"},
    {"tab_type": 2, "name": "我订阅的"},
]
BOOK_CIRCLE_SQUARE_TAB_MAP = {
    str(row["tab_type"]): row["tab_type"] for row in BOOK_CIRCLE_SQUARE_TABS
}
BOOK_CIRCLE_SQUARE_TAB_MAP.update(
    {row["name"]: row["tab_type"] for row in BOOK_CIRCLE_SQUARE_TABS})
BOOK_CIRCLE_TABS = {
    "recommend": {"label": "推荐", "tab_type": 54},
    "creation": {"label": "创作", "tab_type": 50},
    "author": {"label": "作者下场", "tab_type": 51},
}
BOOK_CIRCLE_TAB_MAP = {
    "recommend": "recommend", "推荐": "recommend",
    "creation": "creation", "创作": "creation",
    "author": "author", "作者下场": "author",
}
BOOK_CIRCLE_SORTS = {
    "common": {"label": "综合", "selected_items": "recommend_common"},
    "hot": {"label": "最热", "selected_items": "recommend_hot"},
    "new": {"label": "最新", "selected_items": "recommend_create_time"},
}
BOOK_CIRCLE_SORT_MAP = {
    "common": "common", "综合": "common",
    "hot": "hot", "最热": "hot",
    "new": "new", "最新": "new",
}

APP_TAB_TYPES = {
    "推荐": 2, "2": 2,
    "小说": 25, "25": 25,
    "经典": 11, "11": 11,
    "知识": 12, "12": 12,
    "听书": 5, "5": 5,
    "看剧": 8, "8": 8,
    "视频": 16, "16": 16,
    "短篇": 103, "103": 103,
    "漫画": 9, "9": 9,
    "新书": 31, "31": 31,
    "商城": 15, "15": 15,
}

APP_SORTS = {
    "default": 0, "0": 0, "综合": 0,
    "hot": 24, "24": 24, "热门": 24,
    "new": 76, "76": 76, "最新": 76,
    "score": 12, "12": 12, "评分": 12,
}
APP_BOOK_STATUS = {
    "all": "2", "2": "2", "全部": "2",
    "completed": "0", "0": "0", "完结": "0", "已完结": "0",
    "ongoing": "1", "1": "1", "连载": "1", "连载中": "1",
    "updated": "3", "3": "3", "今日更新": "3",
}
APP_WORD_NUMBER = {
    "all": "0", "0": "0", "全部": "0",
    "u100": "1", "1": "1", "100万字以下": "1",
    "100-300": "2", "2": "2", "100万-300万": "2",
    "300plus": "3", "3": "3", "300万以上": "3",
}
WEB_SORTS = {
    "hot": 0, "0": 0, "最热": 0,
    "new": 1, "1": 1, "最新": 1,
    "word": 2, "2": 2, "字数": 2,
}


def parse_rank_cell_url(cell_url):
    """解析榜单 cell_url 内嵌的 rank-list H5 参数（分类列表/主榜与子榜算法）。"""
    if not cell_url:
        return {"categories": [], "main_algos": [], "sub_algos": [], "cell_gender": None}
    outer = parse_qs(urlsplit(str(cell_url)).query)
    inner = (outer.get("url") or [""])[0]
    if not inner:
        return {"categories": [], "main_algos": [], "sub_algos": [], "cell_gender": None}
    q = parse_qs(urlsplit(inner).query)

    def split_list(key):
        values = q.get(key) or []
        return [x for x in (values[0].split(",") if values else []) if x != ""]

    ids = split_list("category_ids")
    names = split_list("category_names")
    categories = []
    for index, cid in enumerate(ids):
        name = names[index] if index < len(names) else ""
        categories.append({
            "category_id": int(cid) if cid.lstrip("-").isdigit() else cid,
            "name": name,
        })

    def pairs(ids_key, names_key):
        raw_ids = split_list(ids_key)
        raw_names = split_list(names_key)
        out = []
        for index, algo in enumerate(raw_ids):
            out.append({
                "algo_type": int(algo) if algo.lstrip("-").isdigit() else algo,
                "name": raw_names[index] if index < len(raw_names) else "",
            })
        return out

    return {
        "categories": categories,
        "main_algos": pairs("main_algo_type", "main_algo_name"),
        "sub_algos": pairs("sub_algo_type", "sub_algo_name"),
        "cell_gender": (q.get("cell_gender") or [None])[0],
    }


def parse_gender(value, allow_neutral=True):
    s = str(value).strip().lower()
    if s in ("1", "m", "male", "男", "男生", "男频", "男频榜单"):
        return 1
    if s in ("0", "f", "female", "女", "女生", "女频", "女频榜单"):
        return 0
    if allow_neutral and s in ("2", "n", "neutral", "all", "pub", "publication", "出版", "全部"):
        return 2
    raise ValueError("性别参数应为 male/1 或 female/0" + (" 或 neutral/2" if allow_neutral else ""))


def parse_tagged_enum(value, mapping, name):
    key = str(value).strip().lower()
    if key in mapping:
        return mapping[key]
    # Chinese labels may contain uppercase or spaces
    for label, result in mapping.items():
        if isinstance(label, str) and label.lower() == key:
            return result
    raise ValueError("无效的%s：%s（可用：%s）" % (
        name, value, " / ".join(sorted({str(k) for k in mapping if not str(k).isdigit()}, key=len))))


# ---------------------------------------------------------------------------
# PUA 文本解码（网页榜单与书库各一套表）
# ---------------------------------------------------------------------------
_PUA_TABLES = None


def _pua_tables():
    global _PUA_TABLES
    if _PUA_TABLES is None:
        raw = json.loads(
            (Path(__file__).resolve().with_name("pua_tables.json")).read_text(encoding="utf-8"))
        _PUA_TABLES = {
            kind: {int(cp): ch for cp, ch in table.items()}
            for kind, table in raw.items()
        }
    return _PUA_TABLES


def decode_pua(text, kind="web"):
    if not isinstance(text, str) or not text:
        return text
    table = _pua_tables()[kind]
    return "".join(table.get(ord(ch), ch) for ch in text)


def pua_count(text):
    if not isinstance(text, str):
        return 0
    return sum(1 for ch in text if 0xE000 <= ord(ch) <= 0xF8FF)


# ---------------------------------------------------------------------------
# 通用小工具
# ---------------------------------------------------------------------------
def to_int(value, default=None):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def first_value(mapping, *keys, default=""):
    for key in keys:
        value = mapping.get(key)
        if value not in (None, ""):
            return value
    return default


def parse_timestamp(value):
    """把秒/毫秒时间戳或 ISO 时间统一成 Unix 秒；空值/0/非法值返回 None。"""
    if value in (None, "", 0, "0"):
        return None
    if isinstance(value, (int, float)):
        number = float(value)
    else:
        text = str(value).strip()
        if not text:
            return None
        if re.fullmatch(r"-?\d+(?:\.\d+)?", text):
            number = float(text)
        else:
            try:
                parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
            except ValueError:
                return None
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=CST)
            return int(parsed.timestamp())
    if number <= 0:
        return None
    if number > 1e12:  # 毫秒时间戳
        number /= 1000.0
    return int(number)


def format_timestamp(value, with_timezone=True):
    """把任意支持的时间值格式化为东八区 ISO 8601；未知返回空串。"""
    ts = parse_timestamp(value)
    if ts is None:
        return ""
    dt = datetime.fromtimestamp(ts, CST)
    return dt.isoformat(timespec="seconds") if with_timezone else dt.strftime("%Y-%m-%d %H:%M:%S")


def _earliest_channel_time(value):
    """first_online_time 是渠道->秒时间戳的 JSON 映射，取最早渠道时间。"""
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            value = json.loads(text)
        except ValueError:
            return parse_timestamp(text)
    if isinstance(value, dict):
        stamps = [parse_timestamp(v) for v in value.values()]
        stamps = [s for s in stamps if s is not None]
        return min(stamps) if stamps else None
    return parse_timestamp(value)


def book_time_fields(raw):
    """从 App 详情原始字段提取创建/最近更新/末章更新/完结时间（带来源标记）。"""
    if not isinstance(raw, dict):
        raw = {}
    created_ts = parse_timestamp(raw.get("create_time"))
    last_publish_ts = parse_timestamp(raw.get("last_publish_time"))
    last_chapter_ts = parse_timestamp(raw.get("last_chapter_update_time"))
    # App 详情“最近更新”使用 last_publish_time；缺失时回退末章更新时间并标明来源。
    updated_ts = last_publish_ts if last_publish_ts is not None else last_chapter_ts
    updated_source = ("last_publish_time" if last_publish_ts is not None else
                      ("last_chapter_update_time" if last_chapter_ts is not None else ""))
    first_online_ts = _earliest_channel_time(raw.get("first_online_time"))
    finished_ts = parse_timestamp(raw.get("creation_latest_finish_time"))
    return {
        "created_at": format_timestamp(created_ts),
        "created_at_ts": created_ts,
        "updated_at": format_timestamp(updated_ts),
        "updated_at_ts": updated_ts,
        "updated_at_source": updated_source,
        "last_publish_time": raw.get("last_publish_time") if raw.get("last_publish_time") not in (None, "") else "",
        "last_publish_at": format_timestamp(last_publish_ts),
        "last_chapter_update_at": format_timestamp(last_chapter_ts),
        "last_chapter_update_at_ts": last_chapter_ts,
        "first_online_at": format_timestamp(first_online_ts),
        "first_online_at_ts": first_online_ts,
        "finished_at": format_timestamp(finished_ts),
        "finished_at_ts": finished_ts,
    }


def normalize_cover(*values):
    for value in values:
        if not value:
            continue
        text = str(value)
        match = re.search(r"(novel-(?:pic(?:-r)?|static|images)/[^~?#]+)", text)
        if match:
            return MOBILE_COVER_CDN + "/" + match.group(1) + "~tplv-shrink:320:0.image"
        if text.startswith("http://") or text.startswith("https://"):
            return text
    return ""


def dedupe_books(books):
    seen = set()
    result = []
    for book in books:
        book_id = str(book.get("book_id") or "")
        if not book_id or book_id in seen:
            continue
        seen.add(book_id)
        result.append(book)
    return result


def normalize_book(raw, rank=None, decoder=None):
    """把 App / Web 书籍对象统一成一套字段。"""
    if not isinstance(raw, dict):
        return None
    raw = dict(raw)
    if decoder is not None:
        for key in (
            "book_name", "bookName", "author", "abstract", "read_count", "readCount",
            "read_cnt_text", "readCountText", "word_number", "wordNumber", "word_count",
            "wordCount", "category", "tags",
        ):
            value = raw.get(key)
            if isinstance(value, str):
                raw[key] = decoder(value)

    book_id = first_value(raw, "book_id", "bookId", "id")
    title = first_value(raw, "book_name", "bookName", "title")
    if not book_id or not title:
        return None

    creation_status = first_value(raw, "creation_status", "creationStatus")
    if creation_status != "":
        status_text = {"0": "已完结", "1": "连载中", "2": "已下架"}.get(
            str(creation_status), str(creation_status))
    else:
        status_raw = first_value(raw, "status")
        status_text = {"0": "连载中", "1": "已完结", "2": "已下架"}.get(
            str(status_raw), str(status_raw)) if status_raw != "" else ""

    word_raw = first_value(raw, "word_number", "wordNumber", "word_count", "wordCount")
    word_int = to_int(word_raw)
    word_text = str(word_raw) if word_raw != "" else ""
    if word_int is not None:
        word_text = str(word_int)

    read_raw = first_value(raw, "read_count", "readCount")
    read_int = to_int(read_raw)
    read_count = str(read_int) if read_int is not None else str(read_raw)
    read_text = first_value(raw, "read_cnt_text", "read_cnt_text_v2", "readCountText")
    if not read_text and read_raw != "" and read_int is None:
        read_text = str(read_raw)

    score = first_value(raw, "score")
    tags = first_value(raw, "tags", "pure_category_tags")
    if isinstance(tags, list):
        tags = ",".join(str(x) for x in tags)

    cover = normalize_cover(
        first_value(raw, "thumb_url", "thumbUrl", "thumb_uri", "thumbUri"),
        first_value(raw, "detail_page_thumb_url"),
        first_value(raw, "expand_thumb_url"),
    )

    book = {
        "book_id": str(book_id),
        "title": str(title),
        "author": str(first_value(raw, "author", "author_name")),
        "category": str(first_value(raw, "category")),
        "abstract": str(first_value(raw, "abstract", "book_abstract")),
        "status": status_text,
        "creation_status": str(creation_status) if creation_status != "" else "",
        "word_count": word_int,
        "word_count_text": word_text,
        "score": str(score) if score != "" else "",
        "read_count": read_count,
        "read_count_text": str(read_text),
        "tags": str(tags),
        "cover": cover,
    }
    if rank is not None:
        book["rank"] = rank
    return book


def normalize_comment(item):
    """把 App 书评列表的 data_list[] 项归一化为可展示的书评字段。

    保留原始分数/时间/互动数字；缺失字段返回 None/空串而不猜测。
    """
    if not isinstance(item, dict):
        return None
    comment = item.get("comment")
    if not isinstance(comment, dict):
        return None
    common = comment.get("common") if isinstance(comment.get("common"), dict) else {}
    content = common.get("content") if isinstance(common.get("content"), dict) else {}
    user_info = common.get("user_info") if isinstance(common.get("user_info"), dict) else {}
    base_info = user_info.get("base_info") if isinstance(user_info.get("base_info"), dict) else {}
    expand = comment.get("expand") if isinstance(comment.get("expand"), dict) else {}
    stat = comment.get("stat") if isinstance(comment.get("stat"), dict) else {}
    action = comment.get("user_action") if isinstance(comment.get("user_action"), dict) else {}
    comment_id = str(first_value(comment, "comment_id", "commentId"))
    if not comment_id:
        return None
    text = content.get("text")
    if text is None:
        text = ""
    elif not isinstance(text, str):
        text = str(text)
    score_raw = first_value(expand, "score")
    created_ts = parse_timestamp(common.get("create_timestamp", common.get("createTimestamp")))
    return {
        "comment_id": comment_id,
        "text": text,
        "score": str(score_raw) if score_raw != "" else "",
        "score_value": to_int(score_raw),
        "score_suffix_text": str(first_value(expand, "score_suffix_text", "scoreSuffixText")),
        "created_at": format_timestamp(created_ts),
        "created_ts": created_ts,
        "user_id": str(first_value(base_info, "user_id", "userId") or first_value(user_info, "user_id", "userId")),
        "user_name": str(first_value(base_info, "user_name", "userName")),
        "user_avatar": str(first_value(base_info, "user_avatar", "userAvatar")),
        "user_description": str(first_value(base_info, "description")),
        "digg_count": to_int(stat.get("digg_count")),
        "reply_count": to_int(stat.get("reply_count")),
        "forwarded_count": to_int(stat.get("forwarded_count")),
        "read_duration_ms": to_int(stat.get("read_duration")),
        "read_book_count": to_int(stat.get("read_book_count")),
        "show_pv": to_int(stat.get("show_pv")),
        "is_author_stick": bool(action.get("is_author_stick")),
        "user_digg": bool(action.get("user_digg")),
        "user_disagree": bool(action.get("user_disagree")),
        "reply_show_count": to_int(expand.get("reply_show_count")),
    }


def normalize_topic_post(item):
    """书荒话题帖子（novel_comment/topic 的 comment[]）归一化；字段扁平，口径与书评不同。"""
    if not isinstance(item, dict):
        return None
    comment_id = str(first_value(item, "comment_id", "commentId") or "")
    if not comment_id:
        return None
    user_info = item.get("user_info") if isinstance(item.get("user_info"), dict) else {}
    created_ts = parse_timestamp(item.get("create_timestamp", item.get("createTimestamp")))
    text = item.get("text")
    if text is None:
        text = ""
    elif not isinstance(text, str):
        text = str(text)
    related = []
    for raw in item.get("book_info_list") or []:
        book = normalize_book(raw)
        if book:
            related.append(book)
    return {
        "comment_id": comment_id,
        "topic_id": str(first_value(item, "group_id") or ""),
        "text": text,
        "user_id": str(first_value(user_info, "user_id") or ""),
        "user_name": str(first_value(user_info, "user_name") or ""),
        "user_avatar": str(first_value(user_info, "user_avatar") or ""),
        "created_at": format_timestamp(created_ts),
        "created_ts": created_ts,
        "digg_count": to_int(item.get("digg_count")),
        "reply_count": to_int(item.get("reply_count")),
        "forwarded_count": to_int(item.get("forwarded_count")),
        "show_pv": to_int(item.get("show_pv")),
        "read_book_count_tip": str(item.get("read_book_count_tip") or ""),
        "related_books": related[:2],
    }


def safe_filename(name, max_len=80):
    text = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", str(name)).strip().rstrip(". ")
    if not text:
        text = "book"
    if text.upper().split(".")[0] in {
        "CON", "PRN", "AUX", "NUL",
        "COM1", "COM2", "COM3", "COM4", "COM5", "COM6", "COM7", "COM8", "COM9",
        "LPT1", "LPT2", "LPT3", "LPT4", "LPT5", "LPT6", "LPT7", "LPT8", "LPT9",
    }:
        text = "_" + text
    return text[:max_len].rstrip(". ") or "book"


def _collect_raw_books(node, acc):
    if isinstance(node, dict):
        if (node.get("book_id") or node.get("bookId")) and (
            node.get("book_name") or node.get("bookName") or node.get("title")
        ):
            acc.append(node)
            return
        for value in node.values():
            _collect_raw_books(value, acc)
    elif isinstance(node, list):
        for value in node:
            _collect_raw_books(value, acc)


def _content_materials(content):
    """Return (texts, images, book_card_ids) from a UGC content JSON string/dict."""
    if isinstance(content, dict):
        obj = content
    elif isinstance(content, str) and content.strip():
        try:
            obj = json.loads(content)
        except Exception:
            return [], [], []
    else:
        return [], [], []
    if not isinstance(obj, dict):
        return [], [], []
    texts, images, book_ids = [], [], []
    for material in obj.get("materials") or []:
        if not isinstance(material, dict):
            continue
        kind = str(material.get("type") or "")
        data = material.get("data") or {}
        if not isinstance(data, dict):
            continue
        if kind == "img":
            url = data.get("web_url") or data.get("expand_web_url") or data.get("url")
            if url:
                images.append(normalize_cover(url))
        elif kind == "book_card_id":
            bid = data.get("book_card_id")
            if bid:
                book_ids.append(str(bid))
        else:
            text = data.get("text") or data.get("content")
            if text:
                texts.append(str(text))
    return texts, [u for u in images if u][:9], book_ids


def _normalize_ugc_author(user_info):
    if not isinstance(user_info, dict):
        return None
    name = first_value(user_info, "user_name", "name", "nickname")
    avatar = normalize_cover(first_value(user_info, "user_avatar", "avatar", "avatar_url"))
    if not name and not avatar:
        return None
    return {
        "name": str(name or ""),
        "avatar": avatar,
        "is_author": bool(user_info.get("is_author")),
    }


def normalize_ugc_group(group):
    if not isinstance(group, dict):
        return None
    books = []
    for raw in group.get("book_list") or []:
        try:
            book = normalize_book(raw)
        except Exception:
            book = None
        if book:
            books.append(book)
    books = dedupe_books(books)
    title = str(first_value(group, "title", "name") or "")
    if not title and not books:
        return None
    return {
        "booklist_id": str(first_value(group, "booklist_id", "id", "group_id") or ""),
        "title": title,
        "desc": str(first_value(group, "desc", "description") or ""),
        "booklist_type": group.get("booklist_type"),
        "schema": str(group.get("schema") or ""),
        "icon": normalize_cover(first_value(group, "icon_url", "cover", "icon")),
        "books": books,
        "recommend_reasons": group.get("recommend_reasons") or [],
    }


def normalize_ugc_post(item, groups=None):
    if not isinstance(item, dict):
        return None
    post_id = str(first_value(item, "post_id", "postId", "id") or "")
    if not post_id:
        return None
    texts, images, book_ids = _content_materials(item.get("content"))
    text = str(first_value(item, "pure_content", "text", "content_text") or "")
    if not text:
        text = "\n".join(texts)
    title = str(item.get("title") or "")
    related_books = []
    cards = item.get("book_card")
    if isinstance(cards, dict):
        cards = [cards]
    for raw in cards or []:
        try:
            book = normalize_book(raw)
        except Exception:
            book = None
        if book:
            related_books.append(book)
    if not related_books and book_ids:
        related_books = [{"book_id": bid} for bid in book_ids[:3]]
    related_books = dedupe_books(related_books)[:3]
    group_items = []
    for raw in groups if groups is not None else (item.get("book_group_list") or []):
        group = normalize_ugc_group(raw)
        if group:
            group_items.append(group)
    created_ts = parse_timestamp(first_value(item, "create_time", "created_at", "createTime"))
    return {
        "post_id": post_id,
        "title": title,
        "text": text,
        "author": _normalize_ugc_author(item.get("user_info")),
        "digg_count": to_int(first_value(item, "digg_cnt", "digg_count", "like_count")),
        "reply_count": to_int(first_value(item, "reply_cnt", "reply_count", "comment_count")),
        "favorite_count": to_int(first_value(item, "favorite_cnt", "favorite_count")),
        "share_count": to_int(first_value(item, "share_cnt", "share_count")),
        "show_pv": to_int(first_value(item, "show_pv", "view_count")),
        "has_digg": bool(item.get("has_digg")),
        "created_ts": created_ts,
        "created_at": format_timestamp(created_ts) if created_ts is not None else "",
        "book_id": str(first_value(item, "book_id", "bookId") or ""),
        "relative_id": str(first_value(item, "relative_id", "relativeId") or ""),
        "relative_type": item.get("relative_type"),
        "post_type": item.get("post_type"),
        "content_type": first_value(item, "ContentType", "content_type") or None,
        "tags": item.get("tags") or [],
        "cover": normalize_cover(item.get("cover_url") or item.get("cover")),
        "images": images,
        "related_books": related_books,
        "book_groups": group_items,
        "schema": str(item.get("schema") or ""),
    }


def normalize_ugc_topic(item):
    if not isinstance(item, dict):
        return None
    topic = item.get("topic_data") if isinstance(item.get("topic_data"), dict) else item
    desc = item.get("topic_desc") if isinstance(item.get("topic_desc"), dict) else {}
    topic_id = str(first_value(topic, "topic_id", "topicId") or first_value(desc, "topic_id") or first_value(item, "topic_id") or "")
    title = str(first_value(item, "title") or first_value(desc, "topic_title") or first_value(topic, "title") or "")
    if not topic_id and not title:
        return None
    texts, images, _ = _content_materials(desc.get("topic_content"))
    text = str(first_value(desc, "topic_content_text", "desc", "description") or "")
    if not text:
        text = "\n".join(texts)
    return {
        "topic_id": topic_id,
        "title": title,
        "text": text,
        "url": str(first_value(desc, "topic_schema", "schema") or first_value(item, "url") or ""),
        "picture": normalize_cover(first_value(item, "picture") or first_value(desc, "topic_cover") or (images[0] if images else "")),
        "comment_count": to_int(first_value(desc, "comment_count", "commentCount")),
        "visit_count": to_int(first_value(desc, "visit_count", "visitCount")),
        "with_book_count": to_int(first_value(desc, "with_book_count", "book_count")),
        "status": desc.get("status", item.get("status")),
    }


def _extract_ugc_content(cells):
    """Collect normalized posts/topics/book groups from nested bookmall cells."""
    posts, topics, groups, modules = [], [], [], []
    seen_posts, seen_topics, seen_groups = set(), set(), set()

    def add_post(post):
        if post and post["post_id"] not in seen_posts:
            seen_posts.add(post["post_id"])
            posts.append(post)

    def add_topic(topic):
        if topic and (topic["topic_id"] or topic["title"]) not in seen_topics:
            seen_topics.add(topic["topic_id"] or topic["title"])
            topics.append(topic)

    def add_group(group):
        if group:
            key = group["booklist_id"] or group["title"] or id(group)
            if key not in seen_groups:
                seen_groups.add(key)
                groups.append(group)

    def walk(nodes):
        for cell in nodes or []:
            if not isinstance(cell, dict):
                continue
            name = cell.get("cell_name")
            if isinstance(name, dict):
                name = name.get("name") or ""
            children = cell.get("cell_data")
            leaf_groups = [normalize_ugc_group(g) for g in (cell.get("book_group_list") or [])]
            leaf_groups = [g for g in leaf_groups if g]
            for group in leaf_groups:
                add_group(group)
            for raw in cell.get("post_data") or []:
                add_post(normalize_ugc_post(raw, leaf_groups))
            for raw in cell.get("topic_data") or []:
                add_topic(normalize_ugc_topic(raw))
            if children:
                modules.append({
                    "cell_name": str(name or ""),
                    "cell_id": cell.get("cell_id"),
                    "show_type": cell.get("show_type"),
                    "cell_url": cell.get("cell_url"),
                    "cell_type": cell.get("cell_type"),
                    "children": len(children),
                    "post_count": len(cell.get("post_data") or []),
                    "topic_count": len(cell.get("topic_data") or []),
                    "book_group_count": len(leaf_groups),
                })
                walk(children)
            elif cell.get("post_data") or cell.get("topic_data") or leaf_groups:
                modules.append({
                    "cell_name": str(name or ""),
                    "cell_id": cell.get("cell_id"),
                    "show_type": cell.get("show_type"),
                    "cell_url": cell.get("cell_url"),
                    "cell_type": cell.get("cell_type"),
                    "children": 0,
                    "post_count": len(cell.get("post_data") or []),
                    "topic_count": len(cell.get("topic_data") or []),
                    "book_group_count": len(leaf_groups),
                })

    walk(cells)
    return {"posts": posts, "topics": topics, "book_groups": groups, "modules": modules}


def normalize_forum(forum):
    if not isinstance(forum, dict) or not forum:
        return None
    enter = forum.get("enter_msg")
    enter_msg = None
    if isinstance(enter, dict):
        enter_msg = {
            "enter_msg": enter.get("enter_msg") or "",
            "reserve_msg": enter.get("reserve_msg") or "",
            "show_red_spot": bool(enter.get("show_red_spot")),
            "items": enter.get("enter_msg_items") or [],
        }
    topic = normalize_ugc_topic(forum.get("topic")) if isinstance(forum.get("topic"), dict) else None
    return {
        "forum_id": str(first_value(forum, "forum_id", "forumId") or ""),
        "title": str(first_value(forum, "title", "name") or ""),
        "cover": normalize_cover(first_value(forum, "cover", "cover_url")),
        "join_count": to_int(first_value(forum, "join_count", "joinCount")),
        "post_count": to_int(first_value(forum, "post_count", "postCount")),
        "topic_count": to_int(first_value(forum, "topic_count", "topicCount")),
        "relative_id": str(first_value(forum, "relative_id", "relativeId") or ""),
        "relative_type": forum.get("relative_type"),
        "schema": str(forum.get("schema") or ""),
        "deleted": bool(forum.get("deleted")),
        "not_allowed_add_book": bool(forum.get("not_allowed_add_book")),
        "total_count": to_int(forum.get("total_count")),
        "last2_update_count": to_int(forum.get("last2_update_count")),
        "user_relation_type": forum.get("user_relation_type"),
        "enter_msg": enter_msg,
        "topic": topic,
    }


# ---------------------------------------------------------------------------
# 客户端
# ---------------------------------------------------------------------------
class FanqieClient:
    def __init__(self, timeout=30.0, retries=3, delay=0.5, verbose=False,
                 host=APP_HOST, web_host=WEB_HOST, cache_path=None):
        self.timeout = float(timeout)
        self.retries = max(1, int(retries))
        self.delay = float(delay)
        self.verbose = bool(verbose)
        self.host = host
        self.web_host = web_host
        self.official = OA.OfficialClient(
            timeout=self.timeout, retries=self.retries, delay=self.delay,
            verbose=self.verbose)
        if cache_path is None:
            cache_path = os.environ.get("FANQIE_DEVICE_CACHE")
        if cache_path is None:
            cache_path = Path(__file__).resolve().parent / ".cache" / "device.json"
        self.cache_path = Path(cache_path)

    # ---- 日志 / 设备 -------------------------------------------------
    def _log(self, message):
        if self.verbose:
            print("[fanqie] " + str(message), file=sys.stderr, flush=True)

    def _load_cached_device(self):
        env_did = os.environ.get("FANQIE_DEVICE_ID")
        env_iid = os.environ.get("FANQIE_INSTALL_ID")
        if env_did and env_iid:
            self.official._did, self.official._iid = str(env_did), str(env_iid)
            return True
        if not self.cache_path.is_file():
            return False
        try:
            data = json.loads(self.cache_path.read_text(encoding="utf-8"))
            did, iid = str(data["device_id"]), str(data["install_id"])
            if not did or not iid:
                return False
            self.official._did, self.official._iid = did, iid
            return True
        except (OSError, ValueError, KeyError, TypeError):
            return False

    def _save_device(self):
        data = {
            "device_id": str(self.official._did),
            "install_id": str(self.official._iid),
            "saved_at": int(time.time()),
        }
        try:
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.cache_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.cache_path)
        except OSError:
            pass

    def device(self):
        if not self._load_cached_device():
            last = None
            for attempt in range(3):
                try:
                    did, iid = self.official.device
                    self._save_device()
                    self._log("registered anonymous device %s" % did)
                    return did, iid
                except (OA.OfficialError, OSError) as exc:
                    last = exc
                    if attempt < 2:
                        time.sleep(1.0 + attempt)
            raise FanqieError("匿名设备注册失败：%s" % last)
        return self.official._did, self.official._iid

    # ---- 底层 HTTP ---------------------------------------------------
    def _app_request(self, method, path, params=None, body=None):
        """统一 App 匿名请求：GET 带 query，POST 带 JSON body（均按官方方式签名）。"""
        method = str(method or "GET").upper()
        extra = urlencode(list(params.items())) if params else ""
        raw_body = b""
        if body is not None:
            raw_body = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        last = None
        for attempt in range(self.retries):
            try:
                did, iid = self.device()
                query = OA.OfficialClient.common_query(
                    did, iid, int(time.time() * 1000))
                if extra:
                    query += "&" + extra
                # 官方 App 对 POST 也只签 query + 空 body（实测书评接口成功）；不要传 raw_body。
                headers = OA.sign_headers(query, b"", did, iid)
                if method != "GET":
                    headers = list(headers) + [("Content-Type", "application/json; charset=utf-8")]
                status, _, response_body = OA._http(
                    method, path + "?" + query, raw_body, headers,
                    host=self.host, timeout=self.timeout)
                parts = status.split()
                code = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 0
                if code != 200:
                    raise FanqieError("HTTP %s：%s" % (code or status, path), code=code, path=path)
                if not response_body:
                    raise FanqieError("接口返回空响应：%s" % path, path=path)
                try:
                    data = json.loads(response_body)
                except ValueError as exc:
                    raise FanqieError(
                        "响应不是 JSON：%s（%r）" % (path, response_body[:80]), path=path) from exc
                if isinstance(data, dict) and data.get("code") not in (0, None):
                    raise FanqieError(
                        "%s（code=%s, message=%s%s）" % (
                            path, data.get("code"), data.get("message") or "",
                            "，debug=%s" % data["debug_info"] if data.get("debug_info") else ""),
                        code=data.get("code"), path=path)
                return data
            except (OSError, ssl.SSLError, FanqieError) as exc:
                last = exc
                if self.verbose:
                    self._log("请求失败（%d/%d）：%s" % (attempt + 1, self.retries, exc))
                if attempt + 1 < self.retries:
                    time.sleep(0.8 * (attempt + 1))
        if isinstance(last, FanqieError):
            raise last
        raise FanqieError("请求失败：%s（%s）" % (path, last), path=path)

    def _app_get(self, path, params=None):
        return self._app_request("GET", path, params=params)

    def _app_post_json(self, path, body):
        return self._app_request("POST", path, body=body)

    def _web_get(self, path, params=None):
        query = urlencode(list(params.items())) if params else ""
        target = path + ("?" + query if query else "")
        last = None
        for attempt in range(self.retries):
            try:
                headers = [
                    ("User-Agent", WEB_UA),
                    ("Accept", "application/json,text/plain,*/*"),
                    ("Referer", "https://fanqienovel.com/"),
                ]
                status, _, body = OA._http(
                    "GET", target, b"", headers, host=self.web_host, timeout=self.timeout)
                parts = status.split()
                code = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 0
                if code != 200:
                    raise FanqieError("HTTP %s：%s" % (code or status, path), code=code, path=path)
                if not body:
                    raise FanqieError("接口返回空响应：%s" % path, path=path)
                try:
                    data = json.loads(body)
                except ValueError as exc:
                    raise FanqieError(
                        "响应不是 JSON：%s（%r）" % (path, body[:80]), path=path) from exc
                if isinstance(data, dict) and data.get("code") not in (0, None):
                    raise FanqieError(
                        "%s（code=%s, message=%s）" % (
                            path, data.get("code"), data.get("message") or ""),
                        code=data.get("code"), path=path)
                return data
            except (OSError, ssl.SSLError, FanqieError) as exc:
                last = exc
                if attempt + 1 < self.retries:
                    time.sleep(0.8 * (attempt + 1))
        if isinstance(last, FanqieError):
            raise last
        raise FanqieError("请求失败：%s（%s）" % (path, last), path=path)

    # ---- App 榜单 -----------------------------------------------------
    @staticmethod
    def app_rank_catalog():
        return [
            {"key": r["key"], "group": r["group"], "label": r["label"], "algo_type": r["algo"]}
            for r in APP_RANKS
        ] + [
            {"key": r["key"], "group": "gift", "label": r["label"], "rank_type": r["rank_type"]}
            for r in APP_GIFT_RANKS
        ]

    @staticmethod
    def resolve_app_rank(query, group=None):
        key = str(query).strip().lower()
        for spec in APP_RANKS + APP_GIFT_RANKS:
            if spec["key"].lower() == key:
                return spec
        matches = [s for s in APP_RANKS + APP_GIFT_RANKS if s["label"] == str(query).strip()]
        if group and group != "gift":
            preferred = [s for s in matches if s["group"] == group]
            if len(preferred) == 1:
                return preferred[0]
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            raise FanqieError(
                "榜单名称「%s」对应多个榜单（%s），请直接使用 key 或加 --group male|female|pub。" % (
                    query, ", ".join(s["key"] for s in matches)))
        raise FanqieError("未知榜单：%s（先用 ranks 查看可用 key）" % query)

    # ---- App 7.4.9.32 完整榜单（App 对齐层，新 cell） ----------------------
    @staticmethod
    def app_complete_rank_catalog():
        return [
            {
                "key": row["key"], "group": "complete_" + row["section"],
                "section": row["section"],
                "section_label": COMPLETE_RANK_SECTIONS[row["section"]]["label"],
                "label": row["label"], "algo_type": row["algo"],
                "kind": row["kind"],
                "genre_tab": COMPLETE_RANK_SECTIONS[row["section"]]["genre_tab"],
                "nested": bool(row.get("nested")),
                "baseline": row["section"] == "novel",
                "scope": "network_novel" if row["section"] == "novel" else "extension",
            }
            for row in COMPLETE_RANKS
        ]

    @staticmethod
    def resolve_complete_rank(query, section=None):
        text = str(query).strip()
        if section and section not in COMPLETE_RANK_SECTIONS:
            raise FanqieError("完整榜单分组只能是 novel 或 pub")
        key = text.lower()
        for spec in COMPLETE_RANKS:
            if spec["key"].lower() == key:
                return spec
        aliases = {"书荒": "书荒榜", "作者": "作者榜", "巅峰": "巅峰榜", "礼物": "礼物榜"}
        text = aliases.get(text, text)
        matches = [s for s in COMPLETE_RANKS if s["label"] == text]
        if section:
            matches = [s for s in matches if s["section"] == section]
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            raise FanqieError(
                "完整榜单名称「%s」对应多个榜单（%s），请直接使用 key 或加 section=novel|pub。" % (
                    query, ", ".join(s["key"] for s in matches)))
        raise FanqieError(
            "未知完整榜单：%s（完整榜单请使用 complete_* key；旧 65 榜请继续用 app_rank）" % query)

    def app_complete_rank_books(self, rank, offset=0, limit=30, sub_cell=None,
                                session_id=None, client_req_type=None):
        """App 7.4.9.32「完整榜单」单页（新 cell=7098235271900037133）。

        书籍榜读 `cell_view.cell_data[].book_data`；作者榜读 `book_data[].original_author_infos`；
        书荒榜读 `cell_data[].topic_data[].topic_desc`；巅峰榜为嵌套子榜。
        """
        spec = self.resolve_complete_rank(rank)
        offset = int(offset)
        limit = int(limit)
        if offset < 0:
            raise FanqieError("offset 必须 >= 0")
        if limit < 1:
            raise FanqieError("limit 必须 >= 1")
        section = COMPLETE_RANK_SECTIONS[spec["section"]]
        params = {
            "cell_gender": section["cell_gender"],
            "main_algo_type": ",".join(str(x) for x in section["algos"]),
            "genre_tab": section["genre_tab"],
            "gender_list_type": section["gender_list_type"],
            "change_type": 1,
            "rank_list_sub_tab_type_list": "1,2",
            "algo_type": spec["algo"],
            "web_page_version_code": 1,
            "tab_type": 2,
            "list_gender": section["list_gender"],
            "limit": limit,
            "genre_tab_name_list": "小说,出版,短剧,漫剧,听书,短篇",
            "support_gender_list": "true",
            "cell_id": COMPLETE_RANK_CELL_ID,
            "rank_sub_info_type": 0,
            "book_type": 0,
            "genre_tab_list": "2,3,4,5,6,7",
            "rank_sub_info_id": section["rank_sub_info_id"],
            "offset": offset,
            "web_page_key": COMPLETE_RANK_WEB_PAGE_KEY,
            "main_algo_name": ",".join(section["names"]),
            "list_type": "daily",
            "rank_list_style_type": 1,
            "client_req_type": 1 if offset == 0 else 2,
            "need_personal_recommend": 1,
        }
        if session_id:
            params["session_id"] = str(session_id)
        if client_req_type is not None:
            params["client_req_type"] = int(client_req_type)
        # 2026-12-31 真机抓包：巅峰榜的男生/女生子榜除了 rank_list_sub_tab_type，
        # 还必须带 specific_sub_tab_type（男生=5，女生=4）与 client_req_type=4；
        # 只传前者时服务端仍只填充月榜。App 首次进入巅峰榜也使用 client_req_type=4。
        if spec.get("nested"):
            sub_tab_type = {"男生榜": 5, "女生榜": 4}.get(str(sub_cell or "月榜"))
            if sub_tab_type:
                params["specific_sub_tab_type"] = sub_tab_type
                if client_req_type is None:
                    params["client_req_type"] = 4
        payload = self._app_get("/reading/bookapi/bookmall/cell/change/v1/", params)
        data = payload.get("data") or {}
        cell = data.get("cell_view") or {}
        cell_name = str(cell.get("cell_name") or "")
        operation = str(cell.get("cell_operation_type_text") or "")
        if cell_name != "排行榜" or (operation and "完整榜单" not in operation):
            raise IdentityMismatchError(
                "完整榜单身份校验失败：期望 cell_name=排行榜/完整榜单，实际「%s / %s」" % (
                    cell_name, operation))
        raw_cells = cell.get("cell_data") or []
        selector = cell.get("cell_selector") or {}
        top_tabs = []
        for item in ((selector.get("outer_row") or {}).get("items") or []):
            top_tabs.append({
                "name": item.get("show_name"),
                "genre_tab": item.get("selector_item_id"),
                "selected": bool(item.get("is_selected")),
            })
        left_tabs = [
            {"name": name, "algo_type": algo, "key": None,
             "selected": algo == spec["algo"], "kind": "books"}
            for algo, name in zip(section["algos"], section["names"])
        ]
        # 给左栏配 stable key（作者/书荒/巅峰等）。
        by_algo = {row["algo"]: row for row in COMPLETE_RANKS if row["section"] == spec["section"]}
        for tab in left_tabs:
            row = by_algo.get(tab["algo_type"])
            if row:
                tab["key"] = row["key"]
                tab["kind"] = row["kind"]
        sub_cells = []
        chosen_sub = None
        kind = spec["kind"]
        books, authors, topics = [], [], []

        def flatten_books(cells):
            out = []
            for item in cells or []:
                for raw in item.get("book_data") or []:
                    book = normalize_book(raw)
                    if book:
                        out.append(book)
            return out

        if kind == "books":
            cells = raw_cells
            if spec.get("nested"):
                chosen_sub = str(sub_cell or "月榜")
                matches = [s for s in raw_cells or [] if str(s.get("cell_name") or "") == chosen_sub]
                if not matches:
                    names = "、".join(str(s.get("cell_name") or "") for s in raw_cells or [])
                    raise FanqieError("巅峰榜子榜「%s」不存在（可用：%s）" % (chosen_sub, names or "无"))
                # 服务端一次只填充被选中的子榜；其它子榜的 count 未被本次响应观测到，
                # 保持 null，避免把上游空数组误报成“0 本”（2026-12-31 真机确认三者都有数据）。
                for sub in raw_cells or []:
                    name = str(sub.get("cell_name") or "")
                    sub_cells.append({
                        "name": name,
                        "count": len(flatten_books(sub.get("cell_data") or [])) if name == chosen_sub else None,
                        "selected": name == chosen_sub,
                    })
                cells = matches[0].get("cell_data") or []
            raw_books = flatten_books(cells)
            for i, book in enumerate(raw_books):
                book["rank"] = offset + i + 1
                books.append(book)
        elif kind == "authors":
            seen = set()
            for item in raw_cells or []:
                for raw in item.get("book_data") or []:
                    for info in raw.get("original_author_infos") or []:
                        aid = str(info.get("AuthorIdStr") or info.get("AuthorId") or "")
                        name = str(info.get("AuthorName") or "")
                        if not aid or not name or aid in seen:
                            continue
                        seen.add(aid)
                        authors.append({
                            "rank": offset + len(authors) + 1,
                            "author_id": aid,
                            "author_name": name,
                            "representative_book": str(raw.get("book_name") or ""),
                            "tags": list(raw.get("recommend_tags") or []),
                            "avatar_url": str(raw.get("avatar_url") or ""),
                            "raised_rank": to_int(raw.get("rank_list_raised_rank")),
                            "author_key": "2_" + aid,
                        })
        elif kind == "topics":
            seen = set()
            for item in raw_cells or []:
                for topic in item.get("topic_data") or []:
                    desc = topic.get("topic_desc") or {}
                    tid = str(desc.get("topic_id") or topic.get("recommend_group_id") or "")
                    title = str(desc.get("topic_title") or topic.get("title") or "")
                    if not tid or not title or tid in seen:
                        continue
                    seen.add(tid)
                    topics.append({
                        "rank": offset + len(topics) + 1,
                        "topic_id": tid,
                        "title": title,
                        "comment_count": to_int(desc.get("comment_count")),
                        "with_book_count": to_int(desc.get("with_book_count")),
                        "visit_count": to_int(desc.get("visit_count")),
                        "topic_type": desc.get("topic_type"),
                        "topic_type_str": str(desc.get("topic_type_str") or ""),
                    })

        # limit 只裁剪书籍榜展示；next_offset 仍按服务端页大小推进（与旧榜一致）。
        # 作者榜/书荒榜服务端一次返回全部（50/14）且 has_more=false，不能用默认 limit=30
        # 截断后伪装成“只有 30 位作者”，否则剩余内容无法通过翻页取得。
        if kind == "books" and limit and len(books) > limit:
            books = books[:limit]

        warning = (
            "这是 App 7.4.9.32「完整榜单」新 cell（7098235271900037133）的数据；"
            "旧 65 榜使用另一套 cell/算法，保留为扩展研究榜。"
        )
        if spec.get("nested"):
            warning += (" 巅峰榜为嵌套子榜（月榜/男生榜/女生榜），用 sub_cell 选择；"
                        "一次响应只返回所选子榜，未选子榜的 count 为 null；男生/女生子榜按单页，不继续翻页。")
        if kind == "authors":
            warning += " 作者榜返回 50 位作者，不是书籍列表；作者作品用 author_works（user_id=2_<AuthorId>）。"
        if kind == "topics":
            warning += " 书荒榜返回 14 个话题，不是书籍列表；话题详情/帖子用 book_topics。"
        if limit < 30 and data.get("next_offset") is not None:
            warning += " 本页 limit 小于服务端页大小时只裁剪展示，next_offset 仍按服务端页推进；无损翻页请保持 limit=30。"
        return {
            "source": "app_complete_rank",
            "kind": kind,
            "rank": {
                "key": spec["key"], "label": spec["label"],
                "section": spec["section"], "section_label": section["label"],
                "algo_type": spec["algo"], "genre_tab": section["genre_tab"],
                "kind": kind, "nested": bool(spec.get("nested")),
                "cell_id": COMPLETE_RANK_CELL_ID,
                "cell_name": cell_name,
                "operation": operation,
            },
            "query": params,
            "selectors": top_tabs,
            "left_tabs": left_tabs,
            "sub_cells": sub_cells,
            "sub_cell": chosen_sub,
            "books": books,
            "authors": authors,
            "topics": topics,
            "has_more": bool(data.get("has_more")),
            "next_offset": data.get("next_offset"),
            "session_id": data.get("session_id"),
            "offset": offset,
            "limit": limit,
            "client_req_type": params["client_req_type"],
            "cell_alias": str(cell.get("cell_alias") or ""),
            "warning": warning,
        }

    def app_complete_rank_pages(self, rank, pages=1, offset=0, limit=30,
                                sub_cell=None, session_id=None, delay=0.0):
        """完整榜单连续翻页；保留首屏样式，按书/作者/话题 id 去重。"""
        spec = self.resolve_complete_rank(rank)
        requested = pages
        pages = 100 if not pages else int(pages)
        received = 0
        fetched = 0
        seen = set()
        merged = []
        result = None
        last = None
        stop_reason = "page_limit"
        partial = False
        failed_page = None
        error = None
        resume = None
        current_offset = int(offset)
        current_session = session_id
        seen_states = set()
        id_field = {"books": "book_id", "authors": "author_id", "topics": "topic_id"}[spec["kind"]]
        list_field = {"books": "books", "authors": "authors", "topics": "topics"}[spec["kind"]]

        def finish():
            nonlocal result
            if result is None:
                return None
            result["books"] = merged if spec["kind"] == "books" else []
            result["authors"] = merged if spec["kind"] == "authors" else []
            result["topics"] = merged if spec["kind"] == "topics" else []
            result["pages_fetched"] = fetched
            result["has_more"] = bool((last or {}).get("has_more")) and stop_reason in (
                "page_limit", "timeout", "upstream_error")
            result["next_offset"] = (last or {}).get("next_offset")
            result["session_id"] = current_session
            result["page_summary"] = {
                "pages_requested": requested,
                "pages_fetched": fetched,
                "received": received,
                "duplicates": max(0, received - len(merged)),
                "unique": len(merged),
                "stop_reason": stop_reason,
                "partial": partial,
                "failed_page": failed_page,
                "error": error,
                "resume": resume,
                "source": "app_complete_rank",
                "kind": spec["kind"],
            }
            return result

        for index in range(pages):
            state_key = (current_offset, current_session)
            if state_key in seen_states:
                stop_reason, partial, resume = "stalled", True, None
                break
            seen_states.add(state_key)
            page_no = fetched + 1
            try:
                current = self.app_complete_rank_books(
                    spec["key"], offset=current_offset, limit=limit,
                    sub_cell=sub_cell, session_id=current_session,
                    client_req_type=(1 if current_offset == 0 else 2))
            except Exception as exc:
                if result is None:
                    raise
                failed_page = page_no
                stop_reason = "timeout" if isinstance(exc, (TimeoutError, socket.timeout)) else "upstream_error"
                partial = True
                error = {"code": stop_reason, "message": "后续完整榜单分页失败"}
                resume = {"rank": spec["key"], "offset": current_offset, "limit": limit,
                          "session_id": current_session, "sub_cell": sub_cell}
                raise PartialPageError(finish(), failed_page, exc) from None
            last = current
            if result is None:
                result = current
            if current_session is None:
                current_session = current.get("session_id")
            fetched += 1
            page_items = current.get(list_field) or []
            received += len(page_items)
            new_count = 0
            for item in page_items:
                iid = str(item.get(id_field) or "")
                if iid and iid not in seen:
                    seen.add(iid)
                    merged.append(item)
                    new_count += 1
            next_offset = current.get("next_offset")
            resume = None
            if not current.get("has_more"):
                stop_reason, partial, resume = "exhausted", False, None
                break
            if not page_items:
                stop_reason, partial, resume = "empty_page", True, None
                break
            if next_offset is None:
                stop_reason, partial, resume = "missing_state", True, None
                break
            try:
                advanced = int(next_offset) > current_offset
            except (TypeError, ValueError):
                advanced = False
            if not advanced:
                stop_reason, partial, resume = "stalled", True, None
                break
            if new_count == 0:
                stop_reason, partial, resume = "no_new_items", True, None
                break
            resume = {"rank": spec["key"], "offset": next_offset, "limit": limit,
                      "session_id": current_session, "sub_cell": sub_cell}
            current_offset = int(next_offset)
        else:
            stop_reason, partial = "page_limit", False
        finished = finish()
        if finished is not None:
            finished["source"] = "app_complete_rank"
        return finished

    def app_rank_books(self, rank, group=None, offset=0, limit=30, page_index=0,
                       session_id=None, client_req_type=None, category_id=None):
        spec = self.resolve_app_rank(rank, group)
        if spec.get("group") == "gift":
            return self.app_gift_rank_books(
                spec["key"], offset=offset, limit=limit, page_index=page_index)
        group_spec = APP_RANK_GROUPS[spec["group"]]
        effective_category = (spec.get("default_category_id", 0)
                              if category_id is None else int(category_id))
        # 男频/女频共用 cell_id，由 gender_list_type 区分：
        # 0=女频（实测阅读榜 top 为女频书），2=男频；出版物使用独立 cell + 1。
        params = {
            "change_type": 1,
            "offset": int(offset),
            "limit": int(limit),
            "cell_id": group_spec["cell_id"],
            "algo_type": spec["algo"],
            "category_id": effective_category,
            "list_type": group_spec["list_type"],
            "gender_list_type": group_spec["gender_list_type"],
            "genre_type": group_spec["genre_type"],
        }
        if session_id:
            params["session_id"] = str(session_id)
        if client_req_type is not None:
            params["client_req_type"] = int(client_req_type)
        payload = self._app_get("/reading/bookapi/bookmall/cell/change/v1/", params)
        data = payload.get("data") or {}
        cell = data.get("cell_view") or {}
        cell_name = str(cell.get("cell_name") or "")
        expected_name = str(spec.get("expected_cell_name") or spec["label"])
        if cell_name and cell_name != expected_name:
            raise FanqieError(
                "榜单校验失败：请求「%s」（服务端榜名应为「%s」）但实际返回「%s」"
                "（可能 algo_type/cell 已失效）。" % (
                    spec["label"], expected_name, cell_name))
        rank_page = parse_rank_cell_url(cell.get("cell_url") or "")
        raw_books = cell.get("book_data") or []
        books = []
        for i, raw in enumerate(raw_books):
            book = normalize_book(raw, rank=int(offset) + i + 1)
            if book:
                books.append(book)
        if limit and len(books) > int(limit):
            books = books[:int(limit)]
        return {
            "source": "app_rank",
            "rank": {
                "key": spec["key"], "group": spec["group"], "label": spec["label"],
                "cell_name": cell_name, "algo_type": spec["algo"],
                "cell_id": group_spec["cell_id"],
                "genre_type": group_spec["genre_type"],
                "gender_list_type": group_spec["gender_list_type"],
            },
            "query": params,
            "category_id": effective_category,
            "categories": rank_page["categories"],
            "rank_page": rank_page,
            "cell_alias": str(cell.get("cell_alias") or ""),
            "books": books,
            "has_more": bool(data.get("has_more")),
            "next_offset": data.get("next_offset"),
            "rank_version": data.get("rank_version") or "",
            "session_id": data.get("session_id"),
            "offset": int(offset),
            "limit": int(limit),
            "client_req_type": client_req_type,
            "warning": (
                "App 榜单首屏通常 30 本；推荐榜/完本榜等支持 offset 翻页，"
                "追更榜/阅读榜等可能只有首屏，人气榜后页可能重复。"
                "可用 category_id 按主分类过滤；翻页请携带 session_id 与 "
                "client_req_type=2 并按书号去重。"
            ),
        }

    def app_rank_pages(self, rank, group=None, pages=1, offset=0, limit=30,
                       page_index=0, session_id=None, delay=0.0, category_id=None):
        """连续翻页（App 榜单），保留单页合同并附带分页摘要。"""
        spec = self.resolve_app_rank(rank, group)
        requested = pages
        pages = 100 if not pages else int(pages)
        received = 0
        fetched = 0
        seen = set()
        merged = []
        result = None
        last = None
        stop_reason = "page_limit"
        partial = False
        failed_page = None
        error = None
        resume = None

        def finish():
            nonlocal result
            if result is None:
                return
            result["books"] = merged
            result["pages_fetched"] = fetched
            result["has_more"] = bool((last or {}).get("has_more")) and stop_reason in (
                "page_limit", "timeout", "upstream_error")
            result["next_offset"] = (last or {}).get("next_offset")
            result["session_id"] = (last or {}).get("session_id") if spec.get("group") == "gift" else current_session
            result["page_summary"] = {
                "pages_requested": requested,
                "pages_fetched": fetched,
                "received": received,
                "duplicates": max(0, received - len(merged)),
                "unique": len(merged),
                "stop_reason": stop_reason,
                "partial": partial,
                "failed_page": failed_page,
                "error": error,
                "resume": resume,
            }
            return result

        if spec.get("group") == "gift":
            current_page = int(page_index)
            current_session = None
            for index in range(pages):
                page_no = fetched + 1
                try:
                    current = self.app_gift_rank_books(
                        spec["key"], offset=offset, limit=limit, page_index=current_page)
                except Exception as exc:
                    if result is None:
                        raise
                    failed_page = page_no
                    stop_reason = "timeout" if isinstance(exc, (TimeoutError, socket.timeout)) else "upstream_error"
                    partial = True
                    error = {"code": stop_reason, "message": "后续榜单分页失败"}
                    resume = {"rank": spec["key"], "group": "gift", "offset": offset,
                              "limit": limit, "page_index": current_page}
                    raise PartialPageError(finish(), failed_page, exc) from None
                if result is None:
                    result = current
                last = current
                fetched += 1
                page_books = current.get("books") or []
                received += len(page_books)
                new_count = 0
                for book in page_books:
                    if book["book_id"] not in seen:
                        seen.add(book["book_id"]); merged.append(book); new_count += 1
                next_page = current_page + 1
                if not current.get("has_more"):
                    stop_reason, partial, resume = "exhausted", False, None
                    break
                if not page_books:
                    stop_reason, partial, resume = "empty_page", True, None
                    break
                if new_count == 0:
                    stop_reason, partial, resume = "no_new_items", True, None
                    break
                resume = {"rank": spec["key"], "group": "gift", "offset": offset,
                          "limit": limit, "page_index": next_page}
                current_page = next_page
            else:
                stop_reason, partial = "page_limit", False
            return finish()

        current_offset = int(offset)
        current_session = session_id
        seen_states = set()
        for index in range(pages):
            state_key = (current_offset, current_session)
            if state_key in seen_states:
                stop_reason, partial, resume = "stalled", True, None
                break
            seen_states.add(state_key)
            page_no = fetched + 1
            req_type = 1 if current_offset == 0 else 2
            call_category = category_id
            if index > 0 and call_category is None and result is not None:
                call_category = result.get("category_id")
            try:
                current = self.app_rank_books(
                    spec["key"], group=group, offset=current_offset, limit=limit,
                    session_id=current_session, client_req_type=req_type,
                    category_id=call_category)
            except Exception as exc:
                if result is None:
                    raise
                failed_page = page_no
                stop_reason = "timeout" if isinstance(exc, (TimeoutError, socket.timeout)) else "upstream_error"
                partial = True
                error = {"code": stop_reason, "message": "后续榜单分页失败"}
                resume = {"rank": spec["key"], "group": spec["group"],
                          "offset": current_offset, "limit": limit,
                          "session_id": current_session, "category_id": call_category,
                          "page_index": page_index}
                raise PartialPageError(finish(), failed_page, exc) from None
            last = current
            if result is None:
                result = current
            if current_session is None:
                current_session = current.get("session_id")
            fetched += 1
            page_books = current.get("books") or []
            received += len(page_books)
            new_count = 0
            for book in page_books:
                if book["book_id"] not in seen:
                    seen.add(book["book_id"]); merged.append(book); new_count += 1
            next_offset = current.get("next_offset")
            # Resume is only ever a safely usable next state.  Terminal /
            # anomalous stops below leave it None; page_limit sets it only
            # after the next state passed all checks.
            resume = None
            if not current.get("has_more"):
                stop_reason, partial, resume = "exhausted", False, None
                break
            if not page_books:
                stop_reason, partial, resume = "empty_page", True, None
                break
            if next_offset is None:
                stop_reason, partial, resume = "missing_state", True, None
                break
            try:
                advanced = int(next_offset) > current_offset
            except (TypeError, ValueError):
                advanced = False
            if not advanced:
                stop_reason, partial, resume = "stalled", True, None
                break
            if new_count == 0:
                stop_reason, partial, resume = "no_new_items", True, None
                break
            resume = {"rank": spec["key"], "group": spec["group"],
                      "offset": next_offset, "limit": limit,
                      "session_id": current_session, "category_id": call_category,
                      "page_index": page_index}
            current_offset = int(next_offset)
        else:
            stop_reason, partial = "page_limit", False
        return finish()

    def app_gift_rank_books(self, rank, offset=0, limit=30, page_index=0):
        spec = self.resolve_app_rank(rank, "gift")
        if spec.get("group") != "gift":
            raise FanqieError("该接口只支持礼物榜 key")
        if int(page_index) < 0:
            raise FanqieError("page_index 必须 >= 0")
        params = {
            "rank_type": spec["rank_type"],
            "page_index": int(page_index),
            "offset": int(offset),
            "limit": int(limit),
        }
        payload = self._app_get("/reading/ugc/praise/rank/v1/", params)
        data = payload.get("data") or {}
        books = []
        for i, item in enumerate(data.get("book_list") or []):
            if not isinstance(item, dict):
                continue
            raw = item.get("book") if isinstance(item.get("book"), dict) else item
            rank_value = item.get("rank")
            if rank_value is None:
                rank_value = int(offset) + i + 1
            book = normalize_book(raw, rank=rank_value)
            if book:
                if item.get("gift_value") is not None:
                    book["gift_value"] = item.get("gift_value")
                books.append(book)
        if limit and len(books) > int(limit):
            books = books[:int(limit)]
        return {
            "source": "app_gift_rank",
            "rank": {
                "key": spec["key"], "group": "gift", "label": spec["label"],
                "rank_type": spec["rank_type"],
            },
            "query": params,
            "page_index": int(page_index),
            "books": books,
            "has_more": bool(data.get("has_more")),
            "act_state": data.get("act_state"),
        }

    # ---- App 推荐 -----------------------------------------------------
    def _module_from_cell(self, cell, depth=0):
        raw_books = []
        _collect_raw_books(cell, raw_books)
        books = dedupe_books([b for b in (normalize_book(x) for x in raw_books) if b])
        module = {
            "name": str(cell.get("cell_name") or ""),
            "cell_id": str(first_value(cell, "cell_id_str", "cell_id")),
            "show_type": cell.get("show_type"),
            "alias": str(first_value(cell, "cell_alias", "sub_title", "cell_abstract")),
            "books": books,
        }
        submodules = []
        if depth < 2:
            for child in cell.get("cell_data") or []:
                if isinstance(child, dict) and (
                    child.get("book_data") or child.get("cell_data") or
                    any(k in child for k in ("book_name", "bookName"))
                ):
                    submodules.append(self._module_from_cell(child, depth + 1))
        if submodules:
            module["submodules"] = submodules
        return module

    def bookmall_home(self):
        payload = self._app_get("/reading/bookapi/bookmall/homepage/v/")
        modules = [self._module_from_cell(cell) for cell in payload.get("data") or []
                   if isinstance(cell, dict)]
        return {"source": "app_bookmall_home", "modules": modules}

    def bookmall_tabs(self, tab_type=None, tab_index=None):
        params = {}
        if tab_type is not None:
            params["tab_type"] = int(tab_type)
        if tab_index is not None:
            params["tab_index"] = int(tab_index)
        payload = self._app_get("/reading/bookapi/bookmall/tab/v/", params or None)
        data = payload.get("data") or {}
        tabs = []
        for tab in data.get("tab_item") or []:
            if not isinstance(tab, dict):
                continue
            modules = [self._module_from_cell(cell) for cell in tab.get("cell_data") or []
                       if isinstance(cell, dict)]
            tabs.append({
                "title": str(tab.get("title") or ""),
                "tab_type": tab.get("tab_type"),
                "client_tab_type": tab.get("client_tab_type"),
                "modules": modules,
            })
        return {
            "source": "app_bookmall_tabs",
            "tab_index": data.get("tab_index"),
            "requested_tab_type": int(tab_type) if tab_type is not None else None,
            "tabs": tabs,
        }

    def plan_books(self, scene=10, from_="pk_new_book"):
        """App「新书首秀」等 plan 页（/reading/bookapi/plan/v1/，匿名可用）。"""
        params = {"scene": int(scene), "from": str(from_)}
        payload = self._app_get("/reading/bookapi/plan/v1/", params)
        data = payload.get("data") or []
        modules = []
        for cell in data:
            if not isinstance(cell, dict):
                continue
            module = self._module_from_cell(cell)
            modules.append(module)
        books = []
        seen = set()
        for module in modules:
            for book in module.get("books") or []:
                if book["book_id"] not in seen:
                    seen.add(book["book_id"])
                    books.append(book)
        return {
            "source": "app_plan",
            "query": params,
            "modules": modules,
            "books": books,
        }

    # ---- App / Web 分类 ----------------------------------------------
    def web_category_tree(self, gender="male"):
        g = parse_gender(gender, allow_neutral=False)
        payload = self._web_get(
            "/api/author/book/category_list/v0/", {"gender": g})
        rows = payload.get("data") or []
        result = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            name = row.get("name") or ""
            label = row.get("label") or ""
            desc = row.get("description") or ""
            result.append({
                "category_id": to_int(row.get("category_id")),
                "name": decode_pua(name, "web") if isinstance(name, str) else name,
                "label": label,
                "description": decode_pua(desc, "web") if isinstance(desc, str) else desc,
                "cover": normalize_cover(row.get("cover_uri")),
                "gender": "male" if g == 1 else "female",
            })
        return result

    def app_category_front(self):
        payload = self._app_get("/reading/bookapi/new_category/front/v/")
        data = payload.get("data") or {}
        rule = data.get("rule") or {}
        dim_names = {}
        for item in rule.get("dim") or []:
            if isinstance(item, dict) and item.get("value") not in (None, ""):
                dim_names[str(item.get("value"))] = str(item.get("name") or "")
        cards = []
        for item in data.get("down_category") or []:
            if not isinstance(item, dict):
                continue
            dim = str(item.get("dim") or "")
            cards.append({
                "category_id": to_int(item.get("id")),
                "name": str(item.get("name") or ""),
                "dim": dim,
                "dim_name": dim_names.get(dim, ""),
                "genre_type": item.get("genre_type"),
                "book_type": item.get("book_type"),
                "description": str(item.get("description") or ""),
                "cover": normalize_cover(item.get("cover")),
                "tag": item.get("tag"),
            })
        return {
            "source": "app_category_front",
            "tabs": rule.get("tab") or [],
            "tab_map": rule.get("categoy_tab_dic") or {},
            "dimensions": rule.get("dim") or [],
            "categories": cards,
        }

    def app_category_front_new(self, tab=None, need_hot=False, legacy=False):
        """App 7.5.1.32 新版分类页。

        真机请求（7.5.1.32）为 category_new_page_715=0、new_category_tab=-1，
        并带 category_tab_v2=0 / last_choose_tab_v2=0 / source='' /
        distinct_style=1；返回 6 个频道 tab（男生/女生/听书/出版/短剧/漫画）
        和 4 个维度（热门标签/主题/角色/情节）。

        legacy=True 时发送 category_new_page_715=1，取旧的 7.1.5+ 配置
        （8 个默认 tab、9 个维度），仅用于历史/研究对照。
        """
        params = {
            "need_hot": 1 if need_hot else 0,
            "category_tab_v2": 0,
            "last_choose_tab_v2": 0,
            "source": "",
            "distinct_style": 1,
            "new_category_tab": int(tab) if tab is not None else -1,
            "category_new_page_715": 1 if legacy else 0,
        }
        payload = self._app_get("/reading/bookapi/new_category/front/v/", params)
        data = payload.get("data") or {}
        config = data.get("category_tab_config") or {}
        tab_rows = []
        for item in config.get("tab_list") or []:
            if not isinstance(item, dict):
                continue
            tab_rows.append({
                "category_tab": item.get("category_tab"),
                "tab_name": str(item.get("tab_name") or ""),
                "new_category_type": item.get("new_category_type"),
                "hide_side_bar": bool(item.get("hide_side_bar")),
            })
        tab_data = data.get("category_tab_data") or {}
        selected_cat_tab = tab_data.get("category_tab")
        selected_type = None
        for item in tab_rows:
            if item.get("category_tab") == selected_cat_tab:
                selected_type = item.get("new_category_type")
                break
        dimensions = []
        for cell in tab_data.get("cell_data") or []:
            atoms = []
            for atom in cell.get("atom_data") or []:
                cd = atom.get("category_data") or {}
                url = str(cd.get("category_landpage_url") or "")
                parsed = parse_qs(urlsplit(url).query) if url else {}
                def qv(key, default=None):
                    values = parsed.get(key)
                    return values[0] if values else default
                category_id = cd.get("category_id")
                entry = {
                    "name": str(cd.get("name") or ""),
                    "category_id": to_int(category_id) if category_id not in (None, "") else None,
                    "style": atom.get("style", cd.get("style")),
                    "category_type": qv("category_type"),
                    "category_new_page_715": qv("category_new_page_715", "1"),
                    "genre_type": qv("genreType", qv("genre_type")),
                    "gender": qv("gender"),
                    "source": qv("source", "front_category"),
                    "selected_items": qv("selected_items"),
                    "selected_item_from_front_page": qv("selected_item_from_front_page"),
                    "category_landpage_url": url,
                }
                if entry["selected_items"] is None and entry["category_id"] is not None:
                    entry["selected_items"] = str(entry["category_id"])
                if entry["selected_item_from_front_page"] is None and entry["selected_items"] is not None:
                    entry["selected_item_from_front_page"] = entry["selected_items"]
                if selected_type is not None:
                    # 列表 URL 里的 category_type 可能与当前 tab 的 new_category_type 不同；
                    # 当前 tab 的配置值才是服务端实际采用的值（女生=8 等）。
                    entry["category_type"] = str(selected_type)
                atoms.append(entry)
            dimensions.append({
                "name": str(cell.get("cell_name") or ""),
                "atoms": atoms,
            })
        return {
            "source": "app_category_front_715",
            "query": params,
            "legacy": bool(legacy),
            "config": "7.1.5_legacy" if legacy else "7.5.1.32",
            "selected_tab": {
                "category_tab": selected_cat_tab,
                "tab_name": str(tab_data.get("tab_name") or ""),
                "new_category_type": selected_type,
            },
            "tabs": tab_rows,
            "tab_type_list": config.get("tab_type_list") or [],
            "tab_name_list": config.get("tab_name_list") or [],
            "default_tab": config.get("default_tab"),
            "dimensions": dimensions,
            "sub_tabs": tab_data.get("sub_tabs") or [],
            "hide_side_bar": bool(tab_data.get("hide_side_bar")),
        }

    def resolve_web_category(self, gender, query, label=None):
        """按数字 ID 或中文名解析 Web 分类树里的分类。"""
        g = parse_gender(gender, allow_neutral=False)
        query = str(query).strip()
        if query.isdigit():
            return {"category_id": int(query), "name": "", "label": "", "gender": g}
        rows = self.web_category_tree(g)
        candidates = rows
        if label:
            candidates = [r for r in rows if r.get("label") == label]
        exact = [r for r in candidates if r.get("name") == query]
        if not exact and label:
            exact = [r for r in rows if r.get("name") == query]
        if not exact:
            # 子串提示
            similar = [r for r in rows if query and query in (r.get("name") or "")]
            hint = "；相近分类：" + "、".join(
                "%s(%s)" % (r["name"], r["category_id"]) for r in similar[:8]
            ) if similar else ""
            raise FanqieError("找不到分类「%s」%s" % ("%s" % query, hint))
        if len(exact) > 1:
            preferred = [r for r in exact if r.get("label") == "主分类"]
            if len(preferred) == 1:
                return preferred[0]
            raise FanqieError(
                "分类名「%s」有多个匹配：%s；请直接提供数字 ID。" % (
                    query, "、".join("%s(%s/%s)" % (
                        r.get("name"), r.get("category_id"), r.get("label")) for r in exact[:10])))
        return exact[0]

    def category_books(self, category_id, gender="male", genre_type=0, offset=0,
                       limit=20, sort_by=None, book_status=None, word_number=None,
                       sub_category_id=None, category_type=None, category_new_page=None,
                       selected_items=None, selected_item_from_front_page=None,
                       source=None, algo_type=None, session_id=None,
                       client_req_type=None):
        g = parse_gender(gender, allow_neutral=True)
        params = {
            "query_gender": g,
            "genre_type": int(genre_type),
            "category_id": str(category_id),
            "offset": int(offset),
            "limit": int(limit),
        }
        if sort_by is not None:
            params["sort_by"] = str(sort_by)
        if book_status is not None:
            params["book_status"] = str(book_status)
        if word_number is not None:
            params["word_number"] = str(word_number)
        if sub_category_id is not None:
            params["sub_category_id"] = str(sub_category_id)
        if category_new_page is not None:
            params["category_new_page_715"] = 1 if category_new_page else 0
        if category_type is not None:
            params["category_type"] = str(category_type)
        if selected_items is not None:
            params["selected_items"] = (
                ",".join(str(x) for x in selected_items)
                if isinstance(selected_items, (list, tuple)) else str(selected_items))
        if selected_item_from_front_page is not None:
            params["selected_item_from_front_page"] = str(selected_item_from_front_page)
        if source is not None:
            params["source"] = str(source)
        if algo_type is not None:
            params["algo_type"] = str(algo_type)
        if session_id is not None:
            params["session_id"] = str(session_id)
        if client_req_type is not None:
            params["client_req_type"] = str(client_req_type)
        payload = self._app_get("/reading/bookapi/new_category/landing/v/", params)
        data = payload.get("data") or {}
        raw_books = data.get("book_info") or []
        books = []
        for raw in raw_books:
            book = normalize_book(raw)
            if book:
                books.append(book)
        category = data.get("category") or {}
        return {
            "source": "app_category",
            "query": params,
            "mode": "new_715" if category_new_page else "legacy",
            "category": {
                "category_id": to_int(category.get("id"), category_id),
                "name": str(category.get("name") or ""),
                "gender": category.get("gender"),
                "description": str(category.get("description") or ""),
                "extra_info": category.get("extra_info") or "",
            },
            "category_desc": data.get("category_desc") or {},
            "rule": data.get("rule") or {},
            "selector": data.get("selector") or {},
            "order": data.get("order") or {},
            "rank_list_schema": data.get("RankListSchema") or data.get("rank_list_schema"),
            "session_id": data.get("session_id"),
            "books": books,
            "has_more": bool(data.get("has_more")),
            "next_offset": data.get("offset"),
        }

    def web_library_books(self, category_id, gender="male", page_index=0, page_count=18,
                          creation_status=-1, word_count=-1, book_type=-1, sort=0):
        g = parse_gender(gender, allow_neutral=False)
        params = {
            "page_count": int(page_count),
            "page_index": int(page_index),
            "gender": g,
            "category_id": str(category_id),
            "creation_status": int(creation_status),
            "word_count": int(word_count),
            "book_type": int(book_type),
            "sort": int(sort),
        }
        payload = self._web_get("/api/library/book_list", params)
        data = payload.get("data") or {}
        books = []
        for raw in data.get("book_list") or []:
            book = normalize_book(raw, decoder=lambda s: decode_pua(s, "web"))
            if book:
                books.append(book)
        return {
            "source": "web_library",
            "query": params,
            "books": books,
            "has_more": bool(data.get("has_more")),
            "total_count": data.get("total_count"),
            "page_index": int(page_index),
            "page_count": int(page_count),
        }

    # ---- Web 榜单 -----------------------------------------------------
    def web_rank_books(self, category_id, gender="male", rank_type="reading",
                       offset=0, limit=20, rank_version=""):
        g = parse_gender(gender, allow_neutral=False)
        rank_type_key = str(rank_type).strip().lower()
        if rank_type_key in ("reading", "read", "2", "阅读", "阅读榜"):
            mold = 2
        elif rank_type_key in ("new", "1", "新书", "新书榜"):
            mold = 1
        else:
            raise ValueError("rank_type 应为 reading 或 new")
        params = {
            "app_id": 2503,
            "rank_list_type": 3,
            "offset": int(offset),
            "limit": int(limit),
            "category_id": str(category_id),
            "rank_version": rank_version or "",
            "gender": g,
            "rankMold": mold,
        }
        payload = self._web_get("/api/rank/category/list", params)
        data = payload.get("data") or {}
        raw_books = data.get("book_list") or []
        total = to_int(data.get("total_num"))
        if total is not None:
            if int(offset) >= total:
                raw_books = []
            else:
                raw_books = raw_books[:max(0, total - int(offset))]
        books = []
        for i, raw in enumerate(raw_books):
            rank = raw.get("currentPos")
            if rank in (None, ""):
                rank = int(offset) + i + 1
            else:
                rank = to_int(rank, int(offset) + i + 1)
            book = normalize_book(
                raw, rank=rank, decoder=lambda s: decode_pua(s, "rank"))
            if book:
                books.append(book)
        rank_text = data.get("rankTypeText") or ""
        if isinstance(rank_text, str):
            rank_text = decode_pua(rank_text, "rank")
        return {
            "source": "web_rank",
            "query": params,
            "rank_name": rank_text,
            "rank_version": data.get("rankVersion") or "",
            "total": total,
            "books": books,
            "has_more": bool(total is not None and int(offset) + len(books) < total),
            "next_offset": int(offset) + len(books),
        }

    # ---- 书籍详情 / 搜索 ----------------------------------------------
    def book_recommendations(self, book_id, offset=0, limit=10, session_id=None):
        """按书籍取推荐（/reading/reader/recommend/book/，匿名可用）。

        实测参数：book_id、book_num、offset、enable_page=1；可选 session_id。
        """
        book_id = str(book_id).strip()
        if not re.fullmatch(r"\d{6,}", book_id):
            raise FanqieError("无效书号：%s" % book_id)
        params = {
            "book_id": book_id,
            "book_num": int(limit),
            "offset": int(offset),
            "enable_page": 1,
        }
        if session_id:
            params["session_id"] = str(session_id)
        payload = self._app_get("/reading/reader/recommend/book/", params)
        books = []
        seen = set()
        for raw in payload.get("data") or []:
            if not isinstance(raw, dict):
                continue
            book = normalize_book(raw)
            if not book or book.get("book_id") in seen:
                continue
            seen.add(book.get("book_id"))
            books.append(book)
        return {
            "source": "app_book_recommend",
            "query": params,
            "book_id": book_id,
            "books": books,
            "has_more": bool(payload.get("has_more")),
            "next_offset": payload.get("next_offset"),
            "session_id": payload.get("session_id"),
        }

    def book_detail(self, book_id, include_comment_summary=False):
        """App 书籍详情（/reading/bookapi/detail/v1/，匿名可用的完整详情）。

        返回 normalize_book 的常用字段并附加原始数据 `raw`（约 200 个字段）。
        `include_comment_summary=True` 时额外调用匿名书评接口取点评人数/书评条数
        （一次 SmartHot count=1 请求；失败不阻塞详情，通过 comments_error 标注）。
        """
        book_id = str(book_id).strip()
        if not re.fullmatch(r"\d{6,}", book_id):
            raise FanqieError("无效书号：%s" % book_id)
        payload = self._app_get("/reading/bookapi/detail/v1/", {"book_id": book_id})
        data = payload.get("data") or {}
        if not data:
            raise FanqieError("书籍详情为空：book_id=%s，code=%s message=%s" % (
                book_id, payload.get("code"), payload.get("message")))
        book = normalize_book(data) or {"book_id": book_id}
        book.update({
            "source": "app_book_detail",
            "author_id": first_value(data, "author_id", "authorId"),
            "avatar_url": first_value(data, "avatar_url", "avatarUrl"),
            "book_short_name": first_value(data, "book_short_name"),
            "chapter_count": to_int(data.get("serial_count")),
            "first_chapter_title": first_value(data, "first_chapter_title"),
            "last_chapter_title": first_value(data, "last_chapter_title"),
            "last_chapter_update_time": first_value(data, "last_chapter_update_time"),
            "first_online_time": first_value(data, "first_online_time"),
            "publish_time": first_value(data, "publish_time", "published_date"),
            "publisher": first_value(data, "publisher"),
            "isbn": first_value(data, "isbn"),
            "read_count_all": to_int(data.get("read_count_all")),
            "all_bookshelf_count": to_int(data.get("all_bookshelf_count")),
            "listen_count": to_int(data.get("listen_count")),
            "related_bookids": data.get("related_bookids"),
            "related_audio_bookids": data.get("related_audio_bookids"),
            "rank_list_award_array": data.get("rank_list_award_array") or [],
            "raw": data,
        })
        book.update(book_time_fields(data))
        if include_comment_summary:
            try:
                summary = self.book_comment_summary(book_id)
                book.update({
                    "score_count": summary.get("score_count"),
                    "score_text": summary.get("score_text") or "",
                    "comment_count": summary.get("comment_count"),
                    "comment_total": summary.get("total"),
                    "comments_source": "app_book_comments",
                    "comments_fetched_at": summary.get("fetched_at"),
                })
            except Exception as exc:
                # Summary statistics are optional enrichment: any conventional
                # failure must not discard an already successful detail response.
                # Keep diagnostics path-free for MCP/Agent consumers.
                book.update({
                    "score_count": None, "score_text": "", "comment_count": None,
                    "comment_total": None,
                    "comments_error": public_diagnostic_text(exc, "书评统计获取失败"),
                })
        return book

    def book_comments(self, book_id, count=10, cursor="0", sort="smart", include_raw=False,
                      strict_identity=False):
        """匿名 App 书评列表（POST /novel/commentapi/comment/list/<book_id>/v1/）。

        新 APK 7.4.9.32 的 KMP 书评模块（BookDetailCommentRepository -> l0.g）实测可用：
          comment_source=1 (NovelBookComment)
          server_channel=6 (NovelBookExposedBookDetail)
          group_type=1 (UgcRelativeType.Book)
          comment_type=2 (UgcCommentGroupTypeOutter.Book)
        返回 SmartHot 排序下的：
          total / comment_count  书评总条数（common_list_info.total，非去重用户数）
          score_count           点评人数（extra.score_cnt，App 文案见 score_text）
          score_text            如 “8.1万人点评”
          comments[]            归一化书评（正文/评分/作者/时间/点赞/回复/阅读时长等）
        翻页把上一页 next_cursor 作为 cursor 传回即可。
        latest（TimeDesc=3）可取最新书评，但该排序不返回统计（total/score_cnt 为 0），
        因此 latest 模式把统计字段置 None 并标记 stats_available=false；不要用 0 当真实值。
        """
        book_id = str(book_id).strip()
        if not re.fullmatch(r"\d{6,}", book_id):
            raise FanqieError("无效书号：%s" % book_id)
        try:
            count = int(count)
        except (TypeError, ValueError):
            raise FanqieError("书评数量必须是整数")
        if not (1 <= count <= 50):
            raise FanqieError("书评数量必须在 1..50 之间")
        raw_sort = str(sort).strip().lower()
        if raw_sort in ("smart", "hot", "smart_hot", "1"):
            sort_key, sort_value = "smart", BOOK_COMMENT_SORTS["smart"]
        elif raw_sort in ("latest", "newest", "new", "time_desc", "3"):
            sort_key, sort_value = "latest", BOOK_COMMENT_SORTS["latest"]
        else:
            raise FanqieError("不支持的书评排序：%s（可选 smart / latest；服务端不支持 TimeAsc）" % sort)
        cursor_text = str(cursor) if cursor not in (None, "") else "0"
        body = {
            "comment_source": BOOK_COMMENT_SOURCE,
            "server_channel": BOOK_COMMENT_CHANNEL,
            "group_id": book_id,
            "group_type": BOOK_COMMENT_GROUP_TYPE,
            "comment_type": BOOK_COMMENT_TYPE,
            "sort": sort_value,
            "business_param": {"book_id": book_id},
            "count": count,
            "cursor": cursor_text or "0",
            "aid": APP_AID,
            "compliance_status": 0,
        }
        payload = self._app_post_json(BOOK_COMMENT_PATH % book_id, body)
        data = payload.get("data")
        if not isinstance(data, dict) or not data:
            raise FanqieError("书评响应为空：book_id=%s，code=%s message=%s" % (
                book_id, payload.get("code"), payload.get("message")))
        info = data.get("common_list_info") if isinstance(data.get("common_list_info"), dict) else {}
        extra = data.get("extra") if isinstance(data.get("extra"), dict) else {}
        book_info = extra.get("book_info") if isinstance(extra.get("book_info"), dict) else {}
        if strict_identity:
            for container in (book_info, extra, data):
                if not isinstance(container, dict):
                    continue
                for key in ("book_id", "bookId", "group_id"):
                    if container.get(key) not in (None, "") and str(container[key]) != book_id:
                        raise IdentityMismatchError("书评响应书号与请求不一致")
            for container in (data, extra):
                if not isinstance(container, dict):
                    continue
                declared_sort = container.get("sort", container.get("sort_value"))
                if declared_sort not in (None, ""):
                    try:
                        if int(declared_sort) != sort_value:
                            raise IdentityMismatchError("书评响应排序与请求不一致")
                    except (TypeError, ValueError):
                        if str(declared_sort).lower() not in (sort_key, str(sort_value)):
                            raise IdentityMismatchError("书评响应排序与请求不一致")
        comments = []
        for item in data.get("data_list") or []:
            normalized = normalize_comment(item)
            if normalized:
                comments.append(normalized)
        smart = sort_value == 1
        total = to_int(info.get("total")) if smart else None
        score_count = to_int(extra.get("score_cnt")) if smart else None
        score_text = str(extra.get("score_text") or "") if smart else ""
        has_more = bool(info.get("has_more"))
        cursor_out = str(info.get("cursor") or "") if has_more else ""
        fetched_at = int(time.time())
        result = {
            "source": "app_book_comments",
            "channel": "anonymous_app_post",
            "book_id": book_id,
            "book_name": str(first_value(book_info, "book_name", "bookName")),
            "score": str(first_value(book_info, "score")),
            "sort": sort_key,
            "sort_value": sort_value,
            "count": len(comments),
            "total": total,
            "comment_count": total,
            "score_count": score_count,
            "score_text": score_text,
            "stats_available": smart,
            "has_more": has_more,
            "next_cursor": cursor_out,
            "cursor": cursor_out,
            "comments": comments,
            "fetched_at": fetched_at,
        }
        if not smart:
            result["stats_note"] = "latest 排序接口不返回点评人数/书评总数，请用 sort=smart 获取"
        if include_raw:
            result["raw"] = data
        return result

    def book_comment_summary(self, book_id):
        """取单书点评人数与书评条数（SmartHot count=1，轻量）。"""
        result = self.book_comments(
            book_id, count=1, sort="smart", strict_identity=True)
        return {
            "book_id": result.get("book_id"),
            "book_name": result.get("book_name"),
            "score": result.get("score"),
            "score_count": result.get("score_count"),
            "score_text": result.get("score_text"),
            "comment_count": result.get("comment_count"),
            "total": result.get("total"),
            "fetched_at": result.get("fetched_at"),
        }

    def search_suggest(self, query):
        """搜索联想（/reading/bookapi/search/suggest/v/），匿名可用。"""
        query = str(query).strip()
        if not query:
            raise FanqieError("搜索词不能为空")
        payload = self._app_get("/reading/bookapi/search/suggest/v/", {"q": query})
        data = payload.get("data") or {}
        rich = data.get("query_result_v2") or []
        suggestions = []
        for item in rich:
            if not isinstance(item, dict):
                continue
            tags = item.get("tag")
            if not isinstance(tags, list):
                tags = [tags] if tags else []
            suggestions.append({
                "name": first_value(item, "name", "display_word"),
                "keyword": first_value(item, "keyword", "query"),
                "word_type": item.get("word_type"),
                "word_type_str": first_value(item, "word_type_str"),
                "tag": [str(x) for x in tags],
                "search_source_id": str(item.get("search_source_id") or ""),
                "clicked_content": str(item.get("clicked_content") or ""),
                "pic_url": item.get("pic_url") or "",
                "extra_info": item.get("extra_info") or "",
            })
        if not suggestions:
            for word in data.get("query_result") or []:
                suggestions.append({"name": str(word), "keyword": str(word)})
        category_suggestions = [
            item for item in suggestions
            if "分类" in item.get("tag", []) or item.get("word_type_str") == "short_play_category"
        ]
        return {
            "source": "app_search_suggest",
            "query": query,
            "suggestions": suggestions,
            "category_suggestions": category_suggestions,
            "query_result": data.get("query_result") or [],
            "query_result_v2": rich,
        }

    def search_books(self, query, tab_type=3, offset=0, search_source=None,
                     search_id=None, passback=None, strict_tab=False,
                     selected_items=None, search_source_id=None,
                     clicked_content=None, tab_name=None, tag_name=None):
        """App 搜索（/reading/bookapi/search/tab/v/）。

        tab_type=3 为「书籍」；接口一次约 10 本，offset 为记录偏移。
        翻页时必须带上第一页响应 `search_tabs[].search_id` 与 `passback`，
        否则服务端会忽略 offset 并重复返回第一页。
        selected_items 为逗号分隔的 selector_item_id（更新状态/字数/排序等）；
        分类联想书单用 search_source_id + clicked_content=auto，无独立“分类榜”路由。
        """
        query = str(query).strip()
        if not query:
            raise FanqieError("搜索词不能为空")
        if int(offset) < 0:
            raise FanqieError("offset 必须 >= 0")
        params = {"query": query, "offset": int(offset), "tab_type": int(tab_type)}
        if search_source is not None:
            params["search_source"] = str(search_source)
        if search_source_id is not None:
            params["search_source_id"] = str(search_source_id)
        if selected_items is not None:
            if isinstance(selected_items, (list, tuple)):
                selected = ",".join(str(x).strip() for x in selected_items if str(x).strip())
            else:
                selected = str(selected_items).strip()
            if selected:
                params["selected_items"] = selected
        if clicked_content is not None:
            params["clicked_content"] = str(clicked_content)
        elif search_source_id:
            params["clicked_content"] = "auto"
        if tab_name is not None:
            params["tab_name"] = str(tab_name)
        if tag_name is not None:
            params["tag_name"] = str(tag_name)
        if search_id is not None:
            params["search_id"] = str(search_id)
        if passback is not None:
            params["passback"] = str(passback)
        payload = self._app_get("/reading/bookapi/search/tab/v/", params)
        all_tabs = payload.get("search_tabs") or []
        selected = None
        for tab in all_tabs:
            if isinstance(tab, dict) and tab.get("tab_type") == int(tab_type):
                selected = tab
                break
        if selected is None and all_tabs:
            selected = all_tabs[0]
        if strict_tab:
            actual = selected.get("tab_type") if isinstance(selected, dict) else None
            try:
                matches = int(actual) == int(tab_type)
            except (TypeError, ValueError):
                matches = False
            if not matches:
                raise IdentityMismatchError("搜索响应未命中目标 Tab")
        raw_items = (selected or {}).get("data") or []
        books = []
        seen = set()
        for item in raw_items:
            if not isinstance(item, dict):
                continue
            candidates = []
            book_data = item.get("book_data")
            if isinstance(book_data, dict):
                candidates.append(book_data)
            elif isinstance(book_data, list):
                candidates.extend(x for x in book_data if isinstance(x, dict))
            if not candidates and item.get("book_name"):
                candidates.append(item)
            for raw in candidates:
                book = normalize_book(raw)
                if not book or book.get("book_id") in seen:
                    continue
                seen.add(book.get("book_id"))
                books.append(book)
        tabs_summary = []
        for tab in all_tabs:
            if not isinstance(tab, dict):
                continue
            tabs_summary.append({
                "tab_type": tab.get("tab_type"),
                "title": tab.get("title"),
                "has_more": bool(tab.get("has_more")),
                "next_offset": tab.get("next_offset"),
                "search_id": tab.get("search_id"),
            })
        selector = ((all_tabs[0] or {}).get("selector") if all_tabs else None)
        selector_rows = []
        for row in (selector or {}).get("rows") or []:
            if not isinstance(row, dict):
                continue
            selector_rows.append({
                "row_name": row.get("row_name") or row.get("name") or "",
                "type": row.get("type"),
                "selection_type": row.get("selection_type"),
                "items": [
                    {
                        "name": it.get("show_name") or it.get("name") or "",
                        "selector_item_id": str(it.get("selector_item_id") or ""),
                        "selected": bool(it.get("is_selected")),
                    }
                    for it in (row.get("items") or []) if isinstance(it, dict)
                ],
            })
        out = {
            "source": "app_search",
            "query": query,
            "tab_type": int(tab_type),
            "tab_title": (selected or {}).get("title") or "",
            "search_id": (selected or {}).get("search_id") or "",
            "passback": (selected or {}).get("passback"),
            "books": books,
            "has_more": bool((selected or {}).get("has_more")),
            "next_offset": (selected or {}).get("next_offset"),
            "selected_items": params.get("selected_items") or "",
            "search_source_id": params.get("search_source_id") or "",
            "clicked_content": params.get("clicked_content") or "",
            "selector_rows": selector_rows,
            "selectors": selector,
            "tabs": tabs_summary,
        }
        if strict_tab:
            out["actual_tab_type"] = selected.get("tab_type") if isinstance(selected, dict) else None
        return out

    # ---- App 对齐扩展：分类联想书单 / 作者作品 / 书荒话题 -----------------
    def category_board(self, query, offset=0, search_source_id=None,
                       selected_items=None, clicked_content="auto", tab_type=3):
        """搜索分类联想 → 标签书单（App 的“分类榜”）。

        没有独立名次榜路由：先由搜索联想找到带「分类」tag 的项，再用其
        `search_source_id` 调 search/tab；返回的仍是算法排序的搜索书单。
        """
        query = str(query).strip()
        if not query:
            raise FanqieError("分类名不能为空")
        category = None
        if not search_source_id:
            suggest = self.search_suggest(query)
            candidates = suggest.get("category_suggestions") or []
            if not candidates:
                raise FanqieError("搜索联想未找到「%s」的分类入口（可先调用 search_suggest 查看）" % query)
            category = next((x for x in candidates if str(x.get("name") or "") == query), candidates[0])
            search_source_id = str(category.get("search_source_id") or "")
            if not search_source_id:
                raise FanqieError("分类联想项缺少 search_source_id")
            name = str(category.get("name") or query)
        else:
            name = query
        result = self.search_books(
            name, tab_type=tab_type, offset=offset,
            search_source_id=search_source_id, selected_items=selected_items,
            clicked_content=clicked_content)
        result["source"] = "app_category_board"
        result["category"] = {
            "name": name,
            "search_source_id": str(search_source_id),
            "clicked_content": str(clicked_content or ""),
            "word_type": (category or {}).get("word_type"),
            "word_type_str": (category or {}).get("word_type_str"),
            "tag": (category or {}).get("tag") or [],
        }
        result["note"] = (
            "分类榜 = 搜索联想分类项 → search/tab + search_source_id；无独立名次榜路由。"
            "同一搜索链路，结果随 search_source_id 变化，不保证存在固定名次。"
        )
        return result

    def author_works(self, author_id, offset=0, count=10):
        """作者全部作品（/reading/user/author_book/get/v:version/）。

        App 请求的 user_id 是 `2_<AuthorId>`（作者榜 original_author_infos.AuthorId）；
        直接传裸数字会得到 total=0，uid/author_id 会 PARAM_INVALID。
        """
        raw = str(author_id).strip()
        if raw.startswith("2_"):
            key = raw
            aid = raw[2:]
        elif raw.isdigit():
            aid = raw
            key = "2_" + raw
        else:
            raise FanqieError("author_id 应为数字 AuthorId 或 2_<AuthorId>")
        offset = int(offset)
        count = int(count)
        if offset < 0:
            raise FanqieError("offset 必须 >= 0")
        if count < 1:
            raise FanqieError("count 必须 >= 1")
        payload = self._app_get(
            "/reading/user/author_book/get/v:version/",
            {"user_id": key, "offset": offset, "count": count})
        data = payload.get("data") or {}
        books = []
        seen = set()
        for item in data.get("data") or []:
            book = normalize_book(item)
            if not book or book.get("book_id") in seen:
                continue
            seen.add(book.get("book_id"))
            books.append(book)
        total = to_int(data.get("total"))
        has_more = bool(data.get("has_more"))
        return {
            "source": "app_author_works",
            "author": {"author_id": aid, "user_id": key},
            "books": books,
            "count": len(books),
            "total": total,
            "has_more": has_more,
            "offset": offset,
            "requested_count": count,
            "next_offset": (offset + len(books)) if has_more else None,
            "warning": (
                "作者作品接口的 user_id 必须是 2_<AuthorId>；作者榜返回的 AuthorId 可直接传入，"
                "本方法会自动补 2_ 前缀。"
            ),
        }

    def book_topics_rank(self):
        """书荒榜：14 个话题（无分页；不是书籍列表）。"""
        result = self.app_complete_rank_books("complete_topic")
        return {
            "source": "app_book_topics_rank",
            "topics": result.get("topics") or [],
            "count": len(result.get("topics") or []),
            "has_more": bool(result.get("has_more")),
            "next_offset": result.get("next_offset"),
            "rank": result.get("rank"),
            "warning": result.get("warning"),
        }

    def book_topic_detail(self, topic_id):
        """书荒话题详情 + 书友热读榜（10 本）；不含用户资料与帖子正文。"""
        topic_id = str(topic_id).strip()
        if not topic_id.isdigit():
            raise FanqieError("topic_id 必须是数字")
        payload = self._app_get(
            "/reading/ugc/topic/content/v:version/",
            {
                "topic_id": topic_id, "book_id": "11111", "booklist_sesssion_id": "",
                "hot_book_ids": "", "source_type": 20, "forum_id": "",
                "check_red_packet": "false", "no_need_rank_book": "true", "os": "android",
            })
        data = payload.get("data") or {}
        rank_payload = self._app_get(
            "/reading/ugc/rank_book/get/v:version/",
            {"scene": 1, "group_id": topic_id, "os": "android"})
        rank_data = rank_payload.get("data") or {}
        hot_books = []
        seen = set()
        for item in rank_data.get("book_rank_list") or []:
            book = normalize_book(item)
            if not book or book.get("book_id") in seen:
                continue
            seen.add(book.get("book_id"))
            book["rank"] = len(hot_books) + 1
            hot_books.append(book)
        created_ts = parse_timestamp(data.get("create_time"))
        tags = []
        for tag in data.get("highlight_tags") or []:
            if isinstance(tag, dict) and tag.get("tag_name"):
                tags.append({"tag_id": str(tag.get("tag_id") or ""), "tag_name": str(tag.get("tag_name") or "")})
        return {
            "source": "app_book_topic",
            "topic": {
                "topic_id": str(data.get("topic_id") or topic_id),
                "title": str(data.get("title") or ""),
                "content": str(data.get("pure_content") or ""),
                "comment_count": to_int(data.get("comment_count")),
                "forwarded_count": to_int(data.get("forwarded_count")),
                "created_at": format_timestamp(created_ts),
                "created_ts": created_ts,
                "highlight_tags": tags,
                "cover": str(data.get("topic_cover") or ""),
                "topic_type": data.get("topic_type"),
                "status": data.get("status"),
            },
            "hot_books": hot_books,
            "hot_book_count": len(hot_books),
            "show_rank_book": bool(rank_data.get("show_rank_book")),
            "warning": (
                "话题详情本身不含帖子；帖子请用 book_topic_posts。"
                "话题评论数（topic/content.comment_count）与帖子列表 comment_cnt 口径不同。"
            ),
        }

    def book_topic_posts(self, topic_id, offset=0, count=10, sort="smart_hot",
                         session_id=None, tag_id=1):
        """书荒话题帖子（/reading/ugc/novel_comment/topic/v:version/），游标分页。"""
        topic_id = str(topic_id).strip()
        if not topic_id.isdigit():
            raise FanqieError("topic_id 必须是数字")
        offset = int(offset)
        count = int(count)
        if offset < 0:
            raise FanqieError("offset 必须 >= 0")
        if not (1 <= count <= 50):
            raise FanqieError("count 必须在 1..50")
        sort = str(sort or "smart_hot")
        if sort not in ("smart_hot", "latest"):
            raise FanqieError("sort 只支持 smart_hot 或 latest")
        params = {
            "topic_id": topic_id, "book_id": "11111", "offset": offset, "count": count,
            "has_book": "false", "sort": sort, "service_id": 6,
            "session_id": str(session_id or ""), "hot_comment_id": "",
            "source_type": 20, "tag_id": int(tag_id), "os": "android",
        }
        payload = self._app_get("/reading/ugc/novel_comment/topic/v:version/", params)
        data = payload.get("data") or {}
        posts = []
        seen = set()
        for item in data.get("comment") or []:
            post = normalize_topic_post(item)
            if not post or post.get("comment_id") in seen:
                continue
            seen.add(post.get("comment_id"))
            posts.append(post)
        return {
            "source": "app_book_topic_posts",
            "topic_id": topic_id,
            "posts": posts,
            "count": len(posts),
            "comment_count": to_int(data.get("comment_cnt")),
            "has_more": bool(data.get("has_more")),
            "next_offset": data.get("next_offset"),
            "session_id": str(data.get("session_id") or session_id or ""),
            "offset": offset,
            "sort": sort,
            "tag_id": int(tag_id),
        }

    # ---- 广场（社区广场）与书圈 ----------------------------------------
    def community_square(self, tab=None, offset=0, limit=20):
        """7.5.1.32 广场四 tab（bookmall/tab?from=community_square）。"""
        params = {"from": "community_square"}
        if tab is not None:
            key = str(tab)
            if key not in COMMUNITY_SQUARE_TAB_MAP:
                raise FanqieError("广场 tab 只支持 综合(40)、书荒(41)、讨论(42)、创作(43)")
            params["tab_type"] = COMMUNITY_SQUARE_TAB_MAP[key]
        offset = int(offset)
        limit = int(limit)
        if offset < 0:
            raise FanqieError("offset 必须 >= 0")
        if not (1 <= limit <= 100):
            raise FanqieError("limit 必须在 1..100")
        if offset:
            params["offset"] = offset
        if limit != 20:
            params["limit"] = limit
        payload = self._app_get("/reading/bookapi/bookmall/tab/v:version/", params)
        data = payload.get("data") or {}
        tabs = []
        for item in data.get("tab_item") or []:
            tabs.append({
                "tab_type": item.get("tab_type"),
                "title": item.get("title"),
                "client_tab_type": item.get("client_tab_type"),
                "bookstore_id": item.get("bookstore_id"),
                "client_template": item.get("client_template"),
            })
        selected = None
        for item in data.get("tab_item") or []:
            if item.get("cell_data"):
                selected = item
                break
        selected = selected or (data.get("tab_item") or [{}])[0]
        extracted = _extract_ugc_content(selected.get("cell_data") or [])
        return {
            "source": "app_community_square",
            "tab_type": selected.get("tab_type"),
            "tab_title": selected.get("title"),
            "bookstore_id": selected.get("bookstore_id"),
            "tabs": tabs,
            "posts": extracted["posts"],
            "topics": extracted["topics"],
            "book_groups": extracted["book_groups"],
            "modules": extracted["modules"],
            "count": len(extracted["posts"]),
            "has_more": bool(selected.get("has_more")),
            "next_offset": selected.get("next_offset"),
            "session_id": str(selected.get("session_id") or ""),
            "offset": offset,
            "limit": limit,
            "query": params,
        }

    def book_circle_desc(self, book_id):
        """单本书的书圈入口（forum/desc）。"""
        book_id = str(book_id).strip()
        if not book_id.isdigit():
            raise FanqieError("book_id 必须是数字")
        params = {
            "relative_id": book_id, "relative_type": 1, "source_type": 1,
            "count": 0, "query_gender": 0, "last_enter_time": 0,
        }
        payload = self._app_get("/reading/ugc/forum/desc/v:version/", params)
        data = payload.get("data") or {}
        forum = normalize_forum(data.get("forum") or {})
        topic = normalize_ugc_topic(data.get("topic")) if isinstance(data.get("topic"), dict) else None
        posts = []
        seen = set()
        for item in data.get("post_data") or []:
            post = normalize_ugc_post(item)
            if post and post["post_id"] not in seen:
                seen.add(post["post_id"])
                posts.append(post)
        return {
            "source": "app_forum_desc",
            "book_id": book_id,
            "has_forum": bool(forum),
            "forum": forum,
            "topic": topic,
            "posts": posts,
            "enter_msg": data.get("enter_msg"),
            "scroll_bar": data.get("scroll_bar"),
            "basic_style": data.get("basic_style"),
        }

    def book_circle_detail(self, forum_id):
        """书圈详情（forum/detail）。"""
        forum_id = str(forum_id).strip()
        if not forum_id.isdigit():
            raise FanqieError("forum_id 必须是数字")
        params = {
            "forum_id": forum_id, "source_type": 1,
            "query_gender": 0, "last_enter_time": 0,
        }
        payload = self._app_get("/reading/ugc/forum/detail/v:version/", params)
        data = payload.get("data") or {}
        forum = normalize_forum(data.get("forum") or {})
        try:
            book = normalize_book(data.get("book_info")) if isinstance(data.get("book_info"), dict) else None
        except Exception:
            book = None
        author = data.get("author") if isinstance(data.get("author"), dict) else None
        author_out = None
        if author:
            author_out = {
                "author_id": str(first_value(author, "author_id", "id") or ""),
                "name": str(first_value(author, "author_name", "name") or ""),
                "avatar": normalize_cover(first_value(author, "avatar_url", "avatar", "author_avatar")),
            }
        other_forums = []
        for item in data.get("other_forum") or []:
            if isinstance(item, dict) and isinstance(item.get("forum"), dict):
                other_forums.append(normalize_forum(item["forum"]))
            elif isinstance(item, dict):
                other_forums.append(normalize_forum(item))
        return {
            "source": "app_forum_detail",
            "forum_id": forum_id,
            "has_forum": bool(forum),
            "forum": forum,
            "book": book,
            "author": author_out,
            "other_forums": [f for f in other_forums if f],
            "has_wiki": bool(data.get("has_wiki")),
            "is_book_completed": data.get("is_book_completed"),
            "fan_ranklist_schema": data.get("fan_ranklist_schema"),
        }

    def book_circle_feed(self, book_id=None, forum_id=None, tab="recommend",
                         sort="common", offset=0, limit=10):
        """单本书书圈帖子流（bookmall/cell/change?from=forum_double_col）。

        7.5.1.32 真机确认：不再走 forum/get_mixed；tab_type 54/50/51，
        推荐下的 综合/最热/最新 用 selected_items 的 recommend_common /
        recommend_hot / recommend_create_time 区分，没有单独的 sort 字段。
        """
        book_id = str(book_id).strip() if book_id not in (None, "") else None
        forum_id = str(forum_id).strip() if forum_id not in (None, "") else None
        if not book_id and not forum_id:
            raise FanqieError("book_circle_feed 需要 book_id 或 forum_id")
        if book_id is not None and not book_id.isdigit():
            raise FanqieError("book_id 必须是数字")
        if forum_id is not None and not forum_id.isdigit():
            raise FanqieError("forum_id 必须是数字")
        tab_key = str(tab or "recommend")
        if tab_key not in BOOK_CIRCLE_TAB_MAP:
            raise FanqieError("书圈 tab 只支持 推荐(recommend)、创作(creation)、作者下场(author)")
        tab_key = BOOK_CIRCLE_TAB_MAP[tab_key]
        sort_key = str(sort or "common")
        if sort_key not in BOOK_CIRCLE_SORT_MAP:
            raise FanqieError("推荐排序只支持 综合(common)、最热(hot)、最新(new)")
        sort_key = BOOK_CIRCLE_SORT_MAP[sort_key]
        offset = int(offset)
        limit = int(limit)
        if offset < 0:
            raise FanqieError("offset 必须 >= 0")
        if not (1 <= limit <= 50):
            raise FanqieError("limit 必须在 1..50")

        if book_id and not forum_id:
            desc = self.book_circle_desc(book_id)
            forum = desc.get("forum") or {}
            forum_id = str(forum.get("forum_id") or "")
            if not forum_id:
                return {
                    "source": "app_book_circle_feed", "book_id": book_id,
                    "forum_id": "", "has_forum": False, "posts": [],
                    "topics": [], "book_groups": [], "modules": [],
                    "count": 0, "has_more": False, "next_offset": None,
                    "session_id": "", "tab": tab_key, "sort": sort_key,
                    "offset": offset, "limit": limit,
                }
        elif forum_id and not book_id:
            detail = self.book_circle_detail(forum_id)
            forum = detail.get("forum") or {}
            book_id = str(forum.get("relative_id") or (detail.get("book") or {}).get("book_id") or "")
            if not book_id:
                raise FanqieError("无法从 forum_id 解析 related_book_id，请同时传 book_id")

        spec = BOOK_CIRCLE_TABS[tab_key]
        params = {
            "cell_id": BOOK_CIRCLE_FEED_CELL,
            "from": "forum_double_col",
            "algo_type": 710,
            "tab_type": spec["tab_type"],
            "source_tab_type": 0,
            "forum_id": forum_id,
            "related_book_id": book_id,
            "offset": offset,
            "limit": limit,
            "change_type": 1,
            "client_template": 12,
            "client_req_type": 1 if offset == 0 else 2,
            "forum_payload_version": 1,
            "forum_switch_closed": 0,
            "cell_sub_id": 0,
            "web_page_version_code": 0,
            "page": 0,
            "genre": 0,
            "genre_type": 0,
            "book_comment_id": 0,
        }
        if tab_key == "recommend":
            params["selected_items"] = BOOK_CIRCLE_SORTS[sort_key]["selected_items"]
        payload = self._app_get("/reading/bookapi/bookmall/cell/change/v:version/", params)
        data = payload.get("data") or {}
        cell_view = data.get("cell_view") or {}
        extracted = _extract_ugc_content(cell_view.get("cell_data") or [])
        return {
            "source": "app_book_circle_feed",
            "book_id": book_id,
            "forum_id": forum_id,
            "has_forum": True,
            "cell_name": cell_view.get("cell_name"),
            "cell_id": cell_view.get("cell_id"),
            "tab": tab_key,
            "sort": sort_key if tab_key == "recommend" else None,
            "selected_items": params.get("selected_items"),
            "posts": extracted["posts"],
            "topics": extracted["topics"],
            "book_groups": extracted["book_groups"],
            "modules": extracted["modules"],
            "count": len(extracted["posts"]),
            "has_more": bool(data.get("has_more")),
            "next_offset": data.get("next_offset"),
            "session_id": str(data.get("session_id") or ""),
            "offset": offset,
            "limit": limit,
            "query": params,
        }

    def book_circle_square(self, tab_type=1):
        """书圈广场（forum/square）。tab_type: 1 全部圈子 / 3 最近浏览 / 2 我订阅。"""
        payload = self._app_get("/reading/ugc/forum/square/v:version/", {})
        data = payload.get("data") or {}
        tabs = data.get("tab_info") or []
        cells = []
        raw_cells = data.get("cell_data") or {}
        if isinstance(raw_cells, dict):
            items = raw_cells.items()
        else:
            items = []
        for key, cell_items in items:
            categories = []
            for item in cell_items or []:
                if not isinstance(item, dict):
                    continue
                name = item.get("cell_name") or {}
                if isinstance(name, dict):
                    cell_id = name.get("cell_id")
                    cell_name = name.get("name") or ""
                else:
                    cell_id = None
                    cell_name = str(name or "")
                forums = []
                for entry in item.get("data") or []:
                    if isinstance(entry, dict) and isinstance(entry.get("forum"), dict):
                        forum = normalize_forum(entry["forum"])
                        if forum:
                            forum["data_type"] = entry.get("data_type")
                            forums.append(forum)
                categories.append({
                    "cell_id": cell_id,
                    "name": cell_name,
                    "has_more": bool(item.get("has_more")),
                    "forums": forums,
                })
            cells.append({"tab_type": str(key), "categories": categories})
        return {
            "source": "app_forum_square",
            "tab_type": int(tab_type) if str(tab_type).isdigit() else 1,
            "tabs": tabs,
            "cells": cells,
        }

    def book_circle_square_cell(self, tab_type, cell_id, cell_name, offset=0, limit=20):
        """书圈广场单个圈子分页（forum/square_cell）。"""
        tab_type = int(tab_type)
        cell_id = int(cell_id)
        offset = int(offset)
        limit = int(limit)
        if offset < 0:
            raise FanqieError("offset 必须 >= 0")
        if not (1 <= limit <= 50):
            raise FanqieError("limit 必须在 1..50")
        body = {
            "tab_type": tab_type,
            "cell_name": {"name": str(cell_name or ""), "cell_id": cell_id},
            "offset": offset,
            "limit": limit,
        }
        payload = self._app_post_json("/reading/ugc/forum/square_cell/v:version/", body)
        data = payload.get("data") or {}
        cell = data.get("cell_data") or {}
        forums = []
        for entry in (cell.get("data") if isinstance(cell, dict) else []) or []:
            if isinstance(entry, dict) and isinstance(entry.get("forum"), dict):
                forum = normalize_forum(entry["forum"])
                if forum:
                    forum["data_type"] = entry.get("data_type")
                    forums.append(forum)
        return {
            "source": "app_forum_square_cell",
            "tab_type": tab_type,
            "cell_id": cell_id,
            "cell_name": cell_name,
            "forums": forums,
            "count": len(forums),
            "has_more": bool(data.get("has_more")),
            "next_offset": data.get("offset"),
            "session_id": str(data.get("session_id") or ""),
            "offset": offset,
            "limit": limit,
        }

    # ---- 下载 ---------------------------------------------------------
    def download_book(self, book_id, output_dir, start=None, end=None,
                      indent=True, overwrite=False, on_progress=None,
                      should_cancel=None, commit_lock=None):
        book_id = str(book_id)
        if should_cancel is not None:
            should_cancel()
        self.device()
        self.official.delay = self.delay

        def progress(done, total):
            if should_cancel is not None:
                should_cancel()
            if on_progress is not None:
                on_progress(done, total)

        book = self.official.fetch_book(
            book_id, range_start=start, range_end=end, on_progress=progress,
            should_cancel=should_cancel)
        if should_cancel is not None:
            should_cancel()
        if not book.chapters:
            raise FanqieError("没有取到任何章节正文（book_id=%s）" % book_id)
        title = safe_filename(book.book_name or book_id)
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        path = output_dir / ("%s__%s.txt" % (title, book_id))
        if path.exists() and not overwrite:
            # Keep the explicit download result path contract on success, but
            # do not copy a local absolute path into public bookshelf errors.
            raise FanqieError("文件已存在：%s（加 --overwrite 覆盖）" % path.name)
        OA.write_txt(book, str(path), indent=indent, overwrite=overwrite,
                     should_cancel=should_cancel, commit_lock=commit_lock)
        return {
            "book_id": book_id,
            "title": book.book_name,
            "author": book.author,
            "path": str(path),
            "chapters": len(book.chapters),
            "missing": list(book.missing),
            "chars": book.char_count,
        }


__all__ = [
    "FanqieClient", "FanqieError", "IdentityMismatchError", "DownloadCancelled", "PartialPageError", "APP_RANKS", "APP_GIFT_RANKS",
    "APP_RANK_GROUPS", "APP_TAB_TYPES", "decode_pua", "normalize_book",
    "parse_gender",
]
