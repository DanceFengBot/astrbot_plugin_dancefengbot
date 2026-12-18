"""插件配置与目录解析。

配置遵循 NoneBot 插件规范
（https://nonebot.dev/docs/best-practice/data-storing）：

* 可通过 ``.env`` 设置的插件选项使用 :func:`nonebot.get_plugin_config` 读取；
* 配置文件目录、数据目录与缓存目录使用
  `nonebot-plugin-localstore <https://github.com/nonebot/plugin-localstore>`_
  提供的 ``get_plugin_config_dir`` / ``get_plugin_data_dir`` /
  ``get_plugin_cache_dir`` 获取；
* 默认采用 localstore 文档中的 ``LOCALSTORE_USE_CWD=true`` 模式，把目录放在
  **bot 运行目录**下，而不是 Windows 的 ``%APPDATA%`` 等用户目录：

  - 配置目录：``<运行目录>/config/<plugin_id>``
  - 数据目录：``<运行目录>/data/<plugin_id>``
  - 缓存目录：``<运行目录>/cache/<plugin_id>``

目录用途：

* 配置目录：``ApiKeys.yml``、``Curfew.json``、``OfficialMusicIds.json``、
  ``UserTokens.json``、``UserCommands.json``；
* 数据目录：``Images/``、``Fonts/`` 等图片与字体素材；
* 缓存目录：消息中发送的临时图片（由定时任务每天清理）。

如果用户显式配置了 ``LOCALSTORE_USE_CWD`` / ``LOCALSTORE_*_DIR`` /
``LOCALSTORE_PLUGIN_*_DIR``，则以用户配置为准；也可以用 ``DCF_CONFIG_DIR``
（以及 ``DCF_DATA_DIR`` / ``DCF_CACHE_DIR``）单独覆盖本插件的目录。
"""

from __future__ import annotations

import os
import json
from pathlib import Path
from collections.abc import Callable

import yaml
from nonebot import logger, require, get_driver, get_plugin_config
from pydantic import BaseModel

_PLUGIN_ID = "nonebot_plugin_dancefengbot"


def _driver_option(name: str):
    """读取 localstore 相关配置项：环境变量优先，其次 NoneBot 全局配置。"""
    env_value = os.environ.get(name.upper())
    if env_value is not None:
        return env_value
    return getattr(get_driver().config, name, None)


# 判断用户是否显式配置过 localstore（环境变量 / .env）
_USER_CONFIGURED_LOCALSTORE = any(
    _driver_option(name) is not None
    for name in (
        "localstore_use_cwd",
        "localstore_config_dir",
        "localstore_data_dir",
        "localstore_cache_dir",
    )
) or any(
    bool(getattr(get_driver().config, name, None))
    for name in (
        "localstore_plugin_config_dir",
        "localstore_plugin_data_dir",
        "localstore_plugin_cache_dir",
    )
)

if not _USER_CONFIGURED_LOCALSTORE and "LOCALSTORE_USE_CWD" not in os.environ:
    # 必须在 localstore 首次导入前设置，才会影响它的目录解析。
    # 默认让 localstore 使用运行目录：<cwd>/config、<cwd>/data、<cwd>/cache
    os.environ["LOCALSTORE_USE_CWD"] = "true"

require("nonebot_plugin_localstore")

from nonebot_plugin_localstore import (
    get_plugin_data_dir,
    get_plugin_cache_dir,
    get_plugin_config_dir,
)

# 机器人管理员（大铃），对应 Java 端 ``PlainTextHandler.adminsSet``。
# 除此之外，NoneBot 的 ``SUPERUSERS`` 配置同样会被视为管理员。
ADMINS: set[int] = {2587037271}


class Config(BaseModel):
    """插件配置项（在 ``.env`` 中使用 ``DCF_`` 前缀设置）。"""

    dcf_config_dir: Path | None = None
    dcf_data_dir: Path | None = None
    dcf_cache_dir: Path | None = None


_plugin_config = get_plugin_config(Config)


def _legacy_config_dir() -> Path | None:
    """兼容旧版 ``DCF_CONFIG_PATH`` 环境变量。"""
    value = os.environ.get("DCF_CONFIG_PATH")
    if not value:
        return None
    logger.warning("[配置] DCF_CONFIG_PATH 已弃用，请改用 DCF_CONFIG_DIR 或 localstore 的目录配置")
    return Path(value).expanduser()


def _resolve_dir(override: Path | None, getter: Callable[[], Path], kind: str) -> Path:
    """解析插件目录：显式覆盖 > 用户配置的 localstore > 运行目录（默认）。

    默认与 localstore 的 ``LOCALSTORE_USE_CWD=true`` 模式一致：
    ``<cwd>/<kind>/<plugin_id>``。若 localstore 在本插件之前已被其它插件以
    “用户目录”模式导入（环境变量设置得太晚），这里直接回退到运行目录布局。
    """
    if override is not None:
        return override.expanduser().resolve()
    path = getter().expanduser().resolve()
    if _USER_CONFIGURED_LOCALSTORE:
        return path
    expected = (Path.cwd() / kind / _PLUGIN_ID).resolve()
    if path != expected:
        path = expected
    path.mkdir(parents=True, exist_ok=True)
    return path


# 配置 / 数据 / 缓存目录（默认位于 bot 运行目录下）
CONFIG_DIR: Path = _resolve_dir(
    _plugin_config.dcf_config_dir or _legacy_config_dir(), get_plugin_config_dir, "config"
)
DATA_DIR: Path = _resolve_dir(_plugin_config.dcf_data_dir, get_plugin_data_dir, "data")
CACHE_DIR: Path = _resolve_dir(_plugin_config.dcf_cache_dir, get_plugin_cache_dir, "cache")

# 数据目录下的素材子目录（首次运行自动创建）
_DATA_SUBDIRS: tuple[str, ...] = (
    "Images",
    "Images/UserRatioImage",
    "Images/UserInfoImage",
    "Images/Cover",
    "Images/Cover/OfficialImage",
    "Images/Cover/CustomImage",
    "Images/LastPlayImage",
    "Images/Material",
    "Fonts",
)

# 默认配置：仅在文件不存在时写入，已有文件绝不覆盖
_DEFAULT_API_KEYS = """\
# 高德地图 Web 服务 Key（「查找机台」需要；不填则对应功能不可用）
gaodeMapKeys:
  apiKey: ""
"""

_DEFAULT_CURFEW = (
    json.dumps(
        {
            "enabled": False,
            "ranges": [{"start": "23:00", "end": "07:00"}],
            "delay": {"min": 3.0, "max": 4.0},
            "admin_bypass": True,
        },
        ensure_ascii=False,
        indent=2,
    )
    + "\n"
)


_DEFAULT_FILES: dict[str, str] = {
    "ApiKeys.yml": _DEFAULT_API_KEYS,
    "Curfew.json": _DEFAULT_CURFEW,
    "OfficialMusicIds.json": "[]\n",
    "UserCommands.json": "{}\n",
    "UserTokens.json": "{}\n",
}

_README_FALLBACK = """# DanceFengBot 配置目录

本目录由 DanceFengBot 首次运行时自动生成，配置文件说明见插件 README。
"""


def ensure_config() -> None:
    """首次运行时创建配置 / 数据 / 缓存目录与默认配置文件。

    - 只补缺失的文件/目录，不覆盖用户已有配置；
    - 不进行任何网络请求，素材下载在启动钩子中异步执行（见 ``assets.py``）。
    """
    try:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        if not CONFIG_DIR.is_dir():
            raise NotADirectoryError(f"不是目录：{CONFIG_DIR}")

        created: list[str] = []
        for rel in _DATA_SUBDIRS:
            (DATA_DIR / rel).mkdir(parents=True, exist_ok=True)

        for name, content in _DEFAULT_FILES.items():
            path = CONFIG_DIR / name
            if path.exists():
                continue
            path.write_text(content, encoding="utf-8")
            created.append(name)

        readme = CONFIG_DIR / "README.md"
        if not readme.exists():
            readme.write_text(_README_FALLBACK, encoding="utf-8")
            created.append("README.md")

        if created:
            logger.info(f"[配置] 首次运行已生成配置：{CONFIG_DIR} （{', '.join(created)}）")
    except OSError as exc:
        raise RuntimeError(
            f"配置目录初始化失败：{CONFIG_DIR}\n原因：{exc}\n"
            "请检查目录是否存在、是否有写入权限，"
            "或通过 DCF_CONFIG_DIR / DCF_DATA_DIR 指定其它可写目录。"
        ) from exc


# 模块导入即初始化：首次运行自动创建目录与默认配置（已有文件不覆盖）
ensure_config()


class _ApiKeys:
    """高德地图 SDK 密钥，懒加载自配置目录下的 ``ApiKeys.yml``。"""

    def __init__(self) -> None:
        self.gaode_api_key = ""
        self._load()

    def _load(self) -> None:
        yml = CONFIG_DIR / "ApiKeys.yml"
        data: dict = {}
        try:
            data = yaml.safe_load(yml.read_text(encoding="utf-8")) or {}
        except Exception:
            data = {}
        gaode = data.get("gaodeMapKeys") or {}
        self.gaode_api_key = str(gaode.get("apiKey") or "")


api_keys = _ApiKeys()
