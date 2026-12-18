"""舞立方歌曲与封面相关。"""

from .util import OFFICIAL_IDS, get_music, is_official, update_ids_from_api, update_ids_from_file
from .cover import (
    ensure_cover,
    ensure_covers,
    download_cover,
    is_cover_absent,
    get_cover_or_default,
    read_local_cover_index,
    save_local_cover_index,
)
from .model import Music
from .cover_update import (
    CoverUpdateBusy,
    CoverUpdateResult,
    run_scheduled_update,
    update_official_covers,
    fetch_official_cover_index,
)

__all__ = [
    "OFFICIAL_IDS",
    "CoverUpdateBusy",
    "CoverUpdateResult",
    "Music",
    "download_cover",
    "ensure_cover",
    "ensure_covers",
    "fetch_official_cover_index",
    "get_cover_or_default",
    "get_music",
    "is_cover_absent",
    "is_official",
    "read_local_cover_index",
    "run_scheduled_update",
    "save_local_cover_index",
    "update_ids_from_api",
    "update_ids_from_file",
    "update_official_covers",
]
