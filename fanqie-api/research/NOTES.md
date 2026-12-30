# 逆向分析记录（摘要）

> 2026-12-16 第二轮审计已修正本文件下方早期结论：① App 榜单不止 28 项，现已接入并验证 65 项（含扩展榜、分类子榜 108/116/135）；② 分页并非整体失效，部分榜可按 `offset/session_id/client_req_type` 翻到数百至上千本，且支持 `category_id` 主分类过滤。另新增 App 7.1.5+ 新分类页（含 Web 页面）、书籍详情、搜索、新书首秀（plan/v1）、按书推荐（reader/recommend/book），以及 Web 搜索/新分类/推荐来源界面。完整结论见项目根目录 `AUDIT_REPORT.md` 与 `API_REFERENCE.md`。

目标 APK：`<downloads>\novelapp_43536163a_v1327_74732_74732_747e_1795763001.apk`

- SHA-256：`75E73151217AAFBCAC18B7ADCF8BC2C5AA4821F64F8C054B8A314E7F2041ABAA`
- 大小：150,523,119 字节

## 1. Manifest 解析

`axml.py` 对 APK 的二进制 `AndroidManifest.xml` 做最小解析，输出：

```
manifest versionCode=74732 versionName=7.4.7.32 package=com.dragon.read
```

`assets/custom_build.properties` 包含 `flavor = fanqie`；`assets/plugins.json` 出现 `com.dragon.read` 及阅读/短剧/漫画等插件。由此确认目标为番茄小说 7.4.7.32。

## 2. DEX 定位

`dex_inspect.py` 直接解析标准 DEX 的字符串池、字段表、方法表与类数据，不依赖 JADX。示例：

```powershell
python research\dex_inspect.py <apk> --strings "bookmall" --strings "new_category"
python research\dex_inspect.py <apk> --find "rpc/model/GetBookMallCellChangeRequest;" --refs
```

通过路径字符串和 Kotlin/Java 模型类定位到的主要代码对象：

- `GetBookMallCellChangeRequest/Response`（App 榜单）
- `GetBookMallHomePageRequest/Response`（书城首页）
- `BookstoreTabRequest/Response`（底部 tab 推荐）
- `GetNewCategoryLandingPageRequest/Response`（分类落地页）
- `GetNewCategoryFrontPageRequest/Response`（分类首页卡片）
- `GetPraiseRankRequest/Response`、`GetPraiseRankRecordRequest`（礼物榜）
- `GetDetailBookRankRequest`、`GetCategoryDailyRankListRequest`（其它榜单线索）

DEX 字符串可见路由：

```
/reading/bookapi/bookmall/cell/change/v1/
/reading/bookapi/bookmall/homepage/v/
/reading/bookapi/bookmall/tab/v/
/reading/bookapi/new_category/landing/v/
/reading/bookapi/new_category/front/v/
/reading/bookapi/category/list/v/
/reading/ugc/praise/rank/v1/
/reading/reader/batch_full/v
/reading/reader/book/lastpage/recommend/v
...
```

模型字段（节选）：

- `GetBookMallCellChangeRequest`：`cellId`、`cellName`、`cellGender`、`cellSubId`、`genreType`、`algoType`、`offset`、`limit`、`rankVersion`、`listType`、`genderListType`、`changeType` 等
- `GetNewCategoryLandingPageRequest`：`queryGender`、`genreType`、`categoryId`、`offset`、`limit`、`sortBy`、`bookStatus`、`wordNumber`、`subCategoryId` 等
- `BookstoreTabRequest`：`tabType`、`tabIndex`、`offset`、`sessionId`、`tabVersion` 等

参数值（如 101/100/111、cell_id 等）不直接从字段名得到，是先结合线上字典/参考项目提出候选，再用真实接口逐项核对；最终以 `API_REFERENCE.md` 中标注的实测值为准。

## 3. 联网核对清单

- App 榜单：最初只验证 28 项；2026-12-16 第二轮扩展为 65 项（男 11 + 女 11 + 出版物 9 + 礼物 4 + 听书 10 + 知识 9 + 经典 7 + 特色 1 + 分类子榜 3），全部校验 `cell_name`。阅读/巅峰等榜 `offset=30` 与首页交集 30/30（分页无效），但推荐/完本/出版物推荐等可连续翻页数百至上千本，见 `AUDIT_REPORT.md` 2.3。
- 女频榜单：最初只尝试 `gender_list_type=2/1` 得到男频；补充枚举后确认同一男频 `cell_id=7012498777642631182` 在 `gender_list_type=0` 下返回女频书目（阅读榜 top 变为女频书），11 个 algo 的榜名全部匹配，因此新增 11 个女频 key。
- App 礼物榜：`page_index=0` 返回名次 1–20 档，`page_index=1` 返回 21–40 档；`offset` 对分页无影响。
- App 分类落地页：`offset=0` 与 `offset=20` 两页 20 本交集 0；`sort_by=12`、`book_status=0/1`、`word_number=1`、`sub_category_id=511` 均有效。
- App 分类首页：默认返回 194 张卡片；旧版有效参数是 `category_tab_v2`（2=女生 213 卡、3=55、4=39、6/7=111）；`category_tab`/`query_gender` 不改变默认返回。`category_new_page_715=1` + `new_category_tab` 可返回 7.1.5+ 新分类页（8 个 config Tab、9 个维度/原子）；详见 `AUDIT_REPORT.md` 第 3 节。
- Web 分类树：男频 155 项、女频 182 项；`gender=1` 为男频、`gender=0` 为女频。
- Web 榜单：女频阅读榜 `total_num=100`，返回 `rankVersion=1797346200`，解码后书名无 PUA 残留。
- Web 书库：返回 `book_list`、`has_more`、`total_count`；`web` 表解码正确。
- App 书城首页：返回 3 个顶层模块（排行榜、高分佳作、猜你喜欢）。
- App tab 推荐：`tab_type=25` 返回“小说”tab；`2/11/12/5/103/9` 等返回对应内容；部分 tab（看剧、商城）没有标准书籍数据。
- 整本下载：按章节区间下载 2 章成功，文本含元数据头和正文；另测 1 章链路通过。

## 4. 复现边界与失效排查

- 证书/签名常量、公共 query、服务端算法会随 App/网关版本变化。
- 若全部请求返回空响应，先核对 `official_api.py` 的 `SIGN_KEY`、`version_code`、`CHANNEL`、`HOST`。
- 若分类/推荐为空，先核对接口是否改版及分类 ID 是否仍存在于 Web 分类树。
- 若 Web 文本出现大量私用区字符，按新字体/样本重建两套 PUA 映射表。
- 若榜单 `algo_type` 返回了别的榜名，以响应 `cell_name` 为准，不要盲信请求参数。
