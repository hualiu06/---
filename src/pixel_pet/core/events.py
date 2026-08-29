"""Small synchronous event bus for application services.

The bus deliberately has no Qt dependency.  Services publish events on the
thread where their command is executed; UI subscribers should therefore only
be connected when the command runs on the GUI thread.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from threading import RLock
from typing import TYPE_CHECKING, Any, TypeVar

if TYPE_CHECKING:
    from pixel_pet.pomodoro.repository import PomodoroRecord
    from pixel_pet.rewards.model import RewardOutcome
    from pixel_pet.todo.model import TodoItem

AppEvent = TypeVar("AppEvent")
EventHandler = Callable[[Any], None]


@dataclass(frozen=True, slots=True)
class TodoCompleted:
    item: TodoItem


@dataclass(frozen=True, slots=True)
class PomodoroCompleted:
    record: PomodoroRecord


@dataclass(frozen=True, slots=True)
class RewardGranted:
    outcome: RewardOutcome


class EventBus:
    """Synchronous, type-keyed pub/sub bus with safe subscription copies."""

    def __init__(self) -> None:
        self._handlers: defaultdict[type[Any], list[EventHandler]] = defaultdict(list)
        self._lock = RLock()

    def subscribe(self, event_type: type[AppEvent], handler: Callable[[AppEvent], None]) -> None:
        with self._lock:
            if handler not in self._handlers[event_type]:
                self._handlers[event_type].append(handler)  # type: ignore[arg-type]

    def unsubscribe(
        self, event_type: type[AppEvent], handler: Callable[[AppEvent], None]
    ) -> None:
        with self._lock:
            handlers = self._handlers.get(event_type, [])
            if handler in handlers:
                handlers.remove(handler)  # type: ignore[arg-type]

    def publish(self, event: AppEvent) -> None:
        event_type = type(event)
        with self._lock:
            handlers = tuple(self._handlers.get(event_type, ()))
        for handler in handlers:
            handler(event)


__all__ = [
    "AppEvent",
    "EventBus",
    "PomodoroCompleted",
    "RewardGranted",
    "TodoCompleted",
]
