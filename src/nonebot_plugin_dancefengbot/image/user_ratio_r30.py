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
    get_all_recent_list,
    get_sub_recent_30_list,
)
from ..api.lv_ratio_history import LvRatioHistory


class UserRatioRecent30Image:
    @staticmethod
    async def generate(token: Token) -> bytes | None:
        logger.debug(f"[R30图] 开始生成：userId={token.user_id}")
        background, header_images, info, lv_ratio, _ = await prepare_ratio_card(token, "Background5.png")
        if background is None:
            return None

        ratio_list = await LvRatioHistory.get(token)
        all_recent_list = await get_all_recent_list(token.bearer_token)
        recent30_list = get_sub_recent_30_list(all_recent_list, False)

        # 战力分析不访问 GitHub 封面索引
        await prefetch_covers(recent30_list, allow_github=False)

        last = get_last_ratio(ratio_list, info)
        avg1 = average(recent30_list)
        logger.debug(f"[R30图] userId={token.user_id} B30={len(recent30_list)}首 平均战力={avg1:.4f}")
        extra = f"上次战力：{last}\nR-30 战力：{avg1:.4f}\n" + get_ratio_comment(lv_ratio)
        return await asyncio.to_thread(
            render_ratio_card,
            background,
            header_images,
            info,
            token,
            lv_ratio,
            [(recent30_list, 0, 10)],
            extra,
        )
