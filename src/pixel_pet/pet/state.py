import random
from dataclasses import dataclass, field
from enum import StrEnum


class PetState(StrEnum):
    IDLE = "idle"
    DRAGGING = "dragging"
    INTERACTING = "interacting"
    SLEEPING = "sleeping"


@dataclass
class PetModel:
    state: PetState = PetState.IDLE
    frame: int = 0
    facing: int = 1
    idle_pose: int = 0
    interaction_pose: int = 0
    _state_ticks: int = 0
    _next_idle_change: int = 24
    _random: random.Random = field(default_factory=random.Random, repr=False)

    IDLE_SPRITES = ("idle_happy", "idle_cool", "idle_sneeze")
    INTERACTION_SPRITES = ("click_cute", "click_love")

    @property
    def sprite_name(self) -> str:
        if self.state == PetState.SLEEPING:
            return "sleep"
        if self.state == PetState.DRAGGING:
            return "drag_angry"
        if self.state == PetState.INTERACTING:
            return self.INTERACTION_SPRITES[self.interaction_pose]
        return self.IDLE_SPRITES[self.idle_pose]

    def tick(self) -> None:
        """Advance animation and temporary-action timers."""
        self.frame = (self.frame + 1) % 4
        self._state_ticks += 1
        if self.state == PetState.INTERACTING and self._state_ticks >= 9:
            self._enter_idle()
        elif self.state == PetState.IDLE and self._state_ticks >= self._next_idle_change:
            choices = [index for index in range(len(self.IDLE_SPRITES)) if index != self.idle_pose]
            self.idle_pose = self._random.choice(choices)
            self._state_ticks = 0
            self._next_idle_change = self._random.randint(20, 42)

    def interact(self) -> None:
        """Show a short click reaction, alternating so repeated clicks stay lively."""
        if self.state == PetState.SLEEPING:
            self._enter_idle()
        self.interaction_pose = (self.interaction_pose + 1) % len(self.INTERACTION_SPRITES)
        self.state = PetState.INTERACTING
        self._state_ticks = 0

    def start_drag(self) -> None:
        self.state = PetState.DRAGGING
        self._state_ticks = 0

    def finish_drag(self) -> None:
        if self.state == PetState.DRAGGING:
            self._enter_idle()

    def finish_interaction(self) -> None:
        """Return to the persistent idle state after a visual reaction ends."""

        if self.state == PetState.INTERACTING:
            self._enter_idle()

    def _enter_idle(self) -> None:
        self.state = PetState.IDLE
        self._state_ticks = 0
        self._next_idle_change = self._random.randint(20, 42)

    def toggle_sleep(self) -> None:
        if self.state == PetState.SLEEPING:
            self._enter_idle()
        else:
            self.state = PetState.SLEEPING
            self._state_ticks = 0
