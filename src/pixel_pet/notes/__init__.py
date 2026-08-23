"""Desktop sticky-note domain, persistence, and application services."""

from pixel_pet.notes.model import Note, NoteRecord, StickyNote, local_now, new_note_id
from pixel_pet.notes.repository import (
    JsonNoteRepository,
    JsonNotesRepository,
    NoteRepository,
    default_notes_path,
)
from pixel_pet.notes.service import NoteNotFoundError, NotesService

__all__ = [
    "JsonNoteRepository",
    "JsonNotesRepository",
    "Note",
    "NoteNotFoundError",
    "NoteRecord",
    "NoteRepository",
    "NotesService",
    "StickyNote",
    "default_notes_path",
    "local_now",
    "new_note_id",
]
