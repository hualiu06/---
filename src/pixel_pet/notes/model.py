"""UI-independent domain model for desktop sticky notes."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from uuid import uuid4


def local_now() -> datetime:
    """Return an aware local timestamp used by note records."""

    return datetime.now().astimezone()


def new_note_id() -> str:
    """Create a compact stable identifier for a note."""

    return uuid4().hex


@dataclass
class Note:
    """A single user-authored sticky note.

    Notes deliberately keep their data model small so that the JSON storage can
    later be replaced with SQLite without changing the UI. ``title`` is
    optional; ``content`` is the only required user-facing field. ``pinned``
    controls list ordering and is also useful to the desktop floating-note UI.
    """

    id: str
    title: str
    content: str
    created_at: datetime
    updated_at: datetime
    pinned: bool = False
    color: str = "amber"

    def __post_init__(self) -> None:
        self.id = str(self.id).strip()
        if not self.id:
            raise ValueError("note id must not be empty")
        self.title, self.content = self._validate(self.title, self.content)
        self.pinned = bool(self.pinned)
        self.color = self.normalize_color(self.color)

    @classmethod
    def create(
        cls,
        content: str,
        *,
        title: str = "",
        pinned: bool = False,
        color: str = "amber",
        now: datetime | None = None,
        note_id: str | None = None,
    ) -> Note:
        """Create a validated note with a generated stable identifier."""

        timestamp = now or local_now()
        normalized_title, normalized_content = cls._validate(title, content)
        return cls(
            id=note_id or new_note_id(),
            title=normalized_title,
            content=normalized_content,
            created_at=timestamp,
            updated_at=timestamp,
            pinned=bool(pinned),
            color=cls.normalize_color(color),
        )

    @property
    def note_id(self) -> str:
        """Compatibility alias used by some UI consumers."""

        return self.id

    @property
    def text(self) -> str:
        """Compatibility alias for clients that call note content ``text``."""

        return self.content

    @property
    def body(self) -> str:
        """Alias for integrations that call the note body ``body``."""

        return self.content

    @property
    def is_pinned(self) -> bool:
        return self.pinned

    def update(
        self,
        *,
        title: str | None = None,
        content: str | None = None,
        pinned: bool | None = None,
        color: str | None = None,
        now: datetime | None = None,
    ) -> None:
        """Mutate editable fields and refresh ``updated_at``.

        Passing ``None`` leaves a field unchanged. An empty title is allowed,
        while an empty/whitespace-only content raises ``ValueError``.
        """

        next_title = self.title if title is None else title
        next_content = self.content if content is None else content
        normalized_title, normalized_content = self._validate(next_title, next_content)
        self.title = normalized_title
        self.content = normalized_content
        if pinned is not None:
            self.pinned = bool(pinned)
        if color is not None:
            self.color = self.normalize_color(color)
        self.updated_at = now or local_now()

    def copy(self) -> Note:
        """Return a detached copy so repositories do not leak mutable state."""

        return replace(self)

    @staticmethod
    def normalize_color(color: str) -> str:
        allowed = {"amber", "mint", "rose", "sky", "violet"}
        value = str(color).strip().lower()
        return value if value in allowed else "amber"

    @staticmethod
    def _validate(title: str, content: str) -> tuple[str, str]:
        normalized_title = " ".join(str(title).strip().split())
        normalized_content = str(content).replace("\r\n", "\n").replace("\r", "\n").strip()
        if not normalized_content:
            raise ValueError("note content must not be empty")
        if len(normalized_title) > 120:
            raise ValueError("note title must be at most 120 characters")
        if len(normalized_content) > 20_000:
            raise ValueError("note content must be at most 20000 characters")
        return normalized_title, normalized_content


NoteRecord = Note
StickyNote = Note


__all__ = ["Note", "NoteRecord", "StickyNote", "local_now", "new_note_id"]
