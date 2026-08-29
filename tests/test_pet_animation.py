import json
import random
from datetime import datetime
from pathlib import Path

from PySide6.QtGui import QImage

from pixel_pet.pet.animation import (
    AnimationCatalog,
    AnimationClip,
    AnimationFrame,
    AnimationPlayer,
)
from pixel_pet.pet.animation_data import default_animation_manifest_path, load_animation_catalog
from pixel_pet.pet.reactions import PetReactionController
from pixel_pet.pet.state import PetModel, PetState
from pixel_pet.rewards.model import RewardEntry, RewardKind, RewardOutcome


def _catalog() -> AnimationCatalog:
    idle = AnimationClip(
        "idle_happy",
        (AnimationFrame("idle", 100), AnimationFrame("idle", 100, offset_y=-1)),
        loop=True,
    )
    click = AnimationClip(
        "click_love",
        (AnimationFrame("love", 100),),
        priority=80,
        next_clip="idle_happy",
    )
    cute = AnimationClip(
        "click_cute",
        (AnimationFrame("cute", 100),),
        priority=80,
        next_clip="idle_happy",
    )
    drag = AnimationClip(
        "drag_angry",
        (AnimationFrame("drag", 100),),
        priority=100,
        loop=True,
        interruptible=False,
    )
    sleep = AnimationClip(
        "sleep",
        (AnimationFrame("sleep", 100),),
        priority=90,
        loop=True,
        interruptible=False,
    )
    todo = AnimationClip(
        "todo_cheer",
        (AnimationFrame("cute", 100),),
        priority=55,
        next_clip="idle_happy",
        group="reward",
    )
    focus = AnimationClip(
        "focus_complete",
        (AnimationFrame("love", 100),),
        priority=70,
        next_clip="idle_happy",
        group="reward",
    )
    celebration = AnimationClip(
        "celebration_big",
        (AnimationFrame("love", 100),),
        priority=65,
        next_clip="idle_happy",
        group="reward",
    )
    level = AnimationClip(
        "level_up",
        (AnimationFrame("love", 100),),
        priority=75,
        next_clip="idle_happy",
        group="reward",
    )
    idle_cool = AnimationClip(
        "idle_cool",
        (AnimationFrame("idle", 100),),
        next_clip="idle_happy",
    )
    idle_sneeze = AnimationClip(
        "idle_sneeze",
        (AnimationFrame("idle", 100),),
        next_clip="idle_happy",
    )
    clips = {
        clip.name: clip
        for clip in (
            idle,
            click,
            cute,
            drag,
            sleep,
            todo,
            focus,
            celebration,
            level,
            idle_cool,
            idle_sneeze,
        )
    }
    return AnimationCatalog(clips, "idle_happy")


def test_animation_player_advances_by_elapsed_milliseconds() -> None:
    player = AnimationPlayer(_catalog())

    assert not player.advance(99)
    assert player.frame_index == 0
    assert player.advance(1)
    assert player.frame_index == 1
    assert player.advance(250)
    assert player.frame_index == 1


def test_high_priority_animation_interrupts_and_lower_priority_waits() -> None:
    player = AnimationPlayer(_catalog())

    assert player.request("click_love")
    assert player.current_clip_name == "click_love"
    assert not player.request("todo_cheer")
    assert player.queued_clip_names == ("todo_cheer",)
    assert player.advance(100)
    assert player.current_clip_name == "todo_cheer"


def test_reward_queue_deduplicates_and_keeps_stronger_clip() -> None:
    player = AnimationPlayer(_catalog())
    player.request("drag_angry", force=True)

    assert not player.request("todo_cheer")
    assert not player.request("todo_cheer")
    assert not player.request("focus_complete")
    assert player.queued_clip_names == ("focus_complete",)

    player.play_queued_or("idle_happy")
    assert player.current_clip_name == "focus_complete"


def test_reaction_controller_releases_drag_into_queued_reward() -> None:
    pet = PetModel()
    player = AnimationPlayer(_catalog())
    reactions = PetReactionController(pet, player, random.Random(1))
    outcome = RewardOutcome(
        (
            RewardEntry(
                id="todo:1",
                kind=RewardKind.TODO,
                source_id="1",
                title="完成待办",
                points=4,
                affection=2,
                occurred_at=datetime.now().astimezone(),
            ),
        )
    )

    reactions.on_drag_started()
    reactions.on_reward(outcome)
    assert pet.state == PetState.DRAGGING
    assert player.current_clip_name == "drag_angry"

    reactions.on_drag_finished()
    assert pet.state == PetState.IDLE
    assert player.current_clip_name == "todo_cheer"


def test_click_wakes_sleeping_pet_and_plays_immediately() -> None:
    pet = PetModel()
    player = AnimationPlayer(_catalog())
    reactions = PetReactionController(pet, player, random.Random(1))
    reactions.toggle_sleep()

    reactions.on_click()

    assert pet.state == PetState.INTERACTING
    assert player.current_clip_name in PetModel.INTERACTION_SPRITES


def test_animation_manifest_loads_and_damaged_file_falls_back(tmp_path: Path) -> None:
    catalog = load_animation_catalog()
    assert "focus_complete" in catalog.clips
    assert catalog.clips["drag_angry"].priority == 100

    damaged = tmp_path / "manifest.json"
    damaged.write_text(json.dumps({"version": 999}), encoding="utf-8")
    fallback = load_animation_catalog(damaged)

    assert fallback.fallback_name == "idle_happy"
    assert fallback.sprite_names == ("idle_happy",)


def test_generated_animation_sprites_are_transparent_128px_pngs() -> None:
    catalog = load_animation_catalog()
    sprite_dir = default_animation_manifest_path().parent.parent / "sprites"

    for sprite_name in catalog.sprite_names:
        path = sprite_dir / f"{sprite_name}.png"
        assert path.exists(), sprite_name
        image = QImage(str(path))
        assert not image.isNull(), sprite_name
        assert image.size().width() == 128
        assert image.size().height() == 128
        assert image.hasAlphaChannel()
