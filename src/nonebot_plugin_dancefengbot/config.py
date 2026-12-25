"""插件配置与目录解析。

**框架无关**：目录解析走 :mod:`.core.paths`（纯 pathlib + 环境变量），
不再依赖 NoneBot 的 ``get_plugin_config`` 或 ``nonebot-plugin-localstore``。
同一份代码可以在 NoneBot、AstrBot 或纯 Python 环境下使用。

目录用途：

* 配置目录：``ApiKeys.yml``、``Curfew.json``、``OfficialMusicIds.json``、
  ``UserTokens.json``、``UserCommands.json``；
* 数据目录：``Images/``、``Fonts/`` 等图片与字体素材；
* 缓存目录：消息中发送的临时图片（由定时任务每天清理）。

目录位置由环境变量决定（优先级见 ``core.paths``）：
``DCF_CONFIG_DIR`` / ``DCF_DATA_DIR`` / ``DCF_CACHE_DIR``；
兼容旧变量 ``DCF_CONFIG_PATH``；都没有时用当前目录下的 ``DcConfig``。
宿主也可以调用 ``core.paths.configure_paths(root)`` 显式指定。
"""

from __future__ import annotations

import os
import re
import json
from pathlib import Path

import yaml

from .core.paths import data_dir, cache_dir, config_dir
from .core.logging import logger


def _env_set(name: str) -> set[int]:
    """从环境变量读取整数集合（支持逗号 / 分号 / 空白分隔）。"""
    raw = os.environ.get(name, "").strip()
    if not raw:
        return set()
    return {int(part) for part in re.split(r"[,;\s]+", raw) if part.isdigit()}


def _env_str(name: str) -> str:
    return os.environ.get(name, "").strip()


# 机器人管理员，对应 Java 端 ``PlainTextHandler.adminsSet``。
# 不再硬编码具体 QQ 号：从环境变量 ``DCF_ADMINS`` 读取；
# NoneBot 模式下 ``SUPERUSERS`` 同样被视为管理员（见 deps.is_admin_user）。
ADMINS: set[int] = _env_set("DCF_ADMINS")

# 配置 / 数据 / 缓存目录。
# 具体位置由 core.paths 决定（纯 pathlib + 环境变量，不依赖 localstore）：
#   DCF_CONFIG_DIR / DCF_DATA_DIR / DCF_CACHE_DIR，或旧变量 DCF_CONFIG_PATH，
#   都没有时用 ./DcConfig。
CONFIG_DIR: Path = config_dir()
DATA_DIR: Path = data_dir()
CACHE_DIR: Path = cache_dir()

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
        # 配置文件优先，未填时回退到环境变量 DCF_GAODE_API_KEY
        self.gaode_api_key = str(gaode.get("apiKey") or "") or _env_str("DCF_GAODE_API_KEY")


api_keys = _ApiKeys()
