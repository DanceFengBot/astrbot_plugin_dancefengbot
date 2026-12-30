"""AstrBot 适配入口。

业务层（``src/nonebot_plugin_dancefengbot/{core,api,image,info,music,ratio,token,utils}``）
是**框架无关**的纯 Python：日志走 ``core.logging``、目录走 ``core.paths``，
不导入 nonebot 或 astrbot。本文件只负责把 AstrBot 的消息事件翻译成业务调用。

三件事：

1. 初始化插件私有目录（注入 ``core.paths``）与日志（注入 ``core.logging``）；
2. 把 AstrBot 的统一消息事件翻译成业务层调用（全部 ``await``）；
3. 处理平台差异：消息链包装、实例白名单、群聊/私聊权限、宵禁与延迟。
"""

from __future__ import annotations

import re
import sys
import time
import random
import asyncio
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

# AstrBot 的热重载（--reload）只按 ``data.plugins`` 前缀清理 sys.modules
# （见 star_manager._purge_modules），而本插件业务层放在 src/ 下、模块名是
# ``nonebot_plugin_dancefengbot.*``，不在该前缀内——重载后会继续命中旧模块缓存、
# 跑的还是旧代码（实测改了 is_official 仍按旧逻辑走）。
# 这里在导入业务层之前主动清掉，保证热重载真正加载磁盘上的新代码。
for _mod_name in [
    _m
    for _m in list(sys.modules)
    if _m == "nonebot_plugin_dancefengbot" or _m.startswith("nonebot_plugin_dancefengbot.")
]:
    del sys.modules[_mod_name]

from astrbot.api import AstrBotConfig, star, logger  # type: ignore[import-not-found]
from astrbot.api.util import get_astrbot_plugin_data_path  # type: ignore[import-not-found]
from astrbot.api.event import MessageChain, AstrMessageEvent, filter  # type: ignore[import-not-found]

# 插件私有数据根目录：配置 / 数据 / 缓存都放在这里，
# 与旧版 DcConfig 布局一致，已有素材与 Token 不需要搬迁。
_PLUGIN_ROOT = Path(get_astrbot_plugin_data_path()) / "astrbot_plugin_dancefengbot"
_DC_CONFIG = _PLUGIN_ROOT / "DcConfig"

# 先把目录和日志注入 core，再导入业务模块（它们会在导入时读目录）
from nonebot_plugin_dancefengbot.core.paths import configure_paths
from nonebot_plugin_dancefengbot.core.logging import configure_logger

configure_paths(_DC_CONFIG)
configure_logger(logger)

from nonebot_plugin_dancefengbot import store
from nonebot_plugin_dancefengbot import config as plugin_config
from nonebot_plugin_dancefengbot.image import (
    UserInfoImage,
    UserRatioImage,
    LevelScoresImage,
    UserRatioAP30Image,
    UserRatioBest30Image,
    UserRatioRecent30Image,
)
from nonebot_plugin_dancefengbot.music import (
    OFFICIAL_IDS,
    CoverUpdateBusy,
    fetch_goods,
    fetch_ranking,
    update_ids_from_api,
    update_official_covers,
)
from nonebot_plugin_dancefengbot.ratio import get_song_records
from nonebot_plugin_dancefengbot.token import Token, TokenBuilder
from nonebot_plugin_dancefengbot.api.maker import MakerInfo, PublishedMusic
from nonebot_plugin_dancefengbot.core.utils import (
    save_generated_image,
)
from nonebot_plugin_dancefengbot.api.machine import Machine
from nonebot_plugin_dancefengbot.core.curfew import (
    active_window,
    current_settings,
)
from nonebot_plugin_dancefengbot.api.phone_login import PhoneLoginBuilder
from nonebot_plugin_dancefengbot.info.reply_item import ReplyItem
from nonebot_plugin_dancefengbot.info.song_score import format_song_score
from nonebot_plugin_dancefengbot.api.player_music import gain_music_by_code
from nonebot_plugin_dancefengbot.creator_services import (
    MAX_CODES,
    PAGE_SIZE,
    format_codes,
    format_family,
    generate_codes,
    generate_family,
    format_published,
    format_maker_info,
    format_not_creator,
)
from nonebot_plugin_dancefengbot.info.server_status import collect_status


def _mc(message):
    """把 str 包成 MessageChain。

    AstrBot 的 ``event.send`` 只接受 MessageChain；传 str 会在 qq_official
    适配器里遍历 ``message.chain`` 时报 ``'str' object has no attribute 'chain'``。
    """
    if isinstance(message, str):
        return MessageChain().message(message)
    return message


# 只允许私聊使用的命令：涉及登录凭证（Token）与手机号/短信验证码。
#
# 判断依据是「会不会泄露凭证或手机号」，不是「敏不敏感」：
# * Token 类：回显就等于把别人的登录态广播到群里；
# * 手机号登录的**首次绑定**必须私聊（见 _phone_login）：会暴露号码本身。
#   绑定过一次之后可以直接发「手机号登录」复用，允许群里操作。
#
# 明确**允许群聊**的：
# * `登录`（二维码）：个人开发者拿不到陌生人私聊权限，群里扫码是唯一入口，
#   Token 仍只绑定发起扫码的人；
# * `退出登录`：删除发起者自己的本地 Token 与记住的手机号，不回显任何凭证；
# * 兑换码生成/兑换：产出的是可用兑换码，群里使用是设计意图，不涉及账号凭证。
PRIVATE_ONLY_COMMANDS = frozenset(
    {
        "#token",
        "#token0",
        "#setToken0",  # 别名表会统一成 #settoken0，两个键都留一份
        "#settoken0",
        "#refresh",
        "#clearlogin",
        "#save",
        "#load",
    }
)

# QQ 官方 Bot 的回环延迟很长（十几秒），但只有**图片/富媒体**回复才值得先提示：
# 纯文本消息体感几乎无延迟，再加一句提示只是刷屏。
# 这里只列真正出图的指令（对应 main.py 里调 self._image 的分支），不做任何真实延迟。
IMAGE_COMMANDS = frozenset({"info", "ratio", "b30", "ap30", "r30", "分数列表", "看看你的"})

# 文案跟 NoneBot 侧保持一致（commands/info_ratio.py 里就是这句），
# 避免同一个 bot 在两个框架下说法不同。
COMPUTE_COMMANDS = frozenset({"ratio", "b30", "ap30", "r30", "分数列表"})
NOTICE_COMPUTE = "小枫正在计算中,等一下下💦..."
NOTICE_LOOKUP = "小枫正在查询中,等一下下💦..."

ALIASES = {
    "菜单": "help",
    "帮助": "help",
    "个人信息": "info",
    "看看我的": "info",
    "我的信息": "info",
    "我的舞立方": "info",
    "mydc": "info",
    "mywlf": "info",
    "战力分析": "ratio",
    "我的战力": "ratio",
    "查看战力": "ratio",
    "myrt": "ratio",
    "战力分析b30": "b30",
    "myrtb30": "b30",
    "战力分析ap30": "ap30",
    "myrtap30": "ap30",
    "战力分析r30": "r30",
    "myrtr30": "r30",
    "看看你的": "看看你的",
    "康康你的": "看看你的",
    "查找": "机台",
    "查找舞立方": "机台",
    "创作者信息": "创作者信息",
    "我的创作者信息": "创作者信息",
    "谱师信息": "创作者信息",
    "maker": "创作者信息",
    "makerinfo": "创作者信息",
    "我的自制谱": "我的自制谱",
    "我的作品": "我的自制谱",
    "自制谱列表": "我的自制谱",
    "mypublish": "我的自制谱",
    "生成兑换码": "生成兑换码",
    "批量生成兑换码": "生成兑换码",
    "gencode": "生成兑换码",
    "兑换码全家桶": "全家桶",
    "自制谱全家桶": "全家桶",
    "familycode": "全家桶",
    "分数列表": "分数列表",
    "歌曲成绩": "歌曲成绩",
    "单曲成绩": "歌曲成绩",
    "music": "歌曲成绩",
    "myri": "myri",
    "回复文本项": "myri",
    "服务器状态": "status",
    "#status": "status",
    "更新封面": "更新封面",
    "#updatecover": "更新封面",
    "舞立方登录": "登录",
    "qr登录": "登录",
    "退出登录": "#logout",
    "#logout": "#logout",
    "手机号登录": "手机号登录",
    "验证码登录": "手机号登录",
    "取消登录": "取消登录",
    "#token": "#token",
    "#token0": "#token0",
    "#refresh": "#refresh",
    "#save": "#save",
    "#load": "#load",
    "#setToken0": "#settoken0",
    "#settoken0": "#settoken0",
    "#clearLogin": "#clearlogin",
    "#clearlogin": "#clearlogin",
    "#update": "#update",
}


class DanceFengBot(star.Star):
    """跨平台舞立方命令；适配器只使用 AstrBot 统一消息接口。"""

    def __init__(self, context, config: AstrBotConfig | None = None) -> None:
        super().__init__(context, config)
        self.config = config or {}
        self.admins = {str(x) for x in (self._cfg("admins", []) or [])}
        self.platform_instance = str(self._cfg("platform_instance", "") or "").strip()

        # 业务层在 import 时已由 config.validate_config() 建好目录与默认配置
        plugin_config.api_keys._load()
        store.user_tokens_map = store.load_tokens()
        store.phone_bindings = store.load_phone_bindings()

        # 登录状态按「用户」索引，而不是按「会话」。
        # 原因：`unified_msg_origin` 里带平台实例 id，而同一台机器可能挂多个
        # bot 实例且都在同一个群里响应；此时在实例 A 发 `/登录`、在实例 B 发
        # `/取消`，sid 不同就取消不掉。用发送者 id 做 key 才能跨实例取消。
        self._login_busy: set[str] = set()
        self._login_cancelled: set[str] = set()
        # 每个用户一个取消信号；_wait_login_cancel 等它，取消时 set()
        self._login_cancel_events: dict[str, asyncio.Event] = {}
        # 手机号登录的中间状态：{uid: {builder, phone, stage, ts}}
        # 不再用「等用户下一条消息」，等待阶段直接回复验证码即可（见 dispatch_phone_code），
        # 也保留 /图形验证码、/短信验证码 两条显式指令，这样流程中断后能凭指令重试。
        self._phone_state: dict[str, dict] = {}
        self._bg_stop = threading.Event()
        self._start_background_tasks()

    # ------------------------------------------------------------ 配置与工具
    def _cfg(self, key: str, default=None):
        try:
            return self.config.get(key, default)
        except AttributeError:
            return default

    @staticmethod
    def _strip_message(text: str) -> str:
        """剥掉引用块、At 前缀和命令斜杠，返回消息正文。"""
        text = (text or "").strip()
        # 引用组件渲染为 [引用消息(昵称: 内容)]；仅剥离消息开头的完整引用块。
        while text.startswith("[引用消息"):
            close = text.find(")]", len("[引用消息"))
            if close < 0:
                break
            text = text[close + 2 :].lstrip()
        if text.startswith("[引用消息]"):
            text = text[len("[引用消息]") :].lstrip()
        # 去掉 AstrBot 渲染的 At 前缀，否则群里 @ 机器人时 command 变成 "[At:xxx]"
        text = re.sub(r"^(?:\[At:[^\]]*\]\s*)+", "", text)
        if text.startswith(("/", "／")):
            text = text[1:].lstrip()
        return text.strip()

    @classmethod
    def _parse(cls, text: str) -> tuple[str, str]:
        words = cls._strip_message(text).split(None, 1)
        return (words[0].lower(), words[1].strip() if len(words) > 1 else "") if words else ("", "")

    def _is_admin(self, event: AstrMessageEvent) -> bool:
        return str(event.get_sender_id()) in self.admins

    # ------------------------------------------------------------ 后台任务
    def _start_background_tasks(self) -> None:
        """素材检查 + 封面预取的守护线程。

        AstrBot 没有 NoneBot 的启动钩子，上游 ``_on_startup`` 里的
        ``ensure_assets`` 与每日封面更新不会自动跑，这里补上。
        """

        def worker():
            if self._bg_stop.wait(5):
                return
            # 1) 素材（图片/字体）缺失时补一次
            try:
                from nonebot_plugin_dancefengbot.assets import ensure_assets

                ok = asyncio.run(ensure_assets(plugin_config.DATA_DIR))
                logger.info(f"[素材] 启动检查完成，满足关键素材：{ok}")
            except Exception as exc:
                logger.warning(f"[素材] 启动检查失败（不影响出图）：{exc}")

            # 2) 封面预取：先补一次，之后每 24 小时
            while not self._bg_stop.is_set():
                # 2a) 官方自制谱列表（免 token，含封面/曲名/谱师，官方优先）
                try:
                    goods = asyncio.run(fetch_goods())
                    logger.info(f"[自制谱数据] 当前 {len(goods)} 首可用")
                except Exception as exc:
                    logger.warning(f"[自制谱数据] 刷新失败（不影响出图）：{exc}")

                # 2b) 官方排行榜封面（官谱，实时覆盖新曲）
                try:
                    ranking = asyncio.run(fetch_ranking())
                    logger.info(f"[排行榜封面] 当前 {len(ranking)} 首可用")
                except Exception as exc:
                    logger.warning(f"[排行榜封面] 刷新失败（不影响出图）：{exc}")

                # 2c) 官方曲目封面清单（补图）
                try:
                    result = asyncio.run(update_official_covers())
                    logger.info(
                        f"[封面预取] 清单 {result.total}，下载 {result.downloaded}，"
                        f"跳过 {result.skipped}，失败 {result.failed}"
                    )
                except CoverUpdateBusy:
                    logger.info("[封面预取] 已有更新任务在跑，跳过本轮")
                except Exception as exc:
                    logger.warning(f"[封面预取] 失败（不影响出图）：{exc}")
                if self._bg_stop.wait(24 * 3600):
                    return

        thread = threading.Thread(target=worker, name="dcfb-background", daemon=True)
        thread.start()

    # ------------------------------------------------------------ 通用回复
    async def _token(self, event: AstrMessageEvent):
        token = store.user_tokens_map.get(str(event.get_sender_id()))
        if token is None:
            await event.send(_mc("尚未登录。发送“登录”完成绑定。"))
            return None
        try:
            if not await token.check_available():
                await event.send(_mc("登录身份已过期，请重新登录。"))
                return None
        except Exception as exc:
            logger.warning(f"[Token解析] 可用性检测异常：{exc}")
            await event.send(_mc("登录状态检测失败，请稍后再试。"))
            return None
        return token

    async def _image(self, event: AstrMessageEvent, image: bytes | None, name: str) -> None:
        if not image:
            await event.send(_mc("图片生成失败，请稍后再试"))
            return
        path = save_generated_image(image, name, event.get_sender_id())
        await event.send(MessageChain().file_image(str(path)))

    async def _maybe_slow_notice(self, event: AstrMessageEvent, command: str) -> None:
        """QQ 官方 Bot 出图前先回一句提示。

        只在该指令**已确认登录态有效、且确实会出图**时调用——这样才不会出现
        「正在计算中」后面紧跟「尚未登录」这种自相矛盾的提示。
        """
        if event.get_platform_name() != "qq_official":
            return
        if command not in IMAGE_COMMANDS:
            return
        await event.send(_mc(NOTICE_COMPUTE if command in COMPUTE_COMMANDS else NOTICE_LOOKUP))

    # ------------------------------------------------------------ 创作者
    async def _creator(self, event: AstrMessageEvent, command: str, args: str) -> None:
        token = await self._token(event)
        if token is None:
            return
        if command == "创作者信息":
            info = await MakerInfo.get(token)
            if info is None:
                await event.send(_mc("创作者信息获取失败，请稍后再试"))
            elif info.is_creator:
                await event.send(_mc(format_maker_info(info)))
            else:
                await event.send(_mc(format_not_creator(info)))
        elif command == "我的自制谱":
            try:
                page = max(1, int(args.split()[0])) if args else 1
            except ValueError:
                await event.send(_mc("页码需要是数字哦，例如：我的自制谱 2"))
                return
            result = await PublishedMusic.get_page(token, page, PAGE_SIZE)
            if result is None:
                await event.send(_mc("自制谱列表获取失败，请稍后再试"))
                return
            items, total = result
            if not items:
                await event.send(_mc("该页没有作品"))
                return
            await event.send(_mc(format_published(items, page, total, page * PAGE_SIZE < total)))
        elif command == "生成兑换码":
            parts = args.split()
            try:
                music_id = int(parts[0])
                count = max(1, min(int(parts[1]) if len(parts) > 1 else 1, MAX_CODES))
            except (ValueError, IndexError):
                await event.send(_mc("格式：生成兑换码 (歌曲id) (数量，可选)"))
                return
            codes = await generate_codes(token, music_id, count)
            await event.send(_mc(format_codes(music_id, codes, count) if codes else "兑换码生成失败"))
        else:
            result = await generate_family(token)
            if result is None:
                await event.send(_mc("自制谱列表获取失败"))
                return
            entries, skipped = result
            await event.send(_mc(format_family(entries, skipped) if entries or skipped else "你还没有发布过自制谱"))

    # ------------------------------------------------------------ 命令分发
    @filter.event_message_type(filter.EventMessageType.ALL, priority=101)
    async def dispatch_phone_code(self, event: AstrMessageEvent) -> None:
        """手机号登录等验证码时，直接回复验证码即可。

        私聊直接发；群聊里 @ 机器人时可不加斜杠，不 @ 时（开了全量消息）必须加 /。

        独立高优先级 handler 而不塞进 dispatch：验证码不是指令名，先一步认领只匹配
        「该用户确有等待中的登录且格式吻合」的消息，其余原样放行；优先级高于本机
        多实例部署用的 platform_guard（100），也不依赖它存在。
        """
        if self.platform_instance and event.get_platform_id() != self.platform_instance:
            return
        state = self._phone_state_get(str(event.get_sender_id() or ""))
        if state is None:
            return
        code = self._strip_message(event.message_str)
        if not code or any(ch.isspace() for ch in code):
            return
        if state["stage"] == "graph":
            if re.fullmatch(r"[0-9A-Za-z]{3,10}", code) is None:
                return
            event.stop_event()
            await self._graph_login_code(event, code)
        elif state["stage"] == "sms":
            if re.fullmatch(r"\d{4,8}", code) is None:
                return
            event.stop_event()
            await self._sms_login_code(event, code)

    @filter.event_message_type(filter.EventMessageType.ALL, priority=101)
    async def dispatch_redeem_code(self, event: AstrMessageEvent) -> None:
        """整条消息都是 15 位兑换码时逐个尝试，成功一个即停（与 NoneBot 侧一致）。

        独立高优先级 handler：兑换码不是指令名，先一步认领；优先级高于本机多实例
        部署用的 platform_guard（100），也不依赖它存在。兑换码区分大小写，保留原文。
        """
        if self.platform_instance and event.get_platform_id() != self.platform_instance:
            return
        tokens = self._strip_message(event.message_str).split()
        if not tokens or not all(re.fullmatch(r"[0-9A-Za-z]{15}", tok) for tok in tokens):
            return
        event.stop_event()
        await self._redeem_codes(event, tokens)

    async def _redeem_codes(self, event: AstrMessageEvent, codes: list[str]) -> None:
        token = await self._token(event)
        if token is None:
            return
        for i, code in enumerate(codes[:24], start=1):
            await event.send(_mc(f'#{i} 小枫在努力兑换 "{code}" ...'))
            resp = await gain_music_by_code(token, code)
            if resp is None:
                logger.error(f"[兑换码] 第 {i} 个请求失败，中断兑换流程：code={code}")
                return
            if resp.status_code == 200:
                logger.info(f"[兑换码] 第 {i} 个兑换成功：code={code}")
                await event.send(_mc(f'"{code}"兑换成功啦！快去背包找找吧'))
                return
            logger.debug(f"[兑换码] 第 {i} 个失败，状态码 {resp.status_code}：code={code}")
        logger.info(f"[兑换码] 全部兑换码均未成功，共 {min(len(codes), 24)} 个")
        await event.send(_mc("好像都失效了💦💦\n换几个试试吧！"))

    @filter.event_message_type(filter.EventMessageType.ALL)
    async def dispatch(self, event: AstrMessageEvent) -> None:
        # 按实例隔离：配了 platform_instance 就只响应那一个机器人。
        if self.platform_instance and event.get_platform_id() != self.platform_instance:
            return

        command, args = self._parse(event.message_str)
        if not command:
            return
        command = ALIASES.get(command, command)

        # 登录状态按发送者 id 索引，跨平台实例也能取消（见 __init__ 注释）。
        uid = str(event.get_sender_id() or "")
        if uid and uid in self._login_busy and command in {"取消登录", "取消"}:
            self._signal_login_cancel(uid)
            await event.send(_mc("已请求取消当前登录"))
            return

        # 只有 Token / 手机号类命令要求私聊；扫码登录与兑换码在群里照常可用。
        if command in PRIVATE_ONLY_COMMANDS and not event.is_private_chat():
            await event.send(_mc("该功能涉及账号凭证，仅支持私聊使用"))
            return

        # 私域平台沿用宵禁与随机延迟。
        # QQ 官方 Bot 不做真实延迟（它自己就有十几秒回环）；提示语放在
        # _handle 里「确认已登录」之后发，否则会出现「正在计算中」紧跟
        # 「尚未登录」这种多余提示。
        if event.get_platform_name() != "qq_official":
            settings = current_settings()
            window = active_window()
            if window is not None and not (settings.admin_bypass and self._is_admin(event)):
                return
            if settings.delay_max > 0:
                delay = (
                    settings.delay_min
                    if settings.delay_min == settings.delay_max
                    else random.uniform(settings.delay_min, settings.delay_max)
                )
                await asyncio.sleep(max(0, delay))

        await self._handle(event, command, args)

    async def _handle(self, event: AstrMessageEvent, command: str, args: str) -> None:
        if command == "help":
            await event.send(
                _mc(
                    "舞小枫：登录、个人信息、看看你的、战力分析、战力分析b30、战力分析ap30、战力分析r30、"
                    "分数列表、歌曲成绩、查找舞立方、我的创作者信息、我的自制谱、"
                    "生成兑换码、兑换码全家桶、更新封面\n"
                    "手机号登录：首次私聊发「手机号登录 (手机号)」，之后直接发「手机号登录」复用；"
                    "需要人工看图时用「图形验证码 xxxx」或直接回复图形验证码，收到短信后发「短信验证码 xxxx」"
                    "或直接回复短信验证码（群聊 @我 可直接回，不 @ 时加 /）"
                )
            )
            return

        if command == "登录":
            if not event.get_sender_id():
                await event.send(_mc("无法识别发起登录的用户，请换个方式重试"))
                return
            await self._login(event)
            return

        if command == "手机号登录":
            await self._phone_login(event, args)
            return

        if command == "图形验证码":
            await self._graph_login_code(event, args)
            return

        if command == "短信验证码":
            await self._sms_login_code(event, args)
            return

        if command == "取消登录":
            # 扫码登录的取消在 dispatch 里处理；这里只管手机号登录的状态机
            if self._phone_state.pop(str(event.get_sender_id() or ""), None) is not None:
                await event.send(_mc("手机号登录已取消"))
                return
            await event.send(_mc("当前没有进行中的登录"))
            return

        if command in {"创作者信息", "我的自制谱", "生成兑换码", "全家桶"}:
            await self._creator(event, command, args)
            return

        if command == "机台":
            if not args:
                await event.send(_mc("格式：查找舞立方 (地区)"))
                return
            machines = await Machine.get_machine_list_by_region(args)
            if not machines:
                await event.send(_mc(f"在“{args}”没有找到舞立方机台"))
                return
            await event.send(
                _mc("\n".join(f"{m.place_name} {'在线' if m.online else '离线'}\n{m.address}" for m in machines[:5]))
            )
            return

        if command in {"status", "#status"}:
            if self._is_admin(event):
                status = await asyncio.to_thread(collect_status)
                await event.send(_mc(status.format()))
            return

        if command in {"#update", "更新封面"}:
            await self._admin_update(event, args)
            return

        if command == "#settoken0":
            if not self._is_admin(event):
                return
            parts = [p for p in re.split(r"[\s,，]+", args.strip()) if p]
            if len(parts) < 2:
                await event.send(_mc("格式：#setToken0 AccessToken RefreshToken（空格或换行分隔）"))
                return
            token = Token(0, parts[0].strip(), parts[1].strip(), int(time.time() * 1000))
            if await token.check_available():
                store.user_tokens_map["0"] = token
                store.save_tokens()
                await event.send(_mc("默认 Token 已设置"))
            else:
                await event.send(_mc("默认 Token 无效"))
            return

        if command == "#load":
            if not self._is_admin(event):
                return
            store.user_tokens_map = store.load_tokens()
            await event.send(_mc(f"读取成功，共 {len(store.user_tokens_map)} 条"))
            return

        if command == "#save":
            if not self._is_admin(event):
                return
            await event.send(_mc(f"保存成功，共 {store.save_tokens()} 条"))
            return

        if command == "#logout":
            sid = str(event.get_sender_id())
            removed = store.user_tokens_map.pop(sid, None)
            store.save_tokens()
            # 主动退出登录 = 不想留使用痕迹：连同记住的手机号一起清掉。
            # 反过来，Token 只是失效（用户没主动退出）不经过这里，绑定会保留，
            # 下次直接发「手机号登录」就能复用。
            forgotten = store.phone_bindings.pop(sid, None) is not None
            if forgotten:
                store.save_phone_bindings()
            if removed is not None:
                await event.send(_mc("退出登录成功，已清除记住的手机号" if forgotten else "退出登录成功"))
            elif forgotten:
                await event.send(_mc("已清除记住的手机号（当前本来就没有登录态）"))
            else:
                await event.send(_mc("当前账号未登录"))
            return

        if command == "#token0":
            token = store.user_tokens_map.get("0")
            await event.send(_mc(str(token) if token else "默认 Token 不存在"))
            return

        if command == "#clearlogin":
            store.log_status.discard(str(event.get_sender_id()))
            await event.send(_mc("已清空登录状态"))
            return

        if command == "#token":
            token = store.user_tokens_map.get(str(event.get_sender_id()))
            await event.send(_mc(str(token) if token else "当前账号未登录"))
            return

        if command == "#refresh":
            token = await self._token(event)
            if token is None:
                return
            result = await token.refresh()
            store.save_tokens()
            await event.send(_mc("Token 已刷新" if result else "刷新失败，请重新登录"))
            return

        if command not in {"info", "ratio", "b30", "ap30", "r30", "分数列表", "歌曲成绩", "看看你的", "myri"}:
            return

        token = await self._token(event)
        if token is None:
            return

        if command == "info":
            await self._maybe_slow_notice(event, command)
            await self._image(event, await UserInfoImage.generate(token, token.user_id), "UserInfoImage")
        elif command in {"ratio", "b30", "ap30", "r30"}:
            await self._maybe_slow_notice(event, command)
            cls = {
                "ratio": UserRatioImage,
                "b30": UserRatioBest30Image,
                "ap30": UserRatioAP30Image,
                "r30": UserRatioRecent30Image,
            }[command]
            await self._image(event, await cls.generate(token), cls.__name__)
        elif command == "分数列表":
            parts = args.split()
            try:
                level = int(parts[0]) if parts else 1
                page = int(parts[1]) if len(parts) > 1 else 1
            except ValueError:
                await event.send(_mc("格式：分数列表 (等级) (页码)"))
                return
            await self._maybe_slow_notice(event, command)
            await self._image(event, await LevelScoresImage.generate(token, level, page), "LevelScoresImage")
        elif command == "歌曲成绩":
            try:
                song_id = int(args.split()[0])
            except (ValueError, IndexError):
                await event.send(_mc("格式：歌曲成绩 (歌曲id)"))
                return
            rows = await get_song_records(token.bearer_token, song_id)
            if not rows:
                await event.send(_mc("没有找到游玩记录或查询失败"))
                return
            await event.send(_mc(format_song_score(song_id, rows)))
        elif command == "看看你的":
            try:
                target = int(args.split()[0])
            except (ValueError, IndexError):
                await event.send(_mc("格式：看看你的 (舞立方ID/已登录用户ID)"))
                return
            target_token = store.user_tokens_map.get(str(target))
            target_id = target_token.user_id if target_token else target
            await self._maybe_slow_notice(event, command)
            await self._image(event, await UserInfoImage.generate(token, target_id), "UserInfoImage")
        elif command == "myri":
            item = await ReplyItem.get(token)
            await event.send(_mc(str(item)))

    # ------------------------------------------------------------ 二维码登录
    async def _login(self, event: AstrMessageEvent) -> None:
        uid = str(event.get_sender_id() or "")
        if not uid:
            await event.send(_mc("无法识别发起登录的用户，请换个方式重试"))
            return
        if uid in self._login_busy:
            await event.send(_mc("登录流程已在进行中，请继续按提示操作"))
            return
        self._login_busy.add(uid)
        self._login_cancelled.discard(uid)
        cancel_task = poll_task = None
        try:
            builder = TokenBuilder()
            qr_url = await builder.get_qrcode_url()
            if not qr_url:
                await event.send(_mc("二维码获取失败，请稍后再试"))
                return
            await event.send(
                MessageChain().url_image(qr_url).message("\n请扫码登录；最长等待 5 分钟，发送“取消”可退出。")
            )

            # 注意：这里**不能**用 session_waiter 等取消。
            # session_waiter 会注册成该会话的全局拦截，把登录期间用户发的
            # 所有其它指令（比如 /mydc、/战力分析）全部吞掉——实测群里登录后
            # 5 分钟内所有指令都无响应。取消改为在 dispatch 里检测“取消”关键字。
            cancel_task = asyncio.create_task(self._wait_login_cancel(uid))
            poll_task = asyncio.create_task(builder.get_token())
            done, _ = await asyncio.wait(
                {cancel_task, poll_task},
                return_when=asyncio.FIRST_COMPLETED,
            )
            if cancel_task in done or uid in self._login_cancelled:
                poll_task.cancel()
                await event.send(_mc("登录已取消"))
                return
            if poll_task not in done:
                poll_task.cancel()
                return
            token = poll_task.result()
            if token is None:
                await event.send(_mc("登录超时或失败，请重新发送“登录”"))
                return
            store.user_tokens_map[str(event.get_sender_id())] = token
            store.save_tokens()
            await event.send(_mc(f"登录成功，舞立方 ID：{token.user_id}"))
        finally:
            for task in (cancel_task, poll_task):
                if task is not None and not task.done():
                    task.cancel()
            self._login_busy.discard(uid)
            self._login_cancelled.discard(uid)
            self._login_cancel_events.pop(uid, None)

    def _signal_login_cancel(self, session_id: str) -> None:
        """标记取消并唤醒等待者。"""
        self._login_cancelled.add(session_id)
        event = self._login_cancel_events.get(session_id)
        if event is not None:
            event.set()

    async def _wait_login_cancel(self, session_id: str) -> None:
        """等待取消信号；用 Event 唤醒，不轮询。"""
        event = self._login_cancel_events.setdefault(session_id, asyncio.Event())
        if session_id in self._login_cancelled:
            event.set()
        await event.wait()

    # ------------------------------------------------------------ 手机号登录
    # 三个指令串起来：手机号登录 → （可选）图形验证码 → 短信验证码。
    # 图形码能 OCR 自动过就不打扰用户；过不了才发图让人看。
    _PHONE_STATE_TTL = 300

    def _phone_state_get(self, uid: str) -> dict | None:
        """取未过期的手机号登录状态，过期自动清掉。"""
        state = self._phone_state.get(uid)
        if state is None:
            return None
        if time.time() - state["ts"] > self._PHONE_STATE_TTL:
            self._phone_state.pop(uid, None)
            return None
        return state

    async def _send_graph_image(self, event: AstrMessageEvent, image: bytes) -> None:
        path = save_generated_image(image, "LoginGraphCode", event.get_sender_id(), ext="gif")
        await event.send(
            MessageChain()
            .message(
                "自动识别没通过，麻烦你帮我看一下这张图：\n"
                "直接回复图形验证码（群聊 @我 可直接回，不 @ 时加 /，如 /1a2b3），"
                "或发「图形验证码 xxxx」；要退出就发「取消登录」"
            )
            .file_image(str(path))
        )

    async def _phone_login(self, event: AstrMessageEvent, phone: str) -> None:
        sid = str(event.get_sender_id() or "")
        if not sid:
            await event.send(_mc("无法识别发起登录的用户，请换个方式重试"))
            return

        phone = (phone or "").strip()
        known = store.phone_bindings.get(sid, "")
        if phone:
            # 显式给号码 = 首次绑定或换绑：必须私聊，别把手机号发在群里
            if not event.is_private_chat():
                await event.send(_mc("绑定或更换手机号请私聊我；绑定过之后群里直接发「手机号登录」就行"))
                return
            if not phone.isdigit() or len(phone) < 7:
                await event.send(_mc("格式：手机号登录 (手机号)"))
                return
        else:
            # 不带号码 = 复用上次登录成功的号码，群里也能操作
            phone = known
            if not phone:
                await event.send(
                    _mc("第一次用手机号登录请私聊发「手机号登录 (手机号)」；登录过一次以后，再发「手机号登录」就能复用")
                )
                return

        if self._phone_state_get(sid) is not None:
            await event.send(_mc("已经有一个手机号登录在等你输入了；发「取消登录」可以退掉重来"))
            return

        builder = PhoneLoginBuilder(phone)
        state = {"builder": builder, "phone": phone, "stage": "graph", "ts": time.time()}
        self._phone_state[sid] = state

        ok, image = await builder.solve_graph_code()
        if ok:
            state["stage"] = "sms"
            state["ts"] = time.time()
            await event.send(
                _mc(
                    "图形码已经自动过了，短信验证码已发送。\n"
                    "直接回复 1234（群聊 @我 可直接回，不 @ 时加 /），"
                    "或发「短信验证码 1234」；退出用「取消登录」"
                )
            )
            return
        if image is None:
            self._phone_state.pop(sid, None)
            await event.send(_mc("图形验证码获取失败，请检查手机号是否有效"))
            return
        await self._send_graph_image(event, image)

    async def _graph_login_code(self, event: AstrMessageEvent, code: str) -> None:
        sid = str(event.get_sender_id() or "")
        state = self._phone_state_get(sid)
        if state is None or state["stage"] != "graph":
            await event.send(_mc("当前没有等待图形验证码的登录，先发「手机号登录 (手机号)」"))
            return
        text = (code or "").strip()
        if not re.fullmatch(r"[0-9A-Za-z]{3,10}", text):
            await event.send(
                _mc("图形验证码格式不对，直接回复或发「图形验证码 a1b2c」都行（群聊 @我 可直接回，不 @ 时加 /）")
            )
            return

        builder: PhoneLoginBuilder = state["builder"]
        if await builder.get_sms_code(text):
            state["stage"] = "sms"
            state["ts"] = time.time()
            await event.send(
                _mc(
                    "过了！短信验证码已发送，直接回复 1234（群聊 @我 可直接回，不 @ 时加 /），"
                    "或发「短信验证码 1234」；退出用「取消登录」"
                )
            )
            return

        # 图形码是一次性的，错了必须重新取一张再给用户看
        image = await builder.get_graph_code()
        if image is None:
            self._phone_state.pop(sid, None)
            await event.send(_mc("图形验证码已失效，请重新发「手机号登录 (手机号)」"))
            return
        await event.send(_mc("这张不对，换了一张新的："))
        await self._send_graph_image(event, image)

    async def _sms_login_code(self, event: AstrMessageEvent, code: str) -> None:
        sid = str(event.get_sender_id() or "")
        state = self._phone_state_get(sid)
        if state is None or state["stage"] != "sms":
            await event.send(_mc("当前没有等待短信验证码的登录，先发「手机号登录 (手机号)」"))
            return
        text = (code or "").strip()
        if not re.fullmatch(r"\d{4,8}", text):
            await event.send(
                _mc("短信验证码是数字，直接回复或发「短信验证码 1234」都行（群聊 @我 可直接回，不 @ 时加 /）")
            )
            return

        builder: PhoneLoginBuilder = state["builder"]
        token = await builder.login(text)
        if token is None:
            await event.send(
                _mc(
                    "短信验证码错误或已过期，直接重发验证码或「短信验证码 1234」；"
                    "要重收短信就重新发「手机号登录 (手机号)」"
                )
            )
            return
        store.user_tokens_map[sid] = token
        store.save_tokens()
        store.phone_bindings[sid] = str(state.get("phone") or "")
        store.save_phone_bindings()
        self._phone_state.pop(sid, None)
        await event.send(_mc(f"登录成功，舞立方 ID：{token.user_id}"))

    # ------------------------------------------------------------ 管理员
    async def _admin_update(self, event: AstrMessageEvent, args: str) -> None:
        if not self._is_admin(event):
            return
        lowered = args.lower()
        if lowered in {"official", "all"}:
            ok = await update_ids_from_api()
            count = len(OFFICIAL_IDS)
            await event.send(_mc(f"官谱 ID {'已更新，共 ' + str(count) + ' 个' if ok else '更新失败'}"))
            return
        if lowered in {"ranking", "排行榜"}:
            await event.send(_mc("开始拉取官方排行榜封面清单（约 53 页），请稍候…"))
            try:
                ranking = await fetch_ranking(force=True)
            except Exception as exc:
                logger.warning(f"[排行榜封面] 手动刷新失败：{exc}")
                await event.send(_mc(f"排行榜刷新失败：{exc}"))
                return
            await event.send(_mc(f"排行榜封面已更新：{len(ranking)} 首"))
            return
        if lowered in {"goods", "自制谱"}:
            await event.send(_mc("开始拉取官方自制谱列表（约 7 页 / 18MB），请稍候…"))
            try:
                goods = await fetch_goods(force=True)
            except Exception as exc:
                logger.warning(f"[自制谱数据] 手动刷新失败：{exc}")
                await event.send(_mc(f"自制谱列表刷新失败：{exc}"))
                return
            with_cover = sum(1 for v in goods.values() if v.get("pic"))
            await event.send(_mc(f"自制谱列表已更新：{len(goods)} 首（有封面 {with_cover} 首）"))
            return
        if lowered in {"supplement", "cover-supplement", "补充表"}:
            await event.send(_mc("开始补齐缺失封面的本地补充表，请稍候…"))
            try:
                summary = await asyncio.to_thread(self._build_supplements)
            except Exception as exc:
                logger.warning(f"[封面补充表] 生成失败：{exc}")
                await event.send(_mc(f"补充表生成失败：{exc}"))
                return
            await event.send(_mc(summary))
            return
        try:
            result = await update_official_covers(lowered in {"force", "all", "强制", "全部"})
            await event.send(_mc(result.summary()))
        except CoverUpdateBusy:
            await event.send(_mc("官方曲目封面正在更新中，请稍后再试"))

    def _build_supplements(self) -> str:
        """用 wlfmaple 工具箱为「已知 ID 但本地缺图」的曲目补封面地址。

        只处理已经在本地索引/补充表里登记过的 id，避免一次打几百个外部请求；
        想全量刷新仍走 #updateCover。
        """
        import json

        from nonebot_plugin_dancefengbot.music import cover as cover_module
        from nonebot_plugin_dancefengbot.music.supplement import lookup_cover

        known: set[int] = set()
        for data in (
            cover_module.read_local_cover_index(),
            cover_module.read_supplement_index(),
        ):
            known |= {int(mid) for mid in data}
        for cache in (cover_module.official_remote_cache_file, cover_module.custom_remote_cache_file):
            try:
                for item in json.loads(cache.read_text(encoding="utf-8-sig")):
                    known.add(int(item["MusicID"]))
            except (OSError, ValueError, KeyError, TypeError):
                continue

        missing = sorted(mid for mid in known if mid > 0 and cover_module.is_cover_absent(mid))
        if not missing:
            return "补充表无需更新：本地封面都齐全"

        supplements = cover_module.read_supplement_index()
        added = 0
        for music_id in missing:
            url = lookup_cover(music_id)
            if url:
                supplements[music_id] = url
                added += 1
        cover_module.save_supplement_index(supplements)
        return f"缺失封面 {len(missing)} 个，补充表新增 {added} 条，共 {len(supplements)} 条"

    async def terminate(self):
        """插件卸载/重启时保存 Token。

        **不能无条件覆盖**：如果启动时因为路径或临时故障加载到空表，直接
        ``save_tokens()`` 会把磁盘上已有的登录态抹成 ``{}``（实测发生过一次，
        用户被迫重新扫码）。因此内存为空而磁盘有内容时跳过保存。
        """
        self._bg_stop.set()
        try:
            if not store.user_tokens_map and store.USER_TOKENS_FILE.is_file():
                on_disk = store.load_tokens()
                if on_disk:
                    logger.warning(f"[Token存储] 内存为空但磁盘有 {len(on_disk)} 条，跳过保存以免覆盖已有登录态")
                    return
            store.save_tokens()
            store.save_phone_bindings()
        except Exception as exc:
            logger.warning(f"[Token存储] 退出保存失败：{exc}")


__all__ = ["DanceFengBot"]
