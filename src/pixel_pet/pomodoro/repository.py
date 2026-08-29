import json
from dataclasses import asdict, dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True)
class PomodoroRecord:
    task_name: str
    started_at: datetime
    completed_at: datetime
    planned_seconds: int


class PomodoroRepository(Protocol):
    def add(self, record: PomodoroRecord) -> None: ...

    def list_for_date(self, day: date) -> list[PomodoroRecord]: ...


class JsonPomodoroRepository:
    """Small local repository; callers can replace it without changing the service."""

    def __init__(self, path: Path | str) -> None:
        self._path = Path(path)

    @property
    def path(self) -> Path:
        return self._path

    def add(self, record: PomodoroRecord) -> None:
        records = self._read_all()
        records.append(record)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path = self._path.with_suffix(f"{self._path.suffix}.tmp")
        payload = {
            "version": 1,
            "records": [self._serialize(item) for item in records],
        }
        temporary_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        temporary_path.replace(self._path)

    def list_for_date(self, day: date) -> list[PomodoroRecord]:
        return [record for record in self._read_all() if record.started_at.date() == day]

    def _read_all(self) -> list[PomodoroRecord]:
        if not self._path.exists():
            return []
        try:
            payload = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            return []
        if isinstance(payload, dict):
            payload = payload.get("records", [])
        if not isinstance(payload, list):
            return []
        records: list[PomodoroRecord] = []
        for item in payload:
            if not isinstance(item, dict):
                continue
            try:
                records.append(self._deserialize(item))
            except (KeyError, TypeError, ValueError):
                continue
        return records

    @staticmethod
    def _serialize(record: PomodoroRecord) -> dict[str, object]:
        payload = asdict(record)
        payload["started_at"] = record.started_at.isoformat()
        payload["completed_at"] = record.completed_at.isoformat()
        return payload

    @staticmethod
    def _deserialize(payload: dict[str, object]) -> PomodoroRecord:
        return PomodoroRecord(
            task_name=str(payload["task_name"]),
            started_at=datetime.fromisoformat(str(payload["started_at"])),
            completed_at=datetime.fromisoformat(str(payload["completed_at"])),
            planned_seconds=int(str(payload["planned_seconds"])),
        )
