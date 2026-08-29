from dataclasses import dataclass, field
from pathlib import Path

from pixel_pet.ai.model import AiSettings
from pixel_pet.ai.secrets import MemorySecretStore
from pixel_pet.ai.settings import AiSettingsService
from pixel_pet.ai.tools import ToolCall
from pixel_pet.notes.repository import JsonNoteRepository
from pixel_pet.notes.service import NotesService
from pixel_pet.rewards.repository import JsonRewardRepository
from pixel_pet.rewards.service import RewardService
from pixel_pet.todo.repository import JsonTodoRepository
from pixel_pet.todo.service import TodoService
from pixel_pet.ui.window import PetWindow


@dataclass
class MemoryPreferences:
    values: dict[str, float | str] = field(default_factory=dict)

    def get_float(self, key: str, default: float) -> float:
        value = self.values.get(key, default)
        return float(value) if isinstance(value, (int, float)) else default

    def set_float(self, key: str, value: float) -> None:
        self.values[key] = value

    def get_string(self, key: str, default: str) -> str:
        value = self.values.get(key, default)
        return value if isinstance(value, str) else default

    def set_string(self, key: str, value: str) -> None:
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


def test_pet_animation_and_pomodoro_use_independent_timers(qtbot) -> None:
    window = PetWindow(preferences=MemoryPreferences(), display_scale=1.25)
    qtbot.addWidget(window)

    assert window._animation_timer is not window._pomodoro_timer
    assert window._animation_timer.interval() == 80
    assert window._pomodoro_timer.interval() == 250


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


def test_pet_name_is_loaded_persisted_and_propagated_to_chat(qtbot) -> None:
    preferences = MemoryPreferences({"pet_name": "赤兔"})
    window = PetWindow(preferences=preferences, display_scale=1.25)
    qtbot.addWidget(window)

    assert window.pet_name == "赤兔"
    assert window.toolTip().startswith("赤兔")

    window._show_chat()
    assert window._chat_dialog is not None
    assert window._chat_dialog.pet_name == "赤兔"

    window.set_pet_name("  云 驹  ")

    assert window.pet_name == "云 驹"
    assert preferences.values["pet_name"] == "云 驹"
    assert window._chat_dialog.pet_name == "云 驹"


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


def test_pet_window_ai_tools_create_and_refresh_local_items(qtbot, tmp_path: Path) -> None:
    notes = NotesService(JsonNoteRepository(tmp_path / "notes.json"))
    todos = TodoService(JsonTodoRepository(tmp_path / "todos.json"))
    window = PetWindow(
        notes=notes,
        todos=todos,
        rewards=RewardService(JsonRewardRepository(tmp_path / "rewards.json")),
        preferences=MemoryPreferences(),
        display_scale=1.25,
    )
    qtbot.addWidget(window)

    note_result = window._execute_ai_tool(
        ToolCall("note", "create_note", {"title": "灵感", "content": "做一个桌面宠物", "pinned": True})
    )
    todo_result = window._execute_ai_tool(
        ToolCall("todo", "create_todo", {"title": "完善 AI 工具"})
    )
    completed_result = window._execute_ai_tool(
        ToolCall(
            "complete",
            "set_todo_completed",
            {"title": "完善 AI 工具", "completed": True},
        )
    )

    assert note_result.ok and notes.list_notes()[0].title == "灵感"
    assert todo_result.ok
    assert completed_result.ok and todos.list_all()[0].completed


def test_pet_window_ai_tool_opens_notes_surface(qtbot) -> None:
    window = PetWindow(preferences=MemoryPreferences(), display_scale=1.25)
    qtbot.addWidget(window)
    window.show()

    result = window._execute_ai_tool(ToolCall("open", "open_notes", {}))
    qtbot.wait(10)

    assert result.ok
    assert window._notes_dialog is not None and window._notes_dialog.isVisible()


def test_pet_window_opens_rewards_surface_and_shows_todo_award(qtbot, tmp_path: Path) -> None:
    todos = TodoService(JsonTodoRepository(tmp_path / "todos.json"))
    window = PetWindow(
        todos=todos,
        rewards=RewardService(JsonRewardRepository(tmp_path / "rewards.json")),
        preferences=MemoryPreferences(),
        display_scale=1.25,
    )
    qtbot.addWidget(window)
    item = todos.create("完成奖励测试")
    window._on_todo_updated(item.with_completed(True))

    window._show_rewards()
    qtbot.wait(10)

    assert window._rewards_dialog is not None
    assert window._rewards_dialog.isVisible()
    assert window._rewards_dialog.points_value.text() == "4"


def test_pet_window_opens_shop_surface(qtbot, tmp_path: Path) -> None:
    window = PetWindow(
        preferences=MemoryPreferences(),
        display_scale=1.25,
    )
    qtbot.addWidget(window)
    window.show()

    window._show_shop()
    qtbot.wait(10)

    assert window._shop_dialog is not None and window._shop_dialog.isVisible()
    assert len(window.shop.products()) == 3
    assert not hasattr(window, "backend")

    window._shop_dialog.close()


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


def test_combined_settings_update_pet_name_and_size(qtbot, tmp_path: Path) -> None:
    preferences = MemoryPreferences()
    ai_settings = AiSettingsService(tmp_path / "ai.json", MemorySecretStore())
    window = PetWindow(
        ai_settings=ai_settings,
        chat_client=FakeChatClient(),
        preferences=preferences,
        display_scale=1.25,
    )
    qtbot.addWidget(window)

    window._show_settings()
    assert window._ai_settings_dialog is not None
    dialog = window._ai_settings_dialog
    dialog.pet_name_input.setText("赤兔")
    dialog.pet_size_input.setCurrentIndex(dialog.pet_size_input.findData(2.5))
    dialog.save_settings()

    assert window.pet_name == "赤兔"
    assert window.display_scale == 2.5
    assert preferences.values["pet_name"] == "赤兔"
    assert preferences.values["pet_display_scale"] == 2.5
