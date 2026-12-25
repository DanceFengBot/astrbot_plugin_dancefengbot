"""插件配置与目录解析。

配置遵循 NoneBot 插件规范
（https://nonebot.dev/docs/best-practice/data-storing）：

* 配置文件目录、数据目录与缓存目录完全交由
  `nonebot-plugin-localstore <https://github.com/nonebot/plugin-localstore>`_
  管理，本插件只调用 ``get_plugin_config_dir`` / ``get_plugin_data_dir`` /
  ``get_plugin_cache_dir`` 获取路径；
* 插件不修改 localstore、NoneBot 或其他插件的配置，也不自行设置它们的环境变量。
  目录位置由用户通过 localstore 的配置项（``LOCALSTORE_USE_CWD``、
  ``LOCALSTORE_CONFIG_DIR`` / ``LOCALSTORE_DATA_DIR`` / ``LOCALSTORE_CACHE_DIR``
  或按插件 ID 配置的 ``LOCALSTORE_PLUGIN_*_DIR``）决定。

目录用途：

* 配置目录：``ApiKeys.yml``、``Curfew.json``、``OfficialMusicIds.json``、
  ``UserCommands.json`` 等配置文件；
* 数据目录：``Images/``、``Fonts/`` 等图片与字体素材，以及 ``UserTokens.json``；
* 缓存目录：消息中发送的临时图片（由定时任务每天清理）。
"""

from __future__ import annotations

import json
from pathlib import Path

import yaml
from nonebot import logger, require, get_plugin_config
from pydantic import Field, BaseModel

require("nonebot_plugin_localstore")

from nonebot_plugin_localstore import (
    get_plugin_data_dir,
    get_plugin_cache_dir,
    get_plugin_config_dir,
)


class Config(BaseModel):
    """插件配置项（在 ``.env`` 中以 ``DCF_`` 前缀设置）。

    这里只放**真正需要配置**的项；密钥类信息仍建议留在配置文件（``ApiKeys.yml``），
    避免写进 ``.env`` 后随部署一起泄露。
    """

    # 额外管理员 QQ 号；NoneBot 的 ``SUPERUSERS`` 同样视为管理员
    dcf_admins: set[int] = Field(default_factory=set)
    # 高德地图 Key 的配置兜底（``ApiKeys.yml`` 有值时以文件为准）
    dcf_gaode_api_key: str = ""


_plugin_config = get_plugin_config(Config)

# 机器人管理员，对应 Java 端 ``PlainTextHandler.adminsSet``。
# 不再硬编码具体 QQ 号：优先读 ``DCF_ADMINS``，NoneBot 的 ``SUPERUSERS`` 同样视为管理员。
ADMINS: set[int] = set(_plugin_config.dcf_admins)

# 配置 / 数据 / 缓存目录：路径与创建完全由 localstore 按用户配置处理
CONFIG_DIR: Path = get_plugin_config_dir()
DATA_DIR: Path = get_plugin_data_dir()
CACHE_DIR: Path = get_plugin_cache_dir()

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
            "或检查 localstore 的目录配置。"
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
        # 配置文件优先，未填时回退到 .env 里的 DCF_GAODE_API_KEY
        self.gaode_api_key = str(gaode.get("apiKey") or "") or _plugin_config.dcf_gaode_api_key


api_keys = _ApiKeys()
