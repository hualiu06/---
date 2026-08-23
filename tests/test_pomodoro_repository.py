from datetime import UTC, datetime

from pixel_pet.pomodoro.repository import JsonPomodoroRepository, PomodoroRecord


def test_json_repository_round_trip(tmp_path) -> None:
    repository = JsonPomodoroRepository(tmp_path / "pomodoro_history.json")
    record = PomodoroRecord(
        task_name="整理需求",
        started_at=datetime(2026, 8, 22, 10, 0, tzinfo=UTC),
        completed_at=datetime(2026, 8, 22, 10, 25, tzinfo=UTC),
        planned_seconds=25 * 60,
    )

    repository.add(record)

    assert repository.list_for_date(record.started_at.date()) == [record]
