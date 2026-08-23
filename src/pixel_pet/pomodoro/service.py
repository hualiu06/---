from collections.abc import Callable
from datetime import date, datetime
from enum import StrEnum

from pixel_pet.pomodoro.model import PomodoroPhase, PomodoroStatus, PomodoroTimer
from pixel_pet.pomodoro.repository import PomodoroRecord, PomodoroRepository


class PomodoroEvent(StrEnum):
    NONE = "none"
    FOCUS_COMPLETED = "focus_completed"
    BREAK_COMPLETED = "break_completed"


def local_now() -> datetime:
    return datetime.now().astimezone()


class PomodoroService:
    """Application boundary used by Qt now and reusable by other front ends later."""

    def __init__(
        self,
        repository: PomodoroRepository,
        clock: Callable[[], datetime] = local_now,
    ) -> None:
        self.timer = PomodoroTimer()
        self._repository = repository
        self._clock = clock

    def start_focus(self, task_name: str, focus_minutes: int, break_minutes: int) -> None:
        self.timer.start_focus(task_name, focus_minutes, break_minutes, self._clock())

    def start_break(self) -> None:
        self.timer.start_break(self._clock())

    def toggle_pause(self) -> None:
        now = self._clock()
        if self.timer.status == PomodoroStatus.RUNNING:
            self.timer.pause(now)
        elif self.timer.status == PomodoroStatus.PAUSED:
            self.timer.resume(now)

    def tick(self) -> PomodoroEvent:
        now = self._clock()
        if not self.timer.tick(now):
            return PomodoroEvent.NONE
        if self.timer.phase == PomodoroPhase.BREAK:
            return PomodoroEvent.BREAK_COMPLETED
        if self.timer.started_at is None:
            raise RuntimeError("A completed focus timer must have a start time")
        self._repository.add(
            PomodoroRecord(
                task_name=self.timer.task_name,
                started_at=self.timer.started_at,
                completed_at=now,
                planned_seconds=self.timer.focus_seconds,
            )
        )
        return PomodoroEvent.FOCUS_COMPLETED

    def remaining_seconds(self) -> int:
        return self.timer.remaining_seconds(self._clock())

    def remaining_ratio(self) -> float:
        return self.timer.remaining_ratio(self._clock())

    def reset(self) -> None:
        self.timer.reset()

    def records_for(self, day: date) -> list[PomodoroRecord]:
        return self._repository.list_for_date(day)

    def today_records(self) -> list[PomodoroRecord]:
        return self.records_for(self._clock().date())
