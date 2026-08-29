"""Translate pet gestures and application rewards into animation requests."""

from __future__ import annotations

import random

from pixel_pet.rewards.model import RewardKind, RewardOutcome

from .animation import AnimationPlayer
from .state import PetModel, PetState


class PetReactionController:
    """Coordinate persistent behavior with short, prioritized animation clips."""

    IDLE_VARIANTS = ("idle_cool", "idle_sneeze")

    def __init__(
        self,
        pet: PetModel,
        player: AnimationPlayer,
        random_source: random.Random | None = None,
    ) -> None:
        self.pet = pet
        self.player = player
        self._random = random_source or random.Random()
        self._idle_elapsed_ms = 0
        self._next_idle_reaction_ms = self._random.randint(4_000, 8_000)

    def advance(self, elapsed_ms: int) -> bool:
        changed = self.player.advance(elapsed_ms)
        if self.pet.state == PetState.INTERACTING and self.player.current_clip_name.startswith(
            "idle_"
        ):
            self.pet.finish_interaction()
        if self.pet.state != PetState.IDLE or self.player.current_clip_name != "idle_happy":
            self._idle_elapsed_ms = 0
            return changed
        self._idle_elapsed_ms += max(0, elapsed_ms)
        if self._idle_elapsed_ms < self._next_idle_reaction_ms:
            return changed
        self._idle_elapsed_ms = 0
        self._next_idle_reaction_ms = self._random.randint(4_000, 8_000)
        return self.player.request(self._random.choice(self.IDLE_VARIANTS)) or changed

    def on_click(self) -> None:
        was_sleeping = self.pet.state == PetState.SLEEPING
        self.pet.interact()
        self.player.request(self.pet.sprite_name, force=was_sleeping)

    def on_drag_started(self) -> None:
        self.pet.start_drag()
        self.player.request("drag_angry", force=True)

    def on_drag_finished(self) -> None:
        self.pet.finish_drag()
        self.player.play_queued_or("idle_happy")

    def toggle_sleep(self) -> None:
        self.pet.toggle_sleep()
        if self.pet.state == PetState.SLEEPING:
            self.player.request("sleep", force=True)
        else:
            self.player.play_queued_or("idle_happy")

    def on_reward(self, outcome: RewardOutcome, *, leveled_up: bool = False) -> None:
        if not outcome.awarded:
            return
        if leveled_up:
            clip_name = "level_up"
        else:
            kinds = {entry.kind for entry in outcome.entries}
            if RewardKind.WEEKLY in kinds or RewardKind.STREAK in kinds:
                clip_name = "celebration_big"
            elif RewardKind.POMODORO in kinds:
                clip_name = "focus_complete"
            elif RewardKind.DAILY_COMBO in kinds:
                clip_name = "celebration_big"
            else:
                clip_name = "todo_cheer"
        self.player.request(clip_name)


__all__ = ["PetReactionController"]
