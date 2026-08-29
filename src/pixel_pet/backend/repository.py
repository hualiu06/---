"""Persistence for the local backend's simulated library records."""

from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path
from typing import Any, Protocol

from .model import LibraryLoan


class BackendRepository(Protocol):
    def list_loans(self) -> list[LibraryLoan]: ...

    def save_loan(self, loan: LibraryLoan) -> None: ...


class JsonBackendRepository:
    def __init__(self, path: Path | str) -> None:
        self._path = Path(path)

    @property
    def path(self) -> Path:
        return self._path

    def list_loans(self) -> list[LibraryLoan]:
        payload = self._read()
        raw = payload.get("loans", [])
        if not isinstance(raw, list):
            return []
        loans: list[LibraryLoan] = []
        for item in raw:
            try:
                loans.append(self._deserialize(item))
            except (KeyError, TypeError, ValueError):
                continue
        return loans

    def save_loan(self, loan: LibraryLoan) -> None:
        loans = [item for item in self.list_loans() if item.id != loan.id]
        loans.append(loan)
        self._write({"version": 1, "loans": [self._serialize(item) for item in loans]})

    def _read(self) -> dict[str, Any]:
        if not self._path.exists():
            return {"version": 1, "loans": []}
        try:
            payload = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            return {"version": 1, "loans": []}
        return payload if isinstance(payload, dict) else {"version": 1, "loans": []}

    def _write(self, payload: dict[str, Any]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self._path.with_suffix(f"{self._path.suffix}.tmp")
        temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(self._path)

    @staticmethod
    def _serialize(loan: LibraryLoan) -> dict[str, object]:
        return {
            "id": loan.id,
            "title": loan.title,
            "author": loan.author,
            "borrowed_at": loan.borrowed_at.isoformat(),
            "due_date": loan.due_date.isoformat(),
            "returned_at": loan.returned_at.isoformat() if loan.returned_at else None,
        }

    @staticmethod
    def _deserialize(payload: Any) -> LibraryLoan:
        if not isinstance(payload, dict):
            raise TypeError("library loan must be an object")
        returned = payload.get("returned_at")
        return LibraryLoan(
            id=str(payload["id"]),
            title=str(payload["title"]),
            author=str(payload.get("author", "")),
            borrowed_at=datetime.fromisoformat(str(payload["borrowed_at"])),
            due_date=date.fromisoformat(str(payload["due_date"])),
            returned_at=datetime.fromisoformat(str(returned)) if returned else None,
        )


__all__ = ["BackendRepository", "JsonBackendRepository"]
