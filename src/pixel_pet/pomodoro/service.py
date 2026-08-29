from collections.abc import Callable
from datetime import date, datetime
from enum import StrEnum

from pixel_pet.core.events import EventBus, PomodoroCompleted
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
        event_bus: EventBus | None = None,
    ) -> None:
        self.timer = PomodoroTimer()
        self._repository = repository
        self._clock = clock
        self._event_bus = event_bus
        self._last_completed_record: PomodoroRecord | None = None

    @property
    def event_bus(self) -> EventBus | None:
        return self._event_bus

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
        record = PomodoroRecord(
            task_name=self.timer.task_name,
            started_at=self.timer.started_at,
            completed_at=now,
            planned_seconds=self.timer.focus_seconds,
        )
        self._repository.add(record)
        self._last_completed_record = record
        if self._event_bus is not None:
            self._event_bus.publish(PomodoroCompleted(record))
        return PomodoroEvent.FOCUS_COMPLETED

    @property
    def last_completed_record(self) -> PomodoroRecord | None:
        """Return the most recent focus record emitted by :meth:`tick`."""

        return self._last_completed_record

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
