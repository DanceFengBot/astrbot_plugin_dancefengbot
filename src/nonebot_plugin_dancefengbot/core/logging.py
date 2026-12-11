"""框架无关的日志出口。

业务层原先统一 `from nonebot import logger`，把 NoneBot 绑死在了核心代码里。
这里提供一个可注入的代理：

* 默认落到标准库 ``logging``，纯 Python 环境可直接用；
* 宿主（NoneBot / AstrBot）可以在启动时通过 :func:`configure_logger` 注入自己的
  logger，从而让业务日志统一进入宿主的日志体系；
* 只暴露 info / debug / warning / error / exception 五个方法——实测业务层只用这五个。

用法：
    from .core.logging import logger
    logger.info("[模块] 消息")

宿主注入：
    from ...core.logging import configure_logger
    configure_logger(nonebot_logger)      # NoneBot
    configure_logger(astrbot_logger)      # AstrBot
"""

from __future__ import annotations

import logging
from typing import Any

_DEFAULT_NAME = "DanceFengBot"

# 实际承接日志的对象；None 表示还没注入，落到标准库
_backend: Any = None

_std_logger = logging.getLogger(_DEFAULT_NAME)


def configure_logger(backend: Any) -> None:
    """注入宿主 logger。传 None 恢复标准库默认。"""
    global _backend
    _backend = backend


def _target() -> Any:
    return _backend if _backend is not None else _std_logger


class _LoggerProxy:
    """只读代理，避免业务层直接持有宿主对象。"""

    __slots__ = ()

    def debug(self, message: Any, *args: Any, **kwargs: Any) -> None:
        _target().debug(message)

    def info(self, message: Any, *args: Any, **kwargs: Any) -> None:
        _target().info(message)

    def warning(self, message: Any, *args: Any, **kwargs: Any) -> None:
        _target().warning(message)

    def error(self, message: Any, *args: Any, **kwargs: Any) -> None:
        _target().error(message)

    def exception(self, message: Any, *args: Any, **kwargs: Any) -> None:
        _target().exception(message)


logger: Any = _LoggerProxy()

__all__ = ["configure_logger", "logger"]
