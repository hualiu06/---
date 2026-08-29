"""Persistence ports and a small atomic JSON implementation for notes."""

from __future__ import annotations

import builtins
import json
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Protocol

from pixel_pet.notes.model import Note


class NoteRepository(Protocol):
    """Storage boundary consumed by :class:`~pixel_pet.notes.service.NotesService`."""

    def list_all(self) -> list[Note]: ...

    def get(self, note_id: str) -> Note | None: ...

    def add(self, note: Note) -> None: ...

    def update(self, note: Note) -> None: ...

    def delete(self, note_id: str) -> bool: ...


class JsonNoteRepository:
    """Persist notes as UTF-8 JSON with replace-on-write semantics.

    A plain list is used on disk for readability. The reader also accepts a
    versioned ``{"notes": [...]}`` envelope, which makes future migrations
    backward compatible.
    """

    def __init__(self, path: Path | str) -> None:
        self._path = Path(path)

    @property
    def path(self) -> Path:
        return self._path

    def list_all(self) -> builtins.list[Note]:
        return [note.copy() for note in self._read_all()]

    def get(self, note_id: str) -> Note | None:
        wanted = str(note_id)
        for note in self._read_all():
            if note.id == wanted:
                return note.copy()
        return None

    def add(self, note: Note) -> None:
        notes = self._read_all()
        for existing in notes:
            if existing.id == note.id:
                raise ValueError(f"note already exists: {note.id}")
        notes.append(note.copy())
        self._write_all(notes)

    def update(self, note: Note) -> None:
        notes = self._read_all()
        for index, existing in enumerate(notes):
            if existing.id == note.id:
                notes[index] = note.copy()
                self._write_all(notes)
                return
        raise KeyError(f"note not found: {note.id}")

    def save(self, note: Note) -> None:
        """Upsert helper retained for compact integrations."""

        notes = self._read_all()
        for index, existing in enumerate(notes):
            if existing.id == note.id:
                notes[index] = note.copy()
                self._write_all(notes)
                return
        notes.append(note.copy())
        self._write_all(notes)

    def delete(self, note_id: str) -> bool:
        wanted = str(note_id)
        notes = self._read_all()
        remaining = [note for note in notes if note.id != wanted]
        if len(remaining) == len(notes):
            return False
        self._write_all(remaining)
        return True

    def list(self) -> builtins.list[Note]:
        return self.list_all()

    def remove(self, note_id: str) -> bool:
        return self.delete(note_id)

    def _write_all(self, notes: builtins.list[Note]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": 1,
            "notes": [self._serialize(note) for note in notes],
        }
        temporary_path = self._path.with_suffix(f"{self._path.suffix}.tmp")
        temporary_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        temporary_path.replace(self._path)

    def _read_all(self) -> builtins.list[Note]:
        if not self._path.exists():
            return []
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            # A partially written/corrupt local file should not prevent the pet
            # from starting. The next save will replace it atomically.
            return []

        if isinstance(raw, dict):
            raw = raw.get("notes", [])
        if not isinstance(raw, list):
            return []

        notes: builtins.list[Note] = []
        for item in raw:
            if not isinstance(item, dict):
                continue
            try:
                notes.append(self._deserialize(item))
            except (KeyError, TypeError, ValueError):
                # Ignore one malformed record while preserving the rest.
                continue
        return notes

    @staticmethod
    def _serialize(note: Note) -> dict[str, object]:
        payload = asdict(note)
        payload["created_at"] = note.created_at.isoformat()
        payload["updated_at"] = note.updated_at.isoformat()
        return payload

    @staticmethod
    def _deserialize(payload: dict[str, object]) -> Note:
        note_id = str(payload["id"])
        title = str(payload.get("title", ""))
        content = str(payload["content"])
        created_at = datetime.fromisoformat(str(payload["created_at"]))
        updated_at = datetime.fromisoformat(str(payload.get("updated_at", payload["created_at"])))
        normalized_title, normalized_content = Note._validate(title, content)
        return Note(
            id=note_id,
            title=normalized_title,
            content=normalized_content,
            created_at=created_at,
            updated_at=updated_at,
            pinned=bool(payload.get("pinned", False)),
            color=Note.normalize_color(str(payload.get("color", "amber"))),
        )


# A plural spelling is convenient for callers and keeps the public API
# forgiving while retaining the singular class used in type annotations.
JsonNotesRepository = JsonNoteRepository


def default_notes_path(data_dir: Path | str | None = None) -> Path:
    """Return the conventional notes path without coupling to app settings."""

    if data_dir is None:
        from platformdirs import user_data_dir

        data_dir = user_data_dir("PixelPet", "PixelPet")
    return Path(data_dir) / "notes.json"


__all__ = ["JsonNoteRepository", "JsonNotesRepository", "NoteRepository", "default_notes_path"]
