"""Persistence boundary for the local reward ledger."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Protocol

from .model import RewardEntry, RewardKind


class RewardRepository(Protocol):
    def list_all(self) -> list[RewardEntry]: ...

    def add_many(self, entries: list[RewardEntry]) -> None: ...


class JsonRewardRepository:
    """Atomic JSON ledger; damaged records are skipped during recovery."""

    def __init__(self, path: Path | str) -> None:
        self._path = Path(path)

    @property
    def path(self) -> Path:
        return self._path

    def list_all(self) -> list[RewardEntry]:
        if not self._path.exists():
            return []
        try:
            payload = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            return []
        if isinstance(payload, dict):
            payload = payload.get("entries", [])
        if not isinstance(payload, list):
            return []
        entries: list[RewardEntry] = []
        for item in payload:
            try:
                entries.append(self._deserialize(item))
            except (KeyError, TypeError, ValueError):
                continue
        return entries

    def add_many(self, entries: list[RewardEntry]) -> None:
        if not entries:
            return
        existing = self.list_all()
        existing_ids = {entry.id for entry in existing}
        fresh = [entry for entry in entries if entry.id not in existing_ids]
        if not fresh:
            return
        combined = [*existing, *fresh]
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path = self._path.with_suffix(f"{self._path.suffix}.tmp")
        envelope = {
            "version": 1,
            "entries": [self._serialize(entry) for entry in combined],
        }
        temporary_path.write_text(
            json.dumps(envelope, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        temporary_path.replace(self._path)

    @staticmethod
    def _serialize(entry: RewardEntry) -> dict[str, object]:
        return {
            "id": entry.id,
            "kind": entry.kind.value,
            "source_id": entry.source_id,
            "title": entry.title,
            "points": entry.points,
            "affection": entry.affection,
            "occurred_at": entry.occurred_at.isoformat(),
        }

    @staticmethod
    def _deserialize(payload: Any) -> RewardEntry:
        if not isinstance(payload, dict):
            raise TypeError("reward entry must be an object")
        return RewardEntry(
            id=str(payload["id"]),
            kind=RewardKind(str(payload["kind"])),
            source_id=str(payload["source_id"]),
            title=str(payload["title"]),
            points=int(payload["points"]),
            affection=int(payload["affection"]),
            occurred_at=datetime.fromisoformat(str(payload["occurred_at"])),
        )


__all__ = ["JsonRewardRepository", "RewardRepository"]
