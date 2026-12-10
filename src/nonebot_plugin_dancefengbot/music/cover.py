"""封面工具，对应 Java 端 ``com.DanceCube.music.CoverUtil``。

下载封面时先判定歌曲类型（官谱 / 非官谱），再访问 ``dfb-miscellaneous``
仓库维护的封面索引（JSON 集），按歌曲 id 取出封面地址后下载到封面目录：

* 官谱：``DanceCubeCover/Official/CoverData.json``（字段 ``CoverURL``）
* 非官谱：``DanceCubeCover/Custom/CoverData.json``（字段 ``PicPath``）

索引中找不到对应 id 时，退回官方接口 ``MusicData/GetInfo`` 提供的封面地址。
"""

from __future__ import annotations

import io
import json
import os
import threading
from pathlib import Path
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor

from PIL import Image

from .util import get_music, is_official
from ..utils import logger
from ..config import CONFIG_PATH
from ..utils.http import http_get, get_bytes_from_url

official_img_path: Path = CONFIG_PATH / "Images/Cover/OfficialImage"
custom_img_path: Path = CONFIG_PATH / "Images/Cover/CustomImage"
cover_img_path: Path = CONFIG_PATH / "Images/Cover"

official_img_path.mkdir(parents=True, exist_ok=True)
custom_img_path.mkdir(parents=True, exist_ok=True)

# 本地封面索引（由「更新官方曲目封面」维护）；远端索引不可用时用它兜底。
local_cover_index_file: Path = cover_img_path / "CoverData"
official_remote_cache_file: Path = cover_img_path / "OfficialCoverData.json"
custom_remote_cache_file: Path = cover_img_path / "CustomCoverData.json"
# 本地补充表：远端索引里查不到的曲目（新曲、下架曲、非官谱）在这里补地址。
# 由 tools/build_cover_supplements.py 生成，格式与 CoverData 一致。
supplement_cover_file: Path = cover_img_path / "CoverSupplements.json"

# 官谱 / 非官谱封面索引（JSON 集）地址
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

# 索引中封面地址的字段名：官谱用 CoverURL，非官谱用 PicPath
_OFFICIAL_URL_KEY = "CoverURL"
_CUSTOM_URL_KEY = "PicPath"

# GitHub Contents API 兜底：raw.githubusercontent.com 在部分网络不可达，
# 但 api.github.com 通常可用（返回 base64 的 content）。两个索引都 < 1MB。
# 这条路子来自 web 端已验证的实现（DanceFengBot/web issue #1）。
_GITHUB_API_BASE = (
    "https://api.github.com/repos/DanceFengBot/dfb-miscellaneous/contents/"
)
_GITHUB_API_PATHS = {
    True: "DanceCubeCover/Official/CoverData.json",
    False: "DanceCubeCover/Custom/CoverData.json",
}


def _fetch_index_via_github_api(official: bool):
    """用 GitHub Contents API 取索引（base64 正文），失败返回 None。"""
    import base64

    url = _GITHUB_API_BASE + _GITHUB_API_PATHS[official] + "?ref=main"
    resp = http_get(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "DanceFengBot-AstrBot",
        },
        context="封面索引(GitHub API/%s)" % ("官谱" if official else "非官谱"),
    )
    if resp is None or resp.status_code != 200:
        return None
    try:
        data = resp.json()
        content = data.get("content") or ""
        if not content:
            return None
        cleaned = content.replace("\n", "").replace("\r", "")
        raw = base64.b64decode(cleaned)
        return json.loads(raw.decode("utf-8-sig"))
    except Exception as exc:
        logger.warning(f"[封面索引] GitHub API 解码失败：{exc}")
        return None


_cover_index_lock = threading.Lock()
_cover_index_cache: dict[bool, dict[int, str]] = {}


def read_local_cover_index() -> dict[int, str]:
    """读取本地维护的封面索引；失败返回空表。"""
    try:
        data = json.loads(local_cover_index_file.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return {}
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning(f"[封面索引] 本地索引读取失败，已忽略：{local_cover_index_file} | {exc}")
        return {}
    return _index_from_json(data, "CoverURL", "PicPath")


def _index_from_json(data, url_key: str, alt_url_key: str | None = None) -> dict[int, str]:
    if not isinstance(data, list):
        return {}
    index: dict[int, str] = {}
    for item in data:
        if not isinstance(item, dict):
            continue
        music_id_raw = item.get("MusicID")
        try:
            music_id = int(music_id_raw)
        except (TypeError, ValueError):
            continue
        cover_url = item.get(url_key) or (item.get(alt_url_key) if alt_url_key else None)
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
        local_cover_index_file.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except OSError as exc:
        logger.error(f"[封面索引] 本地索引写入失败：{local_cover_index_file} | {exc}")

    with _cover_index_lock:
        _cover_index_cache.setdefault(True, {}).update(merged)
    logger.info(f"[封面索引] 本地索引已更新，共 {len(merged)} 条：{local_cover_index_file}")
    return len(merged)


def _remote_cache_file(official: bool) -> Path:
    return official_remote_cache_file if official else custom_remote_cache_file


def _read_remote_cache(official: bool, url_key: str) -> dict[int, str]:
    path = _remote_cache_file(official)
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        return {}
    return _index_from_json(data, url_key)


def _write_remote_cache(official: bool, payload: list[dict]) -> None:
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


def _load_cover_index(official: bool, *, force: bool = False) -> dict[int, str]:
    """从 GitHub/镜像加载索引并缓存；网络失败时用持久化缓存兜底。

    注：网络请求放在锁外，避免首次加载把出图线程与预取线程一起卡住；
    持锁阶段只做缓存读写，重复加载的代价远小于阻塞风险。
    """
    with _cover_index_lock:
        if not force and official in _cover_index_cache:
            return _cover_index_cache[official]

    index = _fetch_index_remote(official)

    if not index:
        with _cover_index_lock:
            index = _read_remote_cache(official, _OFFICIAL_URL_KEY if official else _CUSTOM_URL_KEY)
        if index:
            logger.warning(f"[封面索引] 网络不可用，使用本地缓存 {len(index)} 条")

    if official:
        local = read_local_cover_index()
        for music_id, cover_url in local.items():
            index.setdefault(music_id, cover_url)

    with _cover_index_lock:
        if not force and official in _cover_index_cache and _cover_index_cache[official]:
            return _cover_index_cache[official]
        _cover_index_cache[official] = index
    return index


def _fetch_index_remote(official: bool) -> dict[int, str]:
    """依次尝试 raw、镜像与 GitHub API；返回空表表示全部失败。"""
    url_key = _OFFICIAL_URL_KEY if official else _CUSTOM_URL_KEY
    kind = "官谱" if official else "非官谱"
    for url in _COVER_INDEX_URLS[official]:
        resp = http_get(url, context=f"封面索引({kind})")
        if resp is None or resp.status_code != 200:
            continue
        try:
            payload = resp.json()
        except Exception as exc:
            logger.warning(f"[封面索引] {kind} 解析失败：{exc}")
            continue
        index = _index_from_json(payload, url_key)
        if index:
            _write_remote_cache(official, payload)
            logger.info(f"[封面索引] {kind} 已加载并缓存 {len(index)} 条")
            return index

    payload = _fetch_index_via_github_api(official)
    if payload:
        index = _index_from_json(payload, url_key)
        if index:
            _write_remote_cache(official, payload)
            logger.info(f"[封面索引] {kind} 经 GitHub API 兜底加载 {len(index)} 条")
            return index

    logger.error(f"[封面索引] {kind} 所有来源均失败：{_COVER_INDEX_URLS[official][0]}")
    return {}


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
    index = _index_from_json(data, "CoverURL", "CoverFull")
    if index:
        logger.debug(f"[封面索引] 补充表已加载 {len(index)} 条：{supplement_cover_file}")
    return index


def save_supplement_index(urls: dict[int, str]) -> int:
    """整体写入本地补充表，返回条数。"""
    payload = [
        {"MusicID": music_id, "CoverURL": cover_url}
        for music_id, cover_url in sorted(urls.items())
        if cover_url
    ]
    supplement_cover_file.parent.mkdir(parents=True, exist_ok=True)
    tmp = supplement_cover_file.with_suffix(supplement_cover_file.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, supplement_cover_file)
    logger.info(f"[封面索引] 补充表已写入 {len(payload)} 条：{supplement_cover_file}")
    return len(payload)


def _resolve_cover_url(id: int) -> str:
    """按优先级解析封面地址。

    顺序：远端索引（含官谱本地合并）→ 本地补充表 → 舞立方官方接口。
    补充表排在官方接口前，因为接口对部分新曲/下架曲会返回 403 或空地址。
    """
    official = is_official(id)
    kind = "官谱" if official else "非官谱"
    url = _load_cover_index(official).get(id, "")
    if url:
        return url

    supplement = read_supplement_index().get(id, "")
    if supplement:
        logger.debug(f"[歌曲封面] id={id}（{kind}）使用本地补充表地址")
        return supplement

    logger.warning(f"[歌曲封面] id={id}（{kind}）未在索引与补充表中找到，改用官方接口地址")
    return get_music(id).cover_url


def _get_img_path(id: int) -> Path:
    if id == 0:
        return cover_img_path / "default.jpg"
    base = official_img_path if is_official(id) else custom_img_path
    return base / f"{id}.jpg"


def is_cover_absent(id: int) -> bool:
    return not _get_img_path(id).exists()


def download_cover(id: int, url: str | None = None) -> None:
    """下载 id 对应封面到本地。"""
    cover_url = url or _resolve_cover_url(id)
    data = get_bytes_from_url(cover_url) if cover_url else None
    if not data:
        logger.error(f"[歌曲封面] id={id} 封面下载失败，URL 无效：{cover_url!r}")
        raise RuntimeError(f"{id} 的 id 封面 url 无效")
    img = Image.open(io.BytesIO(data))
    img.convert("RGB").save(_get_img_path(id), "JPEG")


def ensure_cover(id: int) -> bool:
    """发现封面不存在时自动下载，返回本地是否已有可用封面。"""
    if not is_cover_absent(id):
        return True
    try:
        download_cover(id)
        return True
    except Exception as exc:
        logger.warning(f"[歌曲封面] id={id} 自动下载失败：{exc}")
        return False


def ensure_covers(ids: Iterable[int], max_workers: int = 8) -> int:
    """批量补齐缺失封面，返回成功补齐数量。"""
    missing = list(dict.fromkeys(int(raw) for raw in ids if is_cover_absent(int(raw))))
    if not missing:
        return 0
    workers = max(1, min(max_workers, len(missing)))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        return sum(1 for ok in pool.map(ensure_cover, missing) if ok)


def get_cover_or_default(id: int) -> Image.Image | None:
    """读取封面；无封面时尝试素材包中的卡面作为默认图。"""
    if is_cover_absent(id):
        id = 0
    path = _get_img_path(id)
    try:
        return Image.open(path).convert("RGBA")
    except Exception as exc:
        logger.warning(f"[歌曲封面] 封面读取失败：{path} | {exc}")
        if id != 0:
            return get_cover_or_default(0)
        for fallback in (
            CONFIG_PATH / "Images/UserRatioImage/Card1.png",
            CONFIG_PATH / "Images/Material/Card1.png",
        ):
            try:
                return Image.open(fallback).convert("RGBA")
            except Exception:
                continue
        return None
