import math
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum


class PomodoroPhase(StrEnum):
    FOCUS = "focus"
    BREAK = "break"


class PomodoroStatus(StrEnum):
    IDLE = "idle"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"


@dataclass
class PomodoroTimer:
    """UI-independent timer state based on wall-clock deadlines.

    A deadline is used instead of subtracting one second per UI tick, so the
    timer remains accurate if the event loop is briefly busy or the computer
    wakes after sleeping.
    """

    task_name: str = ""
    phase: PomodoroPhase = PomodoroPhase.FOCUS
    status: PomodoroStatus = PomodoroStatus.IDLE
    focus_seconds: int = 25 * 60
    break_seconds: int = 5 * 60
    started_at: datetime | None = None
    deadline: datetime | None = None
    paused_remaining_seconds: int = 0

    @property
    def is_active(self) -> bool:
        return self.status in (PomodoroStatus.RUNNING, PomodoroStatus.PAUSED)

    @property
    def planned_seconds(self) -> int:
        return self.focus_seconds if self.phase == PomodoroPhase.FOCUS else self.break_seconds

    def start_focus(
        self,
        task_name: str,
        focus_minutes: int,
        break_minutes: int,
        now: datetime,
    ) -> None:
        self._validate_minutes(focus_minutes, "focus_minutes")
        self._validate_minutes(break_minutes, "break_minutes")
        self.task_name = task_name.strip()
        self.focus_seconds = focus_minutes * 60
        self.break_seconds = break_minutes * 60
        self._start_phase(PomodoroPhase.FOCUS, now)

    def start_break(self, now: datetime) -> None:
        self._start_phase(PomodoroPhase.BREAK, now)

    def pause(self, now: datetime) -> None:
        if self.status != PomodoroStatus.RUNNING:
            return
        self.paused_remaining_seconds = self.remaining_seconds(now)
        self.deadline = None
        self.status = PomodoroStatus.PAUSED

    def resume(self, now: datetime) -> None:
        if self.status != PomodoroStatus.PAUSED:
            return
        self.deadline = now + timedelta(seconds=self.paused_remaining_seconds)
        self.status = PomodoroStatus.RUNNING

    def tick(self, now: datetime) -> bool:
        """Advance the timer and report whether the active phase just completed."""
        if self.status != PomodoroStatus.RUNNING or self.deadline is None:
            return False
        if now < self.deadline:
            return False
        self.status = PomodoroStatus.COMPLETED
        self.deadline = None
        self.paused_remaining_seconds = 0
        return True

    def remaining_seconds(self, now: datetime) -> int:
        if self.status == PomodoroStatus.RUNNING and self.deadline is not None:
            return max(0, math.ceil((self.deadline - now).total_seconds()))
        if self.status == PomodoroStatus.PAUSED:
            return self.paused_remaining_seconds
        if self.status == PomodoroStatus.IDLE:
            return self.focus_seconds
        return 0

    def remaining_ratio(self, now: datetime) -> float:
        """Return the fraction of the current phase that is still remaining.

        The ratio uses the unrounded wall-clock remainder, while the visible
        countdown remains whole seconds. Keeping this calculation in the
        domain model makes the progress bar follow exactly the same deadline
        as the timer instead of letting the UI derive a second timeline.
        """
        planned_seconds = max(1, self.planned_seconds)
        if self.status == PomodoroStatus.RUNNING and self.deadline is not None:
            remaining = max(0.0, (self.deadline - now).total_seconds())
        elif self.status == PomodoroStatus.PAUSED:
            remaining = float(self.paused_remaining_seconds)
        elif self.status == PomodoroStatus.IDLE:
            remaining = float(planned_seconds)
        else:
            remaining = 0.0
        return min(1.0, max(0.0, remaining / planned_seconds))

    def reset(self) -> None:
        self.task_name = ""
        self.phase = PomodoroPhase.FOCUS
        self.status = PomodoroStatus.IDLE
        self.started_at = None
        self.deadline = None
        self.paused_remaining_seconds = 0

    def _start_phase(self, phase: PomodoroPhase, now: datetime) -> None:
        self.phase = phase
        self.status = PomodoroStatus.RUNNING
        self.started_at = now
        self.paused_remaining_seconds = self.planned_seconds
        self.deadline = now + timedelta(seconds=self.planned_seconds)

    @staticmethod
    def _validate_minutes(value: int, name: str) -> None:
        if value <= 0:
            raise ValueError(f"{name} must be positive")
