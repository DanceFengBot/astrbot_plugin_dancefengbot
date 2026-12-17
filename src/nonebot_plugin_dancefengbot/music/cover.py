"""封面工具，对应 Java 端 ``com.DanceCube.music.CoverUtil``。

下载封面时先判定歌曲类型（官谱 / 非官谱），再访问 ``dfb-miscellaneous``
仓库维护的封面索引（JSON 集），按歌曲 id 取出封面地址后下载到封面目录：

* 官谱：``DanceCubeCover/Official/CoverData.json``（字段 ``CoverURL``）
* 非官谱：``DanceCubeCover/Custom/CoverData.json``（字段 ``PicPath``）

索引中找不到对应 id 时，退回官方接口 ``MusicData/GetInfo`` 提供的封面地址。
所有网络请求均为异步，批量补齐封面时使用 ``asyncio`` 并发。
"""

from __future__ import annotations

import io
import os
import json
import asyncio
import threading
from pathlib import Path
from collections.abc import Iterable

from PIL import Image

from .util import get_music, is_official
from ..config import DATA_DIR
from ..utils.http import http_get, get_bytes_from_url
from ..core.logging import logger

official_img_path: Path = DATA_DIR / "Images/Cover/OfficialImage"
custom_img_path: Path = DATA_DIR / "Images/Cover/CustomImage"
cover_img_path: Path = DATA_DIR / "Images/Cover"

# 本地封面索引（由「更新官方曲目封面」维护）；远端索引不可用时用它兜底。
# 与数据目录下 Images/Cover/CoverData 保持一致的文件格式：
# [{"MusicID": 2, "CoverURL": "https://..."}, ...]
local_cover_index_file: Path = cover_img_path / "CoverData"
official_remote_cache_file: Path = cover_img_path / "OfficialCoverData.json"
custom_remote_cache_file: Path = cover_img_path / "CustomCoverData.json"
# 本地补充表：远端索引里查不到的曲目（新曲、下架曲、非官谱）在这里补地址。
# 由 tools/build_cover_supplements.py 生成，格式与 CoverData 一致。
supplement_cover_file: Path = cover_img_path / "CoverSupplements.json"

# 官谱 / 非官谱封面索引（JSON 集）地址。
# raw.githubusercontent.com 在部分网络下会被重置，因此按顺序回退到公共镜像。
_OFFICIAL_COVER_DATA_URL = (
    "https://raw.githubusercontent.com/DanceFengBot/dfb-miscellaneous/main/DanceCubeCover/Official/CoverData.json"
)
_CUSTOM_COVER_DATA_URL = (
    "https://raw.githubusercontent.com/DanceFengBot/dfb-miscellaneous/main/DanceCubeCover/Custom/CoverData.json"
)
_COVER_INDEX_URLS = {
    True: (
        _OFFICIAL_COVER_DATA_URL,
        "https://gh-proxy.com/" + _OFFICIAL_COVER_DATA_URL,
        "https://ghproxy.net/" + _OFFICIAL_COVER_DATA_URL,
    ),
    False: (
        _CUSTOM_COVER_DATA_URL,
        "https://gh-proxy.com/" + _CUSTOM_COVER_DATA_URL,
        "https://ghproxy.net/" + _CUSTOM_COVER_DATA_URL,
    ),
}

# GitHub Contents API 兜底：raw 与镜像都不可达时，api.github.com 往往还能通。
_GITHUB_API_BASE = "https://api.github.com/repos/DanceFengBot/dfb-miscellaneous/contents/"
_GITHUB_API_PATHS = {
    True: "DanceCubeCover/Official/CoverData.json",
    False: "DanceCubeCover/Custom/CoverData.json",
}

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

    加载顺序：raw -> gh-proxy -> ghproxy -> GitHub Contents API -> 本地持久化缓存。
    官谱会额外合并本地 ``CoverData``，断网时也能取到封面。
    """
    with _cover_index_lock:
        if not force and official in _cover_index_cache:
            return _cover_index_cache[official]

    index = await _fetch_index_remote(official)

    if not index:
        with _cover_index_lock:
            index = _read_remote_cache(official)
        if index:
            logger.warning(f"[封面索引] 网络不可用，使用本地缓存 {len(index)} 条")

    if official:
        local = read_local_cover_index()
        for music_id, cover_url in local.items():
            index.setdefault(music_id, cover_url)
        if local:
            logger.debug(f"[封面索引] 官谱索引已合并本地索引 {len(local)} 条")

    if not index:
        kind = "官谱" if official else "非官谱"
        logger.error(f"[封面索引] {kind} 加载失败且本地缓存为空：{_COVER_INDEX_URLS[official][0]}")

    with _cover_index_lock:
        _cover_index_cache[official] = index
    return index


async def _fetch_index_remote(official: bool) -> dict[int, str]:
    """依次尝试 raw / 镜像 / GitHub API，返回 ``{id: url}``；全失败返回空表。"""
    url_key = _OFFICIAL_URL_KEY if official else _CUSTOM_URL_KEY
    kind = "官谱" if official else "非官谱"

    for url in _COVER_INDEX_URLS[official]:
        resp = await http_get(url, context=f"封面索引({kind})")
        if resp is None or resp.status_code != 200:
            continue
        try:
            payload = resp.json()
        except Exception as exc:
            logger.warning(f"[封面索引] {kind} 解析失败：{exc}")
            continue
        index = _index_from_payload(payload, url_key)
        if index:
            _write_remote_cache(official, payload)
            logger.info(f"[封面索引] {kind} 已加载并缓存 {len(index)} 条")
            return index

    payload = await _fetch_index_via_github_api(official)
    if payload:
        index = _index_from_payload(payload, url_key)
        if index:
            _write_remote_cache(official, payload)
            logger.info(f"[封面索引] {kind} 经 GitHub API 兜底加载 {len(index)} 条")
            return index

    return {}


def _index_from_payload(payload, url_key: str) -> dict[int, str]:
    if not isinstance(payload, list):
        return {}
    index: dict[int, str] = {}
    for item in payload:
        if not isinstance(item, dict):
            continue
        music_id_raw = item.get("MusicID")
        cover_url = item.get(url_key)
        if music_id_raw is None or not cover_url:
            continue
        try:
            index[int(music_id_raw)] = str(cover_url)
        except (TypeError, ValueError):
            continue
    return index


async def _fetch_index_via_github_api(official: bool):
    """用 GitHub Contents API 取索引（base64 正文），失败返回 None。"""
    import base64

    url = _GITHUB_API_BASE + _GITHUB_API_PATHS[official] + "?ref=main"
    kind = "官谱" if official else "非官谱"
    resp = await http_get(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "DanceFengBot-AstrBot",
        },
        context=f"封面索引(GitHub API/{kind})",
    )
    if resp is None or resp.status_code != 200:
        return None
    try:
        data = resp.json()
        content = data.get("content") or ""
        if not content:
            return None
        cleaned = content.replace("\n", "").replace("\r", "")
        return json.loads(base64.b64decode(cleaned).decode("utf-8-sig"))
    except Exception as exc:
        logger.warning(f"[封面索引] GitHub API 解码失败：{exc}")
        return None


def _remote_cache_file(official: bool) -> Path:
    return official_remote_cache_file if official else custom_remote_cache_file


def _read_remote_cache(official: bool) -> dict[int, str]:
    path = _remote_cache_file(official)
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        return {}
    return _index_from_payload(data, _OFFICIAL_URL_KEY if official else _CUSTOM_URL_KEY)


def _write_remote_cache(official: bool, payload) -> None:
    """原子写入索引缓存：先写临时文件再替换，避免并发读到半截 JSON。"""
    path = _remote_cache_file(official)
    tmp = path.with_suffix(path.suffix + f".{threading.get_ident()}.tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, path)
    except OSError as exc:
        logger.warning(f"[封面索引] 缓存索引写入失败：{path} | {exc}")
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass


def read_supplement_index() -> dict[int, str]:
    """读取本地补充表（``CoverSupplements.json``），失败返回空表。

    补充表只放远端索引覆盖不到的曲目，键是 MusicID，值是可直接下载的封面地址。
    文件不存在是正常状态（还没跑过生成脚本）。
    """
    try:
        data = json.loads(supplement_cover_file.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return {}
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning(f"[封面索引] 补充表读取失败，已忽略：{supplement_cover_file} | {exc}")
        return {}
    index = _index_from_payload(data, "CoverURL") or _index_from_payload(data, "CoverFull")
    if index:
        logger.debug(f"[封面索引] 补充表已加载 {len(index)} 条：{supplement_cover_file}")
    return index


def save_supplement_index(urls: dict[int, str]) -> int:
    """整体写入本地补充表，返回条数。"""
    payload = [
        {"MusicID": music_id, "CoverURL": cover_url} for music_id, cover_url in sorted(urls.items()) if cover_url
    ]
    supplement_cover_file.parent.mkdir(parents=True, exist_ok=True)
    tmp = supplement_cover_file.with_suffix(supplement_cover_file.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, supplement_cover_file)
    logger.info(f"[封面索引] 补充表已写入 {len(payload)} 条：{supplement_cover_file}")
    return len(payload)


async def _resolve_cover_url(id: int) -> str:
    """按优先级解析封面地址。

    **官方优先，第三方兜底**（2026-12-17 更新）：

    1. **官方排行榜缓存** —— 免 token，实时，覆盖官谱在榜曲目（含新曲）
    2. **官方自制谱列表** —— 免 token，覆盖全部自制谱（含新曲与曲名）
    3. **GitHub 索引** —— 第三方，补充已下架旧曲
    4. **官方 GetInfo** —— 逐首查，当前 403，保留以便官方恢复后生效
    5. **wlfmaple 补充表** —— 第三兜底，仅官谱有部分覆盖

    前三级都是本地/内存读，几乎零开销；后两级才发网络请求。
    """
    from .goods import fetch_one as goods_fetch_one
    from .goods import get_cover as goods_cover
    from .official_ranking import get_cached_cover

    official = is_official(id)
    kind = "官谱" if official else "非官谱"

    # 1) 官方排行榜缓存（官谱，含新曲）
    ranking_cover = get_cached_cover(id)
    if ranking_cover:
        logger.debug(f"[歌曲封面] id={id}（{kind}）取自官方排行榜缓存")
        return ranking_cover

    # 2) 官方自制谱列表（含封面，也覆盖未上榜的官谱曲目之外的场景）
    goods_pic = goods_cover(id)
    if not goods_pic:
        # 批量缓存没命中（新上架 / 超出每日快照），走单曲接口按需拉一次。
        # 单次约 2.3 KB，比全量 18 MB 快得多；官谱会返回 null，记负缓存避免重试。
        single = await goods_fetch_one(id)
        if single:
            goods_pic = str(single.get("pic") or "")
    if goods_pic:
        logger.debug(f"[歌曲封面] id={id}（{kind}）取自官方自制谱接口")
        return goods_pic

    # 3) GitHub 索引（含已下架旧曲）
    # 注意：两个索引都查，不完全依赖 is_official() 的判断——
    # OfficialMusicIds.json 可能滞后或缺失（实测空列表时官谱会被query错目录），
    # 先按判定查主索引，没命中再查另一侧，成本只是一次字典查询。
    url = ""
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

    # 4) 官方逐首接口（当前 403，官方恢复后自动生效）
    # 只对官谱试：自制谱走上面的单曲接口就够了，非官谱再查一次纯属浪费请求。
    if official:
        music = await get_music(id)
        if music.cover_url:
            logger.debug(f"[歌曲封面] id={id}（{kind}）取自官方 GetInfo")
            return music.cover_url

    # 5) wlfmaple 兜底
    supplement = read_supplement_index().get(id, "")
    if supplement:
        logger.debug(f"[歌曲封面] id={id}（{kind}）使用 wlfmaple 补充表")
        return supplement

    logger.warning(f"[歌曲封面] id={id}（{kind}）五个来源均未找到封面")
    return ""


def _get_img_path(id: int) -> Path:
    if id == 0:
        return cover_img_path / "default.jpg"
    base = official_img_path if is_official(id) else custom_img_path
    return base / f"{id}.jpg"


def is_cover_absent(id: int) -> bool:
    return not _get_img_path(id).exists()


async def download_cover(id: int, url: str | None = None) -> None:
    """下载 id 对应的封面到封面目录。

    默认按官谱 / 非官谱查对应 JSON 集解析地址；传入 ``url`` 时直接使用该地址
    （供「更新官方曲目封面」批量下载时跳过索引查询）。
    """
    cover_url = url or await _resolve_cover_url(id)
    data = await get_bytes_from_url(cover_url) if cover_url else None
    if not data:
        logger.error(f"[歌曲封面] id={id} 封面下载失败，URL 无效：{cover_url!r}")
        raise RuntimeError(f"{id} 的 id 封面 url 无效")
    img = Image.open(io.BytesIO(data))
    target = _get_img_path(id)
    target.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(target, "JPEG")
    logger.debug(f"[歌曲封面] id={id} 封面已保存：{target}")


async def ensure_cover(id: int) -> bool:
    """发现封面不存在时自动下载，返回本地是否已有可用封面。"""
    if not is_cover_absent(id):
        return True
    logger.debug(f"[歌曲封面] id={id} 本地缺失，尝试自动下载")
    try:
        await download_cover(id)
        return True
    except Exception as exc:
        logger.error(f"[歌曲封面] id={id} 自动下载失败：{exc}")
        return False


async def ensure_covers(ids: Iterable[int], max_workers: int = 8) -> int:
    """批量补齐缺失的封面（并发下载），返回成功补齐的数量。

    用于绘制歌曲网格前预取封面：一次性把缺失的封面下好，避免在绘制循环里
    逐张串行等待网络。单个封面下载失败不影响其它封面。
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
            return await ensure_cover(music_id)

    results = await asyncio.gather(*(_one(music_id) for music_id in missing), return_exceptions=True)
    done = sum(1 for result in results if result is True)
    logger.debug(f"[歌曲封面] 封面补齐完成：{done}/{len(missing)}")
    return done


def get_cover_or_default(id: int) -> Image.Image | None:
    """读取本地封面，缺失时返回默认封面（不触发下载）。

    默认封面 ``default.jpg`` 在素材包里并不总是存在，因此再退一步用素材包
    自带的卡面图，避免整张战力图因为缺一张默认图而生成失败。
    """
    if is_cover_absent(id):
        logger.debug(f"[歌曲封面] id={id} 本地封面缺失，使用默认封面")
        id = 0
    path = _get_img_path(id)
    try:
        return Image.open(path).convert("RGBA")
    except Exception as exc:
        logger.warning(f"[歌曲封面] 封面读取失败：{path} | {exc}")
        if id != 0:
            return get_cover_or_default(0)
        for fallback in (
            DATA_DIR / "Images/UserRatioImage/Card1.png",
            DATA_DIR / "Images/Material/Card1.png",
        ):
            try:
                return Image.open(fallback).convert("RGBA")
            except Exception:
                continue
        return None
