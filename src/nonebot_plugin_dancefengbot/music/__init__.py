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
from .goods import (
    GOODS_CACHE_FILE,
    get_goods,
    fetch_goods,
)
from .goods import (
    search as search_goods,
)
from .goods import (
    get_name as get_goods_name,
)
from .goods import (
    fetch_one as fetch_goods_one,
)
from .goods import (
    get_cover as get_goods_cover,
)
from .model import Music
from .cover_update import (
    CoverUpdateBusy,
    CoverUpdateResult,
    run_scheduled_update,
    update_official_covers,
    fetch_official_cover_index,
)
from .official_ranking import (
    RANKING_CACHE_FILE,
    fetch_ranking,
    is_cache_stale,
    get_cached_cover,
    cache_age_seconds,
)

__all__ = [
    "GOODS_CACHE_FILE",
    "OFFICIAL_IDS",
    "RANKING_CACHE_FILE",
    "CoverUpdateBusy",
    "CoverUpdateResult",
    "Music",
    "cache_age_seconds",
    "download_cover",
    "ensure_cover",
    "ensure_covers",
    "fetch_goods",
    "fetch_goods_one",
    "fetch_official_cover_index",
    "fetch_ranking",
    "get_cached_cover",
    "get_cover_or_default",
    "get_goods",
    "get_goods_cover",
    "get_goods_name",
    "get_music",
    "is_cache_stale",
    "is_cover_absent",
    "is_official",
    "read_local_cover_index",
    "run_scheduled_update",
    "save_local_cover_index",
    "search_goods",
    "update_ids_from_api",
    "update_ids_from_file",
    "update_official_covers",
]
