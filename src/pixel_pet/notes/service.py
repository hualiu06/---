"""Application service for desktop notes."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from pixel_pet.notes.model import Note, local_now, new_note_id
from pixel_pet.notes.repository import NoteRepository


class NoteNotFoundError(LookupError):
    """Raised when an operation references a note that no longer exists."""


class NotesService:
    """CRUD boundary that keeps persistence and UI concerns separate."""

    def __init__(
        self,
        repository: NoteRepository,
        clock: Callable[[], datetime] = local_now,
        id_factory: Callable[[], str] = new_note_id,
    ) -> None:
        self._repository = repository
        self._clock = clock
        self._id_factory = id_factory

    @property
    def repository(self) -> NoteRepository:
        return self._repository

    def list_notes(self) -> list[Note]:
        """Return pinned notes first, then newest edits first."""

        notes = self._repository.list_all()
        return sorted(notes, key=lambda note: (not note.pinned, -note.updated_at.timestamp()))

    # ``all`` is intentionally a small compatibility alias for menu adapters.
    all = list_notes
    list_all = list_notes

    def get(self, note_id: str) -> Note | None:
        return self._repository.get(note_id)

    def create(
        self,
        content: str,
        *,
        title: str = "",
        pinned: bool = False,
        color: str = "amber",
    ) -> Note:
        note = Note.create(
            content,
            title=title,
            pinned=pinned,
            color=color,
            now=self._clock(),
            note_id=self._id_factory(),
        )
        self._repository.add(note)
        return note.copy()

    create_note = create

    def update(
        self,
        note_id: str,
        *,
        title: str | None = None,
        content: str | None = None,
        pinned: bool | None = None,
        color: str | None = None,
    ) -> Note:
        note = self._require(note_id)
        note.update(
            title=title,
            content=content,
            pinned=pinned,
            color=color,
            now=self._clock(),
        )
        self._repository.update(note)
        return note.copy()

    update_note = update

    def delete(self, note_id: str) -> bool:
        return self._repository.delete(note_id)

    delete_note = delete

    def set_pinned(self, note_id: str, pinned: bool = True) -> Note:
        return self.update(note_id, pinned=pinned)

    def toggle_pin(self, note_id: str) -> Note:
        note = self._require(note_id)
        return self.set_pinned(note_id, not note.pinned)

    pin = set_pinned

    def _require(self, note_id: str) -> Note:
        note = self._repository.get(note_id)
        if note is None:
            raise NoteNotFoundError(f"Unknown note: {note_id}")
        return note
