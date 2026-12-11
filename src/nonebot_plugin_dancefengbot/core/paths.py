"""框架无关的路径解析。

原先 `config.py` 依赖 ``nonebot_plugin_localstore`` 定位配置/数据/缓存目录，
这让核心层离不开 NoneBot。这里改成纯 pathlib + 环境变量：

解析优先级（高 → 低）：
1. 显式传入的 root（宿主启动时调用 :func:`configure_paths`）
2. 环境变量 ``DCF_CONFIG_DIR`` / ``DCF_DATA_DIR`` / ``DCF_CACHE_DIR``
3. 兼容旧变量 ``DCF_CONFIG_PATH``（视作配置目录，数据/缓存放在其下）
4. 默认：``./DcConfig``（配置/数据同目录，缓存放 `cache/` 子目录）

之所以默认把配置和数据放同一个 ``DcConfig``，是为了兼容本机已有布局：
用户的 180 MB 封面、字体、UserTokens.json 都在那里，不该因为解耦而搬家。
"""

from __future__ import annotations

import os
from pathlib import Path

_config_dir: Path | None = None
_data_dir: Path | None = None
_cache_dir: Path | None = None


def _env(name: str) -> str | None:
    value = os.environ.get(name)
    return value.strip() if value and value.strip() else None


def _resolve() -> tuple[Path, Path, Path]:
    """按优先级解析三个目录，返回 (config, data, cache)。"""
    explicit_config = _env("DCF_CONFIG_DIR")
    explicit_data = _env("DCF_DATA_DIR")
    explicit_cache = _env("DCF_CACHE_DIR")
    legacy = _env("DCF_CONFIG_PATH")

    if explicit_config:
        config = Path(explicit_config).expanduser().resolve()
    elif legacy:
        config = Path(legacy).expanduser().resolve()
    else:
        config = Path("./DcConfig").resolve()

    data = Path(explicit_data).expanduser().resolve() if explicit_data else config
    cache = Path(explicit_cache).expanduser().resolve() if explicit_cache else (config / "cache").resolve()
    return config, data, cache


def configure_paths(root: Path | str | None = None) -> None:
    """宿主可显式指定插件根目录。

    传 ``root`` 时：config 与 data 都用 root，cache 用 ``root/cache``。
    传 ``None`` 时清空缓存，退回环境变量/默认值。
    """
    global _config_dir, _data_dir, _cache_dir
    if root is None:
        _config_dir = _data_dir = _cache_dir = None
        return
    base = Path(root).expanduser().resolve()
    _config_dir, _data_dir, _cache_dir = base, base, base / "cache"


def config_dir() -> Path:
    global _config_dir
    if _config_dir is None:
        _config_dir, _, _ = _resolve()
    return _config_dir


def data_dir() -> Path:
    global _data_dir
    if _data_dir is None:
        _, _data_dir, _ = _resolve()
    return _data_dir


def cache_dir() -> Path:
    global _cache_dir
    if _cache_dir is None:
        _, _, _cache_dir = _resolve()
    return _cache_dir


__all__ = ["cache_dir", "config_dir", "configure_paths", "data_dir"]
