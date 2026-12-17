"""官方自制谱（商品曲）数据源。

**为什么需要它**

自制谱封面此前只能靠社区索引（``dfb-miscellaneous``）——那份索引只有
``MusicID`` 和封面 URL，**没有曲名**，而且每日更新有延迟。官方其实有
一个免 token 的商品曲列表接口，一条记录里同时给出封面、曲名、谱师、
音频与难度：

```
GET /Dance/api/Goods/GetGoodsMusic?page=N&pagesize=1000&orderby=3&ordertype=2
```

实测（2026-12-17）：7 页、6123 首、约 18 MB、耗时 11 秒，
``PicPath`` 与 ``AudioUrl`` 覆盖率均为 100%。

**与社区索引的关系**

两者互补，都要：

* 官方接口覆盖**最新上架**的曲目（实测比索引多 7 首）
* 社区索引保留**已下架**的历史曲目（实测多 139 首）

**认证**

不需要。带不带 token 返回一致，唯一受账号影响的是 ``IsPurchased``。
"""

from __future__ import annotations

import json
import time
import asyncio
from typing import Any
from pathlib import Path

from ..config import DATA_DIR
from ..utils.http import http_get
from ..core.logging import logger

GOODS_API = "https://dancedemo.shenghuayule.com/Dance/api/Goods/GetGoodsMusic"
GOODS_INFO_API = "https://dancedemo.shenghuayule.com/Dance/api/MusicData/GetGoodsInfo"
_PAGE_SIZE = 1000
_MAX_PAGES = 20
_PAGE_INTERVAL = 0.2
_MAX_PAGE_FAILURES = 3

GOODS_CACHE_FILE: Path = DATA_DIR / "Images" / "Cover" / "GoodsMusic.json"
CACHE_TTL_SECONDS = 24 * 3600

# 进程内缓存：{MusicID: {"name", "pic", "audio", "owner"}}
_goods_cache: dict[int, dict[str, Any]] = {}
_cache_loaded = False
_cache_mtime: float | None = None

# 单曲接口「确认不存在」的负缓存，避免同一首反复请求
_missing_ids: set[int] = set()


def _normalize(item: dict[str, Any]) -> tuple[int, dict[str, Any]] | None:
    """从接口原始记录提炼我们需要的字段，返回 ``(MusicID, 数据)``。"""
    mid = item.get("MusicID")
    if mid is None:
        return None
    try:
        music_id = int(mid)
    except (TypeError, ValueError):
        return None

    data = {
        "name": str(item.get("GoodsName") or "").strip(),
        "pic": str(item.get("PicPath") or "").strip(),
        "audio": str(item.get("AudioUrl") or "").strip(),
        "owner": str(item.get("OwnerName") or "").strip(),
    }
    return music_id, data


def _read_cache_file() -> tuple[dict[int, dict[str, Any]], float]:
    try:
        mtime = GOODS_CACHE_FILE.stat().st_mtime
    except OSError:
        return {}, 0.0

    try:
        raw = json.loads(GOODS_CACHE_FILE.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning(f"[自制谱数据] 缓存读取失败，已忽略：{exc}")
        return {}, 0.0

    result: dict[int, dict[str, Any]] = {}
    if isinstance(raw, dict):
        for key, value in raw.items():
            try:
                music_id = int(key)
            except (TypeError, ValueError):
                continue
            if isinstance(value, dict):
                result[music_id] = value
            elif isinstance(value, str) and value:
                # 兼容旧格式（只有封面 URL）
                result[music_id] = {"name": "", "pic": value, "audio": "", "owner": ""}
    return result, mtime


def _write_cache_file(items: dict[int, dict[str, Any]]) -> float:
    """原子写入缓存，返回 mtime。"""
    try:
        GOODS_CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        payload = {str(k): v for k, v in sorted(items.items())}
        tmp = GOODS_CACHE_FILE.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        tmp.replace(GOODS_CACHE_FILE)
        logger.info(f"[自制谱数据] 缓存已写入 {len(items)} 条：{GOODS_CACHE_FILE}")
        try:
            return GOODS_CACHE_FILE.stat().st_mtime
        except OSError:
            return time.time()
    except OSError as exc:
        logger.warning(f"[自制谱数据] 缓存写入失败：{exc}")
        return time.time()


def _ensure_loaded() -> None:
    global _goods_cache, _cache_loaded, _cache_mtime
    if _cache_loaded:
        return
    cached, mtime = _read_cache_file()
    _goods_cache = cached
    _cache_mtime = mtime
    _cache_loaded = True
    if cached:
        logger.debug(f"[自制谱数据] 已加载磁盘缓存 {len(cached)} 条")


def get_goods(music_id: int) -> dict[str, Any] | None:
    """取单首自制谱的官方数据；没有返回 ``None``。"""
    _ensure_loaded()
    return _goods_cache.get(music_id)


def get_cover(music_id: int) -> str:
    """取自制谱封面地址；没有返回空串。"""
    item = get_goods(music_id)
    return str(item.get("pic") or "") if item else ""


async def fetch_one(music_id: int) -> dict[str, Any] | None:
    """按需拉取单首自制谱信息（出图缺封面时用）。

    走 ``MusicData/GetGoodsInfo``，单次约 2.3 KB，比全量 18 MB 快得多。
    官谱或不存在时接口返回 ``null``，此时记入负缓存避免重复请求。

    拉到后写回进程内缓存，但不落盘——落盘交给每日的全量拉取。
    """
    _ensure_loaded()

    if music_id in _goods_cache:
        return _goods_cache[music_id]
    if music_id in _missing_ids:
        return None

    resp = await http_get(
        f"{GOODS_INFO_API}?musicId={music_id}",
        context=f"自制谱单曲(id={music_id})",
    )
    if resp is None or resp.status_code != 200:
        # 网络问题不记负缓存，下次还会重试
        return None

    try:
        data = resp.json()
    except Exception as exc:
        logger.debug(f"[自制谱数据] id={music_id} 单曲响应解析失败：{exc}")
        return None

    if not isinstance(data, dict):
        # 官谱 / 不存在都返回 null
        _missing_ids.add(music_id)
        logger.debug(f"[自制谱数据] id={music_id} 非自制谱（接口返回 null）")
        return None

    normalized = _normalize(data)
    if normalized is None:
        _missing_ids.add(music_id)
        return None

    mid, item = normalized
    _goods_cache[mid] = item
    logger.debug(f"[自制谱数据] id={music_id} 已按需拉取：{item.get('name')!r}")
    return item


def get_name(music_id: int) -> str:
    item = get_goods(music_id)
    return str(item.get("name") or "") if item else ""


def all_ids() -> set[int]:
    _ensure_loaded()
    return set(_goods_cache)


def search(keyword: str, limit: int = 15) -> list[tuple[int, dict[str, Any]]]:
    """按曲名子串搜索（不区分大小写），供「搜不到新曲」场景用。"""
    _ensure_loaded()
    kw = (keyword or "").strip().lower()
    if not kw:
        return []
    hits: list[tuple[int, dict[str, Any]]] = []
    for music_id, item in _goods_cache.items():
        if kw in str(item.get("name") or "").lower():
            hits.append((music_id, item))
            if len(hits) >= limit:
                break
    return hits


def cache_age_seconds() -> float:
    _ensure_loaded()
    if not _cache_mtime:
        return float("inf")
    return time.time() - _cache_mtime


def is_cache_stale() -> bool:
    return cache_age_seconds() > CACHE_TTL_SECONDS


async def fetch_goods(force: bool = False) -> dict[int, dict[str, Any]]:
    """拉取全量自制谱列表，返回 ``{MusicID: {...}}``。

    失败时返回已有缓存（可能为空），不抛异常。
    """
    global _goods_cache, _cache_loaded, _cache_mtime

    _ensure_loaded()

    if not force and not is_cache_stale() and _goods_cache:
        logger.debug(f"[自制谱数据] 缓存仍有效，跳过拉取（{len(_goods_cache)} 条）")
        return dict(_goods_cache)

    logger.info("[自制谱数据] 开始拉取官方自制谱列表")
    start = time.perf_counter()
    result: dict[int, dict[str, Any]] = {}
    page = 1
    failures = 0
    total = 0

    while page <= _MAX_PAGES:
        url = f"{GOODS_API}?page={page}&pagesize={_PAGE_SIZE}&orderby=3&ordertype=2"
        resp = await http_get(url, context=f"自制谱列表(page={page})")

        if resp is None or resp.status_code != 200:
            failures += 1
            status = resp.status_code if resp is not None else "无响应"
            logger.warning(f"[自制谱数据] 第 {page} 页失败（状态 {status}，连续失败 {failures}/{_MAX_PAGE_FAILURES}）")
            if failures >= _MAX_PAGE_FAILURES:
                break
            page += 1
            continue

        failures = 0
        try:
            data = resp.json()
        except Exception as exc:
            logger.warning(f"[自制谱数据] 第 {page} 页解析失败：{exc}")
            break

        if isinstance(data, dict):
            if page == 1:
                total = int(data.get("RecordCount") or 0)
            items = data.get("List") or []
        elif isinstance(data, list):
            items = data
        else:
            items = []

        if not items:
            break

        for raw in items:
            if not isinstance(raw, dict):
                continue
            normalized = _normalize(raw)
            if normalized is None:
                continue
            music_id, data = normalized
            result[music_id] = data

        page += 1
        await asyncio.sleep(_PAGE_INTERVAL)

    elapsed = time.perf_counter() - start
    if result:
        with_cover = sum(1 for v in result.values() if v.get("pic"))
        logger.info(
            f"[自制谱数据] 拉取完成：{len(result)} 首（接口报告 {total or '未知'}），"
            f"有封面 {with_cover} 首，翻到第 {page - 1} 页，耗时 {elapsed:.1f}s"
        )
        mtime = _write_cache_file(result)
        _goods_cache = result
        _cache_loaded = True
        _cache_mtime = mtime
        return dict(result)

    logger.error("[自制谱数据] 拉取失败，沿用已有缓存")
    return dict(_goods_cache)


__all__ = [
    "CACHE_TTL_SECONDS",
    "GOODS_API",
    "GOODS_CACHE_FILE",
    "GOODS_INFO_API",
    "all_ids",
    "cache_age_seconds",
    "fetch_goods",
    "fetch_one",
    "get_cover",
    "get_goods",
    "get_name",
    "is_cache_stale",
    "search",
]
