from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta

from pixel_pet.pomodoro.model import PomodoroPhase, PomodoroStatus, PomodoroTimer
from pixel_pet.pomodoro.repository import PomodoroRecord
from pixel_pet.pomodoro.service import PomodoroEvent, PomodoroService


@dataclass
class MemoryRepository:
    records: list[PomodoroRecord] = field(default_factory=list)

    def add(self, record: PomodoroRecord) -> None:
        self.records.append(record)

    def list_for_date(self, day: date) -> list[PomodoroRecord]:
        return [record for record in self.records if record.started_at.date() == day]


@dataclass
class FakeClock:
    now: datetime

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **kwargs: int) -> None:
        self.now += timedelta(**kwargs)


def test_focus_timer_uses_deadline_and_completes() -> None:
    now = datetime(2026, 8, 22, 9, 0, tzinfo=UTC)
    timer = PomodoroTimer()

    timer.start_focus("写测试", 25, 5, now)

    assert timer.status == PomodoroStatus.RUNNING
    assert timer.remaining_seconds(now + timedelta(seconds=1)) == 24 * 60 + 59
    assert not timer.tick(now + timedelta(minutes=24, seconds=59))
    assert timer.tick(now + timedelta(minutes=25))
    assert timer.status == PomodoroStatus.COMPLETED


def test_pause_and_resume_keep_remaining_time() -> None:
    now = datetime(2026, 8, 22, 9, 0, tzinfo=UTC)
    timer = PomodoroTimer()
    timer.start_focus("", 25, 5, now)

    timer.pause(now + timedelta(minutes=5))
    assert timer.status == PomodoroStatus.PAUSED
    assert timer.remaining_seconds(now + timedelta(hours=1)) == 20 * 60

    timer.resume(now + timedelta(hours=1))
    assert timer.status == PomodoroStatus.RUNNING
    assert timer.remaining_seconds(now + timedelta(hours=1, minutes=10)) == 10 * 60


def test_remaining_ratio_tracks_the_same_deadline_as_countdown() -> None:
    now = datetime(2026, 8, 22, 9, 0, tzinfo=UTC)
    timer = PomodoroTimer()
    timer.start_focus("", 25, 5, now)

    assert timer.remaining_ratio(now) == 1.0
    assert timer.remaining_ratio(now + timedelta(minutes=5)) == 0.8
    assert timer.remaining_ratio(now + timedelta(minutes=25)) == 0.0


def test_service_records_only_completed_focus_sessions() -> None:
    clock = FakeClock(datetime(2026, 8, 22, 9, 0, tzinfo=UTC))
    repository = MemoryRepository()
    service = PomodoroService(repository, clock)

    service.start_focus("完成项目文档", 1, 1)
    clock.advance(minutes=1)

    assert service.tick() == PomodoroEvent.FOCUS_COMPLETED
    assert len(repository.records) == 1
    assert repository.records[0].task_name == "完成项目文档"

    service.start_break()
    clock.advance(minutes=1)
    assert service.tick() == PomodoroEvent.BREAK_COMPLETED
    assert len(repository.records) == 1


def test_reset_returns_timer_to_idle() -> None:
    now = datetime(2026, 8, 22, 9, 0, tzinfo=UTC)
    timer = PomodoroTimer()
    timer.start_focus("任务", 25, 5, now)

    timer.reset()

    assert timer.status == PomodoroStatus.IDLE
    assert timer.phase == PomodoroPhase.FOCUS
    assert timer.task_name == ""
