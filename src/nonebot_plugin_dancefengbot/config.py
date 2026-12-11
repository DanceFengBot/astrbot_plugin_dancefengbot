"""插件配置与目录解析。

配置遵循 NoneBot 插件规范：

* 可通过 ``.env`` 设置的插件选项使用 :func:`nonebot.get_plugin_config` 读取；
* 配置文件目录、数据目录与缓存目录使用
  `nonebot-plugin-localstore <https://github.com/nonebot/plugin-localstore>`_
  提供的 ``get_plugin_config_dir`` / ``get_plugin_data_dir`` /
  ``get_plugin_cache_dir`` 获取（默认位于系统用户目录，而不是当前工作目录）。

目录用途：

* 配置目录：``ApiKeys.yml``、``Curfew.json``、``OfficialMusicIds.json``、
  ``UserTokens.json``、``UserCommands.json``；
* 数据目录：``Images/``、``Fonts/`` 等图片与字体素材；
* 缓存目录：消息中发送的临时图片（由定时任务每天清理）。

如需保持旧版 ``DcConfig`` 目录的位置，可在 ``.env`` 中设置
``DCF_CONFIG_DIR``（以及可选的 ``DCF_DATA_DIR`` / ``DCF_CACHE_DIR``）。
"""

from __future__ import annotations

import os
import json
from pathlib import Path

import yaml
from nonebot import logger, require, get_plugin_config
from pydantic import BaseModel

require("nonebot_plugin_localstore")

from nonebot_plugin_localstore import (
    get_plugin_data_dir,
    get_plugin_cache_dir,
    get_plugin_config_dir,
)

# 机器人管理员（大铃），对应 Java 端 ``PlainTextHandler.adminsSet``。
# 除此之外，NoneBot 的 ``SUPERUSERS`` 配置同样会被视为管理员。
ADMINS: set[int] = {2587037271}

# 真值写法
_TRUE_VALUES = {"1", "true", "yes", "on"}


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


# 配置 / 数据 / 缓存目录
CONFIG_DIR: Path = (
    (_plugin_config.dcf_config_dir or _legacy_config_dir() or get_plugin_config_dir()).expanduser().resolve()
)
DATA_DIR: Path = (_plugin_config.dcf_data_dir or get_plugin_data_dir()).expanduser().resolve()
CACHE_DIR: Path = (_plugin_config.dcf_cache_dir or get_plugin_cache_dir()).expanduser().resolve()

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
# 腾讯OCR SDK密钥（二维码识别等功能需要；不填则对应功能不可用）
tencentScannerKeys:
  secretId: ""
  secretKey: ""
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


def validate_config() -> None:
    """兼容旧入口：启动时确保目录与默认配置文件已初始化。"""
    ensure_config()


# 模块导入即初始化：首次运行自动创建目录与默认配置（已有文件不覆盖）
validate_config()


class _ApiKeys:
    """腾讯 OCR 与高德地图 SDK 密钥，懒加载自配置目录下的 ``ApiKeys.yml``。"""

    def __init__(self) -> None:
        self.gaode_api_key = ""
        self.tencent_secret_id = ""
        self.tencent_secret_key = ""
        self._load()

    def _load(self) -> None:
        yml = CONFIG_DIR / "ApiKeys.yml"
        data: dict = {}
        try:
            data = yaml.safe_load(yml.read_text(encoding="utf-8")) or {}
        except Exception:
            data = {}
        tencent = data.get("tencentScannerKeys") or {}
        gaode = data.get("gaodeMapKeys") or {}
        self.tencent_secret_id = str(tencent.get("secretId") or "")
        self.tencent_secret_key = str(tencent.get("secretKey") or "")
        self.gaode_api_key = str(gaode.get("apiKey") or "")


api_keys = _ApiKeys()
