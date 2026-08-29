"""Persistence boundaries for todos."""

from __future__ import annotations

import builtins
import json
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Protocol

from pixel_pet.todo.model import TodoItem


class TodoRepository(Protocol):
    """Storage interface consumed by :class:`pixel_pet.todo.TodoService`."""

    def add(self, item: TodoItem) -> None: ...

    def update(self, item: TodoItem) -> None: ...

    def get(self, todo_id: str) -> TodoItem | None: ...

    def delete(self, todo_id: str) -> bool: ...

    def list_all(self) -> builtins.list[TodoItem]: ...


class JsonTodoRepository:
    """Small atomic JSON repository suitable for a desktop application's data dir.

    The file contains a JSON array and is written through a sibling temporary
    file before replacement.  The path is injectable, which keeps tests and
    alternate profiles isolated.
    """

    def __init__(self, path: Path | str) -> None:
        self._path = Path(path)

    @property
    def path(self) -> Path:
        return self._path

    def add(self, item: TodoItem) -> None:
        records = self._read_all()
        if any(existing.id == item.id for existing in records):
            raise ValueError(f"todo already exists: {item.id}")
        records.append(item)
        self._write_all(records)

    def update(self, item: TodoItem) -> None:
        records = self._read_all()
        for index, existing in enumerate(records):
            if existing.id == item.id:
                records[index] = item
                self._write_all(records)
                return
        raise KeyError(f"todo not found: {item.id}")

    def get(self, todo_id: str) -> TodoItem | None:
        normalized_id = str(todo_id).strip()
        return next((item for item in self._read_all() if item.id == normalized_id), None)

    def delete(self, todo_id: str) -> bool:
        normalized_id = str(todo_id).strip()
        records = self._read_all()
        remaining = [item for item in records if item.id != normalized_id]
        if len(remaining) == len(records):
            return False
        self._write_all(remaining)
        return True

    def list_all(self) -> builtins.list[TodoItem]:
        return self._read_all()

    # Friendly aliases for callers that prefer collection-oriented names.
    def list(self) -> builtins.list[TodoItem]:
        return self.list_all()

    def remove(self, todo_id: str) -> bool:
        return self.delete(todo_id)

    def _read_all(self) -> builtins.list[TodoItem]:
        if not self._path.exists():
            return []
        try:
            payload = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            # A damaged local file should not prevent the desktop pet from
            # starting. The next mutation writes a fresh, valid snapshot.
            return []
        if isinstance(payload, dict):
            # Accept a small versioned envelope for forward compatibility.
            payload = payload.get("todos", [])
        if not isinstance(payload, list):
            return []

        records: builtins.list[TodoItem] = []
        for item in payload:
            try:
                records.append(self._deserialize(item))
            except (KeyError, TypeError, ValueError):
                # Ignore one malformed record while preserving healthy items.
                continue
        return records

    def _write_all(self, records: builtins.list[TodoItem]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path = self._path.with_suffix(f"{self._path.suffix}.tmp")
        payload = {
            "version": 1,
            "todos": [self._serialize(item) for item in records],
        }
        temporary_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        temporary_path.replace(self._path)

    @staticmethod
    def _serialize(item: TodoItem) -> dict[str, object]:
        payload = asdict(item)
        payload["created_at"] = item.created_at.isoformat()
        payload["completed_at"] = item.completed_at.isoformat() if item.completed_at else None
        return payload

    @staticmethod
    def _deserialize(payload: object) -> TodoItem:
        if not isinstance(payload, dict):
            raise TypeError("each todo record must be an object")
        try:
            item_id = str(payload["id"])
            title = str(payload["title"])
            completed = bool(payload.get("completed", payload.get("is_completed", False)))
            created_at = datetime.fromisoformat(str(payload["created_at"]))
            completed_raw = payload.get("completed_at")
            completed_at = (
                datetime.fromisoformat(str(completed_raw))
                if completed_raw not in (None, "")
                else None
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("invalid todo record") from exc
        return TodoItem(
            id=item_id,
            title=title,
            completed=completed,
            created_at=created_at,
            completed_at=completed_at,
        )


def default_todo_path(data_dir: Path | str | None = None) -> Path:
    """Return the conventional JSON path, without coupling to app settings."""

    if data_dir is None:
        from platformdirs import user_data_dir

        data_dir = user_data_dir("PixelPet", "PixelPet")
    return Path(data_dir) / "todos.json"


__all__ = ["JsonTodoRepository", "TodoRepository", "default_todo_path"]
