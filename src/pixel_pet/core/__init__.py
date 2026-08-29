"""Application-wide primitives shared by domain services."""

from .events import (
    AppEvent,
    EventBus,
    PomodoroCompleted,
    RewardGranted,
    TodoCompleted,
)

__all__ = [
    "AppEvent",
    "EventBus",
    "PomodoroCompleted",
    "RewardGranted",
    "TodoCompleted",
]
