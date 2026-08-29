import json
from datetime import UTC, datetime

import pytest

from pixel_pet.notes.model import Note
from pixel_pet.notes.repository import JsonNoteRepository
from pixel_pet.notes.service import NoteNotFoundError, NotesService


def test_note_json_repository_round_trip_and_upsert(tmp_path) -> None:
    path = tmp_path / "notes.json"
    repository = JsonNoteRepository(path)
    timestamp = datetime(2026, 8, 23, 9, 0, tzinfo=UTC)
    note = Note.create("准备演示", title="黑客松", now=timestamp)

    repository.save(note)
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["version"] == 1
    assert len(payload["notes"]) == 1
    loaded = repository.get(note.id)
    assert loaded == note

    loaded_note = loaded
    assert loaded_note is not None
    loaded_note.update(content="准备最终演示", now=timestamp)
    repository.save(loaded_note)
    assert repository.list_all() == [loaded_note]


def test_notes_service_sorts_pinned_first_and_supports_crud(tmp_path) -> None:
    repository = JsonNoteRepository(tmp_path / "notes.json")
    now = datetime(2026, 8, 23, 9, 0, tzinfo=UTC)
    service = NotesService(repository, clock=lambda: now)

    first = service.create("first", title="第一条")
    second = service.create("second", title="第二条", pinned=True)
    assert [note.id for note in service.list_notes()] == [second.id, first.id]

    updated = service.update(first.id, content="updated", pinned=True)
    assert updated.content == "updated"
    assert service.toggle_pin(second.id).pinned is False
    assert service.delete(first.id)
    assert not service.delete(first.id)
    assert service.get(first.id) is None

    with pytest.raises(NoteNotFoundError):
        service.update("missing", content="nope")


def test_note_rejects_empty_content_and_normalizes_text() -> None:
    with pytest.raises(ValueError):
        Note.create("  \n  ")

    note = Note.create(" line 1\r\nline 2 ", title="  a   title  ")
    assert note.title == "a title"
    assert note.content == "line 1\nline 2"
