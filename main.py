"""AstrBot integration for the framework-neutral DanceFengBot business layer."""

from __future__ import annotations

import asyncio
import os
import sys
import time
import random
import re
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from astrbot.api import AstrBotConfig, logger, star
from astrbot.api.event import AstrMessageEvent, MessageChain, filter
from astrbot.api.util import get_astrbot_plugin_data_path, session_waiter

# Set the plugin-private config path before importing the business/image modules;
# those modules resolve and cache asset paths during import. This must win over any
# inherited value: the plugin always owns its own data directory.
_PLUGIN_CONFIG_PATH = (
    Path(get_astrbot_plugin_data_path()) / "astrbot_plugin_dancefengbot" / "DcConfig"
)
os.environ["DCF_CONFIG_PATH"] = str(_PLUGIN_CONFIG_PATH)

from nonebot_plugin_dancefengbot import deps, store
from nonebot_plugin_dancefengbot.api.machine import Machine
from nonebot_plugin_dancefengbot.api.maker import MakerInfo, PublishedMusic
from nonebot_plugin_dancefengbot.creator_services import (
    MAX_CODES,
    PAGE_SIZE,
    generate_codes,
    generate_family,
    format_codes,
    format_family,
    format_maker_info,
    format_not_creator,
    format_published,
)
from nonebot_plugin_dancefengbot.info.reply_item import ReplyItem
from nonebot_plugin_dancefengbot.info.server_status import collect_status
from nonebot_plugin_dancefengbot.info.song_score import format_song_score
from nonebot_plugin_dancefengbot.image import (
    LevelScoresImage,
    UserInfoImage,
    UserRatioAP30Image,
    UserRatioBest30Image,
    UserRatioImage,
)
from nonebot_plugin_dancefengbot.music import (
    OFFICIAL_IDS,
    CoverUpdateBusy,
    update_ids_from_api,
    update_official_covers,
)
from nonebot_plugin_dancefengbot.ratio import get_song_records
from nonebot_plugin_dancefengbot.curfew import active_window, current_settings
from nonebot_plugin_dancefengbot.api.player_music import gain_music_by_code
from nonebot_plugin_dancefengbot.api.phone_login import PhoneLoginBuilder
from nonebot_plugin_dancefengbot.token import Token, TokenBuilder


def _mc(message):
    """把 str 包成 MessageChain。

    AstrBot 的 event.send(_mc()) 只接受 MessageChain；传 str 会在 qq_official
    适配器里遍历 message.chain 时报 'str' object has no attribute 'chain'。
    """
    if isinstance(message, str):
        return MessageChain().message(message)
    return message


# 只允许私聊使用的命令。
#
# 依据原 NoneBot 版（commands/login.py、commands/misc.py、commands/creator.py）：
# 这些功能要么会回显登录凭证（Token），要么涉及手机号/短信验证码，
# 要么产出可被滥用的兑换码，在群里执行等于把敏感信息广播给所有人。
# 注意：`登录`（二维码）不在此列——按需求允许在群聊发起，Token 只绑定发起者。
PRIVATE_ONLY_COMMANDS = frozenset(
    {
        "手机号登录",
        "生成兑换码",
        "全家桶",
        "#token",
        "#token0",
        "#setToken0",  # 命令在别名表里统一成 #settoken0
        "#settoken0",
        "#refresh",
        "#logout",
        "#clearlogin",
        "#save",  # 需要管理员，且会回显 Token 条数，群里无意义
        "#load",
    }
)


def _is_private_only(command: str) -> bool:
    return command in PRIVATE_ONLY_COMMANDS


class DanceFengBot(star.Star):
    """跨平台舞立方命令；适配器只使用 AstrBot 统一消息接口。"""

    def __init__(self, context, config: AstrBotConfig | None = None) -> None:
        super().__init__(context, config)
        self.config = config or {}
        self.admins = {str(x) for x in self._cfg("admins", [])}
        self.platform_instance = str(self._cfg("platform_instance", "") or "").strip()
        config_path = _PLUGIN_CONFIG_PATH
        os.environ["DCF_CONFIG_PATH"] = str(config_path)
        import nonebot_plugin_dancefengbot.config as plugin_config

        plugin_config.CONFIG_PATH = config_path
        from nonebot_plugin_dancefengbot import curfew as curfew_module

        curfew_module.CONFIG_PATH = config_path
        curfew_module.CONFIG_FILE = config_path / "Curfew.json"
        config_path.mkdir(parents=True, exist_ok=True)
        deps.CONFIG_PATH = config_path
        deps.CACHE_DIR = config_path / "cache"
        deps.CACHE_DIR.mkdir(parents=True, exist_ok=True)
        store.USER_TOKENS_FILE = config_path / "UserTokens.json"
        plugin_config.ensure_config()
        plugin_config.api_keys._load()
        store.user_tokens_map = store.load_tokens(False)
        self._login_busy: set[str] = set()
        self._login_cancelled: set[str] = set()
        self._prefetch_stop = threading.Event()
        # AstrBot 入口没有 nonebot 那套调度器，这里自己补一个封面预下载：
        # 否则封面永远「用到才下载」，首次出图要现拉 30 张，容易被限流。
        self._start_cover_prefetch()

    def _start_cover_prefetch(self) -> None:
        """后台线程：启动时补一次缺失封面，之后每 24h 补一次。"""

        def worker():
            # 等插件加载完、网络就绪；期间可被 terminate() 唤醒退出
            if self._prefetch_stop.wait(20):
                return
            while not self._prefetch_stop.is_set():
                try:
                    from nonebot_plugin_dancefengbot.music.cover_update import (
                        update_official_covers,
                    )

                    result = update_official_covers()
                    logger.info(
                        f"[封面预取] 清单 {result.total}，下载 {result.downloaded}，"
                        f"跳过 {result.skipped}，失败 {result.failed}"
                    )
                except Exception as exc:  # 后台任务不能崩
                    logger.warning(f"[封面预取] 失败（不影响出图）：{exc}")
                if self._prefetch_stop.wait(24 * 3600):
                    return

        t = threading.Thread(target=worker, name="dcfb-cover-prefetch", daemon=True)
        t.start()
        logger.info("[封面预取] 后台线程已启动")

    def _cfg(self, key: str, default=None):
        try:
            return self.config.get(key, default)
        except AttributeError:
            return default

    @staticmethod
    def _parse(text: str) -> tuple[str, str]:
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
        words = text.split(None, 1)
        return (words[0].lower(), words[1].strip() if len(words) > 1 else "") if words else ("", "")

    def _is_admin(self, event: AstrMessageEvent) -> bool:
        return str(event.get_sender_id()) in self.admins

    async def _token(self, event: AstrMessageEvent):
        token = store.user_tokens_map.get(str(event.get_sender_id()))
        if token is None:
            await event.send(_mc("尚未登录。发送“登录”完成绑定。"))
            return None
        try:
            if not await asyncio.to_thread(token.check_available):
                await event.send(_mc("登录身份已过期，请重新登录。"))
                return None
        except Exception as exc:  # 网络抖动不应把整条命令打断成静默失败
            logger.warning(f"[Token解析] 可用性检测异常，按未知处理：{exc}")
            await event.send(_mc("登录状态检测失败，请稍后再试。"))
            return None
        return token

    async def _image(self, event: AstrMessageEvent, image: bytes | None, name: str) -> None:
        if not image:
            await event.send(_mc("图片生成失败，请稍后再试"))
            return
        path = deps.save_generated_image(image, name, event.get_sender_id())
        await event.send(MessageChain().file_image(str(path)))

    async def _creator(self, event: AstrMessageEvent, command: str, args: str) -> None:
        token = await self._token(event)
        if token is None:
            return
        if command == "创作者信息":
            info = await asyncio.to_thread(MakerInfo.get, token)
            await event.send(_mc("创作者信息获取失败" if info is None else format_maker_info(info) if info.is_creator else format_not_creator(info)))
        elif command == "我的自制谱":
            try:
                page = max(1, int(args.split()[0])) if args else 1
            except ValueError:
                await event.send(_mc("页码需要是数字哦，例如：我的自制谱 2"))
                return
            result = await asyncio.to_thread(PublishedMusic.get_page, token, page, PAGE_SIZE)
            if result is None:
                await event.send(_mc("自制谱列表获取失败，请稍后再试"))
            else:
                items, total = result
                await event.send(_mc(format_published(items, page, total, page * PAGE_SIZE < total) if items else "该页没有作品"))
        elif command == "生成兑换码":
            parts = args.split()
            try:
                music_id = int(parts[0])
                count = max(1, min(int(parts[1]) if len(parts) > 1 else 1, MAX_CODES))
            except (ValueError, IndexError):
                await event.send(_mc("格式：生成兑换码 (歌曲id) (数量，可选)"))
                return
            codes = await asyncio.to_thread(generate_codes, token, music_id, count)
            await event.send(_mc(format_codes(music_id, codes, count) if codes else "兑换码生成失败"))
        else:
            result = await asyncio.to_thread(generate_family, token)
            if result is None:
                await event.send(_mc("自制谱列表获取失败"))
            else:
                entries, skipped = result
                await event.send(_mc(format_family(entries, skipped) if entries or skipped else "你还没有发布过自制谱"))

    @filter.event_message_type(filter.EventMessageType.ALL)
    async def dispatch(self, event: AstrMessageEvent) -> None:
        # 按实例隔离：配了 platform_instance 就只响应那一个机器人。
        # 同实例上的其他插件各自也有实例过滤，不需要在这里抢占事件。
        if self.platform_instance and event.get_platform_id() != self.platform_instance:
            return
        command, args = self._parse(event.message_str)
        if not command:
            return
        command = "登录" if command == "qr登录" else command
        official_platform = event.get_platform_name() == "qq_official"
        if not official_platform:
            settings = current_settings()
            window = active_window()
            if window is not None and not (settings.admin_bypass and self._is_admin(event)):
                return
            if settings.delay_max > 0:
                delay = settings.delay_min if settings.delay_min == settings.delay_max else random.uniform(settings.delay_min, settings.delay_max)
                await asyncio.sleep(max(0, delay))
        aliases = {
            "菜单": "help", "帮助": "help",
            "个人信息": "info", "看看我的": "info", "我的信息": "info", "我的舞立方": "info", "mydc": "info", "mywlf": "info",
            "战力分析": "ratio", "我的战力": "ratio", "查看战力": "ratio", "myrt": "ratio",
            "战力分析b30": "b30", "myrtb30": "b30", "战力分析ap30": "ap30", "myrtap30": "ap30",
            "看看你的": "看看你的", "康康你的": "看看你的",
            "查找": "机台", "查找舞立方": "机台",
            "创作者信息": "创作者信息", "我的创作者信息": "创作者信息", "谱师信息": "创作者信息", "maker": "创作者信息", "makerinfo": "创作者信息",
            "我的自制谱": "我的自制谱", "我的作品": "我的自制谱", "自制谱列表": "我的自制谱", "mypublish": "我的自制谱",
            "生成兑换码": "生成兑换码", "批量生成兑换码": "生成兑换码", "gencode": "生成兑换码",
            "兑换码全家桶": "全家桶", "自制谱全家桶": "全家桶", "familycode": "全家桶",
            "分数列表": "分数列表", "歌曲成绩": "歌曲成绩", "单曲成绩": "歌曲成绩", "music": "歌曲成绩",
            "myri": "myri", "回复文本项": "myri",
            "服务器状态": "status", "#status": "status",
            "更新封面": "更新封面", "#updatecover": "更新封面",
            "舞立方登录": "登录", "qr登录": "登录",
            "退出登录": "#logout", "#logout": "#logout",
            "手机号登录": "手机号登录", "验证码登录": "手机号登录",
            "取消登录": "取消登录",
            "#token": "#token", "#token0": "#token0", "#refresh": "#refresh",
            "#save": "#save", "#load": "#load", "#setToken0": "#settoken0", "#settoken0": "#settoken0",
            "#clearLogin": "#clearlogin", "#clearlogin": "#clearlogin",
            "#update": "#update",
        }
        command = aliases.get(command, command)

        # 私聊专用命令统一在这里拦一次，避免每个分支各写一遍、漏掉其一。
        # 兑换码本身（15 位）也走这条规则：群里贴码就等于公开。
        is_code = len(command) == 15 and command.isalnum()
        if (is_code or _is_private_only(command)) and not event.is_private_chat():
            await event.send(_mc("该功能仅支持私聊使用，请私聊我"))
            return

        if command == "help":
            await event.send(_mc("舞小枫：登录、个人信息、看看你的、战力分析、战力分析b30、战力分析ap30、分数列表、歌曲成绩、查找舞立方、我的创作者信息、我的自制谱、生成兑换码、兑换码全家桶、更新封面"))
            return
        if command == "登录":
            if not event.get_sender_id():
                await event.send(_mc("无法识别发起登录的用户，请私聊重试"))
                return
            await self._login(event)
            return
        if command == "手机号登录":
            await self._phone_login(event, args)
            return
        if command == "取消登录":
            self._login_cancelled.add(event.unified_msg_origin)
            await event.send(_mc("已请求取消当前登录"))
            return
        if command in {"创作者信息", "我的自制谱", "生成兑换码", "全家桶"}:
            await self._creator(event, command, args)
            return
        if command == "机台":
            if not args:
                await event.send(_mc("格式：查找舞立方 (地区)"))
                return
            machines = await asyncio.to_thread(Machine.get_machine_list_by_region, args)
            await event.send(_mc("未找到机台" if not machines else "\n".join(f"{m.place_name} {'在线' if m.online else '离线'}\n{m.address}" for m in machines[:5])))
            return
        if command == "status" or command == "#status" or command == "服务器状态":
            if self._is_admin(event):
                await event.send(_mc((await asyncio.to_thread(collect_status)).format()))
            return
        if command in {"#update", "更新封面"}:
            await self._admin_update(event, args)
            return
        if command == "#settoken0":
            if not self._is_admin(event):
                return
            parts = [p for p in re.split(r"[\s,，]+", args.strip()) if p]
            if len(parts) < 2:
                await event.send(_mc("格式：#setToken0 AccessToken RefreshToken（两个值空格或换行分隔）"))
                return
            token = Token(0, parts[0].strip(), parts[1].strip(), int(time.time() * 1000))
            if await asyncio.to_thread(token.check_available):
                store.user_tokens_map["0"] = token
                store.save_tokens()
                await event.send(_mc("默认 Token 已设置"))
            else:
                await event.send(_mc("默认 Token 无效"))
            return
        if command == "#load":
            if not self._is_admin(event):
                return
            store.user_tokens_map = store.load_tokens(False)
            await event.send(_mc(f"读取成功，共 {len(store.user_tokens_map)} 条"))
            return
        if command == "#save":
            if not self._is_admin(event):
                return
            await event.send(_mc(f"保存成功，共 {store.save_tokens()} 条"))
            return
        if command == "#logout":
            removed = store.user_tokens_map.pop(str(event.get_sender_id()), None)
            store.save_tokens()
            await event.send(_mc("退出登录成功" if removed else "当前账号未登录"))
            return
        if command == "#token0":
            token = store.user_tokens_map.get("0")
            if token is None:
                await event.send(_mc("默认 Token 不存在"))
            else:
                await event.send(_mc(str(token)))
            return
        if command == "#clearlogin":
            store.log_status.discard(str(event.get_sender_id()))
            await event.send(_mc("已清空登录状态"))
            return
        if command == "#token":
            token = store.user_tokens_map.get(str(event.get_sender_id()))
            if token is None:
                await event.send(_mc("当前账号未登录"))
            else:
                await event.send(_mc(str(token)))
            return
        if command == "#refresh":
            token = await self._token(event)
            if token:
                result = await asyncio.to_thread(token.refresh)
                store.save_tokens()
                await event.send(_mc("Token 已刷新" if result else "刷新失败，请重新登录"))
            return
        if command in {"info", "ratio", "b30", "ap30", "分数列表", "歌曲成绩", "看看你的", "myri"} or (
            len(command) == 15 and command.isalnum()
        ):
            token = await self._token(event)
            if token is None:
                return
            if command == "info":
                await self._image(event, await asyncio.to_thread(UserInfoImage.generate, token, token.user_id), "UserInfoImage")
            elif command in {"ratio", "b30", "ap30"}:
                cls = {"ratio": UserRatioImage, "b30": UserRatioBest30Image, "ap30": UserRatioAP30Image}[command]
                await self._image(event, await asyncio.to_thread(cls.generate, token), cls.__name__)
            elif command == "分数列表":
                parts = args.split()
                try:
                    level, page = (int(parts[0]) if parts else 1), (int(parts[1]) if len(parts) > 1 else 1)
                except ValueError:
                    await event.send(_mc("格式：分数列表 (等级) (页码)"))
                    return
                await self._image(event, await asyncio.to_thread(LevelScoresImage.generate, token, level, page), "LevelScoresImage")
            elif command == "歌曲成绩":
                try:
                    song_id = int(args.split()[0])
                except (ValueError, IndexError):
                    await event.send(_mc("格式：歌曲成绩 (歌曲id)"))
                    return
                rows = await asyncio.to_thread(get_song_records, token.bearer_token, song_id)
                await event.send(_mc(format_song_score(song_id, rows) if rows else "没有找到游玩记录或查询失败"))
            elif command == "看看你的":
                try:
                    target = int(args.split()[0])
                except (ValueError, IndexError):
                    await event.send(_mc("格式：看看你的 (舞立方ID/已登录用户ID)"))
                    return
                target_token = store.user_tokens_map.get(str(target))
                await self._image(event, await asyncio.to_thread(UserInfoImage.generate, token, target_token.user_id if target_token else target), "UserInfoImage")
            elif command == "myri":
                await event.send(_mc(str(await asyncio.to_thread(ReplyItem.get, token))))
            else:
                code = command.upper()
                result = await asyncio.to_thread(gain_music_by_code, token, code)
                await event.send(_mc("兑换成功！" if result is not None and result.status_code == 200 else "兑换码无效或请求失败"))

    async def _login(self, event: AstrMessageEvent) -> None:
        sid = event.unified_msg_origin
        if sid in self._login_busy:
            await event.send(_mc("登录流程已在进行中，请继续按提示操作"))
            return
        self._login_busy.add(sid)
        self._login_cancelled.discard(sid)
        try:
            builder = TokenBuilder()
            qr_url = await asyncio.to_thread(builder.get_qrcode_url)
            if not qr_url:
                await event.send(_mc("二维码获取失败，请稍后再试"))
                return
            prompt = "请扫码登录；最长等待 5 分钟，发送“取消”可退出。"
            await event.send(MessageChain().url_image(qr_url).message("\n" + prompt))

            @session_waiter(timeout=300, record_history_chains=False)
            async def wait_qr(controller, response: AstrMessageEvent):
                text = (response.message_str or "").strip()
                # 只响应取消；其它消息不 stop（stop 会结束整个 waiter，等于静默放弃登录）。
                if text in {"取消", "取消登录"}:
                    self._login_cancelled.add(sid)
                    controller.stop()
                    await response.send(_mc("登录已取消"))

            waiter_task = asyncio.create_task(wait_qr(event))
            cancel_task = asyncio.create_task(self._wait_login_cancel(sid))
            poll_task = asyncio.create_task(asyncio.to_thread(builder.get_token))
            done, _ = await asyncio.wait(
                {waiter_task, cancel_task, poll_task},
                return_when=asyncio.FIRST_COMPLETED,
            )
            if cancel_task in done or sid in self._login_cancelled:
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
            return
        finally:
            for task in (locals().get("waiter_task"), locals().get("cancel_task"), locals().get("poll_task")):
                if task is not None and not task.done():
                    task.cancel()
            self._login_busy.discard(sid)
            self._login_cancelled.discard(sid)

    async def _wait_login_cancel(self, session_id: str) -> None:
        """轮询取消标记；0.2s 一次，避免空转占 CPU。"""
        while session_id not in self._login_cancelled:
            await asyncio.sleep(0.2)

    async def _phone_login(self, event: AstrMessageEvent, phone: str) -> None:
        phone = phone.strip()
        if not phone.isdigit() or len(phone) < 7:
            await event.send(_mc("格式：手机号登录 (手机号)"))
            return
        session_id = event.unified_msg_origin
        if session_id in self._login_busy:
            await event.send(_mc("该会话已有登录流程进行中"))
            return
        self._login_busy.add(session_id)
        try:
            builder = PhoneLoginBuilder(phone)
            graph = await asyncio.to_thread(builder.get_graph_code)
            if not graph:
                await event.send(_mc("图形验证码获取失败，请检查手机号"))
                return
            graph_path = deps.save_generated_image(graph, "LoginGraphCode", event.get_sender_id())
            await event.send(MessageChain().message("请识别图片验证码，发送“取消”退出：").file_image(str(graph_path)))

            graph_future = asyncio.get_running_loop().create_future()

            @session_waiter(timeout=180)
            async def wait_graph(controller, response: AstrMessageEvent):
                text = (response.message_str or "").strip()
                if not graph_future.done():
                    graph_future.set_result(text)
                controller.stop()

            waiter_task = asyncio.create_task(wait_graph(event))
            try:
                graph_code = await asyncio.wait_for(graph_future, timeout=180)
            except TimeoutError:
                graph_code = None
            finally:
                waiter_task.cancel()
            if graph_code in {None, "取消"}:
                await event.send(_mc("手机号登录已取消或超时"))
                return
            if not re.fullmatch(r"[0-9A-Za-z]{3,10}", graph_code):
                await event.send(_mc("图形验证码格式不对，请重新发送“手机号登录”"))
                return
            if not await asyncio.to_thread(builder.get_sms_code, graph_code):
                await event.send(_mc("图形验证码错误或短信发送失败，请重新发起手机号登录"))
                return
            await event.send(_mc("短信验证码已发送，请输入短信码；发送“取消”退出。"))

            sms_future = asyncio.get_running_loop().create_future()

            @session_waiter(timeout=180)
            async def wait_sms(controller, response: AstrMessageEvent):
                text = (response.message_str or "").strip()
                if not sms_future.done():
                    sms_future.set_result(text)
                controller.stop()

            sms_task = asyncio.create_task(wait_sms(event))
            try:
                sms_code = await asyncio.wait_for(sms_future, timeout=180)
            except TimeoutError:
                sms_code = None
            finally:
                sms_task.cancel()
            if sms_code in {None, "取消"}:
                await event.send(_mc("手机号登录已取消或超时"))
                return
            if not re.fullmatch(r"\d{4,8}", sms_code):
                await event.send(_mc("短信验证码格式不对，请重新发送“手机号登录”"))
                return
            token = await asyncio.to_thread(builder.login, sms_code)
            if token is None:
                await event.send(_mc("短信验证码无效或登录失败"))
                return
            store.user_tokens_map[str(event.get_sender_id())] = token
            store.save_tokens()
            await event.send(_mc(f"登录成功，舞立方 ID：{token.user_id}"))
        finally:
            self._login_busy.discard(session_id)

    async def _admin_update(self, event: AstrMessageEvent, args: str) -> None:
        if not self._is_admin(event):
            return
        lowered = args.lower()
        if lowered in {"official", "all"}:
            ok = await asyncio.to_thread(update_ids_from_api)
            await event.send(_mc(f"官谱 ID {'已更新，共 ' + str(len(OFFICIAL_IDS)) + ' 个' if ok else '更新失败'}"))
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
            result = await asyncio.to_thread(update_official_covers, lowered in {"force", "all", "强制", "全部"})
            await event.send(_mc(result.summary()))
        except CoverUpdateBusy:
            await event.send(_mc("官方曲目封面正在更新中，请稍后再试"))

    def _build_supplements(self) -> str:
        """用 wlfmaple 工具箱为「已知 ID 但本地缺图」的曲目补封面地址。

        只处理已经在本地索引/补充表里登记过的 id，避免一次请求几百个外部接口；
        想全量刷新仍走 #updateCover。
        """
        from nonebot_plugin_dancefengbot.music import cover as cover_module
        from nonebot_plugin_dancefengbot.music.supplement import lookup_cover

        known: set[int] = set()
        for data in (
            cover_module.read_local_cover_index(),
            cover_module.read_supplement_index(),
            cover_module._load_cover_index(True),
            cover_module._load_cover_index(False),
        ):
            known |= {int(mid) for mid in data}
        for cache in (cover_module.official_remote_cache_file, cover_module.custom_remote_cache_file):
            try:
                import json as _json

                for item in _json.loads(cache.read_text(encoding="utf-8-sig")):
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
        self._prefetch_stop.set()
        store.save_tokens()


__all__ = ["DanceFengBot"]
