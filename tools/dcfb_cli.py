#!/usr/bin/env python3
"""框架无关的命令行入口（证明业务内核可脱离 AstrBot / NoneBot 独立运行）。

用法：
    python tools/dcfb_cli.py --config ./DcConfig info --id 664422
    python tools/dcfb_cli.py --config ./DcConfig machine 上海
    python tools/dcfb_cli.py --config ./DcConfig song 202

这是「解耦」的实证：同一套业务代码，不经任何机器人框架也能跑。
"""

from __future__ import annotations

import sys
import asyncio
import argparse
from pathlib import Path

_HERE = Path(__file__).resolve()
sys.path.insert(0, str(_HERE.parents[1] / "src"))

from nonebot_plugin_dancefengbot.core.logging import configure_logger  # noqa: E402
from nonebot_plugin_dancefengbot.core.paths import configure_paths  # noqa: E402


def _setup(config_dir: Path, verbose: bool) -> None:
    import logging

    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(level=level, format="%(levelname)s %(name)s | %(message)s")
    configure_logger(logging.getLogger("DanceFengBot"))
    configure_paths(config_dir)


async def _cmd_info(args) -> int:
    from nonebot_plugin_dancefengbot import store
    from nonebot_plugin_dancefengbot.image import UserInfoImage

    store.user_tokens_map = store.load_tokens()
    token = store.user_tokens_map.get(str(args.user))
    if token is None:
        print(f"未找到用户 {args.user} 的 Token，已登录：{list(store.user_tokens_map)}")
        return 1
    png = await UserInfoImage.generate(token, args.id or token.user_id)
    if not png:
        print("图片生成失败")
        return 1
    out = Path(args.out or "user_info.png")
    out.write_bytes(png)
    print(f"已生成：{out}（{len(png)} 字节）")
    return 0


async def _cmd_machine(args) -> int:
    from nonebot_plugin_dancefengbot.api.machine import Machine

    items = await Machine.get_machine_list_by_region(args.region)
    if not items:
        print(f"在“{args.region}”没有找到机台")
        return 0
    for m in items[:10]:
        print(f"{m.place_name} {'在线' if m.online else '离线'} | {m.address}")
    return 0


async def _cmd_song(args) -> int:
    from nonebot_plugin_dancefengbot import store
    from nonebot_plugin_dancefengbot.ratio import get_song_records
    from nonebot_plugin_dancefengbot.info.song_score import format_song_score

    store.user_tokens_map = store.load_tokens()
    token = store.user_tokens_map.get(str(args.user))
    if token is None:
        print(f"未找到用户 {args.user} 的 Token")
        return 1
    rows = await get_song_records(token.bearer_token, args.song_id)
    if not rows:
        print("没有游玩记录")
        return 0
    print(format_song_score(args.song_id, rows))
    return 0


async def main() -> int:
    parser = argparse.ArgumentParser(description="DanceFengBot 框架无关 CLI")
    parser.add_argument("--config", default="./DcConfig", help="DcConfig 目录")
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_info = sub.add_parser("info", help="生成个人信息图")
    p_info.add_argument("--user", required=True, help="已登录的账号 id")
    p_info.add_argument("--id", type=int, help="舞立方 ID，默认用登录账号自身")
    p_info.add_argument("--out", help="输出图片路径")
    p_info.set_defaults(func=_cmd_info)

    p_mac = sub.add_parser("machine", help="查找机台")
    p_mac.add_argument("region")
    p_mac.set_defaults(func=_cmd_machine)

    p_song = sub.add_parser("song", help="查询单曲成绩")
    p_song.add_argument("song_id", type=int)
    p_song.add_argument("--user", required=True)
    p_song.set_defaults(func=_cmd_song)

    args = parser.parse_args()
    _setup(Path(args.config).resolve(), args.verbose)
    return await args.func(args)


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
