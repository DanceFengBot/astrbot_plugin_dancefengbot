"""个人信息图，对应 Java 端 ``com.DanceCube.image.UserInfoImage``。"""

from __future__ import annotations

import asyncio

from PIL import Image

from ..token import Token
from .common import _badge_url
from .drawer import ImageDrawer, read_image
from .effect import TextEffect
from ..config import DATA_DIR
from ..info.user import UserInfo
from ..api.ladder import Ladder
from ..info.status import InfoStatus
from ..utils.fonts import load_font
from ..core.logging import logger
from ..info.account import AccountInfo
from ..info.reply_item import ReplyItem

_BG_PATH = DATA_DIR / "Images/UserInfoImage/Background2.png"


def _open_background():
    """读取个人信息图背景（同步 I/O，调用方需放进线程池）。"""
    try:
        return Image.open(_BG_PATH).convert("RGBA")
    except Exception as exc:
        logger.error(f"[个人信息图] 背景图打开失败：{_BG_PATH} | {exc}")
        return None


class UserInfoImage:
    @staticmethod
    async def generate(token: Token, id: int) -> bytes | None:
        logger.debug(f"[个人信息图] 开始生成：请求者={token.user_id} 目标={id}")
        user_info = await UserInfo.get_by_id(token, id)
        ladder = await Ladder.get(token)
        current = next(
            (item for item in ladder if item.is_current and token.user_id == id),
            None,
        )
        rank = current.level_grade if current else -1

        if user_info.status == InfoStatus.NONEXISTENT:
            logger.warning(f"[个人信息图] 目标账号不存在：{id}")
            return None
        if not user_info.headimg_url:
            logger.error(f"[个人信息图] 目标 {id} 缺少头像地址，无法生成图片")
            return None

        # 背景图读取是同步磁盘 I/O，也丢到线程里，避免阻塞事件循环
        bg = await asyncio.to_thread(_open_background)
        if bg is None:
            return None

        logger.debug(
            f"[个人信息图] 目标 {id} 数据就绪：名称={user_info.user_name or '-'} "
            f"战力={user_info.lv_ratio} 段位={rank} 状态={user_info.status.value}"
        )

        # 先把所有图片素材下载完（网络留在协程里），再一次性丢线程绘制
        headimg = await read_image(user_info.headimg_url)
        headimg_box = (
            await read_image(user_info.headimg_box_path_or_none) if user_info.headimg_box_path_or_none else None
        )
        title = await read_image(user_info.title_url_clean) if user_info.title_url_clean else None
        badge = _badge_url(rank)
        badge_img = await read_image(badge) if badge else None

        # 本人视角还要多取账户 / 回复项数据，同样是网络操作
        account_info = reply_item = None
        if user_info.status != InfoStatus.PRIVATE and token.user_id == id:
            account_info = await AccountInfo.get(token)
            reply_item = await ReplyItem.get(token)

        return await asyncio.to_thread(
            _render_user_info,
            bg,
            user_info,
            token,
            id,
            rank,
            headimg,
            headimg_box,
            title,
            badge_img,
            account_info,
            reply_item,
            current,
        )


def _render_user_info(
    bg,
    user_info,
    token,
    id: int,
    rank: int,
    headimg,
    headimg_box,
    title,
    badge_img,
    account_info,
    reply_item,
    current,
) -> bytes:
    """纯同步绘制个人信息图（线程池内执行）。"""
    drawer = ImageDrawer(bg)

    drawer.draw_image(headimg, 120, 150, 137, 137)
    if headimg_box is not None:
        drawer.draw_image(headimg_box, 74, 104, 230, 230)
    if title is not None:
        drawer.draw_image(title, 95, 300, 190, 68)
    if badge_img is not None:
        drawer.draw_image(badge_img, 25, 95, 183, 120)

    effect = TextEffect().set_max_width(235).set_space_height(0)
    drawer.font(load_font("得意黑", 36))

    if user_info.status != InfoStatus.PRIVATE:
        gold = "不可见"
        played_times = "不可见"
        region = "无"
        ladder_score = "不可见"
        if token.user_id == id:
            gold = str(account_info.gold)
            played_times = str(reply_item.played_times)
            if current is not None:
                ladder_score = str(current.level_point)
            region = str(user_info.city_name)

        team = user_info.team_name_or_none if user_info.team_name_or_none else "无"
        drawer.draw_text(
            f"{user_info.user_name}\n\n战队：{team}\n战力：{user_info.lv_ratio}\n金币：{gold}",
            293,
            137,
            effect,
        ).draw_text(
            f"积分：{user_info.music_score}\n"
            f"全连率：{user_info.combo_percent / 100:.2f}%\n"
            f"全国排名：{user_info.rank_nation}\n"
            f"游玩次数：{played_times}\n"
            f"天梯分：{ladder_score}",
            106,
            472,
            effect,
        ).font(load_font("得意黑", 20)).draw_text(f"ID：{user_info.user_id}\n地区：{region}", 293, 175, effect)
    else:
        city = user_info.city_name if user_info.city_name else "无"
        drawer.draw_text(
            f"{user_info.user_name}\n\n地区：{city}\n战力：{user_info.lv_ratio}",
            293,
            137,
            effect,
        ).draw_text("该账号已设置隐私", 106, 472).font(load_font("得意黑", 20)).draw_text(
            "ID：" + str(user_info.user_id), 293, 170
        )

    return drawer.get_image_bytes("png")
