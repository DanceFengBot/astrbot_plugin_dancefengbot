"""封面工具，对应 Java 端 ``com.DanceCube.music.CoverUtil``。

下载封面时先判定歌曲类型（官谱 / 非官谱），再访问 ``dfb-miscellaneous``
仓库维护的封面索引（JSON 集），按歌曲 id 取出封面地址后下载到封面目录：

* 官谱：``DanceCubeCover/Official/CoverData.json``（字段 ``CoverURL``）
* 非官谱：``DanceCubeCover/Custom/CoverData.json``（字段 ``PicPath``）

索引中找不到对应 id 时，退回官方接口 ``MusicData/GetInfo`` 提供的封面地址。
调用方可以传入 ``allow_github=False`` 跳过远端 GitHub 索引，只使用官方接口
和本地索引（战力分析图片采用这一模式）。
所有网络请求均为异步，批量补齐封面时使用 ``asyncio`` 并发。
"""

from __future__ import annotations

import io
import json
import asyncio
import threading
from pathlib import Path
from collections.abc import Iterable

from PIL import Image
from nonebot import logger

from .util import get_music, is_official
from ..config import DATA_DIR
from ..utils.http import http_get, get_bytes_from_url

official_img_path: Path = DATA_DIR / "Images/Cover/OfficialImage"
custom_img_path: Path = DATA_DIR / "Images/Cover/CustomImage"
cover_img_path: Path = DATA_DIR / "Images/Cover"

# 本地封面索引（由「更新官方曲目封面」维护）；远端索引不可用时用它兜底。
# 与数据目录下 Images/Cover/CoverData 保持一致的文件格式：
# [{"MusicID": 2, "CoverURL": "https://..."}, ...]
local_cover_index_file: Path = cover_img_path / "CoverData"

# 官谱 / 非官谱封面索引（JSON 集）地址
_OFFICIAL_COVER_DATA_URL = (
    "https://raw.githubusercontent.com/DanceFengBot/dfb-miscellaneous/main/DanceCubeCover/Official/CoverData.json"
)
_CUSTOM_COVER_DATA_URL = (
    "https://raw.githubusercontent.com/DanceFengBot/dfb-miscellaneous/main/DanceCubeCover/Custom/CoverData.json"
)

# 索引中封面地址的字段名：官谱用 CoverURL，非官谱用 PicPath
_OFFICIAL_URL_KEY = "CoverURL"
_CUSTOM_URL_KEY = "PicPath"

_cover_index_lock = threading.Lock()
_cover_index_cache: dict[bool, dict[int, str]] = {}


def read_local_cover_index() -> dict[int, str]:
    """读取本地封面索引（数据目录下 ``Images/Cover/CoverData``），失败返回空表。"""
    try:
        data = json.loads(local_cover_index_file.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return {}
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning(f"[封面索引] 本地索引读取失败，已忽略：{local_cover_index_file} | {exc}")
        return {}

    if not isinstance(data, list):
        logger.warning(f"[封面索引] 本地索引格式不正确，已忽略：{local_cover_index_file}")
        return {}

    index: dict[int, str] = {}
    for item in data:
        if not isinstance(item, dict):
            continue
        music_id_raw = item.get("MusicID")
        if not isinstance(music_id_raw, (int, str)):
            continue
        try:
            music_id = int(music_id_raw)
        except (TypeError, ValueError):
            continue
        cover_url = item.get("CoverURL") or item.get("PicPath")
        if cover_url:
            index[music_id] = str(cover_url)
    return index


def save_local_cover_index(urls: dict[int, str]) -> int:
    """把封面地址合并写入本地索引，返回合并后的总条数。"""
    merged = read_local_cover_index()
    for raw_id, cover_url in urls.items():
        if cover_url:
            merged[int(raw_id)] = str(cover_url)

    payload = [{"MusicID": music_id, "CoverURL": cover_url} for music_id, cover_url in sorted(merged.items())]
    try:
        local_cover_index_file.parent.mkdir(parents=True, exist_ok=True)
        local_cover_index_file.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    except OSError as exc:
        logger.error(f"[封面索引] 本地索引写入失败：{local_cover_index_file} | {exc}")

    with _cover_index_lock:
        cached = _cover_index_cache.get(True)
        if cached is None:
            _cover_index_cache[True] = dict(merged)
        else:
            cached.update(merged)
    logger.info(f"[封面索引] 本地索引已更新，共 {len(merged)} 条：{local_cover_index_file}")
    return len(merged)


async def _load_cover_index(official: bool, *, force: bool = False) -> dict[int, str]:
    """加载封面索引（按官谱 / 非官谱区分），结果在进程内缓存。

    官谱会额外合并本地索引（``CoverData``），远端索引不可用时也能取到封面。
    返回 ``{歌曲 id: 封面地址}``；加载失败时返回空表（调用方会退回接口地址）。
    """
    with _cover_index_lock:
        if not force and official in _cover_index_cache:
            return _cover_index_cache[official]

    url = _OFFICIAL_COVER_DATA_URL if official else _CUSTOM_COVER_DATA_URL
    url_key = _OFFICIAL_URL_KEY if official else _CUSTOM_URL_KEY
    kind = "官谱" if official else "非官谱"
    index: dict[int, str] = {}

    resp = await http_get(url, context=f"封面索引({kind})")
    if resp is not None:
        try:
            for item in resp.json():
                music_id = item.get("MusicID")
                cover_url = item.get(url_key)
                if music_id is not None and cover_url:
                    index[int(music_id)] = str(cover_url)
        except Exception as exc:
            logger.error(f"[封面索引] {kind} 解析失败：{exc}")

    if official:
        local = read_local_cover_index()
        for music_id, cover_url in local.items():
            index.setdefault(music_id, cover_url)
        if local:
            logger.debug(f"[封面索引] 官谱索引已合并本地索引 {len(local)} 条")

    if index:
        logger.debug(f"[封面索引] {kind} 已加载 {len(index)} 条封面地址")
    else:
        logger.error(f"[封面索引] {kind} 加载失败，索引为空：{url}")

    with _cover_index_lock:
        _cover_index_cache[official] = index
    return index


async def _resolve_cover_url(id: int, *, allow_github: bool = True) -> str:
    """按优先级解析封面地址。

    **官方优先，第三方兜底**：

    1. **官方排行榜缓存** —— 免 token，实时，覆盖在榜曲目（含新曲）
    2. **官方自制谱列表** —— 免 token，覆盖全部自制谱（含曲名）
    3. **GitHub 索引** —— 第三方，补充已下架旧曲；``allow_github=False`` 时
       跳过远端请求，只读本地封面索引 ``CoverData``
    4. **官方 GetInfo** —— 逐首查，当前 403，保留以便官方恢复后生效

    排行榜缓存与本地索引是本地读；自制谱快照未命中时可能需要单曲查询，
    GitHub 索引与官方 GetInfo 才会发起对应网络请求。
    """
    from .goods import fetch_one as goods_fetch_one
    from .goods import get_cover as goods_cover
    from .official_ranking import get_cached_cover

    official = is_official(id)
    kind = "官谱" if official else "非官谱"

    # 1) 官方排行榜缓存（含新曲）
    ranking_cover = get_cached_cover(id)
    if ranking_cover:
        logger.debug(f"[歌曲封面] id={id}（{kind}）取自官方排行榜缓存")
        return ranking_cover

    # 2) 官方自制谱列表；批量快照没命中时走单曲接口按需拉一次
    goods_pic = goods_cover(id)
    if not goods_pic:
        single = await goods_fetch_one(id)
        if single:
            goods_pic = str(single.get("pic") or "")
    if goods_pic:
        logger.debug(f"[歌曲封面] id={id}（{kind}）取自官方自制谱接口")
        return goods_pic

    url = ""
    if allow_github:
        # 3) GitHub 索引（含已下架旧曲）
        # 两个索引都查，不完全依赖 is_official() 的判断——官方 ID 白名单可能滞后，
        # 先按判定查主索引，没命中再查另一侧，成本只是一次字典查询。
        if official:
            url = (await _load_cover_index(True)).get(id, "")
            if not url:
                url = (await _load_cover_index(False)).get(id, "")
        else:
            url = (await _load_cover_index(False)).get(id, "")
            if not url:
                url = (await _load_cover_index(True)).get(id, "")
        if url:
            logger.debug(f"[歌曲封面] id={id}（{kind}）从 JSON 集取到封面：{url}")
            return url
    else:
        # 禁止访问 GitHub 时只用「更新官方曲目封面」保存的本地索引，不读远端索引缓存
        url = read_local_cover_index().get(id, "")
        if url:
            logger.debug(f"[歌曲封面] id={id}（{kind}）取自本地封面索引")
            return url

    # 4) 官方逐首接口（当前 403，官方恢复后自动生效）
    # 只对官谱试：自制谱走上面的单曲接口就够了，非官谱再查一次纯属浪费请求。
    if official:
        music = await get_music(id)
        if music.cover_url:
            logger.debug(f"[歌曲封面] id={id}（{kind}）取自官方 GetInfo")
            return music.cover_url

    logger.warning(f"[歌曲封面] id={id}（{kind}）未取到封面")
    return ""


def _get_img_path(id: int) -> Path:
    if id == 0:
        return cover_img_path / "default.jpg"
    base = official_img_path if is_official(id) else custom_img_path
    return base / f"{id}.jpg"


def is_cover_absent(id: int) -> bool:
    return not _get_img_path(id).exists()


async def download_cover(id: int, url: str | None = None, *, allow_github: bool = True) -> None:
    """下载 id 对应的封面到封面目录。

    默认按官谱 / 非官谱查对应 JSON 集解析地址；传入 ``url`` 时直接使用该地址
    （供「更新官方曲目封面」批量下载时跳过索引查询）。``allow_github=False``
    时解析地址不访问 GitHub 封面索引。
    """
    cover_url = url or await _resolve_cover_url(id, allow_github=allow_github)
    data = await get_bytes_from_url(cover_url) if cover_url else None
    if not data:
        logger.error(f"[歌曲封面] id={id} 封面下载失败，URL 无效：{cover_url!r}")
        raise RuntimeError(f"{id} 的 id 封面 url 无效")
    img = Image.open(io.BytesIO(data))
    target = _get_img_path(id)
    target.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(target, "JPEG")
    logger.debug(f"[歌曲封面] id={id} 封面已保存：{target}")


async def ensure_cover(id: int, *, allow_github: bool = True) -> bool:
    """发现封面不存在时自动下载，返回本地是否已有可用封面。

    ``allow_github=False`` 时禁用 GitHub 封面索引，其余封面来源不变。
    """
    if not is_cover_absent(id):
        return True
    logger.debug(f"[歌曲封面] id={id} 本地缺失，尝试自动下载")
    try:
        await download_cover(id, allow_github=allow_github)
        return True
    except Exception as exc:
        logger.error(f"[歌曲封面] id={id} 自动下载失败：{exc}")
        return False


async def ensure_covers(ids: Iterable[int], max_workers: int = 8, *, allow_github: bool = True) -> int:
    """批量补齐缺失的封面（并发下载），返回成功补齐的数量。

    用于绘制歌曲网格前预取封面：一次性把缺失的封面下好，避免在绘制循环里
    逐张串行等待网络。单个封面下载失败不影响其它封面。``allow_github=False``
    时所有封面都不访问 GitHub 索引。
    """
    missing: list[int] = []
    seen: set[int] = set()
    for raw in ids:
        music_id = int(raw)
        if music_id in seen:
            continue
        seen.add(music_id)
        if is_cover_absent(music_id):
            missing.append(music_id)
    if not missing:
        return 0
    logger.debug(f"[歌曲封面] 共 {len(missing)} 张封面缺失，开始并发下载：{missing}")
    semaphore = asyncio.Semaphore(max(1, max_workers))

    async def _one(music_id: int) -> bool:
        async with semaphore:
            return await ensure_cover(music_id, allow_github=allow_github)

    results = await asyncio.gather(*(_one(music_id) for music_id in missing), return_exceptions=True)
    done = sum(1 for result in results if result is True)
    logger.debug(f"[歌曲封面] 封面补齐完成：{done}/{len(missing)}")
    return done


def get_cover_or_default(id: int) -> Image.Image | None:
    """读取本地封面，缺失时返回默认封面（不触发下载）。"""
    if is_cover_absent(id):
        logger.debug(f"[歌曲封面] id={id} 本地封面缺失，使用默认封面")
        id = 0
    try:
        return Image.open(_get_img_path(id)).convert("RGBA")
    except Exception as exc:
        logger.error(f"[歌曲封面] 封面读取失败：{_get_img_path(id)} | {exc}")
        return None
