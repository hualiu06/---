import math
from pathlib import Path

from PySide6.QtCore import QPoint, QRect, Qt, QTimer
from PySide6.QtGui import QCloseEvent, QColor, QFont, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QDialog, QMenu, QWidget

from pixel_pet.ai.client import ChatClient
from pixel_pet.ai.openai_compatible import OpenAICompatibleClient
from pixel_pet.ai.service import ChatService
from pixel_pet.ai.settings import AiSettingsService
from pixel_pet.config import settings
from pixel_pet.notes.repository import JsonNoteRepository
from pixel_pet.notes.service import NotesService
from pixel_pet.pet.state import PetModel, PetState
from pixel_pet.pomodoro.model import PomodoroPhase, PomodoroStatus
from pixel_pet.pomodoro.repository import JsonPomodoroRepository
from pixel_pet.pomodoro.service import PomodoroEvent, PomodoroService
from pixel_pet.preferences import JsonPreferences, Preferences
from pixel_pet.todo.repository import JsonTodoRepository
from pixel_pet.todo.service import TodoService
from pixel_pet.ui.ai_settings_dialog import AiSettingsDialog
from pixel_pet.ui.chat_dialog import ChatDialog
from pixel_pet.ui.notes_dialog import NoteEditorDialog, NotesDialog
from pixel_pet.ui.pomodoro_dialog import (
    PomodoroHistoryDialog,
    PomodoroPromptDialog,
    PomodoroSetupDialog,
    PomodoroStatusDialog,
    position_dialog_near,
)
from pixel_pet.ui.pomodoro_style import POMODORO_MENU_STYLE
from pixel_pet.ui.todo_dialog import TodoDialog


class PetWindow(QWidget):
    """Transparent desktop-pet window driven by reference-derived pixel sprites."""

    SPRITE_SIZE = 128
    DEFAULT_DISPLAY_SCALE = 2.0
    DISPLAY_SCALE = DEFAULT_DISPLAY_SCALE
    WINDOW_SIZE = round(SPRITE_SIZE * DEFAULT_DISPLAY_SCALE)
    MIN_DISPLAY_SCALE = 1.25
    MAX_DISPLAY_SCALE = 3.0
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
        ai_settings: AiSettingsService | None = None,
        chat_client: ChatClient | None = None,
        chat_service: ChatService | None = None,
    ) -> None:
        super().__init__()
        self.pet = PetModel()
        self.pomodoro = pomodoro or PomodoroService(
            JsonPomodoroRepository(settings.data_dir / "pomodoro_history.json")
        )
        self.notes = notes or NotesService(JsonNoteRepository(settings.data_dir / "notes.json"))
        self.todos = todos or TodoService(JsonTodoRepository(settings.data_dir / "todos.json"))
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
        self._drag_offset: QPoint | None = None
        self._press_position: QPoint | None = None
        self._is_dragging = False
        self._badge_pressed = False
        self._pomodoro_status_dialog: PomodoroStatusDialog | None = None
        self._notes_dialog: NotesDialog | None = None
        self._todo_dialog: TodoDialog | None = None
        self._ai_settings_dialog: AiSettingsDialog | None = None
        self._chat_dialog: ChatDialog | None = None
        self._sprites = self._load_sprites()
        self.setFixedSize(self.window_size, self.window_size)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setToolTip("小红马 — 左键互动或拖动，右键打开菜单")

        self._timer = QTimer(self)
        self._timer.setInterval(180)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    @staticmethod
    def _load_sprites() -> dict[str, QPixmap]:
        sprite_dir = Path(__file__).parents[1] / "assets" / "sprites"
        names = (*PetModel.IDLE_SPRITES, *PetModel.INTERACTION_SPRITES, "drag_angry", "sleep")
        sprites = {name: QPixmap(str(sprite_dir / f"{name}.png")) for name in names}
        missing = [name for name, sprite in sprites.items() if sprite.isNull()]
        if missing:
            raise RuntimeError(f"Missing desktop-pet sprites: {', '.join(missing)}")
        return sprites

    def _tick(self) -> None:
        self.pet.tick()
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
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        sprite = self._sprites[self.pet.sprite_name]
        scale_factor = self.window_size / (self.SPRITE_SIZE * self.DEFAULT_DISPLAY_SCALE)
        bob = 0
        if self.pet.state == PetState.IDLE:
            bob = round(-4 * scale_factor) if self.pet.frame == 1 else 0
        elif self.pet.state == PetState.SLEEPING:
            bob = round(3 * scale_factor) if self.pet.frame in (2, 3) else 0
        elif self.pet.state == PetState.INTERACTING:
            bob = round(-8 * scale_factor) if self.pet.frame in (1, 2) else 0
        painter.drawPixmap(0, bob, self.window_size, self.window_size, sprite)
        if self.pet.state == PetState.INTERACTING and self.pet.sprite_name == "click_love":
            self._paint_hearts(painter)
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

    def _paint_hearts(self, painter: QPainter) -> None:
        scale_factor = self.window_size / (self.SPRITE_SIZE * self.DEFAULT_DISPLAY_SCALE)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#ff385c"))
        pulse = 1 if self.pet.frame in (1, 2) else 0
        for original_x, original_y in ((32, 66), (197, 56), (210, 117)):
            x = round(original_x * scale_factor)
            y = round(original_y * scale_factor)
            unit = max(2, round((4 + pulse) * scale_factor))
            painter.drawRect(x, y, unit * 2, unit)
            painter.drawRect(x + unit * 3, y, unit * 2, unit)
            painter.drawRect(x, y + unit, unit * 5, unit)
            painter.drawRect(x + unit, y + unit * 2, unit * 3, unit)
            painter.drawRect(x + unit * 2, y + unit * 3, unit, unit)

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
                    self.pet.start_drag()
                    self.update()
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
                self.pet.finish_drag()
            else:
                self.pet.interact()
            self._drag_offset = None
            self._press_position = None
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
        chat_action = menu.addAction("和小红马聊天")
        ai_settings_action = menu.addAction("AI 设置")
        size_menu = menu.addMenu("宠物大小")
        size_actions: dict[object, float] = {}
        for label, scale in self.DISPLAY_SCALE_PRESETS:
            size_action = size_menu.addAction(label)
            size_action.setCheckable(True)
            size_action.setChecked(abs(self.display_scale - scale) < 0.01)
            size_actions[size_action] = scale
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
        elif selected == chat_action:
            self._show_chat()
        elif selected == ai_settings_action:
            self._show_ai_settings()
        elif selected in size_actions:
            self.set_display_scale(size_actions[selected])
        elif selected == sleep_action:
            self.pet.toggle_sleep()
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
        else:
            self._todo_dialog.refresh()
        position_dialog_near(self._todo_dialog, self)
        self._todo_dialog.show()
        self._todo_dialog.raise_()
        self._todo_dialog.activateWindow()

    def _show_ai_settings(self) -> None:
        if self._ai_settings_dialog is None:
            dialog = AiSettingsDialog(self.ai_settings, parent=self)
            dialog.chat_service = self.chat_service
            dialog.settings_saved.connect(self._on_ai_settings_saved)
            self._ai_settings_dialog = dialog
        else:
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

    def _on_ai_settings_saved(self, _values: object) -> None:
        if self._chat_dialog is not None:
            self._chat_dialog.refresh_connection_status()

    def _show_chat(self) -> None:
        if self._chat_dialog is None:
            dialog = ChatDialog(chat_service=self.chat_service, parent=self)
            dialog.settings_requested.connect(self._show_ai_settings)
            self._chat_dialog = dialog
        else:
            self._chat_dialog.refresh_connection_status()
        position_dialog_near(self._chat_dialog, self)
        self._chat_dialog.show()
        self._chat_dialog.raise_()
        self._chat_dialog.activateWindow()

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
        completed_count = len(self.pomodoro.today_records())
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
        self._timer.stop()
        for dialog in (
            self._pomodoro_status_dialog,
            self._notes_dialog,
            self._todo_dialog,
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
        super().closeEvent(event)

    @staticmethod
    def _format_seconds(seconds: int) -> str:
        minutes, remainder = divmod(max(0, seconds), 60)
        return f"{minutes:02d}:{remainder:02d}"
