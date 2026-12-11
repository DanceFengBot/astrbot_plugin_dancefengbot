"""宵禁与回复延迟——NoneBot 适配层。

纯逻辑（时段解析、配置加载、判断）已搬到 :mod:`.core.curfew`；
这里只保留 NoneBot 的全局预处理钩子，并把 core 的 API 转出，
让既有调用点（``from . import curfew; curfew.describe()``）不用改。

AstrBot 侧不导入本模块，它直接用 ``core.curfew``。
"""

from __future__ import annotations

from nonebot import get_driver
from nonebot.matcher import Matcher
from nonebot.message import run_preprocessor
from nonebot.adapters import Event
from nonebot.exception import IgnoredException
from nonebot.adapters.onebot.v11 import MessageEvent

# 管理员判断：NoneBot 侧用 SUPERUSERS，core 侧不依赖框架
from .config import ADMINS
from .core.curfew import (
    CONFIG_FILE,
    DEFAULT_DELAY,
    DEFAULT_RANGES,
    TimeWindow,
    CurfewSettings,
    describe,
    active_window,
    current_settings,
)
from .core.logging import logger


def _is_admin_user(user_id) -> bool:
    if user_id in ADMINS:
        return True
    try:
        return str(user_id) in get_driver().config.superusers
    except Exception:
        return False


@run_preprocessor
async def _apply_curfew_and_delay(matcher: Matcher, event: Event) -> None:
    """全局运行前处理：宵禁时段静默拦截，其余情况按配置延迟。"""
    # 只处理消息事件；加好友请求等其它事件不受宵禁影响
    if not isinstance(event, MessageEvent):
        return

    settings = current_settings()
    user_id = getattr(event, "user_id", 0)

    window = active_window()
    if window is not None:
        if settings.admin_bypass and _is_admin_user(user_id):
            logger.debug(f"[宵禁] 管理员 QQ={user_id} 在 {window} 内调用，已放行")
        else:
            logger.info(f"[宵禁] 当前处于 {window}，已静默忽略 QQ={user_id} 的调用")
            # 抛出后 NoneBot 会取消该响应器，不执行任何处理函数、不发送任何消息
            raise IgnoredException("curfew")

    # 多步会话（got / receive）产生的临时响应器不再重复延迟，只延迟功能首次触发
    if matcher.temp:
        return

    low, high = settings.delay_min, settings.delay_max
    if high <= 0:
        return
    import random
    import asyncio

    delay = random.uniform(low, high) if high > low else low
    logger.debug(f"[延迟] 回复前等待 {delay:.2f} 秒（配置 {low:g}~{high:g} 秒）")
    await asyncio.sleep(delay)


__all__ = [
    "CONFIG_FILE",
    "DEFAULT_DELAY",
    "DEFAULT_RANGES",
    "CurfewSettings",
    "TimeWindow",
    "active_window",
    "current_settings",
    "describe",
]
