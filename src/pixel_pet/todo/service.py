"""Application service for todo CRUD and sorting/filtering."""

from __future__ import annotations

import builtins
from collections.abc import Callable, Iterable
from datetime import datetime

from pixel_pet.core.events import EventBus, TodoCompleted
from pixel_pet.todo.model import TodoItem, local_now, new_todo_id
from pixel_pet.todo.repository import TodoRepository


class TodoService:
    """Use-case boundary for creating and maintaining todo items.

    The service owns normalization, IDs, timestamps and completion semantics;
    UI code only needs to call these methods and refresh its list.
    """

    def __init__(
        self,
        repository: TodoRepository,
        clock: Callable[[], datetime] = local_now,
        id_factory: Callable[[], str] = new_todo_id,
        event_bus: EventBus | None = None,
    ) -> None:
        self._repository = repository
        self._clock = clock
        self._id_factory = id_factory
        self._event_bus = event_bus

    @property
    def repository(self) -> TodoRepository:
        return self._repository

    @property
    def event_bus(self) -> EventBus | None:
        return self._event_bus

    def create(self, title: str) -> TodoItem:
        item = TodoItem(id=self._id_factory(), title=title, created_at=self._clock())
        self._repository.add(item)
        return item

    def add(self, title: str) -> TodoItem:
        """Alias for :meth:`create` used by compact integrations."""

        return self.create(title)

    def get(self, todo_id: str) -> TodoItem | None:
        return self._repository.get(todo_id)

    def toggle(self, todo_id: str) -> TodoItem:
        item = self._require(todo_id)
        return self.set_completed(todo_id, not item.completed)

    def toggle_complete(self, todo_id: str) -> TodoItem:
        """Descriptive alias for :meth:`toggle`."""

        return self.toggle(todo_id)

    def set_completed(self, todo_id: str, completed: bool) -> TodoItem:
        item = self._require(todo_id)
        if item.completed == completed:
            return item
        updated = item.with_completed(completed, at=self._clock())
        self._repository.update(updated)
        if completed and self._event_bus is not None:
            self._event_bus.publish(TodoCompleted(updated))
        return updated

    def delete(self, todo_id: str) -> bool:
        return self._repository.delete(todo_id)

    def remove(self, todo_id: str) -> bool:
        """Alias for :meth:`delete`."""

        return self.delete(todo_id)

    def list(self, *, include_completed: bool = True) -> builtins.list[TodoItem]:
        items = self._repository.list_all()
        if not include_completed:
            items = [item for item in items if not item.completed]
        # Pending work is more useful at the top, while creation order remains
        # stable inside each group.
        return sorted(items, key=lambda item: (item.completed, item.created_at, item.id))

    def list_all(self) -> builtins.list[TodoItem]:
        return self.list(include_completed=True)

    all = list_all

    def pending(self) -> builtins.list[TodoItem]:
        return self.list(include_completed=False)

    list_pending = pending

    def completed(self) -> builtins.list[TodoItem]:
        return [item for item in self.list_all() if item.completed]

    list_completed = completed

    def replace_all(self, items: Iterable[TodoItem]) -> None:
        """Replace storage contents when importing a profile.

        This optional helper intentionally uses only the repository protocol's
        CRUD methods, so it also works with an in-memory test repository.
        """

        existing = self._repository.list_all()
        for item in existing:
            self._repository.delete(item.id)
        for item in items:
            self._repository.add(item)

    def _require(self, todo_id: str) -> TodoItem:
        item = self._repository.get(todo_id)
        if item is None:
            raise KeyError(f"todo not found: {todo_id}")
        return item


__all__ = ["TodoService"]
