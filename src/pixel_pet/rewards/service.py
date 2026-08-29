"""Reward rules for completed todos, focus sessions and consistency."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from datetime import date, datetime, timedelta

from pixel_pet.core.events import EventBus, PomodoroCompleted, RewardGranted, TodoCompleted
from pixel_pet.pomodoro.repository import PomodoroRecord
from pixel_pet.todo.model import TodoItem

from .model import (
    DailyProgress,
    RewardEntry,
    RewardKind,
    RewardOutcome,
    RewardSummary,
    WeeklyProgress,
    affection_level,
)
from .repository import RewardRepository


def local_now() -> datetime:
    return datetime.now().astimezone()


_STREAK_REWARDS = {
    3: (5, 2),
    7: (15, 5),
    14: (30, 10),
    30: (60, 20),
}


class RewardService:
    """Own the deterministic, locally persisted reward settlement rules."""

    def __init__(
        self,
        repository: RewardRepository,
        clock: Callable[[], datetime] = local_now,
        event_bus: EventBus | None = None,
    ) -> None:
        self._repository = repository
        self._clock = clock
        self._event_bus = event_bus
        if event_bus is not None:
            event_bus.subscribe(TodoCompleted, self._on_todo_completed)
            event_bus.subscribe(PomodoroCompleted, self._on_pomodoro_completed)

    @property
    def repository(self) -> RewardRepository:
        return self._repository

    @property
    def event_bus(self) -> EventBus | None:
        return self._event_bus

    def close(self) -> None:
        """Detach event handlers when the application composition is closed."""

        if self._event_bus is not None:
            self._event_bus.unsubscribe(TodoCompleted, self._on_todo_completed)
            self._event_bus.unsubscribe(PomodoroCompleted, self._on_pomodoro_completed)

    def _on_todo_completed(self, event: TodoCompleted) -> None:
        self._publish(self.award_todo_completion(event.item))

    def _on_pomodoro_completed(self, event: PomodoroCompleted) -> None:
        self._publish(self.award_pomodoro_completion(event.record))

    def _publish(self, outcome: RewardOutcome) -> None:
        if outcome.awarded and self._event_bus is not None:
            self._event_bus.publish(RewardGranted(outcome))

    def award_todo_completion(self, item: TodoItem) -> RewardOutcome:
        if not item.completed:
            return RewardOutcome()
        occurred_at = item.completed_at or self._clock()
        entry = RewardEntry(
            id=f"todo:{item.id}",
            kind=RewardKind.TODO,
            source_id=item.id,
            title="完成待办",
            points=4,
            affection=2,
            occurred_at=occurred_at,
        )
        return self._settle_action(entry)

    def award_pomodoro_completion(self, record: PomodoroRecord) -> RewardOutcome:
        source_id = f"{record.started_at.isoformat()}|{record.completed_at.isoformat()}"
        minutes = max(1, record.planned_seconds // 60)
        points, affection = self._pomodoro_reward(minutes)
        entry = RewardEntry(
            id=f"pomodoro:{source_id}",
            kind=RewardKind.POMODORO,
            source_id=source_id,
            title=f"完成 {minutes} 分钟专注",
            points=points,
            affection=affection,
            occurred_at=record.completed_at,
        )
        return self._settle_action(entry)

    def summary(self, *, on: date | None = None) -> RewardSummary:
        today = on or self._clock().date()
        entries = self.entries()
        points = sum(entry.points for entry in entries)
        affection = sum(entry.affection for entry in entries)
        return RewardSummary(
            points=points,
            affection=affection,
            level=affection_level(affection),
            current_streak=self._current_streak(self._action_days(entries), today),
            daily=self._daily_progress(entries, today),
            weekly=self._weekly_progress(entries, self._week_start(today)),
        )

    def entries(self, *, limit: int | None = None) -> list[RewardEntry]:
        entries = sorted(
            self._repository.list_all(),
            key=lambda entry: (entry.occurred_at, entry.id),
            reverse=True,
        )
        return entries if limit is None else entries[: max(0, limit)]

    def _settle_action(self, action: RewardEntry) -> RewardOutcome:
        entries = self._repository.list_all()
        if any(entry.id == action.id for entry in entries):
            return RewardOutcome()
        fresh = [action]
        projected = [*entries, action]
        fresh.extend(self._daily_combo_entries(projected, action.occurred_at))
        projected = [*entries, *fresh]
        fresh.extend(self._streak_entries(projected, action.occurred_at))
        projected = [*entries, *fresh]
        weekly = self._weekly_reward_entries(projected, action.occurred_at)
        fresh.extend(weekly)
        self._repository.add_many(fresh)
        return RewardOutcome(tuple(fresh))

    @staticmethod
    def _pomodoro_reward(minutes: int) -> tuple[int, int]:
        if minutes < 15:
            return 1, 1
        if minutes < 25:
            return 3, 2
        if minutes < 45:
            return 5, 3
        if minutes < 60:
            return 7, 3
        extra_blocks = max(0, (minutes - 60) // 30)
        return min(15, 9 + extra_blocks * 2), min(8, 4 + extra_blocks)

    def _daily_combo_entries(
        self, entries: list[RewardEntry], occurred_at: datetime
    ) -> list[RewardEntry]:
        day = occurred_at.date()
        progress = self._daily_progress(entries, day)
        if not progress.completed_todo or not progress.completed_pomodoro:
            return []
        entry_id = f"daily_combo:{day.isoformat()}"
        if any(entry.id == entry_id for entry in entries):
            return []
        return [
            RewardEntry(
                id=entry_id,
                kind=RewardKind.DAILY_COMBO,
                source_id=day.isoformat(),
                title="今日双目标",
                points=10,
                affection=8,
                occurred_at=occurred_at,
            )
        ]

    def _streak_entries(
        self, entries: list[RewardEntry], occurred_at: datetime
    ) -> list[RewardEntry]:
        day = occurred_at.date()
        streak = self._streak_ending_on(self._action_days(entries), day)
        run_start = day - timedelta(days=max(0, streak - 1))
        fresh: list[RewardEntry] = []
        for milestone, (points, affection) in _STREAK_REWARDS.items():
            source_id = f"{milestone}:{run_start.isoformat()}"
            entry_id = f"streak:{source_id}"
            already_awarded = any(
                entry.kind == RewardKind.STREAK and entry.source_id == source_id
                for entry in entries
            )
            if streak >= milestone and not already_awarded:
                fresh.append(
                    RewardEntry(
                        id=entry_id,
                        kind=RewardKind.STREAK,
                        source_id=source_id,
                        title=f"连续活跃 {milestone} 天",
                        points=points,
                        affection=affection,
                        occurred_at=occurred_at,
                    )
                )
        return fresh

    def _weekly_reward_entries(
        self, entries: list[RewardEntry], occurred_at: datetime
    ) -> list[RewardEntry]:
        week_start = self._week_start(occurred_at.date())
        progress = self._weekly_progress(entries, week_start)
        entry_id = f"weekly:{week_start.isoformat()}"
        if progress.completed_goals < 2 or any(entry.id == entry_id for entry in entries):
            return []
        return [
            RewardEntry(
                id=entry_id,
                kind=RewardKind.WEEKLY,
                source_id=week_start.isoformat(),
                title="每周目标奖励",
                points=50,
                affection=10,
                occurred_at=occurred_at,
            )
        ]

    @staticmethod
    def _daily_progress(entries: Iterable[RewardEntry], day: date) -> DailyProgress:
        day_entries = [entry for entry in entries if entry.occurred_at.date() == day]
        return DailyProgress(
            day=day,
            completed_todo=any(entry.kind == RewardKind.TODO for entry in day_entries),
            completed_pomodoro=any(entry.kind == RewardKind.POMODORO for entry in day_entries),
            combo_awarded=any(entry.kind == RewardKind.DAILY_COMBO for entry in day_entries),
        )

    def _weekly_progress(
        self, entries: Iterable[RewardEntry], week_start: date
    ) -> WeeklyProgress:
        week_end = week_start + timedelta(days=7)
        week_entries = [
            entry
            for entry in entries
            if week_start <= entry.occurred_at.date() < week_end
        ]
        pomodoros = sum(entry.kind == RewardKind.POMODORO for entry in week_entries)
        todos = sum(entry.kind == RewardKind.TODO for entry in week_entries)
        active_days = len(self._action_days(week_entries))
        completed_goals = sum((pomodoros >= 5, todos >= 8, active_days >= 5))
        return WeeklyProgress(
            week_start=week_start,
            pomodoros=pomodoros,
            todos=todos,
            active_days=active_days,
            completed_goals=completed_goals,
            reward_awarded=any(entry.kind == RewardKind.WEEKLY for entry in week_entries),
        )

    @staticmethod
    def _action_days(entries: Iterable[RewardEntry]) -> set[date]:
        return {
            entry.occurred_at.date()
            for entry in entries
            if entry.kind in {RewardKind.TODO, RewardKind.POMODORO}
        }

    @classmethod
    def _current_streak(cls, days: set[date], today: date) -> int:
        if not days:
            return 0
        latest = max(days)
        if latest < today - timedelta(days=1):
            return 0
        return cls._streak_ending_on(days, latest)

    @staticmethod
    def _streak_ending_on(days: set[date], end: date) -> int:
        streak = 0
        cursor = end
        while cursor in days:
            streak += 1
            cursor -= timedelta(days=1)
        return streak

    @staticmethod
    def _week_start(day: date) -> date:
        return day - timedelta(days=day.weekday())


__all__ = ["RewardService", "local_now"]
