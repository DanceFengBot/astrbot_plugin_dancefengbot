"""登录 / 退出登录相关命令。"""

from __future__ import annotations

import re
import time

from nonebot import logger, on_command, on_message, on_fullmatch
from nonebot.params import CommandArg
from nonebot.matcher import Matcher
from nonebot.adapters.onebot.v11 import Message, MessageSegment
from nonebot.adapters.onebot.v11.event import MessageEvent, GroupMessageEvent, PrivateMessageEvent

from .. import store
from ..deps import private_rule, generated_image_segment
from ..token import TokenBuilder
from ..utils.http import get_bytes_from_url
from ..api.phone_login import PhoneLoginBuilder

# ---------------------------------------------------------------- 二维码登录
dc_login = on_fullmatch(("登录", "舞立方登录"), rule=private_rule, priority=5, block=True)


@dc_login.handle()
async def _dc_login(event: PrivateMessageEvent, matcher: Matcher) -> None:
    qq = str(event.user_id)
    logger.info(f"[二维码登录] 收到登录请求：QQ={qq}")
    if qq in store.log_status:
        logger.debug(f"[二维码登录] QQ={qq} 正在登录中，忽略重复请求")
        await matcher.finish("(´。＿。｀)不要重复登录啊喂！")

    builder = TokenBuilder()
    try:
        qr_url = await builder.get_qrcode_url()
    except RuntimeError as e:
        logger.error(f"[二维码登录] 获取二维码失败：{e}")
        await matcher.finish(str(e))
    qr_bytes = await get_bytes_from_url(qr_url)
    if not qr_bytes:
        logger.error(f"[二维码登录] 二维码图片下载失败：{qr_url}")
        await matcher.finish("二维码获取失败，请稍后再试")
    logger.debug(f"[二维码登录] 二维码图片已就绪，{len(qr_bytes)} 字节，已发送给 QQ={qq}")

    await matcher.send(
        MessageSegment.text("🤗快用微信扫码，在五分钟内登录上吧~")
        + generated_image_segment(qr_bytes, "LoginQrcode", qq)
    )

    store.log_status.add(qq)
    try:
        token = await builder.get_token()
        if token is None:
            logger.warning(f"[二维码登录] QQ={qq} 扫码超时")
            await matcher.send("超时啦~ 请重试一下吧！")
        else:
            store.user_tokens_map[qq] = token
            logger.info(f"[二维码登录] QQ={qq} 登录成功，userId={token.user_id}")
            await matcher.send(
                f"登录成功啦~(●'◡'●)\n你的ID是：{token.user_id}\n\n⭐要是账号不匹配的话，重新发送登录就好了"
            )
            await matcher.send("欢迎加入机器人的QQ群聊：908659951。")
    finally:
        store.log_status.discard(qq)


# ---------------------------------------------------------------- 退出登录
dc_logout = on_fullmatch("退出登录", rule=private_rule, priority=5, block=True)


@dc_logout.handle()
async def _dc_logout(event: PrivateMessageEvent, matcher: Matcher) -> None:
    qq = str(event.user_id)
    logger.debug(f"[退出登录] 收到请求：QQ={qq}")
    if qq in store.log_status:
        await matcher.finish("(´。＿。｀)你正在登录诶！登录后再试试吧")
    # 主动退出登录 = 不想留使用痕迹：Token 和记住的手机号一起清。
    # Token 只是失效（用户没主动退出）不经过这里，绑定保留。
    removed = store.user_tokens_map.pop(qq, None)
    forgotten = store.phone_bindings.pop(qq, None) is not None
    if removed is None and not forgotten:
        await matcher.finish("舞小枫这没有过你的账号！")
    if removed is not None:
        store.save_tokens()
        logger.info(f"[退出登录] QQ={qq} 已删除本地 Token")
    if forgotten:
        store.save_phone_bindings()
        logger.info(f"[退出登录] QQ={qq} 已清除记住的手机号")
    await matcher.finish("退出登录成功！" + ("（已清除记住的手机号）" if forgotten else ""))


# ---------------------------------------------------------------- 手机号登录
# 图形码能 OCR 自动过就不打扰用户；过不了才发图，由用户直接回复验证码补上。
# 不用 got()：会话状态断了还能凭指令续，也不会吞掉别的指令。
_phone_pending: dict[str, dict] = {}
_PHONE_TTL = 300

_GRAPH_CODE_RE = re.compile(r"[0-9A-Za-z]{3,10}")
_SMS_CODE_RE = re.compile(r"\d{4,8}")


def _phone_pending_get(qq: str) -> dict | None:
    item = _phone_pending.get(qq)
    if item is None:
        return None
    if time.time() - item["ts"] > _PHONE_TTL:
        _phone_pending.pop(qq, None)
        return None
    return item


def _strip_reply_prefix(text: str) -> str:
    """从消息里取出直接回复的验证码：去掉可能的命令斜杠与首尾空白。"""
    text = (text or "").strip()
    if text.startswith(("/", "／")):
        text = text[1:].lstrip()
    return text.strip()


def _pending_code(event: MessageEvent) -> tuple[str, str] | None:
    """等待验证码时识别直接回复的纯验证码，返回 (stage, code)。"""
    state = _phone_pending_get(str(event.user_id))
    if state is None:
        return None
    code = _strip_reply_prefix(event.get_message().extract_plain_text())
    if not code or any(ch.isspace() for ch in code):
        return None
    if state["stage"] == "graph" and _GRAPH_CODE_RE.fullmatch(code):
        return "graph", code
    if state["stage"] == "sms" and _SMS_CODE_RE.fullmatch(code):
        return "sms", code
    return None


async def _send_graph(matcher: Matcher, image: bytes, qq: str, tip: str) -> None:
    await matcher.send(MessageSegment.text(tip) + generated_image_segment(image, "LoginGraphCode", qq, "gif"))


async def _apply_graph_code(matcher: Matcher, qq: str, state: dict, text: str) -> None:
    builder: PhoneLoginBuilder = state["builder"]
    if await builder.get_sms_code(text):
        state["stage"] = "sms"
        state["ts"] = time.time()
        await matcher.finish(
            "过了！短信验证码已发送，直接回复 1234 或发「短信验证码 1234」都行（群聊 @我 可直接回，不 @ 时加 /）"
        )

    image = await builder.get_graph_code()
    if image is None:
        _phone_pending.pop(qq, None)
        await matcher.finish("图形验证码已失效，请重新发「手机号登录 (手机号)」")
    await _send_graph(
        matcher,
        image,
        qq,
        "这张不对，换了一张新的：\n直接回复图形验证码或发「图形验证码 xxxx」（群聊 @我 可直接回，不 @ 时加 /）",
    )


async def _apply_sms_code(matcher: Matcher, qq: str, state: dict, text: str) -> None:
    builder: PhoneLoginBuilder = state["builder"]
    token = await builder.login(text)
    if token is None:
        await matcher.finish(
            "短信验证码错误或已过期，直接重发验证码或「短信验证码 1234」；"
            "要重收短信就重新发「手机号登录 (手机号)」"
        )

    store.user_tokens_map[qq] = token
    store.save_tokens()
    store.phone_bindings[qq] = str(state.get("phone") or "")
    store.save_phone_bindings()
    _phone_pending.pop(qq, None)
    logger.info(f"[手机号登录] QQ={qq} 登录成功，userId={token.user_id}")
    await matcher.finish(
        f"登录成功啦~(●'◡'●)\n你的ID是：{token.user_id}\n\n"
        "⭐要是账号不匹配的话，重新登录就好了\n\n"
        "欢迎加入机器人的QQ群聊：908659951。"
    )


phone_login = on_command("手机号登录", aliases={"验证码登录"}, priority=5, block=True)


@phone_login.handle()
async def _phone_login_start(event: MessageEvent, matcher: Matcher, args: Message = CommandArg()) -> None:
    number = args.extract_plain_text().strip()
    qq = str(event.user_id)
    logger.info(f"[手机号登录] 收到登录请求：QQ={qq}")
    in_group = isinstance(event, GroupMessageEvent)
    known = store.phone_bindings.get(qq, "")

    if number:
        # 显式给号码 = 首次绑定或换绑：必须私聊
        if in_group:
            await matcher.finish("绑定或更换手机号请私聊我；绑定过之后群里直接发「手机号登录」就行")
    else:
        number = known
        if not number:
            await matcher.finish(
                "第一次用手机号登录请私聊发「手机号登录 (手机号)」；登录过一次以后，再发「手机号登录」就能复用"
            )
    if not number:
        await matcher.finish(
            "格式：手机号登录 (手机号)\n例：手机号登录 100xxxx0000\n“手机号登录“和(手机号)之间是有空格的。"
        )
    if _phone_pending_get(qq) is not None:
        await matcher.finish("已经有一个手机号登录在等你输入了；发「取消登录」可以退掉重来")

    builder = PhoneLoginBuilder(number)
    state = {"builder": builder, "stage": "graph", "ts": time.time()}
    _phone_pending[qq] = state

    ok, image = await builder.solve_graph_code()
    if ok:
        state["stage"] = "sms"
        state["ts"] = time.time()
        await matcher.finish(
            "图形码已经自动过了，短信验证码已发送。\n"
            "直接回复 1234 或发「短信验证码 1234」都行（群聊 @我 可直接回，不 @ 时加 /）"
        )
    if image is None:
        _phone_pending.pop(qq, None)
        logger.warning("[手机号登录] 图形验证码获取失败，判定为无效手机号")
        await matcher.finish("无效的手机号！")
    await _send_graph(
        matcher,
        image,
        qq,
        "🐈自动识别没通过，麻烦你帮我看一下：\n"
        "直接回复图形验证码或发「图形验证码 xxxx」（群聊 @我 可直接回，不 @ 时加 /）",
    )


async def _reply_code_rule(event: MessageEvent) -> bool:
    return _pending_code(event) is not None


reply_code_cmd = on_message(rule=_reply_code_rule, priority=5, block=True)


@reply_code_cmd.handle()
async def _reply_code(event: MessageEvent, matcher: Matcher) -> None:
    """等待验证码时直接回复即可：私聊不带斜杠；群聊 @ 机器人可省斜杠，不 @ 时要加 /。"""
    qq = str(event.user_id)
    state = _phone_pending_get(qq)
    if state is None:
        return
    text = _strip_reply_prefix(event.get_message().extract_plain_text())
    if state["stage"] == "graph":
        await _apply_graph_code(matcher, qq, state, text)
    else:
        await _apply_sms_code(matcher, qq, state, text)


graph_code_cmd = on_command("图形验证码", priority=5, block=True)


@graph_code_cmd.handle()
async def _graph_code(event: MessageEvent, matcher: Matcher, args: Message = CommandArg()) -> None:
    qq = str(event.user_id)
    state = _phone_pending_get(qq)
    if state is None or state["stage"] != "graph":
        await matcher.finish("当前没有等待图形验证码的登录，先发「手机号登录 (手机号)」")
    text = args.extract_plain_text().strip()
    if not text:
        await matcher.finish("格式：图形验证码 xxxx")
    await _apply_graph_code(matcher, qq, state, text)


sms_code_cmd = on_command("短信验证码", priority=5, block=True)


@sms_code_cmd.handle()
async def _sms_code(event: MessageEvent, matcher: Matcher, args: Message = CommandArg()) -> None:
    qq = str(event.user_id)
    state = _phone_pending_get(qq)
    if state is None or state["stage"] != "sms":
        await matcher.finish("当前没有等待短信验证码的登录，先发「手机号登录 (手机号)」")
    text = args.extract_plain_text().strip()
    if not text:
        await matcher.finish("格式：短信验证码 1234")
    await _apply_sms_code(matcher, qq, state, text)


# ---------------------------------------------------------------- 错别字梗
fake_login = on_fullmatch("登陆", rule=private_rule, priority=5, block=True)


@fake_login.handle()
async def _fake_login(matcher: Matcher) -> None:
    await matcher.finish("（生气）你当小枫飞机场啊！登陆登陆的...")
