"""登录 / 退出登录相关命令。"""

from __future__ import annotations

from nonebot import logger, on_command, on_fullmatch
from nonebot.params import CommandArg, ArgPlainText
from nonebot.matcher import Matcher
from nonebot.adapters.onebot.v11 import Message, MessageSegment
from nonebot.adapters.onebot.v11.event import PrivateMessageEvent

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
    if qq not in store.user_tokens_map:
        await matcher.finish("舞小枫这没有过你的账号！")
    del store.user_tokens_map[qq]
    logger.info(f"[退出登录] QQ={qq} 已删除本地 Token")
    await matcher.finish("退出登录成功！")


# ---------------------------------------------------------------- 手机号登录
phone_login = on_command("手机号登录", aliases={"验证码登录"}, rule=private_rule, priority=5, block=True)


@phone_login.handle()
async def _phone_login_start(event: PrivateMessageEvent, matcher: Matcher, args: Message = CommandArg()) -> None:
    number = args.extract_plain_text().strip()
    logger.info(f"[手机号登录] 收到登录请求：QQ={event.user_id}")
    if not number:
        await matcher.finish(
            "格式：手机号登录 (手机号)\n例：手机号登录 100xxxx0000\n“手机号登录“和(手机号)之间是有空格的。"
        )

    builder = PhoneLoginBuilder(number)
    graph = await builder.get_graph_code()
    if not graph:
        logger.warning("[手机号登录] 图形验证码获取失败，判定为无效手机号")
        await matcher.finish("无效的手机号！")

    matcher.state["builder"] = builder
    matcher.state["qq"] = str(event.user_id)
    await matcher.send(
        MessageSegment.text("🐈reCATcha 猫娘检测！\n如果你不是一只猫娘，请发送该识别码")
        + generated_image_segment(graph, "LoginGraphCode", str(event.user_id))
        + MessageSegment.text("*请勿频繁登录！")
    )


@phone_login.got("graph_code")
async def _phone_login_graph(matcher: Matcher, graph_code: str = ArgPlainText("graph_code")) -> None:
    builder: PhoneLoginBuilder = matcher.state["builder"]
    text = graph_code.strip()
    if text == "取消":
        logger.info("[手机号登录] 用户主动取消登录")
        await matcher.finish("登录已取消")
    if not await builder.get_sms_code(text):
        logger.warning("[手机号登录] 图形验证码校验未通过")
        await matcher.reject_arg("graph_code", "图形验证码错误，重新发送\n*如需要取消登录请发送“取消”")
    await matcher.send("很棒，你不是一只猫娘！\n验证码已发出，请及时查收并直接发送给舞小枫")


@phone_login.got("sms_code")
async def _phone_login_sms(matcher: Matcher, sms_code: str = ArgPlainText("sms_code")) -> None:
    builder: PhoneLoginBuilder = matcher.state["builder"]
    text = sms_code.strip()
    if text == "取消":
        logger.info("[手机号登录] 用户主动取消登录")
        await matcher.finish("登录已取消")
    token = await builder.login(text)
    if token is None:
        logger.warning("[手机号登录] 短信验证码校验未通过")
        await matcher.reject_arg("sms_code", "验证码错误，重新发送\n*如需要取消登录请发送“取消”")

    store.user_tokens_map[matcher.state["qq"]] = token
    logger.info(f"[手机号登录] QQ={matcher.state['qq']} 登录成功，userId={token.user_id}")
    await matcher.finish(
        f"登录成功啦~(●'◡'●)\n你的ID是：{token.user_id}\n\n"
        "⭐要是账号不匹配的话，重新登录就好了\n\n"
        "欢迎加入机器人的QQ群聊：908659951。"
    )


# ---------------------------------------------------------------- 错别字梗
fake_login = on_fullmatch("登陆", rule=private_rule, priority=5, block=True)


@fake_login.handle()
async def _fake_login(matcher: Matcher) -> None:
    await matcher.finish("（生气）你当小枫飞机场啊！登陆登陆的...")
