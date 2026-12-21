"""手机号登录，对应 Java 端 ``com.DanceCube.api.PhoneLoginBuilder``。

舞立方的手机号登录是三段式：

1. ``GET /api/Common/GetGraphCode?phone=`` —— 拿图形验证码（GIF，5 位字母数字）；
2. ``GET /api/Common/GetSMSCode?phone=&graphCode=`` —— 图形码通过才发短信；
3. ``POST /token``（``client_type=phone``）—— 短信码换 Token。

服务端**强制**校验图形码（不带直接 404 缺参、带错返回 400「验证码错误」），
不像同门的舞战纪那样可以只发短信。因此这里提供 ``solve_graph_code``：
装了 ``ddddocr`` 时自动识别并试错重取，识别不了才把图交给人看。
"""

from __future__ import annotations

import time
import base64
import asyncio

from ..token import Token
from ..utils.http import http_get, http_post
from ..core.logging import logger

_BASE = "https://dancedemo.shenghuayule.com/Dance"


def _mask_phone(phone: str) -> str:
    """日志里只留首尾，避免把手机号写进日志。"""
    phone = str(phone or "")
    if len(phone) <= 5:
        return "***"
    return f"{phone[:3]}****{phone[-2:]}"


class PhoneLoginBuilder:
    def __init__(self, phone_number: str) -> None:
        self.phone_number = phone_number

    async def get_graph_code(self) -> bytes | None:
        """获取图形验证码图片（实际是 GIF），返回原始字节。"""
        masked = _mask_phone(self.phone_number)
        logger.debug(f"[手机号登录] 获取图形验证码：phone={masked}")
        resp = await http_get(
            f"{_BASE}/api/Common/GetGraphCode?phone={self.phone_number}",
            context="手机号登录-图形验证码",
        )
        if resp is None:
            logger.error(f"[手机号登录] 图形验证码请求失败：phone={masked}")
            return None
        if resp.status_code != 200:
            logger.error(f"[手机号登录] 图形验证码状态码 {resp.status_code}：{resp.text[:200]}")
            return None
        try:
            raw = resp.text.strip().strip('"')
            data = base64.b64decode(raw)
            logger.debug(f"[手机号登录] 图形验证码获取成功，{len(data)} 字节")
            return data
        except Exception as exc:
            logger.error(f"[手机号登录] 图形验证码解码失败：{exc}；内容（前 200 字符）：{resp.text[:200]}")
            return None

    async def get_sms_code(self, graph_code: str) -> bool:
        """提交图形验证码；通过时服务端下发短信并返回 200。"""
        masked = _mask_phone(self.phone_number)
        logger.debug(f"[手机号登录] 提交图形验证码：phone={masked}，code={graph_code}")
        resp = await http_get(
            f"{_BASE}/api/Common/GetSMSCode?phone={self.phone_number}&graphCode={graph_code}",
            context="手机号登录-短信验证码",
        )
        if resp is None:
            logger.error(f"[手机号登录] 短信验证码请求失败：phone={masked}")
            return False
        if resp.status_code != 200:
            logger.info(f"[手机号登录] 图形验证码未通过（{resp.status_code}）：{resp.text[:120]}")
            return False
        logger.info(f"[手机号登录] 短信验证码已发送：phone={masked}")
        return True

    async def solve_graph_code(self, attempts: int = 3) -> tuple[bool, bytes | None]:
        """先尝试 OCR 自动通过图形码。

        返回 ``(是否已发出短信, 需要人工识别的图片)``：

        * ``(True, None)`` —— OCR 识别成功，短信已发出，等用户填短信码；
        * ``(False, image)`` —— 自动识别没通过，把最后一张图交给人看；
        * ``(False, None)`` —— 连图形码都取不到（多半是号码无效）。

        服务端的图形码一次性，校验失败即作废，所以每次重试都重新取一张。
        """
        from .captcha_ocr import recognize

        masked = _mask_phone(self.phone_number)
        last_image: bytes | None = None
        for index in range(max(1, attempts)):
            image = await self.get_graph_code()
            if not image:
                return False, None
            last_image = image
            text = await asyncio.to_thread(recognize, image)
            if not text:
                logger.debug(f"[手机号登录] 第 {index + 1} 次 OCR 无结果")
                continue
            if await self.get_sms_code(text):
                logger.info(f"[手机号登录] 第 {index + 1} 次 OCR 通过：{text}（phone={masked}）")
                return True, None
            logger.debug(f"[手机号登录] 第 {index + 1} 次 OCR 未通过：{text}")
        logger.info(f"[手机号登录] 自动识别 {attempts} 次未通过，转人工：phone={masked}")
        return False, last_image

    async def login(self, sms_code: str) -> Token | None:
        """手机号登录，返回 Token。"""
        masked = _mask_phone(self.phone_number)
        logger.debug(f"[手机号登录] 使用短信验证码登录：phone={masked}")
        resp = await http_post(
            f"{_BASE}/token",
            headers={"content-type": "application/x-www-form-urlencoded"},
            data={
                "client_type": "phone",
                "grant_type": "client_credentials",
                "client_id": self.phone_number,
                "client_secret": sms_code,
            },
            context="手机号登录-换取Token",
        )
        if resp is None:
            logger.error(f"[手机号登录] 登录请求失败：phone={masked}")
            return None
        if resp.status_code != 200:
            logger.error(f"[手机号登录] 登录失败，状态码 {resp.status_code}：{resp.text[:200]}")
            return None
        try:
            data = resp.json()
            token = Token(
                user_id=data.get("userId", 0),
                access_token=data.get("access_token"),
                refresh_token=data.get("refresh_token"),
                rec_time=int(time.time() * 1000),
            )
        except Exception as exc:
            logger.error(f"[手机号登录] Token 响应解析失败：{exc}；内容（前 200 字符）：{resp.text[:200]}")
            return None
        logger.info(f"[手机号登录] 登录成功，userId={token.user_id}")
        return token
