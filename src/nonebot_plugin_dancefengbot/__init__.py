"""DanceFengBot 包入口。

同一个源码树服务两种运行环境：

* **NoneBot2**：检测到 ``nonebot`` 可用时加载 ``nonebot_entry``，行为与原插件一致；
* **AstrBot**：``nonebot`` 不存在时本包只作为「框架无关的业务库」被 ``main.py`` 引用，
  由 ``_astrbot_shim`` 在导入业务模块前注入最小兼容桩。
"""

from __future__ import annotations

__version__ = "2026.12.11"

try:
    import nonebot  # noqa: F401
except ImportError:
    # AstrBot 运行时：不加载 NoneBot 入口，交给 main.py 驱动的适配层
    __plugin_meta__ = None
else:
    from .nonebot_entry import *  # noqa: F403
    from .nonebot_entry import __version__, __plugin_meta__

__all__ = ["__plugin_meta__", "__version__"]
