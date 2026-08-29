"""Backend-side library records for local simulation."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime


@dataclass(frozen=True, slots=True)
class LibraryLoan:
    id: str
    title: str
    author: str
    borrowed_at: datetime
    due_date: date
    returned_at: datetime | None = None

    def __post_init__(self) -> None:
        if not self.id.strip() or not self.title.strip():
            raise ValueError("library loan id and title must not be empty")
        if self.borrowed_at.tzinfo is None:
            raise ValueError("borrowed_at must be timezone-aware")
        if self.returned_at is not None and self.returned_at.tzinfo is None:
            raise ValueError("returned_at must be timezone-aware")

    @property
    def active(self) -> bool:
        return self.returned_at is None


__all__ = ["LibraryLoan"]
