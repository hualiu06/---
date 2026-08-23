"""Domain objects for the desktop pet's todo list.

The model deliberately has no Qt or persistence dependencies.  A todo is an
immutable value object; changing its completion state returns a new instance.
That makes it safe for both the JSON repository and a future database-backed
implementation to share the same service layer.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime
from uuid import uuid4


def local_now() -> datetime:
    """Return a timezone-aware local timestamp."""

    return datetime.now().astimezone()


def new_todo_id() -> str:
    """Create a compact, stable identifier for a todo item."""

    return uuid4().hex


@dataclass(frozen=True, slots=True)
class TodoItem:
    """A single user todo.

    ``title`` is normalized by trimming surrounding whitespace.  The item is
    immutable so callers should use :meth:`with_completed` when changing its
    status instead of mutating it in place.
    """

    id: str
    title: str
    completed: bool = False
    created_at: datetime = field(default_factory=local_now)
    completed_at: datetime | None = None

    def __post_init__(self) -> None:
        item_id = self.id.strip()
        title = self.title.strip()
        if not item_id:
            raise ValueError("todo id must not be empty")
        if not title:
            raise ValueError("todo title must not be empty")
        if len(title) > 200:
            raise ValueError("todo title must be at most 200 characters")
        object.__setattr__(self, "id", item_id)
        object.__setattr__(self, "title", title)
        if not self.completed and self.completed_at is not None:
            # A pending item cannot have a completion timestamp.  Clearing it
            # here also makes deserialization tolerant of old/corrupt data.
            object.__setattr__(self, "completed_at", None)

    @property
    def is_completed(self) -> bool:
        """Readable alias used by UI code and integrations."""

        return self.completed

    def with_completed(self, completed: bool, *, at: datetime | None = None) -> TodoItem:
        """Return this item with a new completion state.

        When marking an item complete and no timestamp is supplied, the local
        clock is used.  Unchecking always clears ``completed_at``.
        """

        timestamp = (at or local_now()) if completed else None
        return replace(self, completed=completed, completed_at=timestamp)


# ``Todo`` and ``TodoRecord`` are intentionally kept as aliases.  They make
# the module pleasant to use from small integrations while preserving one
# canonical runtime type for the repository and service.
Todo = TodoItem
TodoRecord = TodoItem


__all__ = ["Todo", "TodoItem", "TodoRecord", "local_now", "new_todo_id"]
