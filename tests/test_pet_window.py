from dataclasses import dataclass, field
from pathlib import Path

from pixel_pet.ai.model import AiSettings
from pixel_pet.ai.secrets import MemorySecretStore
from pixel_pet.ai.settings import AiSettingsService
from pixel_pet.notes.repository import JsonNoteRepository
from pixel_pet.notes.service import NotesService
from pixel_pet.todo.repository import JsonTodoRepository
from pixel_pet.todo.service import TodoService
from pixel_pet.ui.window import PetWindow


@dataclass
class MemoryPreferences:
    values: dict[str, float] = field(default_factory=dict)

    def get_float(self, key: str, default: float) -> float:
        return self.values.get(key, default)

    def set_float(self, key: str, value: float) -> None:
        self.values[key] = value


def test_pet_scale_changes_window_and_persists(qtbot) -> None:
    preferences = MemoryPreferences()
    window = PetWindow(preferences=preferences, display_scale=1.25)
    qtbot.addWidget(window)

    assert window.window_size == 160
    assert window.size().width() == 160

    window.set_display_scale(2.5)

    assert window.window_size == 320
    assert window.size().height() == 320
    assert preferences.values["pet_display_scale"] == 2.5


def test_pet_scale_keeps_window_center(qtbot) -> None:
    window = PetWindow(preferences=MemoryPreferences(), display_scale=1.25)
    qtbot.addWidget(window)
    window.move(100, 120)
    window.show()
    qtbot.wait(10)
    center = window.frameGeometry().center()

    window.set_display_scale(3.0)

    assert window.frameGeometry().center() == center


def test_pet_scale_is_clamped_to_supported_range(qtbot) -> None:
    preferences = MemoryPreferences()
    window = PetWindow(preferences=preferences, display_scale=99)
    qtbot.addWidget(window)

    assert window.display_scale == PetWindow.MAX_DISPLAY_SCALE
    assert window.window_size == 384

    window.set_display_scale(0.1)

    assert window.display_scale == PetWindow.MIN_DISPLAY_SCALE
    assert window.window_size == 160


def test_pet_window_opens_notes_and_todos_with_shared_services(qtbot, tmp_path: Path) -> None:
    notes = NotesService(JsonNoteRepository(tmp_path / "notes.json"))
    todos = TodoService(JsonTodoRepository(tmp_path / "todos.json"))
    preferences = MemoryPreferences()
    window = PetWindow(
        notes=notes,
        todos=todos,
        preferences=preferences,
        display_scale=1.25,
    )
    qtbot.addWidget(window)
    window.show()
    qtbot.wait(20)

    window._show_notes()
    window._show_todos()
    qtbot.wait(20)

    assert window._notes_dialog is not None
    assert window._notes_dialog.isVisible()
    assert window._todo_dialog is not None
    assert window._todo_dialog.isVisible()

    window._notes_dialog.close()
    window._todo_dialog.close()


def test_pet_window_close_hides_auxiliary_surfaces(qtbot) -> None:
    window = PetWindow(preferences=MemoryPreferences(), display_scale=1.25)
    qtbot.addWidget(window)
    window.show()
    window._show_notes()
    window._show_todos()
    qtbot.wait(10)

    window.close()
    qtbot.wait(10)

    assert window._notes_dialog is not None and not window._notes_dialog.isVisible()
    assert window._todo_dialog is not None and not window._todo_dialog.isVisible()


class FakeChatClient:
    def close(self) -> None:
        return


def test_pet_window_opens_cloud_chat_and_ai_settings(qtbot, tmp_path: Path) -> None:
    ai_settings = AiSettingsService(tmp_path / "ai.json", MemorySecretStore())
    ai_settings.save(AiSettings(enabled=True), "secret")
    window = PetWindow(
        ai_settings=ai_settings,
        chat_client=FakeChatClient(),
        preferences=MemoryPreferences(),
        display_scale=1.25,
    )
    qtbot.addWidget(window)
    window.show()
    qtbot.wait(20)

    window._show_ai_settings()
    window._show_chat()
    qtbot.wait(20)

    assert window._ai_settings_dialog is not None
    assert window._ai_settings_dialog.isVisible()
    assert window._chat_dialog is not None
    assert window._chat_dialog.isVisible()
