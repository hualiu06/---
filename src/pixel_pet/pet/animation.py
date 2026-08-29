"""UI-independent animation clips and elapsed-time playback."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class AnimationFrame:
    """One timed frame in source-pixel coordinates."""

    sprite_name: str
    duration_ms: int
    offset_x: int = 0
    offset_y: int = 0
    effect: str | None = None

    def __post_init__(self) -> None:
        if not self.sprite_name.strip():
            raise ValueError("animation frame sprite_name must not be empty")
        if self.duration_ms <= 0:
            raise ValueError("animation frame duration_ms must be positive")


@dataclass(frozen=True, slots=True)
class AnimationClip:
    """A named animation with interruption and continuation metadata."""

    name: str
    frames: tuple[AnimationFrame, ...]
    priority: int = 10
    loop: bool = False
    interruptible: bool = True
    next_clip: str | None = None
    group: str | None = None

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("animation clip name must not be empty")
        if not self.frames:
            raise ValueError("animation clip must contain at least one frame")
        if self.priority < 0:
            raise ValueError("animation clip priority must not be negative")


@dataclass(frozen=True, slots=True)
class AnimationCatalog:
    """Validated collection of clips with a safe fallback."""

    clips: Mapping[str, AnimationClip]
    fallback_name: str

    def __post_init__(self) -> None:
        if self.fallback_name not in self.clips:
            raise ValueError("animation fallback clip is missing")
        for name, clip in self.clips.items():
            if name != clip.name:
                raise ValueError(f"animation clip key does not match its name: {name}")
            if clip.next_clip is not None and clip.next_clip not in self.clips:
                raise ValueError(f"animation clip has an unknown next_clip: {clip.next_clip}")

    @property
    def sprite_names(self) -> tuple[str, ...]:
        return tuple(
            dict.fromkeys(
                frame.sprite_name
                for clip in self.clips.values()
                for frame in clip.frames
            )
        )

    @property
    def fallback_sprite_name(self) -> str:
        return self.clips[self.fallback_name].frames[0].sprite_name


class AnimationPlayer:
    """Advance clips by elapsed milliseconds and arbitrate animation requests."""

    def __init__(self, catalog: AnimationCatalog) -> None:
        self._catalog = catalog
        self._current_name = catalog.fallback_name
        self._frame_index = 0
        self._frame_elapsed_ms = 0
        self._queue: list[str] = []

    @property
    def current_clip(self) -> AnimationClip:
        return self._catalog.clips[self._current_name]

    @property
    def current_clip_name(self) -> str:
        return self._current_name

    @property
    def current_frame(self) -> AnimationFrame:
        return self.current_clip.frames[self._frame_index]

    @property
    def frame_index(self) -> int:
        return self._frame_index

    @property
    def queued_clip_names(self) -> tuple[str, ...]:
        return tuple(self._queue)

    def request(
        self,
        clip_name: str,
        *,
        force: bool = False,
        queue: bool = True,
        clear_queue: bool = False,
    ) -> bool:
        """Request a clip, returning whether visible playback changed immediately."""

        resolved_name = self._resolve_name(clip_name)
        requested = self._catalog.clips[resolved_name]
        current = self.current_clip
        if clear_queue:
            self._queue.clear()
        if force:
            self._start(resolved_name)
            return True
        if resolved_name == self._current_name:
            return False
        if requested.priority > current.priority or (
            requested.priority == current.priority and current.interruptible
        ):
            self._start(resolved_name)
            return True
        if queue:
            self._enqueue(resolved_name)
        return False

    def play_queued_or(self, fallback_name: str) -> bool:
        """Release a persistent override and play the best pending reaction."""

        next_name = self._pop_best_queued() or self._resolve_name(fallback_name)
        changed = next_name != self._current_name or self._frame_index != 0
        self._start(next_name)
        return changed

    def advance(self, elapsed_ms: int) -> bool:
        """Advance using real elapsed time, safely handling delayed UI ticks."""

        if elapsed_ms <= 0:
            return False
        remaining = int(elapsed_ms)
        changed = False
        while remaining > 0:
            frame = self.current_frame
            until_next = frame.duration_ms - self._frame_elapsed_ms
            if remaining < until_next:
                self._frame_elapsed_ms += remaining
                break
            remaining -= until_next
            self._frame_elapsed_ms = 0
            changed = self._advance_frame() or changed
        return changed

    def _advance_frame(self) -> bool:
        clip = self.current_clip
        if self._frame_index + 1 < len(clip.frames):
            self._frame_index += 1
            return True
        if clip.loop:
            self._frame_index = 0
            return True
        next_name = self._pop_best_queued() or clip.next_clip or self._catalog.fallback_name
        self._start(self._resolve_name(next_name))
        return True

    def _enqueue(self, clip_name: str) -> bool:
        if clip_name == self._current_name or clip_name in self._queue:
            return False
        incoming = self._catalog.clips[clip_name]
        if incoming.group is not None:
            for index, queued_name in enumerate(self._queue):
                queued = self._catalog.clips[queued_name]
                if queued.group != incoming.group:
                    continue
                if incoming.priority > queued.priority:
                    self._queue[index] = clip_name
                    return True
                return False
        self._queue.append(clip_name)
        return True

    def _pop_best_queued(self) -> str | None:
        if not self._queue:
            return None
        best_index = max(
            range(len(self._queue)),
            key=lambda index: (self._catalog.clips[self._queue[index]].priority, -index),
        )
        return self._queue.pop(best_index)

    def _start(self, clip_name: str) -> None:
        self._current_name = clip_name
        self._frame_index = 0
        self._frame_elapsed_ms = 0

    def _resolve_name(self, clip_name: str) -> str:
        return clip_name if clip_name in self._catalog.clips else self._catalog.fallback_name


__all__ = [
    "AnimationCatalog",
    "AnimationClip",
    "AnimationFrame",
    "AnimationPlayer",
]
