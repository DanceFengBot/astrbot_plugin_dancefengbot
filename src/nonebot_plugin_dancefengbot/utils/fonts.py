"""字体加载工具。

原 Java 项目使用 AWT 字体（得意黑 / Microsoft YaHei UI / 庞门正道标题体），
字体文件存放于插件数据目录下的 ``Fonts/``，这里映射到 Pillow 的 ``ImageFont``。
"""

from __future__ import annotations

from pathlib import Path
from functools import lru_cache

from PIL import ImageFont

from ..config import DATA_DIR
from ..core.logging import logger

FONTS_DIR: Path = DATA_DIR / "Fonts"

# 字体名 -> 字体文件（与 Java 端 ``new Font(name, ...)`` 对应）
_FONT_FILES: dict[str, str] = {
    "得意黑": "SmileySans-Oblique.ttf",
    "smileysans": "SmileySans-Oblique.ttf",
    "microsoft yahei ui": "MSYHBD.TTC",
    "微软雅黑": "MSYHBD.TTC",
    "庞门正道标题体": "PANGMENZHENGDAOBIAOTITI-1.TTF",
    "pangmen": "PANGMENZHENGDAOBIAOTITI-1.TTF",
}

# 兜底顺序
_FALLBACKS: tuple[str, ...] = (
    "SmileySans-Oblique.ttf",
    "SourceHanSans.otf",
    "SourceHanSans-Bold.otf",
    "MSYHBD.TTC",
    "PANGMENZHENGDAOBIAOTITI-1.TTF",
)


def _find(name: str) -> Path | None:
    key = name.strip().lower()
    fname = _FONT_FILES.get(name) or _FONT_FILES.get(key)
    if fname:
        p = FONTS_DIR / fname
        if p.exists():
            return p
    for cand in _FALLBACKS:
        p = FONTS_DIR / cand
        if p.exists():
            return p
    return None


@lru_cache(maxsize=128)
def load_font(name: str, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """按字体名和字号加载 ``ImageFont``，带缓存。"""
    path = _find(name)
    if path is None:
        logger.warning(f"[字体] 未找到可用字体文件（{name}），改用 Pillow 默认字体：{FONTS_DIR}")
        return ImageFont.load_default()
    try:
        # TTC 容器显式选择第一个中文字体面，避免平台默认面不一致。
        font = ImageFont.truetype(str(path), size, index=0)
        logger.debug(f"[字体] 已加载：{path.name} size={size} family={font.getname()}")
        return font
    except Exception as exc:
        logger.error(f"[字体] 加载失败：{path} size={size} | {exc}，改用 Pillow 默认字体")
        return ImageFont.load_default()
