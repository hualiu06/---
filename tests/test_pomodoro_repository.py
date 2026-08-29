import json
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


def test_json_repository_accepts_legacy_list_and_recovers_bad_records(tmp_path) -> None:
    path = tmp_path / "pomodoro_history.json"
    path.write_text(
        json.dumps(
            [
                {
                    "task_name": "保留",
                    "started_at": "2026-08-22T10:00:00+00:00",
                    "completed_at": "2026-08-22T10:25:00+00:00",
                    "planned_seconds": 1500,
                },
                {"broken": True},
            ]
        ),
        encoding="utf-8",
    )
    repository = JsonPomodoroRepository(path)

    assert len(repository.list_for_date(datetime(2026, 8, 22, tzinfo=UTC).date())) == 1

    path.write_text("not json", encoding="utf-8")
    assert repository.list_for_date(datetime(2026, 8, 22, tzinfo=UTC).date()) == []


def test_json_repository_writes_versioned_envelope(tmp_path) -> None:
    path = tmp_path / "pomodoro_history.json"
    repository = JsonPomodoroRepository(path)
    repository.add(
        PomodoroRecord(
            task_name="版本",
            started_at=datetime(2026, 8, 22, 10, 0, tzinfo=UTC),
            completed_at=datetime(2026, 8, 22, 10, 25, tzinfo=UTC),
            planned_seconds=1500,
        )
    )
    payload = json.loads(path.read_text(encoding="utf-8"))

    assert payload["version"] == 1
    assert len(payload["records"]) == 1
