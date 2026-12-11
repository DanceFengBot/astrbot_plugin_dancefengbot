"""框架无关的通用工具：计时、图片缓存落盘、Token 解析。

这些原本混在 ``deps.py`` 里，和 NoneBot 的 Rule/Matcher 绑在一起。
拆出来后，业务侧（含 AstrBot 适配层）可以直接复用，不需要任何框架对象。
"""

from __future__ import annotations

import re
import time
import asyncio
from pathlib import Path
from datetime import datetime

from .paths import cache_dir
from .logging import logger

# 缓存文件名中的日期格式，形如 ``UserInfoImage_2587037271_20261008.png``
_DATE_FORMAT = "%Y%m%d"

ON_NO_LOGIN = '好像还没有登录诶(´。＿。｀)\n私信发送"登录"一起来玩吧！'
ON_INVALID = "小枫看到登录身份过期了💦\n重新私信登录恢复吧💦"


class Timer:
    """统计一段业务耗时（毫秒），用于调试输出。"""

    __slots__ = ("_start",)

    def __init__(self) -> None:
        self._start = time.perf_counter()

    @property
    def elapsed_ms(self) -> int:
        return int((time.perf_counter() - self._start) * 1000)

    def __str__(self) -> str:
        return f"{self.elapsed_ms}ms"


def _today_stamp() -> str:
    """当天日期戳（``YYYYMMDD``），用于拼接缓存文件名。"""
    return datetime.now().strftime(_DATE_FORMAT)


def save_generated_image(image_bytes: bytes, method: str, qq: str | int, ext: str = "png") -> Path:
    """把代码生成的图片保存到缓存目录，返回落盘路径。

    文件名为 ``<操作>_<id>_<日期>.<ext>``，同一天同一操作会覆盖，避免缓存膨胀。

    文件名做了安全化：QQ 官方平台的 sender id 是 openid，很长且可能含特殊字符，
    直接拼进文件名会因路径分隔符或超长而写盘失败。
    """
    target = cache_dir()
    target.mkdir(parents=True, exist_ok=True)
    safe_qq = re.sub(r"[^0-9A-Za-z_-]", "_", str(qq))[:80] or "user"
    safe_method = re.sub(r"[^0-9A-Za-z_-]", "_", str(method)) or "image"
    path = target / f"{safe_method}_{safe_qq}_{_today_stamp()}.{ext.lstrip('.')}"
    path.write_bytes(image_bytes)
    logger.debug(f"[图片缓存] 生成图片已保存：{path}")
    return path


def clear_cache(keep_current_day: bool = False) -> int:
    """清理缓存目录，返回删除的文件数。

    ``keep_current_day=True`` 时保留文件名日期为当天的缓存（启动时清掉上次运行
    遗留的图片）；默认清空全部，由每天 0:00 的定时任务调用。
    """
    target = cache_dir()
    if not target.is_dir():
        target.mkdir(parents=True, exist_ok=True)
        return 0

    today = _today_stamp()
    removed = 0
    for item in target.iterdir():
        try:
            if not item.is_file():
                continue
            if keep_current_day and item.stem.endswith(f"_{today}"):
                continue
            item.unlink()
            removed += 1
        except OSError as exc:
            logger.warning(f"[缓存清理] 删除失败：{item} | {exc}")
    logger.info(f"[缓存清理] 已清理 {removed} 个缓存图片{'（保留当天缓存）' if keep_current_day else ''}：{target}")
    return removed


async def resolve_token_async(
    qq: str | int,
    *,
    no_login: str = ON_NO_LOGIN,
    invalid: str = ON_INVALID,
):
    """按 id 取可用 Token；不存在/失效返回 ``(None, 提示文案)``。

    与框架无关：调用方自己决定怎么把提示发出去。
    """
    from ..store import user_tokens_map

    token = user_tokens_map.get(str(qq))
    if token is None:
        logger.debug(f"[Token解析] id={qq} 未登录")
        return None, no_login
    if not await asyncio.to_thread(token.check_available):
        logger.warning(f"[Token解析] id={qq} 的 Token 已失效")
        return None, invalid
    logger.debug(f"[Token解析] id={qq} 的 Token 可用，userId={token.user_id}")
    return token, ""


__all__ = [
    "ON_INVALID",
    "ON_NO_LOGIN",
    "Timer",
    "clear_cache",
    "resolve_token_async",
    "save_generated_image",
]
