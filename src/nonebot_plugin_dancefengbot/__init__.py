"""DanceFengBot 包入口。

同一份源码树服务两种运行环境：

* **NoneBot2**：检测到 ``nonebot`` 可用时加载 ``nonebot_entry``，行为与原插件一致；
* **AstrBot / 纯 Python**：``nonebot`` 不存在时本包只作为「框架无关业务库」使用，
  由 ``main.py``（AstrBot）或任意宿主注入 ``core.paths`` / ``core.logging``。

业务层（core / api / image / info / music / ratio / token / utils）**不导入任何框架**，
可以直接被 CLI、HTTP 服务或单元测试调用。
"""

from __future__ import annotations

__version__ = "2026.12.20.1"

try:
    import nonebot  # noqa: F401
except ImportError:
    # 非 NoneBot 环境：不加载 NoneBot 入口，交给宿主驱动的适配层
    __plugin_meta__ = None
else:
    from .nonebot_entry import *  # noqa: F403
    from .nonebot_entry import __version__, __plugin_meta__

__all__ = ["__plugin_meta__", "__version__"]
