"""框架无关的核心层。

这里的模块**不得**导入 nonebot / astrbot / 任何宿主框架。
业务层（api / image / info / music / ratio / token / store / creator_services）
只允许依赖本包。

这样同一个业务内核既能被 NoneBot 插件、AstrBot 插件驱动，
也能被 CLI、HTTP 服务或单元测试直接调用。
"""

from __future__ import annotations

from .paths import data_dir, cache_dir, config_dir, configure_paths
from .logging import logger, configure_logger

__all__ = [
    "cache_dir",
    "config_dir",
    "configure_logger",
    "configure_paths",
    "data_dir",
    "logger",
]
