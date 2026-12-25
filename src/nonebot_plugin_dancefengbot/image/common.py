"""战力图 / 分数图共享的素材与绘制逻辑。

字体等素材在首次使用时才加载（``localstore`` 数据目录中的素材由启动钩子
异步下载，模块导入时可能尚未就绪）。
"""

from __future__ import annotations

from functools import cache
from collections.abc import Sequence

from PIL import Image
from nonebot import logger

from .drawer import BLACK, WHITE, ImageDrawer, read_image
from .effect import TextEffect, ImageEffect
from ..config import DATA_DIR
from ..music.cover import ensure_covers, get_cover_or_default
from ..utils.fonts import load_font
from ..ratio.recorded import RecordedMusicInfo
from ..ratio.acc_grade import AccGrade

RATIO_IMAGE_PATH = DATA_DIR / "Images/UserRatioImage"


# 字体（与 Java 端 new Font(...) 对应）；用函数延迟加载，避免素材未就绪时被缓存成默认字体
def info_font():
    return load_font("得意黑", 45)


def id_font():
    return load_font("得意黑", 30)


def title_font():
    return load_font("Microsoft YaHei UI", 32)


def score_font():
    return load_font("庞门正道标题体", 52)


def combo_font():
    return load_font("庞门正道标题体", 15)


def level_font():
    return load_font("庞门正道标题体", 23)


@cache
def _asset(name: str) -> Image.Image | None:
    p = RATIO_IMAGE_PATH / name
    try:
        return Image.open(p).convert("RGBA")
    except Exception as exc:
        logger.error(f"[图片素材] 素材加载失败：{p} | {exc}")
        return None


def _grade_asset(grade: AccGrade) -> str:
    return {
        AccGrade.SSS_AP: "AP.png",
        AccGrade.SSS: "SSS.png",
        AccGrade.SS: "SS.png",
        AccGrade.S: "S.png",
        AccGrade.A: "A.png",
        AccGrade.B: "B.png",
        AccGrade.C: "C.png",
        AccGrade.D: "D.png",
    }.get(grade, "D.png")


def _card_asset(difficulty: int) -> str:
    if difficulty in (0, -1):
        return "Card1.png"
    if difficulty == 1:
        return "Card2.png"
    if difficulty == 2:
        return "Card3.png"
    return "Card1.png"


def _fix(grade: AccGrade) -> int:
    if grade in (AccGrade.SSS, AccGrade.C):
        return 0
    if grade == AccGrade.SS:
        return -17
    if grade == AccGrade.S:
        return -6
    return 5  # A B D 与 AP


def _badge_url(rank: int) -> str | None:
    base = "https://dancewebdemo.shenghuayule.com/dance/static/userCenter_img/"
    mapping = {
        0: "quanminxingBadge0.png",
        1: "quanminxingBadge1.png",
        2: "quanminxingBadge2.png",
        3: "quanminxingBadge3.png",
        4: "quanminxingBadge5.png",
        5: "quanminxingBadge6.png",
        6: "quanminxingBadge7.png",
    }
    name = mapping.get(rank)
    return base + name if name else None


async def prepare_ratio_card(
    token, background_name: str
) -> tuple[Image.Image | None, dict[str, Image.Image | None], object, int, int]:
    """准备战力图 / 分数图底卡：返回 (background, header_images, info, lv_ratio, rank)。

    这里只做网络与素材准备，**不做任何绘制**——绘制统一交给
    :func:`render_ratio_card` 在线程池中执行，避免 Pillow 阻塞事件循环。
    """
    from ..info.user import UserInfo
    from ..api.ladder import Ladder

    info = await UserInfo.get(token)
    ladder = await Ladder.get(token)
    current = next((item for item in ladder if item.is_current), None)
    rank = current.level_grade if current else -1
    logger.debug(f"[图片生成] 用户 {info.user_id} 段位={rank} 战力={info.lv_ratio} 背景={background_name}")

    bg = _asset(background_name)
    if bg is None:
        logger.error(f"[图片生成] 背景素材缺失，无法生成图片：{background_name}")
        return None, {}, info, 0, rank

    # 先把头像 / 头像框 / 称号 / 徽章全部下载完成（网络必须留在协程里 await）。
    header_images = await _fetch_header_images(info, rank)
    return bg, header_images, info, info.lv_ratio, rank


async def _fetch_header_images(info, rank: int) -> dict[str, Image.Image | None]:
    """预取头部素材（头像 / 头像框 / 称号 / 徽章），网络操作留在协程中。"""
    return {
        "headimg": await read_image(info.headimg_url),
        "headimg_box": await read_image(info.headimg_box_path_or_none),
        "title": await read_image(info.title_url_clean) if info.title_url_clean else None,
        "badge": await read_image(_badge_url(rank)) if _badge_url(rank) else None,
    }


def draw_header(drawer: ImageDrawer, images: dict[str, Image.Image | None]) -> None:
    """绘制头像、头像框、称号与段位徽章（使用预取好的图片对象）。"""
    drawer.draw_image(images.get("headimg"), 34, 180, 174, 174)
    drawer.draw_image(images.get("headimg_box"), -24, 122, 290, 290)
    if images.get("title") is not None:
        drawer.draw_image(images["title"], 13, 373, 230, 79)
    if images.get("badge") is not None:
        drawer.draw_image(images["badge"], -60, 122, 183, 120)


def draw_user_info_text(drawer: ImageDrawer, info, token, lv_ratio: int) -> None:
    """绘制左侧用户文本信息。"""
    user_info_text = f"{info.user_name}\n\n战队：{info.team_name_or_none}\n排名：{info.rank_nation}\n战力：{lv_ratio}"
    drawer.color(BLACK).font(id_font()).draw_text(f"ID：{token.user_id}", 245, 200)
    drawer.font(id_font()).draw_text(f"地区：{info.city_name}", 245, 230)
    drawer.font(info_font()).draw_text(user_info_text, 245, 160, TextEffect().set_max_width(230).set_space_height(0))


async def prefetch_covers(music_list: Sequence[RecordedMusicInfo], *, allow_github: bool = True) -> None:
    """绘制前预取缺失的封面（并发下载）。网络操作，必须在协程中先做完。

    ``allow_github=False`` 时只从官方接口/本地索引补封面，不访问 GitHub。
    """
    await ensure_covers((info.id for info in music_list), allow_github=allow_github)


def draw_music_grid(
    drawer: ImageDrawer,
    music_list: Sequence[RecordedMusicInfo],
    lv_ratio: int,
    dy_offset: int = 0,
    max_rows: int = 5,
) -> None:
    """绘制歌曲卡片网格（同步，线程内执行；封面需先由 :func:`prefetch_covers` 备好）。"""
    dx, dy = 395, 180
    index = 0
    for row in range(max_rows):
        for col in range(3):
            if index >= len(music_list):
                return
            info = music_list[index]
            index += 1
            dx2 = col * dx
            dy2 = row * dy + dy_offset

            cover = get_cover_or_default(info.id)
            card = _asset(_card_asset(info.difficulty))
            grade = _asset(_grade_asset(info.acc_grade))
            fix = _fix(info.acc_grade)
            effect = ImageEffect().set_arc(35)

            diff = f"+{info.ratio_int - lv_ratio}" if info.ratio_int > lv_ratio else str(info.ratio_int - lv_ratio)

            drawer.draw_image(cover, 16 + dx2, 621 + dy2, 130, 158, effect)
            drawer.draw_image(card, 15 + dx2, 620 + dy2)
            drawer.draw_image(grade, 285 + fix + dx2, 715 + dy2)
            drawer.font(title_font(), BLACK).draw_text(info.name, 160 + dx2, 624 + dy2, TextEffect().set_max_width(220))
            drawer.font(score_font()).draw_text(str(info.score), 160 + dx2, 662 + dy2)
            drawer.font(combo_font()).draw_text(
                f"{info.combo}\n{info.miss}\n{info.accuracy:.2f}%",
                230 + dx2,
                726 + dy2,
                TextEffect().set_space_height(1),
            )
            drawer.draw_text(f"> {info.ratio_int} ({diff})", 163 + dx2, 708 + dy2)
            drawer.font(level_font(), WHITE).draw_text(str(info.level), 17 + dx2, 753 + dy2)


def render_ratio_card(
    background: Image.Image,
    header_images: dict[str, Image.Image | None],
    info,
    token,
    lv_ratio: int,
    grid_blocks: Sequence[tuple[Sequence[RecordedMusicInfo], int, int]],
    extra_text: str | None = None,
) -> bytes:
    """把底卡、头部素材与若干歌曲网格画成 PNG（纯同步，供 to_thread 调用）。

    ``grid_blocks`` 每项为 ``(曲目列表, dy_offset, max_rows)``，
    绘制顺序与原来逐个 ``await draw_music_grid`` 时完全一致。
    """
    drawer = ImageDrawer(background.copy())
    draw_header(drawer, header_images)
    draw_user_info_text(drawer, info, token, lv_ratio)
    for music_list, dy_offset, max_rows in grid_blocks:
        draw_music_grid(drawer, music_list, lv_ratio, dy_offset=dy_offset, max_rows=max_rows)
    if extra_text is not None:
        drawer.font(info_font()).color(BLACK).draw_text(extra_text, 720, 160, TextEffect().set_space_height(-6))
    return drawer.get_image_bytes("png")


def get_last_ratio(ratio_list: list, info) -> int:
    if ratio_list:
        return ratio_list[-(2 if len(ratio_list) > 1 else 1)].ratio
    return info.lv_ratio


RATIO_COMMENTS = [
    '  "你已初步了解这款游戏了\n  继续练习吧~"',
    '  "你已经适应10级的歌曲了\n  继续练习吧~"',
    '  "你正在对线14级的歌了\n  继续加油~"',
    '  "你即将迈入大佬的行列\n  加油加油！"',
    '  "恭喜突破1800守门员\n  正式成为大佬啦！"',
    '  "你即将成神\n  请继续和1819对线"',
    '  "你已步入神的行列\n  快快杀19吧~"',
    '  "你已经成为外星人\n  正在薄纱一切歌曲"',
]


def get_ratio_comment(ratio: int) -> str:
    if ratio <= 1000:
        return RATIO_COMMENTS[0]
    if ratio < 1300:
        return RATIO_COMMENTS[1]
    if ratio < 1500:
        return RATIO_COMMENTS[2]
    if ratio < 1800:
        return RATIO_COMMENTS[3]
    if ratio < 1900:
        return RATIO_COMMENTS[4]
    if ratio < 2000:
        return RATIO_COMMENTS[5]
    if ratio < 2080:
        return RATIO_COMMENTS[6]
    if ratio <= 2100:
        return RATIO_COMMENTS[7]
    return ""
