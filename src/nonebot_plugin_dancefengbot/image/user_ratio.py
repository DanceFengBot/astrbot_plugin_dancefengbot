from __future__ import annotations

import asyncio

from nonebot import logger

from ..token import Token
from .common import (
    get_last_ratio,
    prefetch_covers,
    get_ratio_comment,
    render_ratio_card,
    prepare_ratio_card,
)
from ..ratio.calculator import (
    average,
    get_all_rank_list,
    get_all_recent_list,
    get_sub_rank_15_list,
    get_sub_recent_15_list,
)
from ..api.lv_ratio_history import LvRatioHistory


class UserRatioImage:
    @staticmethod
    async def generate(token: Token) -> bytes | None:
        logger.debug(f"[B15-R15图] 开始生成：userId={token.user_id}")
        background, header_images, info, lv_ratio, _ = await prepare_ratio_card(token, "Background1.png")
        if background is None:
            return None

        ratio_list = await LvRatioHistory.get(token)
        all_rank_list = await get_all_rank_list(token.bearer_token)
        all_recent_list = await get_all_recent_list(token.bearer_token)
        rank15_list = get_sub_rank_15_list(all_rank_list)
        recent15_list = get_sub_recent_15_list(all_recent_list, False)

        # 两段网格的封面一次性预取完，再进线程绘制；战力分析不访问 GitHub 封面索引
        await prefetch_covers(rank15_list, allow_github=False)
        await prefetch_covers(recent15_list, allow_github=False)

        last = get_last_ratio(ratio_list, info)
        avg1 = average(rank15_list)
        avg2 = average(recent15_list)
        all_avg = (avg1 + avg2) / 2
        logger.debug(
            f"[B15-R15图] userId={token.user_id} B15={len(rank15_list)}首 "
            f"R15={len(recent15_list)}首 平均战力={all_avg:.4f}"
        )
        extra = (
            f"上次战力：{last}\n"
            f"B-15 战力：{avg1:.4f}\n"
            f"R-15 战力：{avg2:.4f}\n"
            f"平均战力：{all_avg:.5f}\n" + get_ratio_comment(lv_ratio)
        )
        return await asyncio.to_thread(
            render_ratio_card,
            background,
            header_images,
            info,
            token,
            lv_ratio,
            [(rank15_list, 0, 5), (recent15_list, 1065, 5)],
            extra,
        )
