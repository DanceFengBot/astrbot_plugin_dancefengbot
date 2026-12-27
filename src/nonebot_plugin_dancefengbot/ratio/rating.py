"""单曲战力公式。

按谱面定数（``level``）与准确率（``acc``，百分比 0~100）计算单曲战力，取整。
分段与官方口径一致：100% / [98, 100) / [95, 98) / [90, 95) 四段线性，
90% 以下按随定数递减的斜率线性，70% 以下记 0。
"""

from __future__ import annotations


def compute_rating(level: int, acc: float) -> int:
    """返回定数 ``level``、准确率 ``acc``（百分比，0~100）对应的单曲战力（取整）。"""
    acc100 = max(0, min(int(acc * 100), 10000))
    if level < 1 or level > 19:
        return 0

    base_ratings = [
        (level + 2) * 100.0,  # 100
        (level + 1) * 100.0,  # [98, 100)
        level * 100.0,  # [95, 98)
        (level - 1 + 0 * (19 - level) / 19.0) * 100.0,  # [90, 95)
        (level - 2 + 1 * (19 - level) / 19.0) * 100.0,  # [85, 90)
        (level - 3 + 2 * (19 - level) / 19.0) * 100.0,  # [80, 85)
        (level - 4 + 3 * (19 - level) / 19.0) * 100.0,  # [75, 80)
        (level - 5 + 4 * (19 - level) / 19.0) * 100.0,  # [70, 75)
    ]

    if acc100 == 10000:
        base_rating = base_ratings[0]
        offset_rating = 0.0
    elif 9800 <= acc100 < 10000:
        base_rating = base_ratings[1]
        offset_rating = (acc100 - 9800) / 200.0 * 100
    elif 9500 <= acc100 < 9800:
        base_rating = base_ratings[2]
        offset_rating = (acc100 - 9500) / 300.0 * 100
    elif 9000 <= acc100 < 9500:
        base_rating = base_ratings[3]
        offset_rating = (acc100 - 9000) / 500.0 * 100
    elif 8500 <= acc100 < 9000:
        base_rating = base_ratings[4]
        offset_rating = (acc100 - 8500) / 500.0 * (base_ratings[3] - base_rating)
    elif 8000 <= acc100 < 8500:
        base_rating = base_ratings[5]
        offset_rating = (acc100 - 8000) / 500.0 * (base_ratings[4] - base_rating)
    elif 7500 <= acc100 < 8000:
        base_rating = base_ratings[6]
        offset_rating = (acc100 - 7500) / 500.0 * (base_ratings[5] - base_rating)
    elif 7000 <= acc100 < 7500:
        base_rating = base_ratings[7]
        offset_rating = (acc100 - 7000) / 500.0 * (base_ratings[6] - base_rating)
    else:
        base_rating = 0.0
        offset_rating = 0.0

    return int(base_rating + offset_rating)


__all__ = ["compute_rating"]
