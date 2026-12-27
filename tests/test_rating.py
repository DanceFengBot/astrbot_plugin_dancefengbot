"""单曲战力公式与 B15/B30 排序规则。"""

from __future__ import annotations

from typing import Any


def _compute_rating(level: int, acc: float) -> int:
    from nonebot_plugin_dancefengbot.ratio.rating import compute_rating

    return compute_rating(level, acc)


def _make(id: int, level: int, acc: float, time: str) -> Any:
    from nonebot_plugin_dancefengbot.ratio.rank_music import RankMusicInfo

    return RankMusicInfo(
        id,
        f"song{id}",
        1,
        {
            "MusicLevOld": 0,
            "MusicRank": level,
            "MusicLev": 11,
            "PlayerPercent": acc * 100,  # 接口返回 ×100 的整数（10000 = 100%）
            "PlayerScore": 1000000,
            "ComboCount": 100,
            "PlayerMiss": 0,
            "RecordTime": time,
        },
    )


def test_rating_full_combo_level_10():
    # 100% 时基础值 = (定数 + 2) * 100
    assert _compute_rating(10, 100.0) == 1200


def test_rating_boundaries():
    # [98, 100) 区间线性：98% 落在 (定数+1)*100
    assert _compute_rating(10, 98.0) == 1100
    # 99% = 1100 + 1/2 * 100
    assert _compute_rating(10, 99.0) == 1150
    # [95, 98) 区间：95% 落在 level*100
    assert _compute_rating(10, 95.0) == 1000
    # 97% = 1000 + 2/3*100 -> int(1066.66) = 1066
    assert _compute_rating(10, 97.0) == 1066
    # [90, 95)：90% 落在 (level-1)*100
    assert _compute_rating(10, 90.0) == 900
    # 92.5% = 900 + 2.5/5*100 = 950
    assert _compute_rating(10, 92.5) == 950


def test_rating_low_acc_and_out_of_range():
    # 70% 以下为 0
    assert _compute_rating(10, 69.99) == 0
    assert _compute_rating(10, 0.0) == 0
    # 定数越界为 0
    assert _compute_rating(0, 100.0) == 0
    assert _compute_rating(20, 100.0) == 0


def test_rating_truncates_not_rounds():
    # 98.01%：1100 + 0.01/2*100 = 1100.5 -> int 截断 1100
    assert _compute_rating(10, 98.01) == 1100


def test_b30_tie_breaks_by_time_desc():
    from nonebot_plugin_dancefengbot.ratio.calculator import get_sub_rank_30_list

    # 三首同战力（同定数、同 ACC），时间不同
    a = _make(1, 10, 100.0, "2025-01-01 10:00:00")
    b = _make(2, 10, 100.0, "2025-06-01 10:00:00")
    c = _make(3, 10, 100.0, "2025-03-01 10:00:00")
    ranked = get_sub_rank_30_list([a, b, c])
    assert [m.id for m in ranked] == [2, 3, 1]


def test_b15_uses_same_tie_break():
    from nonebot_plugin_dancefengbot.ratio.calculator import get_sub_rank_15_list

    a = _make(1, 10, 100.0, "2025-01-01 10:00:00")
    b = _make(2, 10, 100.0, "2025-06-01 10:00:00")
    ranked = get_sub_rank_15_list([a, b])
    assert [m.id for m in ranked] == [2, 1]


def test_ratio_ordering_primary():
    from nonebot_plugin_dancefengbot.ratio.calculator import get_sub_rank_30_list

    # 战力优先于时间：高战力但时间更早的仍排前面
    high = _make(1, 12, 100.0, "2024-01-01 00:00:00")
    low = _make(2, 10, 100.0, "2025-01-01 00:00:00")
    ranked = get_sub_rank_30_list([low, high])
    assert [m.id for m in ranked] == [1, 2]


def test_ap30_still_accuracy_filtered():
    from nonebot_plugin_dancefengbot.ratio.calculator import get_sub_ap30_list

    a = _make(1, 10, 100.0, "2025-01-01 00:00:00")
    b = _make(2, 10, 99.0, "2025-01-01 00:00:00")
    ranked = get_sub_ap30_list([a, b])
    assert [m.id for m in ranked] == [1]
