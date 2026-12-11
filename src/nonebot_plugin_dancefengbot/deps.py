"""NoneBot 适配层依赖。

**文件职责已收窄**：真正的工具（计时、图片落盘、缓存清理、Token 解析）都搬到了
:mod:`.core.utils`，这里只保留 NoneBot 特有的命令规则（``Rule`` / ``Matcher``）。

导入本模块需要 NoneBot。框架无关代码请直接用 ``core.utils``。
"""

from __future__ import annotations

import asyncio

from nonebot import get_driver
from nonebot.rule import Rule
from nonebot.matcher import Matcher
from nonebot.adapters.onebot.v11 import (
    MessageEvent,
    MessageSegment,
    GroupMessageEvent,
    PrivateMessageEvent,
)

from .token import Token
from .config import ADMINS
from .core.utils import (
    ON_INVALID,
    ON_NO_LOGIN,
    Timer,
    clear_cache,
    save_generated_image,
)

# 这两个文案在 core.utils 已定义，这里仅做转出（保持旧的导入路径可用）


async def _is_private(event) -> bool:
    return isinstance(event, PrivateMessageEvent)


async def _is_group(event) -> bool:
    return isinstance(event, GroupMessageEvent)


private_rule = Rule(_is_private)
group_rule = Rule(_is_group)


def is_admin_user(user_id: int) -> bool:
    if user_id in ADMINS:
        return True
    try:
        superusers = get_driver().config.superusers
        return str(user_id) in superusers
    except Exception:
        return False


async def _is_admin(event) -> bool:
    return isinstance(event, MessageEvent) and is_admin_user(event.user_id)


admin_rule = Rule(_is_admin)


async def to_thread(func, *args, **kwargs):
    """在独立线程中运行阻塞调用，避免阻塞事件循环。"""
    return await asyncio.to_thread(func, *args, **kwargs)


def generated_image_segment(image_bytes: bytes, method: str, qq: str | int, ext: str = "png") -> MessageSegment:
    """把生成的图片存入缓存目录后，以源文件（本地路径）形式发送。"""
    path = save_generated_image(image_bytes, method, qq, ext)
    return MessageSegment.image(path.resolve().as_uri())


async def resolve_token(
    matcher: Matcher,
    qq,
    no_login: str = ON_NO_LOGIN,
    invalid: str = ON_INVALID,
) -> Token | None:
    """按 id 解析可用 Token；失效时通过 matcher 发提示并返回 ``None``。

    NoneBot 专用薄封装，真正的判断逻辑在 ``core.utils.resolve_token_async``。
    """
    from .core.utils import resolve_token_async

    token, message = await resolve_token_async(qq, no_login=no_login, invalid=invalid)
    if token is None and message:
        await matcher.send(message)
    return token


__all__ = [
    "ON_INVALID",
    "ON_NO_LOGIN",
    "Timer",
    "admin_rule",
    "clear_cache",
    "generated_image_segment",
    "group_rule",
    "is_admin_user",
    "private_rule",
    "resolve_token",
    "save_generated_image",
    "to_thread",
]
