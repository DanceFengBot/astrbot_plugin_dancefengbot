"""指定等级分数列表图，对应 Java 端 ``com.DanceCube.image.LevelScoresImage``。"""

from __future__ import annotations

import math
import asyncio

from ..token import Token
from .common import (
    prefetch_covers,
    render_ratio_card,
    prepare_ratio_card,
)
from ..core.logging import logger
from ..ratio.calculator import average, get_all_rank_list
from ..ratio.rank_music import RankMusicInfo


def _get_level_scores_for_level(music_info_list: list[RankMusicInfo], level: int) -> list[RankMusicInfo]:
    valid = [m for m in music_info_list if m.level == level and m.is_official()]
    valid.sort(key=lambda m: m.accuracy, reverse=True)
    return valid


def _get_total_pages(music_info_list: list[RankMusicInfo], level: int) -> int:
    return math.ceil(len(_get_level_scores_for_level(music_info_list, level)) / 30)


def _get_paginated_level_scores(music_info_list: list[RankMusicInfo], level: int, page: int) -> list[RankMusicInfo]:
    valid = _get_level_scores_for_level(music_info_list, level)
    start = (page - 1) * 30
    end = min(page * 30, len(valid))
    if start >= len(valid):
        return []
    return valid[start:end]


class LevelScoresImage:
    @staticmethod
    async def generate(token: Token, level: int, pages: int) -> bytes | None:
        logger.debug(f"[分数列表图] 开始生成：userId={token.user_id} level={level} page={pages}")
        background, header_images, info, lv_ratio, _ = await prepare_ratio_card(token, "Background4.png")
        if background is None:
            return None

        all_rank_list = await get_all_rank_list(token.bearer_token)
        level_scores_list = _get_paginated_level_scores(all_rank_list, level, pages)
        total_pages = _get_total_pages(all_rank_list, level)
        logger.debug(f"[分数列表图] level={level} 第{pages}/{total_pages}页，本页 {len(level_scores_list)} 首")

        await prefetch_covers(level_scores_list)

        avg1 = average(level_scores_list)
        extra = f"{level}分数列表\n战力：{avg1:.4f}\n第{pages}页，共{total_pages}页\n"
        return await asyncio.to_thread(
            render_ratio_card,
            background,
            header_images,
            info,
            token,
            lv_ratio,
            [(level_scores_list, 0, 10)],
            extra,
        )
