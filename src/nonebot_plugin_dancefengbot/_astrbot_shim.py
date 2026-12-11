"""AstrBot 运行时为 NoneBot 依赖提供最小兼容桩。

上游自 v2026.12.11 起全面适配 NoneBot 插件规范：业务层大量 ``from nonebot import logger``、
``get_plugin_config``、``require``，配置目录走 ``nonebot_plugin_localstore``。
AstrBot 环境里这些包都不存在，直接 import 业务模块会 ``ModuleNotFoundError``。

这个模块在导入任何业务模块**之前**把最小的假模块塞进 ``sys.modules``，让业务层
（config / store / deps / http / image / ratio / info / api / music / utils）
可以原样复用上游代码，而不必改动上游 40 多个文件。

设计要点：

* **只在真 NoneBot 不存在时安装**，NoneBot 模式下零影响；
* ``logger`` 只提供 info/debug/warning/error/exception，实测业务层只用到这五个；
* **config / data / cache 三个目录都指向同一个 DcConfig**，保持与旧版数据布局兼容，
  已有的 180 MB 封面、字体、UserTokens.json 不需要搬动；
* 幂等：重复调用不会重复安装。
"""

from __future__ import annotations

import sys
import types
from typing import Any, ClassVar
from pathlib import Path

_SHIM_FLAG = "_dcfb_astrbot_shim_installed"


def _make_module(name: str, **attrs: Any) -> types.ModuleType:
    module = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(module, key, value)
    sys.modules[name] = module
    return module


class _LoggerProxy:
    """把 NoneBot 的 logger 调用转发到 AstrBot 的 logger。"""

    __slots__ = ()

    def _target(self):
        try:
            from astrbot.api import logger as astrbot_logger  # type: ignore[import-not-found]

            return astrbot_logger
        except Exception:
            import logging

            return logging.getLogger("DanceFengBot")

    def debug(self, message, *args, **kwargs):
        return self._target().debug(message)

    def info(self, message, *args, **kwargs):
        return self._target().info(message)

    def warning(self, message, *args, **kwargs):
        return self._target().warning(message)

    def error(self, message, *args, **kwargs):
        return self._target().error(message)

    def exception(self, message, *args, **kwargs):
        return self._target().exception(message)


class _NullRule:
    """``nonebot.rule.Rule`` 的占位实现：永远判定为真。"""

    def __init__(self, *args, **kwargs) -> None:
        self.checkers = args

    async def __call__(self, *args, **kwargs) -> bool:
        return True


class _NullMatcher:
    """``nonebot.matcher.Matcher`` 的占位类型，仅供注解与 isinstance 检查。"""

    state: ClassVar[dict] = {}
    temp: ClassVar[bool] = False


class _NullEvent:
    """``nonebot.adapters.Event`` 的占位类型。"""


class _NullMessageEvent(_NullEvent):
    """OneBot ``MessageEvent`` 的占位类型。"""

    user_id = 0
    group_id = None


class _NullGroupMessageEvent(_NullMessageEvent):
    group_id = 0


class _NullPrivateMessageEvent(_NullMessageEvent):
    pass


class _NullMessageSegment:
    """``MessageSegment`` 占位：AstrBot 路径不会真的用它发消息。"""

    @staticmethod
    def image(path_or_uri: str) -> "_NullMessageSegment":
        return _NullMessageSegment()

    @staticmethod
    def text(text: str) -> "_NullMessageSegment":
        return _NullMessageSegment()

    @staticmethod
    def at(qq: int) -> "_NullMessageSegment":
        return _NullMessageSegment()

    def __add__(self, other):
        return self


class _NullIgnoredException(Exception):
    """``nonebot.exception.IgnoredException`` 的占位。"""


class _NullConfigSection:
    """``get_driver().config`` 的最小替身，只提供业务层读到的字段。"""

    superusers: ClassVar[set[str]] = set()

    def __getattr__(self, name: str):
        return None


class _NullDriver:
    config = _NullConfigSection()

    async def on_startup(self, func):
        return func

    async def on_shutdown(self, func):
        return func


def _install(plugin_root: Path) -> None:
    """安装桩模块；``plugin_root`` 是插件私有数据根目录（通常是 DcConfig）。"""
    if sys.modules.get(_SHIM_FLAG):
        return
    if "nonebot" in sys.modules and not getattr(sys.modules["nonebot"], "__dcfb_stub__", False):
        # 真 NoneBot 环境，什么也不用做
        return

    root = Path(plugin_root)
    config_dir = root
    data_dir = root
    cache_dir = root / "cache"

    logger = _LoggerProxy()

    def get_plugin_config(model):
        try:
            return model()
        except Exception:
            return model

    def require(name: str):
        return None

    def get_driver():
        return _NullDriver()

    def get_plugin_by_module_name(name: str):
        return None

    def run_preprocessor(func):
        return func

    # ---- nonebot 包及其子模块 ----
    nonebot = _make_module(
        "nonebot",
        logger=logger,
        get_plugin_config=get_plugin_config,
        require=require,
        get_driver=get_driver,
        get_plugin_by_module_name=get_plugin_by_module_name,
    )
    nonebot.__dcfb_stub__ = True  # type: ignore[attr-defined]

    _make_module("nonebot.matcher", Matcher=_NullMatcher)
    _make_module("nonebot.rule", Rule=_NullRule)
    _make_module("nonebot.message", run_preprocessor=run_preprocessor)
    _make_module("nonebot.exception", IgnoredException=_NullIgnoredException)
    _make_module("nonebot.adapters", Event=_NullEvent)

    onebot_pkg = _make_module("nonebot.adapters.onebot")
    onebot_v11 = _make_module(
        "nonebot.adapters.onebot.v11",
        Bot=object,
        MessageEvent=_NullMessageEvent,
        GroupMessageEvent=_NullGroupMessageEvent,
        PrivateMessageEvent=_NullPrivateMessageEvent,
        MessageSegment=_NullMessageSegment,
        FriendRequestEvent=_NullEvent,
        Message=list,
    )
    onebot_pkg.v11 = onebot_v11  # type: ignore[attr-defined]

    _make_module("nonebot.plugin", PluginMetadata=lambda **kwargs: kwargs)

    # ---- localstore：三个目录都指向 DcConfig，保持旧数据布局 ----
    localstore = _make_module(
        "nonebot_plugin_localstore",
        get_plugin_data_dir=lambda: data_dir,
        get_plugin_cache_dir=lambda: cache_dir,
        get_plugin_config_dir=lambda: config_dir,
    )
    localstore.__dcfb_stub__ = True  # type: ignore[attr-defined]

    sys.modules[_SHIM_FLAG] = True  # type: ignore[assignment]


def install_shim(plugin_root: Path | str) -> None:
    """对外入口：在导入业务模块之前调用一次。"""
    _install(Path(plugin_root))
