"""图形验证码 OCR（可选依赖 ``ddddocr``）。

舞立方的 ``GetGraphCode`` 返回 5 位字母数字的 GIF，没有干扰线，适合用现成的
通用 OCR 模型识别。``ddddocr`` 自带上百 MB 的 ONNX 模型，属于**可选依赖**：

* 装了 → 手机号登录可以自动过图形码，用户只需填短信码；
* 没装 → 自动降级成「发图给用户看」，调用方走人工输入。

业务层只依赖本模块输出的字符串，不碰任何框架。
"""

from __future__ import annotations

from ..core.logging import logger

# 延迟加载：ddddocr 首次 import 要读模型，放在第一次真需要识别时再付这个成本
_ocr = None
_unavailable = False


def _load():
    global _ocr, _unavailable
    if _ocr is not None or _unavailable:
        return _ocr
    try:
        # 可选依赖：仓库的 .venv 里不一定装，运行时由宿主环境提供
        import ddddocr  # pyright: ignore[reportMissingImports]
    except Exception as exc:  # 依赖缺失或二进制加载失败
        logger.info(f"[图形验证码] ddddocr 不可用，回退人工输入：{type(exc).__name__}: {exc}")
        _unavailable = True
        return None
    try:
        _ocr = ddddocr.DdddOcr(show_ad=False)
    except Exception as exc:
        logger.warning(f"[图形验证码] ddddocr 初始化失败，回退人工输入：{exc}")
        _unavailable = True
        return None
    logger.debug("[图形验证码] ddddocr 已就绪")
    return _ocr


def is_available() -> bool:
    """OCR 是否可用（只看依赖是否加载成功）。"""
    return _load() is not None


def recognize(image: bytes) -> str:
    """识别图形验证码，失败返回空串。

    同步阻塞（ONNX 推理约几十毫秒），调用方应放到 ``asyncio.to_thread`` 里。
    只保留字母数字，长度不在这里限制——服务端规则变了也不会误伤。
    """
    ocr = _load()
    if ocr is None or not image:
        return ""
    try:
        text = str(ocr.classification(image) or "")
    except Exception as exc:
        logger.debug(f"[图形验证码] 识别异常：{exc}")
        return ""
    cleaned = "".join(ch for ch in text if ch.isalnum())
    if cleaned != text.strip():
        logger.debug(f"[图形验证码] 原始识别结果已清洗：{text!r} -> {cleaned!r}")
    # 舞立方的码固定是小写十六进制（5 位），统一转小写便于后续按格式过滤
    return cleaned.lower()
