"""Creator feature services shared by AstrBot and NoneBot adapters."""

from __future__ import annotations

import asyncio

from .token import Token
from .api.maker import PublishedMusic, generate_music_code
from .core.logging import logger

PAGE_SIZE = 10
MAX_CODES = 50
MAX_FAMILY = 30
_MAX_CONSECUTIVE_FAILURES = 3


def format_maker_info(info) -> str:
    return "\n".join(
        [
            "🎨 创作者信息",
            f"名称：{info.user_name or '未知'}",
            f"ID：{info.user_id}",
            f"创作等级：Lv.{info.maker_grade}",
            f"创作经验：{info.maker_exp:,}",
            f"创作金币：{info.total_profit:,}",
            "创作者认证：已开通",
            "",
            "发送“我的自制谱”查看已发布作品",
        ]
    )


def format_not_creator(info) -> str:
    return "\n".join(
        [
            "🎨 创作者信息",
            f"名称：{info.user_name or '未知'}",
            f"ID：{info.user_id}",
            "创作者认证：未开通",
            "",
            "你好像还不是舞立方的创作者哦～",
            "在舞立方完成谱师认证并发布自制谱后，就能查看创作数据、生成兑换码啦",
        ]
    )


def format_published(items: list[PublishedMusic], page: int, total: int = 0, has_more: bool = False) -> str:
    lines = [f"🎼 我的自制谱（第 {page} 页）"]
    for item in items:
        details = [f"{item.price_sale} 金币/天"] if item.price_sale else []
        if item.clicks_ratio:
            details.append(f"点播 {item.clicks_ratio}")
        lines.append(f"{item.music_id}  {item.name}" + ("  " + "  ".join(details) if details else ""))
    lines.append(f"共 {total} 首" if total else f"本页 {len(items)} 首")
    if has_more:
        lines.append(f"发送“我的自制谱 {page + 1}”查看下一页")
    return "\n".join(lines)


def format_codes(music_id: int, codes: list[str], requested: int) -> str:
    title = f"🎟 兑换码生成完成（歌曲 {music_id}，共 {len(codes)} 个）"
    if requested != len(codes):
        title = f"🎟 兑换码部分生成成功（歌曲 {music_id}，请求 {requested} 个，成功 {len(codes)} 个）"
    return "\n".join([title, "", *codes, "", "⚠️ 兑换码仅可使用一次，请勿公开分享"])


def format_family(entries: list[tuple[PublishedMusic, str]], skipped: int) -> str:
    lines = [f"🎟 兑换码全家桶（共 {len(entries) + skipped} 首）", ""]
    for music, code in entries:
        lines.extend([f"{music.music_id}  {music.name}", code])
    if skipped:
        lines.append(f"（有 {skipped} 首生成失败，可能已下架或没有权限）")
    lines.extend(["", "⚠️ 兑换码仅可使用一次，请勿公开分享"])
    return "\n".join(lines)


async def generate_codes(token: Token, music_id: int, count: int) -> list[str]:
    codes = []
    failures = 0
    for index in range(count):
        code = await generate_music_code(token, music_id, index)
        if code:
            codes.append(code)
            failures = 0
        else:
            failures += 1
            logger.warning(f"[创作者] 第 {index + 1}/{count} 个兑换码生成失败：musicId={music_id}")
            if failures >= _MAX_CONSECUTIVE_FAILURES:
                break
        await asyncio.sleep(0.1)
    return codes


async def generate_family(token: Token) -> tuple[list[tuple[PublishedMusic, str]], int] | None:
    charts = []
    page = 1
    while len(charts) < MAX_FAMILY:
        result = await PublishedMusic.get_page(token, page, 15)
        if result is None:
            if page == 1:
                return None
            break
        items, total = result
        if not items:
            break
        charts.extend(items)
        if (total and page * 15 >= total) or len(items) < 15:
            break
        page += 1
    charts = charts[:MAX_FAMILY]
    entries, skipped = [], 0
    for index, music in enumerate(charts):
        code = await generate_music_code(token, music.music_id, index)
        if code:
            entries.append((music, code))
        else:
            skipped += 1
        await asyncio.sleep(0.1)
    return entries, skipped
