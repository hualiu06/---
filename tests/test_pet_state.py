from pixel_pet.pet.state import PetModel, PetState


def test_pet_frame_wraps() -> None:
    pet = PetModel()
    for _ in range(4):
        pet.tick()
    assert pet.frame == 0


def test_sleep_toggle() -> None:
    pet = PetModel()
    pet.toggle_sleep()
    assert pet.state == PetState.SLEEPING
    pet.toggle_sleep()
    assert pet.state == PetState.IDLE


def test_click_interaction_returns_to_idle() -> None:
    pet = PetModel()
    pet.interact()
    assert pet.state == PetState.INTERACTING
    assert pet.sprite_name in PetModel.INTERACTION_SPRITES
    for _ in range(9):
        pet.tick()
    assert pet.state == PetState.IDLE


def test_drag_uses_angry_pose_until_release() -> None:
    pet = PetModel()
    pet.start_drag()
    assert pet.state == PetState.DRAGGING
    assert pet.sprite_name == "drag_angry"
    pet.finish_drag()
    assert pet.state == PetState.IDLE
