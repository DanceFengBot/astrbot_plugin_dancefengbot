"""已游玩谱面成绩父类，对应 Java 端 ``com.DanceCube.ratio.RecordedMusicInfo``。"""

from __future__ import annotations

from .rating import compute_rating
from .acc_grade import AccGrade


class RecordedMusicInfo:
    def __init__(
        self,
        id: int,
        name: str,
        difficulty: int,
        level: int,
        level_type: int,
        accuracy: float,
        score: int,
        combo: int,
        miss: int,
        record_time: str = "",
    ) -> None:
        self.id = id
        self.name = name
        self.difficulty = difficulty
        self.level = level
        self.level_type = level_type
        self.accuracy = accuracy
        self.score = score
        self.combo = combo
        self.miss = miss
        self.record_time = record_time
        self.ratio = compute_rating(level, accuracy)

    @property
    def ratio_int(self) -> int:
        return round(self.ratio)

    @property
    def acc_grade(self) -> AccGrade:
        return AccGrade.get(self.accuracy)

    def is_official(self) -> bool:
        raise NotImplementedError
