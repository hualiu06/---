import math
from pathlib import Path

from PySide6.QtCore import QElapsedTimer, QPoint, QRect, Qt, QTimer
from PySide6.QtGui import QCloseEvent, QColor, QFont, QPainter
from PySide6.QtWidgets import QApplication, QDialog, QMenu, QToolTip, QWidget

from pixel_pet.ai.client import ChatClient
from pixel_pet.ai.openai_compatible import OpenAICompatibleClient
from pixel_pet.ai.service import ChatService
from pixel_pet.ai.settings import AiSettingsService
from pixel_pet.ai.tools import ToolCall, ToolResult
from pixel_pet.config import settings
from pixel_pet.core.events import EventBus, RewardGranted
from pixel_pet.notes.repository import JsonNoteRepository
from pixel_pet.notes.service import NotesService
from pixel_pet.pet.animation import AnimationPlayer
from pixel_pet.pet.animation_data import load_animation_catalog
from pixel_pet.pet.reactions import PetReactionController
from pixel_pet.pet.state import PetModel, PetState
from pixel_pet.pomodoro.model import PomodoroPhase, PomodoroStatus
from pixel_pet.pomodoro.repository import JsonPomodoroRepository
from pixel_pet.pomodoro.service import PomodoroEvent, PomodoroService
from pixel_pet.preferences import JsonPreferences, Preferences
from pixel_pet.rewards.model import RewardOutcome, affection_level
from pixel_pet.rewards.repository import JsonRewardRepository
from pixel_pet.rewards.service import RewardService
from pixel_pet.shop.repository import JsonShopRepository
from pixel_pet.shop.service import ShopService
from pixel_pet.todo.model import TodoItem
from pixel_pet.todo.repository import JsonTodoRepository
from pixel_pet.todo.service import TodoService
from pixel_pet.ui.ai_settings_dialog import AiSettingsDialog
from pixel_pet.ui.chat_dialog import ChatDialog
from pixel_pet.ui.notes_dialog import NoteEditorDialog, NotesDialog
from pixel_pet.ui.pet_renderer import PetRenderer
from pixel_pet.ui.pomodoro_dialog import (
    PetRenameDialog,
    PomodoroHistoryDialog,
    PomodoroPromptDialog,
    PomodoroSetupDialog,
    PomodoroStatusDialog,
    position_dialog_near,
)
from pixel_pet.ui.pomodoro_style import POMODORO_MENU_STYLE
from pixel_pet.ui.rewards_dialog import RewardsDialog
from pixel_pet.ui.shop_dialog import ShopDialog
from pixel_pet.ui.todo_dialog import TodoDialog


class PetWindow(QWidget):
    """Transparent desktop-pet window driven by reference-derived pixel sprites."""

    SPRITE_SIZE = 128
    DEFAULT_DISPLAY_SCALE = 2.0
    DISPLAY_SCALE = DEFAULT_DISPLAY_SCALE
    WINDOW_SIZE = round(SPRITE_SIZE * DEFAULT_DISPLAY_SCALE)
    MIN_DISPLAY_SCALE = 1.25
    MAX_DISPLAY_SCALE = 3.0
    DEFAULT_PET_NAME = "小红马"
    DISPLAY_SCALE_PRESETS = (
        ("小 · 125%", 1.25),
        ("标准 · 200%", 2.0),
        ("大 · 250%", 2.5),
        ("超大 · 300%", 3.0),
    )

    def __init__(
        self,
        pomodoro: PomodoroService | None = None,
        *,
        preferences: Preferences | None = None,
        display_scale: float | None = None,
        notes: NotesService | None = None,
        todos: TodoService | None = None,
        rewards: RewardService | None = None,
        shop: ShopService | None = None,
        ai_settings: AiSettingsService | None = None,
        chat_client: ChatClient | None = None,
        chat_service: ChatService | None = None,
    ) -> None:
        super().__init__()
        self.pet = PetModel()
        self.events = EventBus()
        self.pomodoro = pomodoro or PomodoroService(
            JsonPomodoroRepository(settings.data_dir / "pomodoro_history.json"),
            event_bus=self.events,
        )
        self.notes = notes or NotesService(JsonNoteRepository(settings.data_dir / "notes.json"))
        self.todos = todos or TodoService(
            JsonTodoRepository(settings.data_dir / "todos.json"), event_bus=self.events
        )
        self.rewards = rewards or RewardService(
            JsonRewardRepository(settings.data_dir / "rewards.json"), event_bus=self.events
        )
        self.shop = shop or ShopService(
            JsonShopRepository(settings.data_dir / "shop.json"), self.rewards
        )
        try:
            self.shop.ensure_test_products()
        except OSError:
            # A read-only profile should still allow the desktop pet to start;
            # the catalog can be initialized later when the shop opens.
            pass
        self._event_driven_rewards = (
            self.pomodoro.event_bus is self.events
            and self.todos.event_bus is self.events
            and self.rewards.event_bus is self.events
        )
        self.events.subscribe(RewardGranted, self._on_reward_granted)
        if chat_service is not None:
            self.chat_service = chat_service
            self.ai_settings = getattr(chat_service, "settings_service", None) or ai_settings
            if self.ai_settings is None:
                self.ai_settings = AiSettingsService(settings.data_dir / "ai_settings.json")
            self._chat_client = getattr(chat_service, "client", None) or chat_client
        else:
            self.ai_settings = ai_settings or AiSettingsService(
                settings.data_dir / "ai_settings.json"
            )
            self._chat_client = chat_client or OpenAICompatibleClient()
            self.chat_service = ChatService(self.ai_settings, self._chat_client)
        self._preferences = preferences or JsonPreferences(settings.data_dir / "preferences.json")
        saved_scale = self._preferences.get_float("pet_display_scale", self.DEFAULT_DISPLAY_SCALE)
        initial_scale = saved_scale if display_scale is None else display_scale
        self.display_scale = self._clamp_display_scale(initial_scale)
        self.window_size = self._window_size_for_scale(self.display_scale)
        self.pet_name = self._load_pet_name()
        self._drag_offset: QPoint | None = None
        self._press_position: QPoint | None = None
        self._last_pointer_x: int | None = None
        self._is_dragging = False
        self._badge_pressed = False
        self._pomodoro_status_dialog: PomodoroStatusDialog | None = None
        self._notes_dialog: NotesDialog | None = None
        self._todo_dialog: TodoDialog | None = None
        self._rewards_dialog: RewardsDialog | None = None
        self._shop_dialog: ShopDialog | None = None
        self._ai_settings_dialog: AiSettingsDialog | None = None
        self._chat_dialog: ChatDialog | None = None
        animation_catalog = load_animation_catalog()
        self._animation_player = AnimationPlayer(animation_catalog)
        self._reactions = PetReactionController(self.pet, self._animation_player)
        sprite_dir = Path(__file__).parents[1] / "assets" / "sprites"
        self._pet_renderer = PetRenderer.from_directory(
            sprite_dir,
            animation_catalog.sprite_names,
            animation_catalog.fallback_sprite_name,
        )
        # Kept as a compatibility view for integrations that inspect the
        # already-loaded sprite mapping.
        self._sprites = self._pet_renderer.sprites
        self.setFixedSize(self.window_size, self.window_size)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self._refresh_pet_identity()

        self._animation_clock = QElapsedTimer()
        self._animation_clock.start()
        self._animation_timer = QTimer(self)
        self._animation_timer.setInterval(80)
        self._animation_timer.timeout.connect(self._advance_animation)
        self._animation_timer.start()

        self._pomodoro_timer = QTimer(self)
        self._pomodoro_timer.setInterval(250)
        self._pomodoro_timer.timeout.connect(self._poll_pomodoro)
        self._pomodoro_timer.start()

        # Backward-compatible alias; new code should use the purpose-specific
        # timers above.
        self._timer = self._animation_timer

    def _tick(self) -> None:
        """Compatibility hook that advances both independent UI clocks once."""

        self._advance_animation()
        self._poll_pomodoro()

    def _advance_animation(self) -> None:
        elapsed_ms = min(1_000, max(0, self._animation_clock.restart()))
        if self._reactions.advance(elapsed_ms):
            self.update()

    def _poll_pomodoro(self) -> None:
        pomodoro_event = self.pomodoro.tick()
        if pomodoro_event != PomodoroEvent.NONE:
            self._close_pomodoro_status()
            self._handle_pomodoro_event(pomodoro_event)
        else:
            self._refresh_pomodoro_status()
        self.update()

    def paintEvent(self, event) -> None:
        del event
        painter = QPainter(self)
        self._pet_renderer.paint(
            painter,
            self._animation_player.current_frame,
            frame_index=self._animation_player.frame_index,
            target_size=self.window_size,
            facing=self.pet.facing,
        )
        if self.pomodoro.timer.is_active:
            self._paint_pomodoro_badge(painter)
        painter.end()

    def _paint_pomodoro_badge(self, painter: QPainter) -> None:
        remaining = self._format_seconds(self.pomodoro.remaining_seconds())
        timer = self.pomodoro.timer
        if timer.status == PomodoroStatus.PAUSED:
            phase_label = "暂停"
            accent = QColor("#e9b44c")
        elif timer.phase == PomodoroPhase.BREAK:
            phase_label = "休息"
            accent = QColor("#55b59f")
        else:
            phase_label = "专注"
            accent = QColor("#e84f38")

        badge = self._pomodoro_badge_rect()
        scale_factor = self.window_size / (self.SPRITE_SIZE * self.DEFAULT_DISPLAY_SCALE)
        shadow = badge.translated(2, 2)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 90))
        painter.drawRect(shadow)
        painter.setBrush(QColor("#201a1d"))
        painter.drawRect(badge)
        inner = badge.adjusted(2, 2, -2, -2)
        painter.setBrush(QColor(44, 35, 39, 238))
        painter.drawRect(inner)
        painter.setBrush(accent)
        painter.drawRect(inner.left(), inner.top(), 5, inner.height())
        painter.setPen(QColor("#fff3e8"))
        painter.setFont(
            QFont("Microsoft YaHei UI", max(7, round(8 * scale_factor)), QFont.Weight.DemiBold)
        )
        painter.drawText(
            inner.adjusted(7, 0, -2, 0),
            Qt.AlignmentFlag.AlignCenter,
            f"{phase_label} {remaining}",
        )

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            if self.pomodoro.timer.is_active and self._pomodoro_badge_rect().contains(
                event.position().toPoint()
            ):
                self._badge_pressed = True
                event.accept()
                return
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self._press_position = event.globalPosition().toPoint()
            self._last_pointer_x = event.globalPosition().toPoint().x()
            self._is_dragging = False

    def mouseMoveEvent(self, event) -> None:
        if (
            self._drag_offset is not None
            and self._press_position is not None
            and event.buttons() & Qt.MouseButton.LeftButton
        ):
            distance = (event.globalPosition().toPoint() - self._press_position).manhattanLength()
            if distance >= QApplication.startDragDistance():
                if not self._is_dragging:
                    self._is_dragging = True
                    self._reactions.on_drag_started()
                    self.update()
                current_x = event.globalPosition().toPoint().x()
                if self._last_pointer_x is not None and current_x != self._last_pointer_x:
                    self.pet.facing = 1 if current_x > self._last_pointer_x else -1
                self._last_pointer_x = current_x
                self.move(event.globalPosition().toPoint() - self._drag_offset)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            if self._badge_pressed:
                self._badge_pressed = False
                if self.pomodoro.timer.is_active:
                    self._show_pomodoro_status()
                event.accept()
                return
            if self._is_dragging:
                self._reactions.on_drag_finished()
            else:
                self._reactions.on_click()
            self._drag_offset = None
            self._press_position = None
            self._last_pointer_x = None
            self._is_dragging = False
            self.update()

    @classmethod
    def _clamp_display_scale(cls, value: float) -> float:
        try:
            numeric_value = float(value)
        except (TypeError, ValueError):
            numeric_value = cls.DEFAULT_DISPLAY_SCALE
        if not math.isfinite(numeric_value):
            numeric_value = cls.DEFAULT_DISPLAY_SCALE
        return min(cls.MAX_DISPLAY_SCALE, max(cls.MIN_DISPLAY_SCALE, numeric_value))

    @classmethod
    def _window_size_for_scale(cls, scale: float) -> int:
        return round(cls.SPRITE_SIZE * scale)

    def _pomodoro_badge_rect(self) -> QRect:
        scale_factor = self.window_size / (self.SPRITE_SIZE * self.DEFAULT_DISPLAY_SCALE)
        width = max(82, round(106 * scale_factor))
        height = max(28, round(34 * scale_factor))
        x = self.window_size - width - max(6, round(8 * scale_factor))
        y = max(4, round(8 * scale_factor))
        return QRect(x, y, width, height)

    def set_display_scale(self, scale: float, *, persist: bool = True) -> None:
        """Resize the pet while keeping its current center on screen."""
        new_scale = self._clamp_display_scale(scale)
        if new_scale == self.display_scale:
            if persist:
                self._preferences.set_float("pet_display_scale", new_scale)
            return

        center = self.frameGeometry().center()
        self.display_scale = new_scale
        self.window_size = self._window_size_for_scale(new_scale)
        self.setFixedSize(self.window_size, self.window_size)
        if self.isVisible():
            center_offset = (self.window_size - 1) // 2
            self.move(center - QPoint(center_offset, center_offset))
        if persist:
            self._preferences.set_float("pet_display_scale", new_scale)
        self.update()

    def _load_pet_name(self) -> str:
        getter = getattr(self._preferences, "get_string", None)
        if not callable(getter):
            return self.DEFAULT_PET_NAME
        value = str(getter("pet_name", self.DEFAULT_PET_NAME)).strip()
        return value[:20] or self.DEFAULT_PET_NAME

    def set_pet_name(self, name: str, *, persist: bool = True) -> None:
        normalized = " ".join(str(name).split()).strip()[:20]
        if not normalized:
            return
        self.pet_name = normalized
        if persist:
            setter = getattr(self._preferences, "set_string", None)
            if callable(setter):
                setter("pet_name", normalized)
        self._refresh_pet_identity()

    def _refresh_pet_identity(self) -> None:
        self.setToolTip(f"{self.pet_name} — 左键互动或拖动，右键打开菜单")
        if self._chat_dialog is not None:
            self._chat_dialog.set_pet_name(self.pet_name)

    def contextMenuEvent(self, event) -> None:
        menu = QMenu(self)
        menu.setStyleSheet(POMODORO_MENU_STYLE)

        pause_action = None
        finish_action = None
        if self.pomodoro.timer.is_active:
            phase_label = "休息" if self.pomodoro.timer.phase == PomodoroPhase.BREAK else "专注"
            time_label = self._format_seconds(self.pomodoro.remaining_seconds())
            status_label = "已暂停" if self.pomodoro.timer.status == PomodoroStatus.PAUSED else "中"
            pomodoro_action = menu.addAction(f"{phase_label}{status_label} · {time_label}")
            pause_label = (
                "继续专注" if self.pomodoro.timer.status == PomodoroStatus.PAUSED else "暂停专注"
            )
            pause_action = menu.addAction(pause_label)
            finish_action = menu.addAction("结束本轮…")
        else:
            pomodoro_action = menu.addAction("开始一轮专注…")

        completed_count = len(self.pomodoro.today_records())
        records_action = menu.addAction(f"今日记录 · {completed_count} 个番茄")
        notes_action = menu.addAction("便签")
        pending_count = len(self.todos.pending())
        todo_action = menu.addAction(f"待办事项 · {pending_count} 项待处理")
        rewards_action = menu.addAction("成长与积分")
        shop_action = menu.addAction("积分商店")
        chat_action = menu.addAction(f"和{self.pet_name}聊天")
        settings_action = menu.addAction("设置…")
        menu.addSeparator()
        sleep_label = "唤醒" if self.pet.state == PetState.SLEEPING else "睡觉"
        sleep_action = menu.addAction(sleep_label)
        menu.addSeparator()
        quit_action = menu.addAction("退出")
        selected = menu.exec(event.globalPos())
        if selected == pomodoro_action:
            if self.pomodoro.timer.is_active:
                self._show_pomodoro_status()
            else:
                self._start_pomodoro()
        elif selected == pause_action:
            self._toggle_pomodoro_pause()
        elif selected == finish_action:
            self._confirm_finish_pomodoro()
        elif selected == records_action:
            self._show_today_records()
        elif selected == notes_action:
            self._show_notes()
        elif selected == todo_action:
            self._show_todos()
        elif selected == rewards_action:
            self._show_rewards()
        elif selected == shop_action:
            self._show_shop()
        elif selected == chat_action:
            self._show_chat()
        elif selected == settings_action:
            self._show_settings()
        elif selected == sleep_action:
            self._reactions.toggle_sleep()
            self.update()
        elif selected == quit_action:
            self.close()
            app = QApplication.instance()
            if app is not None:
                app.quit()
        event.accept()

    def _start_pomodoro(self) -> None:
        dialog = PomodoroSetupDialog(
            self,
            focus_minutes=self.pomodoro.timer.focus_seconds // 60,
            break_minutes=self.pomodoro.timer.break_seconds // 60,
        )
        position_dialog_near(dialog, self)
        dialog.task_input.setFocus()
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        self.pomodoro.start_focus(
            dialog.task_name,
            dialog.focus_minutes,
            dialog.break_minutes,
        )
        self.update()

    def _show_pomodoro_status(self) -> None:
        if not self.pomodoro.timer.is_active:
            return
        if self._pomodoro_status_dialog is None:
            dialog = PomodoroStatusDialog(self)
            dialog.pause_requested.connect(self._toggle_pomodoro_pause)
            dialog.finish_requested.connect(self._confirm_finish_pomodoro)
            self._pomodoro_status_dialog = dialog

        self._pomodoro_status_dialog.show()
        self._refresh_pomodoro_status()
        position_dialog_near(self._pomodoro_status_dialog, self)
        self._pomodoro_status_dialog.raise_()
        self._pomodoro_status_dialog.activateWindow()

    def _refresh_pomodoro_status(self) -> None:
        dialog = self._pomodoro_status_dialog
        if dialog is None or not dialog.isVisible():
            return
        timer = self.pomodoro.timer
        if not timer.is_active:
            dialog.close()
            return
        dialog.update_state(
            timer.phase,
            timer.status,
            timer.task_name,
            self.pomodoro.remaining_seconds(),
            timer.planned_seconds,
            self.pomodoro.remaining_ratio(),
        )

    def _close_pomodoro_status(self) -> None:
        if self._pomodoro_status_dialog is not None:
            self._pomodoro_status_dialog.close()

    def _toggle_pomodoro_pause(self) -> None:
        self.pomodoro.toggle_pause()
        self._refresh_pomodoro_status()
        self.update()

    def _confirm_finish_pomodoro(self) -> None:
        dialog = PomodoroPromptDialog(
            self,
            window_title="结束本轮",
            icon="warning",
            eyebrow="END SESSION",
            title="要结束这轮专注吗？",
            message="当前进度不会计入今日完成记录，你也可以继续坚持一会儿。",
            primary_text="结束本轮",
            secondary_text="继续专注",
            dangerous=True,
        )
        position_dialog_near(dialog, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.pomodoro.reset()
            self._close_pomodoro_status()
            self.update()

    def _show_today_records(self) -> None:
        dialog = PomodoroHistoryDialog(self.pomodoro.today_records(), self)
        position_dialog_near(dialog, self)
        dialog.exec()

    def _show_notes(self) -> None:
        if self._notes_dialog is None:
            dialog = NotesDialog(service=self.notes, parent=self)
            dialog.create_requested.connect(self._create_note)
            dialog.edit_requested.connect(self._edit_note)
            dialog.delete_requested.connect(self._delete_note)
            dialog.pin_requested.connect(self._toggle_note_pin)
            self._notes_dialog = dialog
        else:
            self._notes_dialog.refresh()

        position_dialog_near(self._notes_dialog, self)
        self._notes_dialog.show()
        self._notes_dialog.raise_()
        self._notes_dialog.activateWindow()

    def _create_note(self) -> None:
        editor = NoteEditorDialog(parent=self)
        position_dialog_near(editor, self)
        editor.title_input.setFocus()
        if editor.exec() != QDialog.DialogCode.Accepted:
            return
        self.notes.create(
            editor.note_content,
            title=editor.note_title,
            pinned=editor.pinned,
        )
        if self._notes_dialog is not None:
            self._notes_dialog.refresh()

    def _edit_note(self, note_id: str) -> None:
        note = self.notes.get(note_id)
        if note is None:
            return
        editor = NoteEditorDialog(note, self)
        position_dialog_near(editor, self)
        editor.title_input.setFocus()
        if editor.exec() != QDialog.DialogCode.Accepted:
            return
        self.notes.update(
            note_id,
            title=editor.note_title,
            content=editor.note_content,
            pinned=editor.pinned,
        )
        if self._notes_dialog is not None:
            self._notes_dialog.refresh()

    def _delete_note(self, note_id: str) -> None:
        self.notes.delete(note_id)
        if self._notes_dialog is not None:
            self._notes_dialog.refresh()

    def _toggle_note_pin(self, note_id: str) -> None:
        self.notes.toggle_pin(note_id)
        if self._notes_dialog is not None:
            self._notes_dialog.refresh()

    def _show_todos(self) -> None:
        if self._todo_dialog is None:
            self._todo_dialog = TodoDialog(service=self.todos, parent=self)
            if not self._event_driven_rewards:
                self._todo_dialog.item_toggled.connect(self._on_todo_updated)
        else:
            self._todo_dialog.refresh()
        position_dialog_near(self._todo_dialog, self)
        self._todo_dialog.show()
        self._todo_dialog.raise_()
        self._todo_dialog.activateWindow()

    def _show_rewards(self) -> None:
        if self._rewards_dialog is None:
            self._rewards_dialog = RewardsDialog(self.rewards, parent=self)
        else:
            self._rewards_dialog.refresh()
        position_dialog_near(self._rewards_dialog, self)
        self._rewards_dialog.show()
        self._rewards_dialog.raise_()
        self._rewards_dialog.activateWindow()

    def _show_shop(self) -> None:
        try:
            self.shop.ensure_test_products()
        except OSError:
            pass
        if self._shop_dialog is None:
            self._shop_dialog = ShopDialog(self.shop, parent=self)
        else:
            self._shop_dialog.refresh()
        position_dialog_near(self._shop_dialog, self)
        self._shop_dialog.show()
        self._shop_dialog.raise_()
        self._shop_dialog.activateWindow()

    def _on_todo_updated(self, item: object) -> None:
        if self._event_driven_rewards:
            return
        if not isinstance(item, TodoItem):
            return
        outcome = self.rewards.award_todo_completion(item)
        self._refresh_rewards(outcome)

    def _on_reward_granted(self, event: RewardGranted) -> None:
        self._refresh_rewards(event.outcome)

    def _refresh_rewards(self, outcome: RewardOutcome | None = None) -> None:
        if self._rewards_dialog is not None:
            self._rewards_dialog.refresh()
        if outcome is not None and outcome.awarded:
            summary = self.rewards.summary()
            previous_affection = max(0, summary.affection - outcome.affection)
            leveled_up = summary.level.level > affection_level(previous_affection).level
            self._reactions.on_reward(outcome, leveled_up=leveled_up)
            self.update()
            message = outcome.summary_text()
            self.setToolTip(f"{self.pet_name} · {message}")
            QToolTip.showText(self.mapToGlobal(self.rect().topRight()), message, self)
            QTimer.singleShot(3500, self._refresh_pet_identity)

    def _rename_pet(self) -> None:
        dialog = PetRenameDialog(self.pet_name, self)
        position_dialog_near(dialog, self)
        dialog.name_input.setFocus()
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.set_pet_name(dialog.pet_name)

    def _show_settings(self) -> None:
        if self._ai_settings_dialog is None:
            dialog = AiSettingsDialog(
                self.ai_settings,
                parent=self,
                pet_name=self.pet_name,
                display_scale=self.display_scale,
                display_scale_presets=self.DISPLAY_SCALE_PRESETS,
            )
            dialog.chat_service = self.chat_service
            dialog.settings_saved.connect(self._on_ai_settings_saved)
            dialog.pet_settings_saved.connect(self._on_pet_settings_saved)
            self._ai_settings_dialog = dialog
        else:
            self._ai_settings_dialog.set_pet_preferences(self.pet_name, self.display_scale)
            # Re-read values in case another surface changed them.  The
            # dialog intentionally exposes a small, explicit reload hook.
            loader = getattr(self._ai_settings_dialog, "_load_values", None)
            if callable(loader):
                loader()
        # Apply the work-area cap once before the first show as well.  This
        # prevents a large-font layout from asking Windows for an oversized
        # initial native geometry.  Reposition after ``show`` so any
        # non-client frame reported by the platform is included in the final
        # placement.
        position_dialog_near(self._ai_settings_dialog, self)
        self._ai_settings_dialog.show()
        position_dialog_near(self._ai_settings_dialog, self)
        self._ai_settings_dialog.raise_()
        self._ai_settings_dialog.activateWindow()

    def _show_ai_settings(self) -> None:
        """Backward-compatible entry point used by the chat surface."""

        self._show_settings()

    def _on_pet_settings_saved(self, pet_name: str, display_scale: float) -> None:
        self.set_pet_name(pet_name)
        self.set_display_scale(display_scale)

    def _on_ai_settings_saved(self, _values: object) -> None:
        if self._chat_dialog is not None:
            self._chat_dialog.refresh_connection_status()

    def _show_chat(self) -> None:
        if self._chat_dialog is None:
            dialog = ChatDialog(
                chat_service=self.chat_service,
                parent=self,
                pet_name=self.pet_name,
                tool_executor=self._execute_ai_tool,
            )
            dialog.settings_requested.connect(self._show_settings)
            self._chat_dialog = dialog
        else:
            self._chat_dialog.refresh_connection_status()
        position_dialog_near(self._chat_dialog, self)
        self._chat_dialog.show()
        self._chat_dialog.raise_()
        self._chat_dialog.activateWindow()

    def _execute_ai_tool(self, call: ToolCall) -> ToolResult:
        """Execute a validated chat tool on the Qt GUI thread."""

        arguments = call.arguments
        if call.name == "open_pomodoro":
            if self.pomodoro.timer.is_active:
                self._show_pomodoro_status()
            else:
                self._start_pomodoro()
            return ToolResult(True, "已打开番茄钟界面")
        if call.name == "open_notes":
            self._show_notes()
            return ToolResult(True, "已打开便签界面")
        if call.name == "open_todos":
            self._show_todos()
            return ToolResult(True, "已打开待办界面")
        if call.name == "open_rewards":
            self._show_rewards()
            return ToolResult(True, "已打开成长与积分界面")
        if call.name == "open_shop":
            self._show_shop()
            return ToolResult(True, "已打开积分商店")
        if call.name == "create_note":
            note = self.notes.create(
                str(arguments["content"]),
                title=str(arguments.get("title", "")),
                pinned=bool(arguments.get("pinned", False)),
            )
            if self._notes_dialog is not None:
                self._notes_dialog.refresh()
            return ToolResult(
                True,
                "便签已创建",
                {"note_id": note.id, "title": note.title or "无标题便签"},
            )
        if call.name == "create_todo":
            item = self.todos.create(str(arguments["title"]))
            if self._todo_dialog is not None:
                self._todo_dialog.refresh()
            return ToolResult(
                True,
                "待办已创建",
                {"todo_id": item.id, "title": item.title},
            )
        if call.name == "set_todo_completed":
            requested_title = str(arguments["title"]).strip()
            matches = [
                item
                for item in self.todos.list_all()
                if item.title.casefold() == requested_title.casefold()
            ]
            if not matches:
                return ToolResult(False, f"没有找到标题为“{requested_title}”的待办")
            if len(matches) > 1:
                return ToolResult(False, f"有多条同名待办“{requested_title}”，无法确定要操作哪一条")
            item = self.todos.set_completed(matches[0].id, bool(arguments["completed"]))
            if self._todo_dialog is not None:
                self._todo_dialog.refresh()
            if not self._event_driven_rewards:
                self._refresh_rewards(self.rewards.award_todo_completion(item))
            state = "已完成" if item.completed else "未完成"
            return ToolResult(
                True,
                f"待办已设为{state}",
                {"todo_id": item.id, "title": item.title, "completed": item.completed},
            )
        if call.name == "start_pomodoro":
            if self.pomodoro.timer.is_active:
                return ToolResult(False, "已有一轮番茄钟正在进行，请先结束当前计时")
            self.pomodoro.start_focus(
                str(arguments["task_name"]),
                int(arguments["focus_minutes"]),
                int(arguments["break_minutes"]),
            )
            self.update()
            self._show_pomodoro_status()
            return ToolResult(
                True,
                "番茄钟已启动",
                {
                    "task_name": self.pomodoro.timer.task_name,
                    "focus_minutes": self.pomodoro.timer.focus_seconds // 60,
                    "break_minutes": self.pomodoro.timer.break_seconds // 60,
                },
            )
        return ToolResult(False, f"不支持的内部功能：{call.name}")

    def _handle_pomodoro_event(self, event: PomodoroEvent) -> None:
        if event == PomodoroEvent.BREAK_COMPLETED:
            dialog = PomodoroPromptDialog(
                self,
                window_title="休息结束",
                icon="done",
                eyebrow="BREAK COMPLETE",
                title="休息结束，状态已刷新",
                message="活动一下肩颈，准备好后再开始下一轮。",
                primary_text="知道了",
            )
            position_dialog_near(dialog, self)
            dialog.exec()
            self.pomodoro.reset()
            return

        timer = self.pomodoro.timer
        task_name = timer.task_name or "未命名任务"
        records = self.pomodoro.today_records()
        completed_count = len(records)
        if not self._event_driven_rewards:
            record = self.pomodoro.last_completed_record
            outcome = self.rewards.award_pomodoro_completion(record) if record is not None else None
            self._refresh_rewards(outcome)
        dialog = PomodoroPromptDialog(
            self,
            window_title="专注完成",
            icon="done",
            eyebrow="FOCUS COMPLETE",
            title="这一轮完成得很漂亮",
            message="小红马已经替你记下这次专注，现在可以放松一下。",
            detail=f"{task_name} · {timer.focus_seconds // 60} 分钟\n"
            f"今天已完成 {completed_count} 个番茄",
            primary_text=f"休息 {timer.break_seconds // 60} 分钟",
            secondary_text="稍后再说",
        )
        position_dialog_near(dialog, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.pomodoro.start_break()
        else:
            self.pomodoro.reset()

    def closeEvent(self, event: QCloseEvent) -> None:
        """Close auxiliary floating surfaces together with the pet window."""
        self._animation_timer.stop()
        self._pomodoro_timer.stop()
        for dialog in (
            self._pomodoro_status_dialog,
            self._notes_dialog,
            self._todo_dialog,
            self._rewards_dialog,
            self._shop_dialog,
            self._ai_settings_dialog,
            self._chat_dialog,
        ):
            if dialog is not None:
                dialog.close()
                # Tool windows can remain visible until their close event is
                # processed; hide explicitly so quitting never leaves a
                # floating panel behind the pet.
                dialog.hide()
        client = self._chat_client
        if client is not None:
            close = getattr(client, "close", None)
            if callable(close):
                close()
        self.events.unsubscribe(RewardGranted, self._on_reward_granted)
        close_rewards = getattr(self.rewards, "close", None)
        if callable(close_rewards):
            close_rewards()
        super().closeEvent(event)

    @staticmethod
    def _format_seconds(seconds: int) -> str:
        minutes, remainder = divmod(max(0, seconds), 60)
        return f"{minutes:02d}:{remainder:02d}"
