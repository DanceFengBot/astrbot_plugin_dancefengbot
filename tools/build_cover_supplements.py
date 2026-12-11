"""生成封面本地补充表。

背景见 DanceFengBot/web issue #1：远端封面索引只覆盖一部分曲目，新曲、
下架曲和部分非官谱查不到地址；舞立方官方 `MusicData/GetInfo` 对其中一些
还会直接 403。大枫树工具箱（wlfmaple.cn）的官方封面接口能按 MusicID 返回
封面直链，因此用它补一张本地表：

    DcConfig/Images/Cover/CoverSupplements.json

插件解析封面时的优先级：远端索引 → 本地补充表 → 官方接口。

用法（在本机 AstrBot 数据目录上跑）：

    python tools/build_cover_supplements.py --missing
    python tools/build_cover_supplements.py --ids 13965,23681,202
    python tools/build_cover_supplements.py --library OfficialMusicIds.json

`--missing` 会扫描缓存与封面目录里出现过、但本地没有封面文件的 ID。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

# 允许脚本直接运行（不依赖已安装插件包）
_SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(_SRC))

# 业务层依赖 nonebot / localstore；在非 NoneBot 环境（如本机命令行）先装兼容桩。
# 桩只用于让 import 通过，这里指向系统临时目录，避免在仓库或工作目录里生成 DcConfig。
def _preinstall_shim() -> None:
    import tempfile

    root = Path(tempfile.gettempdir()) / "dcfb-shim-placeholder"
    try:
        from nonebot_plugin_dancefengbot._astrbot_shim import install_shim

        install_shim(root)
    except Exception:
        pass


_preinstall_shim()

from nonebot_plugin_dancefengbot.music.supplement import lookup_cover  # noqa: E402


def collect_missing_ids(config_path: Path, official_ids_file: Path | None) -> list[int]:
    """找出本地缺封面的 ID：官方曲库 + 已有索引里登记过的 id。"""
    candidates: set[int] = set()

    if official_ids_file and official_ids_file.is_file():
        try:
            for raw in json.loads(official_ids_file.read_text(encoding="utf-8")):
                candidates.add(int(raw))
        except (OSError, json.JSONDecodeError, TypeError, ValueError):
            print(f"[warn] 无法读取官谱 ID 列表：{official_ids_file}", file=sys.stderr)

    cover_root = config_path / "Images" / "Cover"
    for name in ("CoverData", "OfficialCoverData.json", "CustomCoverData.json", "CoverSupplements.json"):
        path = cover_root / name
        if not path.is_file():
            continue
        try:
            for item in json.loads(path.read_text(encoding="utf-8-sig")):
                candidates.add(int(item["MusicID"]))
        except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError):
            continue

    missing: list[int] = []
    for music_id in sorted(candidates):
        if music_id <= 0:
            continue
        for sub in ("OfficialImage", "CustomImage"):
            target = cover_root / sub / f"{music_id}.jpg"
            if target.is_file():
                break
        else:
            missing.append(music_id)
    return missing


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="生成封面本地补充表")
    parser.add_argument("--config", help="DcConfig 目录；默认从 DCF_CONFIG_PATH 读取")
    parser.add_argument("--ids", help="逗号分隔的 MusicID 列表")
    parser.add_argument("--missing", action="store_true", help="扫描本地缺失封面的 ID")
    parser.add_argument("--library", help="官谱 ID JSON 文件（配合 --missing 使用）")
    parser.add_argument("--sleep", type=float, default=0.4, help="每个请求之间的间隔秒数")
    args = parser.parse_args(argv)

    import os

    config_path = Path(
        args.config or os.environ.get("DCF_CONFIG_PATH") or "./DcConfig"
    ).resolve()
    if not config_path.is_dir():
        print(f"[error] DcConfig 不存在：{config_path}", file=sys.stderr)
        return 2

    if args.ids:
        ids = [int(x) for x in args.ids.replace("，", ",").split(",") if x.strip()]
    elif args.missing:
        library = Path(args.library).resolve() if args.library else config_path / "OfficialMusicIds.json"
        ids = collect_missing_ids(config_path, library)
    else:
        parser.error("需要 --ids 或 --missing")
        return 2

    if not ids:
        print("[info] 没有需要补的 ID")
        return 0

    cover_root = config_path / "Images" / "Cover"
    supplement_file = cover_root / "CoverSupplements.json"
    existing: dict[int, str] = {}
    if supplement_file.is_file():
        try:
            for item in json.loads(supplement_file.read_text(encoding="utf-8-sig")):
                existing[int(item["MusicID"])] = str(item["CoverURL"])
        except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError):
            existing = {}

    found = 0
    for index, music_id in enumerate(ids, 1):
        url = lookup_cover(music_id)
        if url:
            existing[music_id] = url
            found += 1
            print(f"[{index}/{len(ids)}] {music_id} -> {url}")
        else:
            print(f"[{index}/{len(ids)}] {music_id} -> 未找到", file=sys.stderr)
        if args.sleep:
            time.sleep(args.sleep)

    payload = [
        {"MusicID": music_id, "CoverURL": cover_url}
        for music_id, cover_url in sorted(existing.items())
        if cover_url
    ]
    supplement_file.parent.mkdir(parents=True, exist_ok=True)
    tmp = supplement_file.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, supplement_file)

    print(f"\n补充表已写入 {len(payload)} 条（本次新增/更新 {found} 条）：{supplement_file}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
