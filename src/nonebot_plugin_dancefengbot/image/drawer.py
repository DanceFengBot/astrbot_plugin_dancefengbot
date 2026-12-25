"""Pillow 版图片绘制器，对应 Java 端 ``com.Tools.image.ImageDrawer``。"""

from __future__ import annotations

import io
import asyncio
from pathlib import Path

from PIL import Image, ImageDraw

from .effect import TextEffect, ImageEffect
from ..utils.http import get_bytes_from_url
from ..core.logging import logger

BLACK = (0, 0, 0)
WHITE = (255, 255, 255)

# 舞立方静态资源 CDN 前缀（用于相对路径的头像框 / 称号）
CDN_BASE = "https://dancewebdemo.shenghuayule.com"


def make_round_corner(img: Image.Image, arc_w: int, arc_h: int) -> Image.Image:
    """为图片添加圆角。"""
    if arc_w < 0 or arc_h < 0:
        return img
    img = img.convert("RGBA")
    mask = Image.new("L", img.size, 0)
    md = ImageDraw.Draw(mask)
    radius = max(1, round(min(arc_w, arc_h) / 2))
    md.rounded_rectangle([0, 0, img.size[0] - 1, img.size[1] - 1], radius=radius, fill=255)
    out = Image.new("RGBA", img.size, (0, 0, 0, 0))
    out.paste(img, (0, 0), mask)
    return out


def _decode(data: bytes) -> Image.Image:
    """把图片字节解码为 RGBA（同步 CPU 操作，调用方需放进线程池）。"""
    return Image.open(io.BytesIO(data)).convert("RGBA")


def _open_path(path: Path) -> Image.Image:
    """从本地文件读取 RGBA 图片（同步 I/O，调用方需放进线程池）。"""
    return Image.open(path).convert("RGBA")


async def read_image(source: str | None) -> Image.Image | None:
    """从 URL / 文件 / 相对路径读取图片，失败返回 ``None``。"""
    if not source:
        logger.debug("[图片读取] 未提供图片来源，跳过")
        return None
    s = str(source).strip()
    data: bytes | None = None
    if s.startswith(("http://", "https://")):
        data = await get_bytes_from_url(s)
    elif s.startswith("/"):
        data = await get_bytes_from_url(CDN_BASE + s)
    else:
        p = Path(s)
        if await asyncio.to_thread(p.exists):  # 存在性检查同样是同步 I/O
            try:
                return await asyncio.to_thread(_open_path, p)
            except Exception as exc:
                logger.error(f"[图片读取] 本地图片打开失败：{p} | {exc}")
                return None
        data = await get_bytes_from_url(CDN_BASE + "/" + s)
    if not data:
        logger.error(f"[图片读取] 图片下载失败，返回空：{s}")
        return None
    try:
        # 解码是 CPU 密集操作，放到线程池避免阻塞事件循环
        return await asyncio.to_thread(_decode, data)
    except Exception as exc:
        logger.error(f"[图片读取] 图片解码失败：{s} | {exc}")
        return None


class ImageDrawer:
    def __init__(self, image: Image.Image) -> None:
        self.image = image
        self.draw = ImageDraw.Draw(self.image)
        self._color = BLACK
        self._font = None

    def color(self, color) -> "ImageDrawer":
        self._color = color
        return self

    def font(self, font, color=None) -> "ImageDrawer":
        self._font = font
        if color is not None:
            self._color = color
        return self

    def _line_height(self) -> int:
        if self._font is None:
            return 10
        ascent, descent = self._font.getmetrics()
        return ascent + descent

    def _add_dots(self, text: str, max_width: int) -> str:
        if self._font is None:
            return text
        if self.draw.textlength(text, font=self._font) <= max_width:
            return text
        ellipsis = "..."
        while text and self.draw.textlength(text + ellipsis, font=self._font) > max_width:
            text = text[:-1]
        return text + ellipsis

    def draw_text(self, text: str, x: int, y: int, effect: TextEffect | None = None) -> "ImageDrawer":
        if effect is None:
            self.draw.text((x, y), text, font=self._font, fill=self._color)
            return self

        if effect.space_height is not None:
            line_height = self._line_height()
            for line in text.split("\n"):
                if effect.max_width is not None:
                    line = self._add_dots(line, effect.max_width)
                self.draw.text((x, y), line, font=self._font, fill=self._color)
                y += line_height + effect.space_height
        else:
            if effect.max_width is not None:
                text = self._add_dots(text, effect.max_width)
            self.draw.text((x, y), text, font=self._font, fill=self._color)
        return self

    def draw_image(
        self,
        img: Image.Image | None,
        x: int,
        y: int,
        width: int | None = None,
        height: int | None = None,
        effect: ImageEffect | None = None,
    ) -> "ImageDrawer":
        if img is None:
            return self
        if effect is not None:
            img = make_round_corner(img, effect.arc_w, effect.arc_h)
        if width is not None and height is not None:
            img = img.resize((width, height), Image.Resampling.LANCZOS)
        img = img.convert("RGBA")
        self.image.paste(img, (x, y), img)
        return self

    def get_image_bytes(self, fmt: str = "png") -> bytes:
        bio = io.BytesIO()
        out = self.image.convert("RGB") if fmt.lower() in ("jpg", "jpeg") else self.image
        out.save(bio, format="JPEG" if fmt.lower() in ("jpg", "jpeg") else "PNG")
        return bio.getvalue()
