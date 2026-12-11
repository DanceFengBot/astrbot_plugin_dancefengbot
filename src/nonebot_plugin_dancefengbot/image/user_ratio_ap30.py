"""战力分析（AP30）图，对应 Java 端 ``com.DanceCube.image.UserRatioAP30Image``。"""

from __future__ import annotations

from ..token import Token
from .common import (
    BLACK,
    TextEffect,
    info_font,
    get_last_ratio,
    draw_music_grid,
    get_ratio_comment,
    prepare_ratio_card,
)
from ..core.logging import logger
from ..ratio.calculator import (
    average,
    get_all_rank_list,
    get_sub_ap30_list,
)
from ..api.lv_ratio_history import LvRatioHistory


class UserRatioAP30Image:
    @staticmethod
    async def generate(token: Token) -> bytes | None:
        logger.debug(f"[AP30图] 开始生成：userId={token.user_id}")
        drawer, info, lv_ratio, _ = await prepare_ratio_card(token, "Background3.png")
        if drawer is None:
            return None

        ratio_list = await LvRatioHistory.get(token)
        all_rank_list = await get_all_rank_list(token.bearer_token)
        ap30_list = get_sub_ap30_list(all_rank_list, True)

        await draw_music_grid(drawer, ap30_list, lv_ratio, dy_offset=0, max_rows=10)

        last = get_last_ratio(ratio_list, info)
        avg1 = average(ap30_list)
        logger.debug(f"[AP30图] userId={token.user_id} AP30={len(ap30_list)}首 平均战力={avg1:.4f}")
        extra = f"上次战力：{last}\nAP-30 战力：{avg1:.4f}\n" + get_ratio_comment(lv_ratio)
        drawer.font(info_font()).color(BLACK).draw_text(extra, 720, 160, TextEffect().set_space_height(-6))
        drawer.dispose()
        return drawer.get_image_bytes("png")
