"""战力计算，对应 Java 端 ``com.DanceCube.ratio.RatioCalculator``。"""

from __future__ import annotations

import json
from typing import TypeVar
from datetime import datetime

from .recorded import RecordedMusicInfo
from .rank_music import RankMusicInfo
from ..utils.http import http_get
from .recent_music import RecentMusicInfo
from ..core.logging import logger

_BASE = "https://dancedemo.shenghuayule.com/Dance"

T = TypeVar("T", bound=RecordedMusicInfo)


def _time_key(value: str) -> datetime:
    """把游玩时间字符串解析成可比较的 datetime，解析不了排最后。"""
    text = str(value or "").strip()
    if not text:
        return datetime.min
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        pass
    for fmt in (
        "%Y-%m-%d %H:%M:%S.%f",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d",
        "%Y/%m/%d %H:%M:%S",
        "%Y/%m/%d",
    ):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return datetime.min


def _ratio_time_key(info: RecordedMusicInfo) -> tuple[float, datetime]:
    """战力倒序为主、游玩时间倒序为辅的排序键。"""
    return (info.ratio, _time_key(info.record_time))


def average(multi_info: list[T]) -> float:
    if not multi_info:
        return 0.0
    return sum(info.ratio for info in multi_info) / len(multi_info)


def _get_category_rank_list(json_str: str) -> list[RankMusicInfo]:
    try:
        arr = json.loads(json_str)
    except Exception as exc:
        logger.error(f"[战力计算] 榜单响应解析失败：{exc}；内容（前 200 字符）：{json_str[:200]}")
        return []
    result: list[RankMusicInfo] = []
    for obj in arr:
        for info in obj.get("ItemRankList", []):
            result.append(
                RankMusicInfo(
                    obj.get("MusicID", 0),
                    obj.get("Name", ""),
                    obj.get("OwnerType", 0),
                    info,
                )
            )
    return result


async def get_all_rank_list(auth: str) -> list[RankMusicInfo]:
    url = f"{_BASE}/api/User/GetMyRankNew?musicIndex="
    music_infos: list[RankMusicInfo] = []
    for i in range(2, 7):  # 2 3 4 5 6：国语 粤语 韩语 欧美 其它
        resp = await http_get(
            url + str(i),
            headers={"Authorization": auth},
            context=f"战力计算-榜单(musicIndex={i})",
        )
        if resp is not None:
            before = len(music_infos)
            music_infos.extend(_get_category_rank_list(resp.text))
            logger.debug(f"[战力计算] musicIndex={i} 取得 {len(music_infos) - before} 条成绩")
        else:
            logger.warning(f"[战力计算] musicIndex={i} 榜单请求失败，已跳过")
    logger.info(f"[战力计算] 榜单成绩合计 {len(music_infos)} 条")
    return music_infos


async def get_all_recent_list(auth: str) -> list[RecentMusicInfo]:
    resp = await http_get(
        f"{_BASE}/api/User/GetLastPlay",
        headers={"Authorization": auth},
        context="战力计算-最近游玩",
    )
    if resp is None:
        logger.error("[战力计算] 最近游玩记录请求失败")
        return []
    try:
        arr = json.loads(resp.text)
    except Exception as exc:
        logger.error(f"[战力计算] 最近游玩记录解析失败：{exc}；内容（前 200 字符）：{resp.text[:200]}")
        return []
    result = [RecentMusicInfo(e) for e in arr]
    logger.debug(f"[战力计算] 最近游玩记录 {len(result)} 条")
    return result


def is_ratio_valid(music_info: RecordedMusicInfo) -> bool:
    return music_info.level >= 0 and music_info.is_official()


def get_sub_rank_15_list(music_info_list: list[RankMusicInfo]) -> list[RankMusicInfo]:
    music_info_list.sort(key=_ratio_time_key, reverse=True)
    return [m for m in music_info_list if is_ratio_valid(m)][:15]


def get_sub_rank_30_list(music_info_list: list[RankMusicInfo]) -> list[RankMusicInfo]:
    music_info_list.sort(key=_ratio_time_key, reverse=True)
    return [m for m in music_info_list if is_ratio_valid(m)][:30]


def get_sub_recent_15_list(music_info_list: list[RecentMusicInfo], official_only: bool) -> list[RecentMusicInfo]:
    if not official_only:
        return music_info_list[:15]
    return [m for m in music_info_list if is_ratio_valid(m)][:15]


def get_sub_recent_30_list(music_info_list: list[RecentMusicInfo], official_only: bool) -> list[RecentMusicInfo]:
    if not official_only:
        return music_info_list[:30]
    return [m for m in music_info_list if is_ratio_valid(m)][:30]


def get_sub_ap30_list(music_info_list: list[RankMusicInfo]) -> list[RankMusicInfo]:
    music_info_list.sort(key=_ratio_time_key, reverse=True)
    return [m for m in music_info_list if is_ratio_valid(m) and m.accuracy == 100.0][:30]


async def get_song_records(auth: str, song_id: int) -> list[RankMusicInfo] | None:
    """查询歌曲 id 的个人成绩，按难度类型（``MusicLev``）排序返回。

    同一难度若存在多条记录（例如同一首歌出现在多个分类里），只保留准确率
    最高的一条。拉取榜单失败（返回空表）时返回 ``None``，交由调用方区分
    「查询失败」与「没有游玩记录」。
    """
    song_id = int(song_id)
    all_records = await get_all_rank_list(auth)
    if not all_records:
        return None

    best: dict[int, RankMusicInfo] = {}
    for record in all_records:
        if record.id != song_id:
            continue
        current = best.get(record.level_type)
        if current is None or record.accuracy > current.accuracy:
            best[record.level_type] = record

    logger.debug(f"[单曲成绩] id={song_id} 命中 {len(best)} 个难度：{sorted(best)}")
    return sorted(best.values(), key=lambda r: r.level_type)
