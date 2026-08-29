"""Domain models for points, affection and non-visual growth rewards."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum


class RewardKind(StrEnum):
    TODO = "todo"
    POMODORO = "pomodoro"
    DAILY_COMBO = "daily_combo"
    STREAK = "streak"
    WEEKLY = "weekly"


@dataclass(frozen=True, slots=True)
class RewardEntry:
    id: str
    kind: RewardKind
    source_id: str
    title: str
    points: int
    affection: int
    occurred_at: datetime

    def __post_init__(self) -> None:
        if not self.id.strip() or not self.source_id.strip():
            raise ValueError("reward identifiers must not be empty")
        if not self.title.strip():
            raise ValueError("reward title must not be empty")
        if self.points < 0 or self.affection < 0:
            raise ValueError("reward values must not be negative")
        if self.occurred_at.tzinfo is None:
            raise ValueError("reward timestamp must be timezone-aware")


@dataclass(frozen=True, slots=True)
class AffectionLevel:
    level: int
    name: str
    minimum: int
    next_minimum: int | None
    benefit: str

    def progress(self, affection: int) -> tuple[int, int]:
        if self.next_minimum is None:
            return max(0, affection - self.minimum), 0
        return max(0, affection - self.minimum), self.next_minimum - self.minimum


AFFECTION_LEVELS: tuple[AffectionLevel, ...] = (
    AffectionLevel(1, "初次见面", 0, 100, "我们刚刚开始，一起完成第一个小目标吧。"),
    AffectionLevel(2, "开始熟悉", 100, 250, "已经记住了你认真完成事情的样子。"),
    AffectionLevel(3, "默契渐长", 250, 450, "每一次完成，都让我们的默契更进一步。"),
    AffectionLevel(4, "形成信赖", 450, 700, "稳定的坚持，比偶尔冲刺更值得珍惜。"),
    AffectionLevel(5, "亲密伙伴", 700, 1000, "我们已经共同积累了许多小小的胜利。"),
    AffectionLevel(6, "学习伙伴", 1000, 1400, "需要专注时，我会一直在这里陪着你。"),
    AffectionLevel(7, "相互陪伴", 1400, 1800, "努力与休息都很重要，不必一直赶路。"),
    AffectionLevel(8, "值得依靠", 1800, 2300, "一路走到这里，你已经建立了自己的节奏。"),
    AffectionLevel(9, "心意相通", 2300, 3000, "距离最佳搭档只差一步。"),
    AffectionLevel(10, "最佳搭档", 3000, None, "已达成当前最高好感等级。"),
)


def affection_level(affection: int) -> AffectionLevel:
    normalized = max(0, int(affection))
    for level in reversed(AFFECTION_LEVELS):
        if normalized >= level.minimum:
            return level
    return AFFECTION_LEVELS[0]


@dataclass(frozen=True, slots=True)
class DailyProgress:
    day: date
    completed_todo: bool
    completed_pomodoro: bool
    combo_awarded: bool


@dataclass(frozen=True, slots=True)
class WeeklyProgress:
    week_start: date
    pomodoros: int
    todos: int
    active_days: int
    completed_goals: int
    reward_awarded: bool


@dataclass(frozen=True, slots=True)
class RewardSummary:
    points: int
    affection: int
    level: AffectionLevel
    current_streak: int
    daily: DailyProgress
    weekly: WeeklyProgress


@dataclass(frozen=True, slots=True)
class RewardOutcome:
    entries: tuple[RewardEntry, ...] = ()

    @property
    def points(self) -> int:
        return sum(entry.points for entry in self.entries)

    @property
    def affection(self) -> int:
        return sum(entry.affection for entry in self.entries)

    @property
    def awarded(self) -> bool:
        return bool(self.entries)

    def summary_text(self) -> str:
        if not self.entries:
            return "本次没有新增奖励"
        titles = "、".join(entry.title for entry in self.entries)
        return f"+{self.points} 积分 · +{self.affection} 好感度（{titles}）"


__all__ = [
    "AFFECTION_LEVELS",
    "AffectionLevel",
    "DailyProgress",
    "RewardEntry",
    "RewardKind",
    "RewardOutcome",
    "RewardSummary",
    "WeeklyProgress",
    "affection_level",
]
