from collections.abc import Sequence

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from pixel_pet.pomodoro.model import PomodoroPhase, PomodoroStatus
from pixel_pet.pomodoro.repository import PomodoroRecord
from pixel_pet.ui.pomodoro_style import POMODORO_STYLE


def _label(text: str, object_name: str | None = None) -> QLabel:
    widget = QLabel(text)
    if object_name is not None:
        widget.setObjectName(object_name)
    return widget


def _button(text: str, object_name: str) -> QPushButton:
    widget = QPushButton(text)
    widget.setObjectName(object_name)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    return widget


def _repolish(widget: QWidget) -> None:
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()


class PixelHeroIcon(QWidget):
    """Small code-drawn icon that does not depend on platform emoji fonts."""

    def __init__(self, kind: str) -> None:
        super().__init__()
        self.kind = kind
        self.setObjectName("heroIcon")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedSize(50, 50)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        painter.setPen(QPen(QColor("#fff3e8"), 3))

        if self.kind == "done":
            painter.drawLine(14, 25, 22, 33)
            painter.drawLine(22, 33, 37, 16)
        elif self.kind == "warning":
            painter.drawLine(25, 13, 25, 30)
            painter.drawRect(23, 36, 4, 4)
        elif self.kind == "chat":
            # One speech bubble with text lines keeps the chat identity clear
            # at the small, deliberately pixelated hero-icon size.
            painter.drawRect(10, 14, 30, 23)
            painter.drawLine(16, 37, 13, 41)
            painter.drawLine(13, 41, 23, 37)
            painter.drawLine(17, 21, 33, 21)
            painter.drawLine(17, 27, 29, 27)
            painter.drawLine(17, 33, 25, 33)
        elif self.kind == "settings":
            # A compact eight-tooth gear, drawn with crisp blocks so it
            # remains recognizable without relying on a symbol font.
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#fff3e8"))
            painter.drawRect(21, 9, 8, 7)
            painter.drawRect(21, 34, 8, 7)
            painter.drawRect(9, 21, 7, 8)
            painter.drawRect(34, 21, 7, 8)
            painter.drawRect(13, 13, 8, 8)
            painter.drawRect(29, 13, 8, 8)
            painter.drawRect(13, 29, 8, 8)
            painter.drawRect(29, 29, 8, 8)
            painter.drawEllipse(14, 14, 22, 22)
            painter.setBrush(QColor("#e84f38"))
            painter.drawEllipse(22, 22, 6, 6)
        elif self.kind == "growth":
            painter.drawRect(22, 11, 7, 7)
            painter.drawRect(18, 18, 15, 7)
            painter.drawRect(15, 25, 21, 7)
            painter.drawRect(11, 32, 29, 7)
            painter.drawLine(25, 13, 25, 36)
        elif self.kind == "history":
            for y in (16, 24, 32):
                painter.drawRect(13, y, 3, 3)
                painter.drawLine(21, y + 1, 37, y + 1)
        else:
            painter.drawRect(14, 13, 22, 24)
            painter.drawLine(25, 18, 25, 26)
            painter.drawLine(25, 26, 31, 30)
        painter.end()


class DialogHeader(QFrame):
    """A compact drag handle for the frameless transparent dialogs."""

    def __init__(self) -> None:
        super().__init__()
        self._drag_offset: QPoint | None = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            window = self.window()
            self._drag_offset = event.globalPosition().toPoint() - window.frameGeometry().topLeft()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.window().move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = None
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            event.accept()
            return
        super().mouseReleaseEvent(event)


class PixelCloseButton(QPushButton):
    """Code-drawn close glyph so the transparent chrome is font-independent."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("windowCloseButton")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("关闭")
        self.setFixedSize(28, 28)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        painter.setPen(QPen(QColor("#fff3e8"), 2))
        painter.drawLine(9, 9, 19, 19)
        painter.drawLine(19, 9, 9, 19)
        painter.end()


class PomodoroDialog(QDialog):
    """Shared visual shell for every Pomodoro surface."""

    def __init__(self, parent=None, *, title: str, minimum_width: int = 410) -> None:
        super().__init__(parent)
        self.setObjectName("pomodoroDialog")
        self.setWindowTitle(title)
        self.setWindowFlags(
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setAutoFillBackground(False)
        self.setMinimumWidth(minimum_width)
        self.setStyleSheet(POMODORO_STYLE)

    def hero(self, icon: str, eyebrow: str, title: str, subtitle: str) -> QFrame:
        card = DialogHeader()
        card.setObjectName("heroCard")

        icon_widget = PixelHeroIcon(icon)
        icon_widget.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

        eyebrow_label = _label(eyebrow, "eyebrow")
        title_label = _label(title, "dialogTitle")
        subtitle_label = _label(subtitle, "dialogSubtitle")
        subtitle_label.setWordWrap(True)
        for label in (eyebrow_label, title_label, subtitle_label):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

        copy_layout = QVBoxLayout()
        copy_layout.setContentsMargins(0, 0, 0, 0)
        copy_layout.setSpacing(3)
        copy_layout.addWidget(eyebrow_label)
        copy_layout.addWidget(title_label)
        copy_layout.addWidget(subtitle_label)

        layout = QHBoxLayout(card)
        layout.setContentsMargins(16, 15, 18, 15)
        layout.setSpacing(14)
        layout.addWidget(icon_widget, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(copy_layout, 1)
        close_button = PixelCloseButton()
        close_button.clicked.connect(self.reject)
        layout.addWidget(close_button, 0, Qt.AlignmentFlag.AlignTop)
        return card


class PomodoroSetupDialog(PomodoroDialog):
    """Collect one focus session without owning any timer state."""

    PRESET_MINUTES = (15, 25, 45, 60)

    def __init__(
        self,
        parent=None,
        *,
        focus_minutes: int = 25,
        break_minutes: int = 5,
    ) -> None:
        super().__init__(parent, title="开始番茄专注", minimum_width=430)

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 22, 22, 20)
        root.setSpacing(15)
        root.addWidget(
            self.hero(
                "focus",
                "FOCUS WITH ME",
                "开始一轮专注",
                "定下一个小目标，小红马会安静陪你完成。",
            )
        )

        content = QFrame()
        content.setObjectName("contentCard")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(17, 16, 17, 17)
        content_layout.setSpacing(10)

        content_layout.addWidget(_label("这轮要完成什么？", "fieldLabel"))
        self.task_input = QLineEdit()
        self.task_input.setPlaceholderText("例如：完成项目文档（可不填）")
        self.task_input.setClearButtonEnabled(True)
        self.task_input.setMaxLength(80)
        content_layout.addWidget(self.task_input)
        content_layout.addSpacing(5)

        timing_layout = QHBoxLayout()
        timing_layout.setSpacing(10)

        focus_column = QVBoxLayout()
        focus_column.setSpacing(6)
        focus_column.addWidget(_label("专注时长", "fieldLabel"))
        self.focus_input = self._minutes_input(focus_minutes, minimum=1, maximum=180)
        focus_column.addWidget(self.focus_input)

        break_column = QVBoxLayout()
        break_column.setSpacing(6)
        break_column.addWidget(_label("休息时长", "fieldLabel"))
        self.break_input = self._minutes_input(break_minutes, minimum=1, maximum=60)
        break_column.addWidget(self.break_input)

        timing_layout.addLayout(focus_column, 1)
        timing_layout.addLayout(break_column, 1)
        content_layout.addLayout(timing_layout)
        content_layout.addSpacing(4)

        content_layout.addWidget(_label("快速选择", "helperText"))
        preset_layout = QHBoxLayout()
        preset_layout.setSpacing(7)
        self._preset_buttons: dict[int, QPushButton] = {}
        for minutes in self.PRESET_MINUTES:
            preset = _button(f"{minutes} 分钟", "presetButton")
            preset.setCheckable(True)
            preset.clicked.connect(
                lambda checked=False, value=minutes: self.focus_input.setValue(value)
            )
            preset_layout.addWidget(preset)
            self._preset_buttons[minutes] = preset
        content_layout.addLayout(preset_layout)
        content_layout.addSpacing(3)
        content_layout.addWidget(
            _label("开始后可在宠物右键菜单中暂停、继续或结束本轮。", "helperText")
        )

        root.addWidget(content)

        button_layout = QHBoxLayout()
        button_layout.setSpacing(9)
        button_layout.addStretch()
        cancel_button = _button("取消", "secondaryButton")
        cancel_button.clicked.connect(self.reject)
        start_button = _button("开始专注", "primaryButton")
        start_button.setDefault(True)
        start_button.clicked.connect(self.accept)
        button_layout.addWidget(cancel_button)
        button_layout.addWidget(start_button)
        root.addLayout(button_layout)

        self.focus_input.valueChanged.connect(self._sync_presets)
        self._sync_presets(self.focus_input.value())

    @property
    def task_name(self) -> str:
        return self.task_input.text().strip()

    @property
    def focus_minutes(self) -> int:
        return self.focus_input.value()

    @property
    def break_minutes(self) -> int:
        return self.break_input.value()

    def _sync_presets(self, value: int) -> None:
        for minutes, button in self._preset_buttons.items():
            button.setChecked(minutes == value)

    @staticmethod
    def _minutes_input(value: int, *, minimum: int, maximum: int) -> QSpinBox:
        input_widget = QSpinBox()
        input_widget.setRange(minimum, maximum)
        input_widget.setValue(value)
        input_widget.setSingleStep(5)
        input_widget.setSuffix(" 分钟")
        return input_widget


class PetRenameDialog(PomodoroDialog):
    """Collect a short display name for the desktop pet."""

    def __init__(self, current_name: str, parent=None) -> None:
        super().__init__(parent, title="给宠物重命名", minimum_width=410)

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 22, 22, 20)
        root.setSpacing(14)
        root.addWidget(
            self.hero(
                "focus",
                "PET NAME",
                "给宠物起个名字",
                "这个名字会显示在聊天入口、聊天回复和桌面提示中。",
            )
        )

        content = QFrame()
        content.setObjectName("contentCard")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(16, 14, 16, 16)
        content_layout.setSpacing(8)
        content_layout.addWidget(_label("宠物名称", "fieldLabel"))
        self.name_input = QLineEdit(current_name)
        self.name_input.setPlaceholderText("例如：小红马")
        self.name_input.setClearButtonEnabled(True)
        self.name_input.setMaxLength(20)
        self.name_input.selectAll()
        content_layout.addWidget(self.name_input)
        content_layout.addWidget(_label("支持 1—20 个字符，首尾空格会自动去除。", "helperText"))
        root.addWidget(content)

        buttons = QHBoxLayout()
        buttons.setSpacing(9)
        buttons.addStretch()
        cancel_button = _button("取消", "secondaryButton")
        cancel_button.clicked.connect(self.reject)
        self.save_button = _button("保存名称", "primaryButton")
        self.save_button.setDefault(True)
        self.save_button.clicked.connect(self._accept_if_valid)
        buttons.addWidget(cancel_button)
        buttons.addWidget(self.save_button)
        root.addLayout(buttons)

        self.name_input.textChanged.connect(
            lambda text: self.save_button.setEnabled(bool(text.strip()))
        )

    @property
    def pet_name(self) -> str:
        return self.name_input.text().strip()

    def _accept_if_valid(self) -> None:
        if self.pet_name:
            self.accept()


class PomodoroStatusDialog(PomodoroDialog):
    pause_requested = Signal()
    finish_requested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent, title="番茄钟状态", minimum_width=390)
        self.setWindowModality(Qt.WindowModality.NonModal)

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 22, 22, 20)
        root.setSpacing(14)
        root.addWidget(
            self.hero("focus", "FOCUS SESSION", "正在陪你专注", "不用赶，保持自己的节奏。")
        )

        timer_card = QFrame()
        timer_card.setObjectName("contentCard")
        timer_layout = QVBoxLayout(timer_card)
        timer_layout.setContentsMargins(18, 16, 18, 18)
        timer_layout.setSpacing(8)

        phase_row = QHBoxLayout()
        self.phase_badge = _label("专注中", "phaseBadge")
        self.phase_badge.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.status_caption = _label("保持节奏", "mutedText")
        phase_row.addWidget(self.phase_badge)
        phase_row.addStretch()
        phase_row.addWidget(self.status_caption)
        timer_layout.addLayout(phase_row)

        self.timer_value = _label("25:00", "timerValue")
        self.timer_value.setAlignment(Qt.AlignmentFlag.AlignCenter)
        timer_layout.addWidget(self.timer_value)

        self.progress = QProgressBar()
        self.progress.setRange(0, 1000)
        self.progress.setTextVisible(False)
        timer_layout.addWidget(self.progress)
        root.addWidget(timer_card)

        task_card = QFrame()
        task_card.setObjectName("contentCard")
        task_layout = QVBoxLayout(task_card)
        task_layout.setContentsMargins(16, 13, 16, 14)
        task_layout.setSpacing(4)
        task_layout.addWidget(_label("本轮任务", "mutedText"))
        self.task_value = _label("未命名任务", "taskValue")
        self.task_value.setWordWrap(True)
        task_layout.addWidget(self.task_value)
        root.addWidget(task_card)

        button_layout = QHBoxLayout()
        button_layout.setSpacing(8)
        close_button = _button("收起", "secondaryButton")
        close_button.clicked.connect(self.close)
        finish_button = _button("结束本轮", "dangerButton")
        finish_button.clicked.connect(self.finish_requested.emit)
        self.pause_button = _button("暂停专注", "primaryButton")
        self.pause_button.clicked.connect(self.pause_requested.emit)
        button_layout.addWidget(close_button)
        button_layout.addStretch()
        button_layout.addWidget(finish_button)
        button_layout.addWidget(self.pause_button)
        root.addLayout(button_layout)

    def update_state(
        self,
        phase: PomodoroPhase,
        status: PomodoroStatus,
        task_name: str,
        remaining_seconds: int,
        planned_seconds: int,
        remaining_ratio: float | None = None,
    ) -> None:
        is_paused = status == PomodoroStatus.PAUSED
        if is_paused:
            phase_property = "paused"
            phase_label = "已暂停"
            caption = "时间已为你停住"
        elif phase == PomodoroPhase.BREAK:
            phase_property = "break"
            phase_label = "休息中"
            caption = "起来活动一下吧"
        else:
            phase_property = "focus"
            phase_label = "专注中"
            caption = "保持节奏"

        for widget in (self.phase_badge, self.progress):
            widget.setProperty("phase", phase_property)
            _repolish(widget)

        minutes, seconds = divmod(max(0, remaining_seconds), 60)
        if remaining_ratio is None:
            remaining_ratio = remaining_seconds / max(1, planned_seconds)
        progress_value = round(min(1.0, max(0.0, remaining_ratio)) * 1000)
        self.phase_badge.setText(phase_label)
        self.status_caption.setText(caption)
        self.timer_value.setText(f"{minutes:02d}:{seconds:02d}")
        self.progress.setValue(progress_value)
        self.task_value.setText(task_name or "未命名任务")
        self.pause_button.setText("继续专注" if is_paused else "暂停专注")


class PomodoroPromptDialog(PomodoroDialog):
    def __init__(
        self,
        parent=None,
        *,
        window_title: str,
        icon: str,
        eyebrow: str,
        title: str,
        message: str,
        primary_text: str,
        secondary_text: str | None = None,
        detail: str | None = None,
        dangerous: bool = False,
    ) -> None:
        super().__init__(parent, title=window_title, minimum_width=400)

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 22, 22, 20)
        root.setSpacing(14)
        root.addWidget(self.hero(icon, eyebrow, title, message))

        if detail:
            detail_card = QFrame()
            detail_card.setObjectName("contentCard")
            detail_layout = QVBoxLayout(detail_card)
            detail_layout.setContentsMargins(16, 13, 16, 13)
            detail_label = _label(detail, "taskValue")
            detail_label.setWordWrap(True)
            detail_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            detail_layout.addWidget(detail_label)
            root.addWidget(detail_card)

        button_layout = QHBoxLayout()
        button_layout.setSpacing(9)
        button_layout.addStretch()
        secondary_button = None
        if secondary_text is not None:
            secondary_button = _button(secondary_text, "secondaryButton")
            secondary_button.clicked.connect(self.reject)
            button_layout.addWidget(secondary_button)
        primary_name = "dangerButton" if dangerous else "primaryButton"
        primary_button = _button(primary_text, primary_name)
        primary_button.clicked.connect(self.accept)
        button_layout.addWidget(primary_button)
        root.addLayout(button_layout)

        if dangerous and secondary_button is not None:
            secondary_button.setDefault(True)
        else:
            primary_button.setDefault(True)


class PomodoroHistoryDialog(PomodoroDialog):
    def __init__(self, records: Sequence[PomodoroRecord], parent=None) -> None:
        super().__init__(parent, title="今日专注记录", minimum_width=430)

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 22, 22, 20)
        root.setSpacing(14)
        root.addWidget(
            self.hero("history", "TODAY'S FOCUS", "今日专注记录", "每一个完成的小目标都算数。")
        )

        total_minutes = sum(record.planned_seconds for record in records) // 60
        summary_layout = QHBoxLayout()
        summary_layout.setSpacing(10)
        summary_layout.addWidget(self._summary_card("完成番茄", f"{len(records)} 个"))
        summary_layout.addWidget(self._summary_card("累计专注", f"{total_minutes} 分钟"))
        root.addLayout(summary_layout)

        history_list_card = QFrame()
        history_list_card.setObjectName("historyListCard")
        history_list_layout = QVBoxLayout(history_list_card)
        history_list_layout.setContentsMargins(12, 12, 12, 12)
        history_list_layout.setSpacing(8)
        history_list_layout.addWidget(_label("最近完成", "cardTitle"))
        if records:
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setMinimumHeight(190)
            scroll.setMaximumHeight(270)
            scroll_content = QWidget()
            records_layout = QVBoxLayout(scroll_content)
            records_layout.setContentsMargins(0, 0, 4, 0)
            records_layout.setSpacing(8)
            for record in reversed(records[-8:]):
                records_layout.addWidget(self._record_row(record))
            records_layout.addStretch()
            scroll.setWidget(scroll_content)
            history_list_layout.addWidget(scroll)
        else:
            empty_layout = QVBoxLayout()
            empty_layout.setContentsMargins(6, 12, 6, 12)
            empty_title = _label("今天还没有完成番茄", "taskValue")
            empty_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty_hint = _label("从一个 15 分钟的小目标开始吧。", "mutedText")
            empty_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty_layout.addWidget(empty_title)
            empty_layout.addWidget(empty_hint)
            history_list_layout.addLayout(empty_layout)
        root.addWidget(history_list_card)

    @staticmethod
    def _summary_card(title: str, value: str) -> QFrame:
        card = QFrame()
        card.setObjectName("summaryCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(15, 13, 15, 14)
        layout.setSpacing(2)
        layout.addWidget(_label(title, "mutedText"))
        layout.addWidget(_label(value, "summaryValue"))
        return card

    @staticmethod
    def _record_row(record: PomodoroRecord) -> QFrame:
        row = QFrame()
        row.setObjectName("recordRow")
        layout = QHBoxLayout(row)
        layout.setContentsMargins(14, 11, 14, 11)
        layout.setSpacing(12)

        copy_layout = QVBoxLayout()
        copy_layout.setContentsMargins(0, 0, 0, 0)
        copy_layout.setSpacing(2)
        task = _label(record.task_name or "未命名任务", "taskValue")
        task.setWordWrap(True)
        started_at = record.started_at.astimezone().strftime("%H:%M")
        copy_layout.addWidget(task)
        copy_layout.addWidget(_label(f"{started_at} 开始", "mutedText"))

        duration = _label(f"{record.planned_seconds // 60} 分钟", "cardTitle")
        layout.addLayout(copy_layout, 1)
        layout.addWidget(duration, 0, Qt.AlignmentFlag.AlignVCenter)
        return row


def position_dialog_near(dialog: QDialog, anchor: QWidget, margin: int = 14) -> None:
    """Place a dialog beside the pet and keep it inside the current screen."""
    screen = anchor.screen()
    if screen is None:
        return

    available = screen.availableGeometry()
    if bool(dialog.property("fitToScreen")):
        # High-DPI Windows can add a non-client frame after the first show.
        # Reserve a conservative amount of headroom in *Qt logical pixels*
        # and let the scrollable surface absorb the remaining height.  Using
        # the work area minus only the dialog margin is enough for most
        # windows, but can leave a requested geometry exactly at the edge of
        # the monitor and trigger QWindowsWindow::setGeometry warnings.
        handle = dialog.windowHandle()
        frame_margins = handle.frameMargins() if handle is not None else None
        frame_width = 0
        frame_height = 0
        if frame_margins is not None:
            frame_width = frame_margins.left() + frame_margins.right()
            frame_height = frame_margins.top() + frame_margins.bottom()
        # The handle is unavailable when a dialog is positioned before its
        # first show. Keep a larger fallback for that case; it is harmless on
        # normal displays and prevents the first native geometry negotiation
        # from landing on the exact work-area boundary.
        frame_width = max(frame_width, 32)
        frame_height = max(frame_height, 48)
        max_width = max(320, available.width() - (margin * 2) - frame_width)
        max_height = max(320, available.height() - (margin * 2) - frame_height)

        # A previously displayed dialog may retain a smaller maximum size,
        # while a large-font layout may report a minimum larger than the
        # safe work area.  Fit-to-screen surfaces are explicitly scrollable,
        # so lower only the explicit height constraint in that exceptional
        # case instead of asking Windows for an impossible minimum track size.
        if dialog.minimumHeight() > max_height:
            dialog.setMinimumHeight(max_height)
        if dialog.minimumWidth() > max_width:
            dialog.setMinimumWidth(max_width)
        dialog.setMaximumSize(max_width, max_height)
    dialog.adjustSize()
    if bool(dialog.property("fitToScreen")):
        # ``adjustSize`` may still return a stale size after a stylesheet or
        # font change. Clamp the client size once more before moving it.
        target_width = max(dialog.minimumWidth(), min(dialog.width(), max_width))
        target_height = max(dialog.minimumHeight(), min(dialog.height(), max_height))
        dialog.resize(target_width, target_height)
    anchor_geometry = anchor.frameGeometry()
    width = dialog.width()
    height = dialog.height()

    right_x = anchor_geometry.right() + margin
    left_x = anchor_geometry.left() - width - margin
    x = right_x if right_x + width <= available.right() else left_x
    x = max(available.left() + margin, min(x, available.right() - width - margin))

    centered_y = anchor_geometry.center().y() - height // 2
    y = max(
        available.top() + margin,
        min(centered_y, available.bottom() - height - margin),
    )
    dialog.move(x, y)
