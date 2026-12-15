"""官方排行榜封面缓存。

**为什么需要它**

舞立方的官方逐首接口 ``MusicData/GetInfo`` 已 403 不可用，而社区索引
（``dfb-miscellaneous``）的官谱快照每月才更新一次，新曲会缺。

但官方还有一个**免 token、实时**的接口：

```
GET /Dance/api/User/GetMusicRankingNew?musicIndex=0&page=N&pagesize=50
```

它返回当前全部上榜曲目（实测 1040 首），**带曲名、封面、难度与各难度实时榜一**。
翻完全部页约 53 次请求，拿到后缓存到磁盘，供封面解析优先使用。

**数据边界**（2026-12-12 实测）

* 1040 首，ID 范围 2 ~ 23870，新曲齐全
* 缺 42 首旧曲（已下架/长期不上榜），这批靠月度索引补
* **没有物量**：`MusicCombo` 在 `MusicItemList`（用户维度），此处拿不到

**优先级定位**

官方排行榜是「官方优先」策略的第一顺位：

```
官方排行榜（本模块，实时）
    -> 官方 GetInfo（逐首，当前 403）
    -> GitHub 月度索引（旧曲兜底）
    -> wlfmaple（第三兜底）
```
"""

from __future__ import annotations

import json
import time
import asyncio
from pathlib import Path

from ..config import DATA_DIR
from ..utils.http import http_get
from ..core.logging import logger

RANKING_API = "https://dancedemo.shenghuayule.com/Dance/api/User/GetMusicRankingNew"
ALL_MUSIC_INDEX = 0

# 每页固定只返回 20 条（接口忽略 pagesize），翻页上限用于防止死循环
_MAX_PAGES = 120
_MAX_PAGE_FAILURES = 3
_PAGE_INTERVAL = 0.12  # 请求间隔，避免触发限流
_PREFETCH_TIMEOUT = 25

# 缓存文件与 TTL
RANKING_CACHE_FILE: Path = DATA_DIR / "Images" / "Cover" / "OfficialRanking.json"
CACHE_TTL_SECONDS = 24 * 3600

# 进程内缓存：{MusicID: cover_url}
_ranking_cache: dict[int, str] = {}
_cache_loaded = False
_cache_mtime: float | None = None


def _read_cache_file() -> tuple[dict[int, str], float]:
    """读磁盘缓存，返回 ({id: cover}, mtime)。失败返回空表。"""
    try:
        mtime = RANKING_CACHE_FILE.stat().st_mtime
    except OSError:
        return {}, 0.0

    try:
        raw = json.loads(RANKING_CACHE_FILE.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning(f"[排行榜封面] 缓存读取失败，已忽略：{exc}")
        return {}, 0.0

    result: dict[int, str] = {}
    if isinstance(raw, dict):
        for key, value in raw.items():
            try:
                music_id = int(key)
            except (TypeError, ValueError):
                continue
            cover = ""
            if isinstance(value, str):
                cover = value
            elif isinstance(value, dict):
                cover = str(value.get("cover") or "")
            if cover:
                result[music_id] = cover
    return result, mtime


def _write_cache_file(items: dict[int, str]) -> float:
    """原子写入缓存，返回写入后的 mtime（失败时返回当前时间）。"""
    try:
        RANKING_CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        payload = {str(k): v for k, v in sorted(items.items())}
        tmp = RANKING_CACHE_FILE.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=0), encoding="utf-8")
        tmp.replace(RANKING_CACHE_FILE)
        logger.info(f"[排行榜封面] 缓存已写入 {len(items)} 条：{RANKING_CACHE_FILE}")
        try:
            return RANKING_CACHE_FILE.stat().st_mtime
        except OSError:
            return time.time()
    except OSError as exc:
        logger.warning(f"[排行榜封面] 缓存写入失败：{exc}")
        return time.time()


def get_cached_cover(music_id: int) -> str:
    """从进程/磁盘缓存取封面地址；没有返回空串。

    这里刻意做成同步只读：调用方多在绘图线程里并发取图，避免 await 开销。
    """
    global _ranking_cache, _cache_loaded, _cache_mtime

    if not _cache_loaded:
        cached, mtime = _read_cache_file()
        _ranking_cache = cached
        _cache_mtime = mtime
        _cache_loaded = True
        if cached:
            logger.debug(f"[排行榜封面] 已加载磁盘缓存 {len(cached)} 条")

    return _ranking_cache.get(music_id, "")


def cache_age_seconds() -> float:
    """缓存年龄（秒）；无缓存返回 inf。"""
    if _cache_mtime is None:
        _, mtime = _read_cache_file()
        if not mtime:
            return float("inf")
        return time.time() - mtime
    return time.time() - _cache_mtime


def is_cache_stale() -> bool:
    return cache_age_seconds() > CACHE_TTL_SECONDS


async def fetch_ranking(force: bool = False) -> dict[int, str]:
    """拉取官方排行榜封面全量，返回 {MusicID: cover}。

    失败时返回已有缓存（可能为空），不抛异常。
    """
    global _ranking_cache, _cache_loaded, _cache_mtime

    if not force and not is_cache_stale():
        get_cached_cover(0)  # 触发一次磁盘缓存加载
        if _ranking_cache:
            logger.debug(f"[排行榜封面] 缓存仍有效，跳过拉取（{len(_ranking_cache)} 条）")
            return dict(_ranking_cache)

    logger.info("[排行榜封面] 开始拉取官方排行榜封面清单")
    start = time.perf_counter()
    result: dict[int, str] = {}
    page = 1
    failures = 0

    while page <= _MAX_PAGES:
        url = f"{RANKING_API}?musicIndex={ALL_MUSIC_INDEX}&page={page}&pagesize=50"
        resp = await http_get(url, context=f"排行榜封面(page={page})")

        if resp is None or resp.status_code != 200:
            failures += 1
            status = resp.status_code if resp is not None else "无响应"
            logger.warning(f"[排行榜封面] 第 {page} 页失败（状态 {status}，连续失败 {failures}/{_MAX_PAGE_FAILURES}）")
            if failures >= _MAX_PAGE_FAILURES:
                break
            page += 1
            continue

        failures = 0
        try:
            data = resp.json()
        except Exception as exc:
            logger.warning(f"[排行榜封面] 第 {page} 页解析失败：{exc}")
            break

        items = data.get("List") if isinstance(data, dict) else None
        if not items:
            break

        for item in items:
            music_id = item.get("MusicID")
            cover = str(item.get("Cover") or "").strip()
            if music_id is None or not cover:
                continue
            # 去掉 /200 缩放后缀，取原图
            if cover.endswith("/200"):
                cover = cover[: -len("/200")]
            result[int(music_id)] = cover

        page += 1
        await asyncio.sleep(_PAGE_INTERVAL)

    elapsed = time.perf_counter() - start
    if result:
        logger.info(f"[排行榜封面] 拉取完成：{len(result)} 首，翻到第 {page - 1} 页，耗时 {elapsed:.1f}s")
        mtime = _write_cache_file(result)
        _ranking_cache = result
        _cache_loaded = True
        _cache_mtime = mtime
        return dict(result)

    logger.error("[排行榜封面] 拉取失败，沿用已有缓存")
    return dict(_ranking_cache)


def is_in_ranking(music_id: int) -> bool:
    """该 ID 是否出现在官方排行榜缓存里。

    排行榜只列官谱，所以命中即可判定为官谱；``is_official()`` 用它兜底
    白名单滞后的新曲。
    """
    return bool(get_cached_cover(music_id))


__all__ = [
    "CACHE_TTL_SECONDS",
    "RANKING_CACHE_FILE",
    "cache_age_seconds",
    "fetch_ranking",
    "get_cached_cover",
    "is_cache_stale",
    "is_in_ranking",
]
