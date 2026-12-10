"""wlfmaple 工具箱封面查询。

DanceFengBot/web issue #1 记录的问题：远端封面索引只覆盖部分曲目，新曲、
下架曲与部分非官谱查不到地址，舞立方官方 `MusicData/GetInfo` 有时直接 403。
大枫树工具箱（wlfmaple.cn）的 `/api/tools/official-cover` 能按 MusicID
返回封面原图直链（`CoverFull`），因此用它给本地补充表提供数据。

这个模块只负责「查地址」，不落盘；落盘由 ``cover.save_supplement_index``
和 ``tools/build_cover_supplements.py`` 负责。
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request

API_URL = "https://wlfmaple.cn/api/tools/official-cover"
USER_AGENT = "DanceFengBot-AstrBot/1.0 (+https://github.com/DanceFengBot)"
TIMEOUT = 20
RETRIES = 2


def _get_json(url: str) -> dict | None:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(RETRIES + 1):
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
                if response.status != 200:
                    return None
                return json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError):
            if attempt >= RETRIES:
                return None
            time.sleep(1.5 * (attempt + 1))
    return None


def lookup_cover(music_id: int) -> str:
    """按 MusicID 查封面原图直链，查不到返回空串。"""
    url = f"{API_URL}?key={urllib.parse.quote(str(music_id))}"
    data = _get_json(url)
    if not data:
        return ""
    for song in data.get("songs") or []:
        try:
            if int(song.get("MusicID")) != int(music_id):
                continue
        except (TypeError, ValueError):
            continue
        full = str(song.get("CoverFull") or "").strip()
        if full:
            return full
        cover = str(song.get("Cover") or "").strip()
        if cover.endswith("/200"):
            cover = cover[: -len("/200")]
        return cover
    return ""
