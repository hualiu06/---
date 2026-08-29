"""Transparent, pixel-pet themed todo list dialog.

The dialog can be used in two modes:

* Pass a :class:`~pixel_pet.todo.service.TodoService` with ``service=`` (or
  as the first positional argument) for a ready-to-use persistent list.
* Pass an initial sequence of :class:`~pixel_pet.todo.model.TodoItem` objects
  without a service when the host application wants to own persistence.  CRUD
  signals are emitted in that mode and the dialog still remains fully usable.

No main-window code is imported here, so integrations can add a context-menu
entry without creating a dependency cycle.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from uuid import uuid4

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from pixel_pet.todo.model import TodoItem
from pixel_pet.todo.service import TodoService
from pixel_pet.ui.pomodoro_dialog import PomodoroDialog, _button, _label
from pixel_pet.ui.pomodoro_style import POMODORO_STYLE

TODO_STYLE = """
QFrame#todoRow {
    background-color: rgba(44, 35, 39, 232);
    border: 1px solid #46373c;
    border-radius: 11px;
}

QFrame#todoListCard {
    background-color: rgba(44, 35, 39, 232);
    border: 1px solid #46373c;
    border-radius: 12px;
}

QFrame#todoRow:hover {
    background-color: rgba(55, 42, 47, 238);
    border-color: #76545b;
}

QFrame#todoRow[completed="true"] {
    background-color: rgba(39, 35, 38, 218);
    border-color: #4d4548;
}

QCheckBox#todoCheck {
    color: #fff3e8;
    spacing: 8px;
}

QCheckBox#todoCheck::indicator {
    width: 19px;
    height: 19px;
    border-radius: 6px;
    background-color: rgba(36, 29, 32, 232);
    border: 1px solid #80636a;
}

QCheckBox#todoCheck::indicator:hover {
    border-color: #e86550;
    background-color: #38282b;
}

QCheckBox#todoCheck::indicator:checked {
    background-color: #e84f38;
    border-color: #ff8069;
}

QLabel#todoTitle {
    color: #fff3e8;
    font-size: 14px;
    font-weight: 700;
}

QLabel#todoTitle[completed="true"] {
    color: #9e8f8f;
}

QLabel#todoMeta, QLabel#todoStats {
    color: #bfaeaa;
    font-size: 12px;
}

QPushButton#todoDeleteButton {
    min-width: 28px;
    max-width: 28px;
    min-height: 28px;
    max-height: 28px;
    padding: 0;
    color: #bfaeaa;
    background-color: transparent;
    border: 1px solid transparent;
    border-radius: 7px;
    font-size: 17px;
    font-weight: 600;
}

QPushButton#todoDeleteButton:hover {
    color: #fff3e8;
    background-color: #74342f;
    border-color: #e86550;
}

QPushButton#todoFilterButton {
    min-height: 31px;
    padding: 0 12px;
    color: #cdbbb6;
    background-color: #272023;
    border: 1px solid #4c3d42;
    border-radius: 8px;
    font-size: 12px;
    font-weight: 700;
}

QPushButton#todoFilterButton:hover {
    color: #fff3e8;
    border-color: #a75c51;
    background-color: #38282b;
}

QPushButton#todoFilterButton:checked {
    color: #fff3e8;
    background-color: #6c302c;
    border-color: #e86550;
}

QFrame#todoEmptyCard {
    background-color: rgba(44, 35, 39, 210);
    border: 1px dashed #604b51;
    border-radius: 11px;
}
"""


def _repolish(widget: QWidget) -> None:
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()


class TodoItemRow(QFrame):
    """A compact row with completion checkbox and delete affordance."""

    toggled = Signal(str, bool)
    delete_requested = Signal(str)

    def __init__(self, item: TodoItem, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("todoRow")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._item = item

        layout = QHBoxLayout(self)
        layout.setContentsMargins(11, 8, 8, 8)
        layout.setSpacing(9)

        self.checkbox = QCheckBox()
        self.checkbox.setObjectName("todoCheck")
        self.checkbox.setCursor(Qt.CursorShape.PointingHandCursor)
        self.checkbox.setAccessibleName("完成待办")
        self.checkbox.stateChanged.connect(self._on_state_changed)
        layout.addWidget(self.checkbox, 0, Qt.AlignmentFlag.AlignTop)

        copy = QVBoxLayout()
        copy.setContentsMargins(0, 0, 0, 0)
        copy.setSpacing(2)
        self.title_label = QLabel()
        self.title_label.setObjectName("todoTitle")
        self.title_label.setWordWrap(True)
        self.title_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        copy.addWidget(self.title_label)
        self.meta_label = QLabel()
        self.meta_label.setObjectName("todoMeta")
        copy.addWidget(self.meta_label)
        layout.addLayout(copy, 1)

        self.delete_button = QPushButton("×")
        self.delete_button.setObjectName("todoDeleteButton")
        self.delete_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.delete_button.setToolTip("删除待办")
        self.delete_button.clicked.connect(lambda: self.delete_requested.emit(self._item.id))
        layout.addWidget(self.delete_button, 0, Qt.AlignmentFlag.AlignVCenter)
        self.set_item(item)

    @property
    def item(self) -> TodoItem:
        return self._item

    def set_item(self, item: TodoItem) -> None:
        self._item = item
        self.checkbox.blockSignals(True)
        self.checkbox.setChecked(item.completed)
        self.checkbox.blockSignals(False)
        self.title_label.setText(item.title)
        self.meta_label.setText("已完成" if item.completed else "待处理")
        value = "true" if item.completed else "false"
        for widget in (self, self.title_label):
            # Re-polishing an unchanged dynamic property briefly removes the
            # row's styled background on Windows.  Only refresh the style when
            # completion actually changes.
            if widget.property("completed") != value:
                widget.setProperty("completed", value)
                _repolish(widget)
        # A strike-through communicates completion without relying only on
        # color, which is useful for low-contrast desktop backgrounds.
        font = self.title_label.font()
        font.setStrikeOut(item.completed)
        self.title_label.setFont(font)

    def _on_state_changed(self, _state: int) -> None:
        # ``stateChanged`` exposes the check state as an ``int`` in PySide6,
        # while ``Qt.CheckState.Checked`` is an enum and does not compare equal
        # to that integer.  Read the checkbox itself so a real mouse click is
        # persisted as completed instead of immediately rendering unchecked.
        checked = self.checkbox.isChecked()
        self.toggled.emit(self._item.id, checked)


class TodoDialog(PomodoroDialog):
    """Transparent todo manager with optional service-backed persistence.

    Parameters
    ----------
    items:
        Initial items for standalone/in-memory use.  A ``TodoService`` passed
        here as the first positional argument is also accepted for convenience.
    service:
        Optional persistent service.  When supplied, every CRUD operation is
        written immediately through the service's repository.
    """

    todo_created = Signal(object)
    todo_updated = Signal(object)
    todo_deleted = Signal(str)

    # More explicit names for host integrations; both sets are emitted.
    item_created = Signal(object)
    item_toggled = Signal(object)
    item_deleted = Signal(str)

    def __init__(
        self,
        items: Sequence[TodoItem] | TodoService | None = None,
        parent: QWidget | None = None,
        *,
        service: TodoService | None = None,
    ) -> None:
        items_value: Sequence[TodoItem] | None
        if isinstance(items, TodoService) and service is None:
            service = items
            items_value = None
        else:
            items_value = items if not isinstance(items, TodoService) else None
        super().__init__(parent, title="待办事项", minimum_width=440)
        self.setWindowModality(Qt.WindowModality.NonModal)
        self._service = service
        initial_items: Sequence[TodoItem]
        if service is not None and items_value is None:
            initial_items = service.list_all()
        else:
            initial_items = items_value if items_value is not None else ()
        self._items: dict[str, TodoItem] = {item.id: item for item in initial_items}
        self._filter = "all"
        self._rows: dict[str, TodoItemRow] = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 22, 22, 20)
        root.setSpacing(13)
        root.addWidget(
            self.hero(
                "history",
                "KEEP IT LIGHT",
                "待办",
                "把脑海里的小事放下来，完成一项就勾掉一项。",
            )
        )

        add_card = QFrame()
        add_card.setObjectName("contentCard")
        add_layout = QHBoxLayout(add_card)
        add_layout.setContentsMargins(12, 11, 11, 11)
        add_layout.setSpacing(8)
        self.input = QLineEdit()
        self.input.setPlaceholderText("添加一个待办事项…")
        self.input.setMaxLength(200)
        self.input.setClearButtonEnabled(True)
        self.input.returnPressed.connect(self._create_from_input)
        add_layout.addWidget(self.input, 1)
        self.add_button = _button("添加", "primaryButton")
        self.add_button.setMinimumWidth(84)
        self.add_button.setMaximumWidth(110)
        self.add_button.clicked.connect(self._create_from_input)
        add_layout.addWidget(self.add_button)
        root.addWidget(add_card)

        todo_list_card = QFrame()
        todo_list_card.setObjectName("todoListCard")
        todo_list_layout = QVBoxLayout(todo_list_card)
        todo_list_layout.setContentsMargins(12, 10, 12, 12)
        todo_list_layout.setSpacing(8)

        stats_row = QHBoxLayout()
        stats_row.setSpacing(6)
        self.stats_label = _label("", "todoStats")
        stats_row.addWidget(self.stats_label)
        stats_row.addStretch()
        self._filter_buttons: dict[str, QPushButton] = {}
        for key, text in (("all", "全部"), ("pending", "待处理"), ("completed", "已完成")):
            button = _button(text, "todoFilterButton")
            button.setCheckable(True)
            button.clicked.connect(lambda _checked=False, value=key: self.set_filter(value))
            stats_row.addWidget(button)
            self._filter_buttons[key] = button
        todo_list_layout.addLayout(stats_row)

        self._scroll_area = QScrollArea()
        self._scroll_area.setObjectName("todoScroll")
        self._scroll_area.setWidgetResizable(True)
        self._scroll_area.setMinimumHeight(170)
        self._scroll_area.setMaximumHeight(330)
        self._scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll_content = QWidget()
        self._rows_layout = QVBoxLayout(self._scroll_content)
        self._rows_layout.setContentsMargins(0, 0, 4, 0)
        self._rows_layout.setSpacing(8)
        self._scroll_area.setWidget(self._scroll_content)

        self.empty_card = QFrame()
        self.empty_card.setObjectName("todoEmptyCard")
        empty_layout = QVBoxLayout(self.empty_card)
        empty_layout.setContentsMargins(16, 20, 16, 20)
        self.empty_title = _label("还没有待办", "todoTitle")
        self.empty_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_hint = _label("先写下一件最想完成的小事吧。", "todoMeta")
        self.empty_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_layout.addWidget(self.empty_title)
        empty_layout.addWidget(self.empty_hint)

        # The rows and empty message occupy one stable slot.  Keeping them as
        # sibling widgets and hiding one caused the list card (and sometimes
        # the whole frameless dialog) to jump while deferred row deletions
        # were still participating in layout calculations.
        self._content_stack = QStackedWidget()
        self._content_stack.setObjectName("todoContentStack")
        self._content_stack.setMinimumHeight(170)
        self._content_stack.setMaximumHeight(330)
        self._content_stack.addWidget(self._scroll_area)
        self._content_stack.addWidget(self.empty_card)
        todo_list_layout.addWidget(self._content_stack)
        self.todo_list_card = todo_list_card
        root.addWidget(todo_list_card)

        self.setStyleSheet(POMODORO_STYLE + TODO_STYLE)
        self._sync_filter_buttons()
        self._render()

    @property
    def service(self) -> TodoService | None:
        return self._service

    def items(self) -> list[TodoItem]:
        """Return the current list in pending-first display order."""

        return sorted(
            self._items.values(), key=lambda item: (item.completed, item.created_at, item.id)
        )

    def visible_items(self) -> list[TodoItem]:
        """Return only the rows shown under the active filter."""

        return self._visible_items()

    def set_items(self, items: Sequence[TodoItem]) -> None:
        self._items = {item.id: item for item in items}
        self._render()

    def refresh(self) -> None:
        """Reload items from the configured service, if any."""

        if self._service is not None:
            self._items = {item.id: item for item in self._service.list_all()}
            self._render()

    def set_filter(self, value: str) -> None:
        if value not in {"all", "pending", "completed"}:
            raise ValueError("filter must be all, pending or completed")
        self._filter = value
        self._sync_filter_buttons()
        self._render()

    def add_todo(self, title: str) -> TodoItem | None:
        """Create and display a todo; blank titles are ignored."""

        if not title.strip():
            self.input.setFocus()
            return None
        if self._service is not None:
            item = self._service.create(title)
        else:
            item = TodoItem(id=uuid4().hex, title=title, created_at=datetime.now().astimezone())
        self._items[item.id] = item
        self._emit_created(item)
        self._render()
        self.input.clear()
        self.input.setFocus()
        return item

    def toggle_todo(self, todo_id: str, completed: bool | None = None) -> TodoItem | None:
        item = self._items.get(todo_id)
        if item is None and self._service is not None:
            item = self._service.get(todo_id)
        if item is None:
            return None
        if self._service is not None:
            updated = (
                self._service.toggle(todo_id)
                if completed is None
                else self._service.set_completed(todo_id, completed)
            )
        else:
            updated = item.with_completed(
                not item.completed if completed is None else completed,
                at=datetime.now().astimezone(),
            )
        self._items[updated.id] = updated
        self._emit_updated(updated)
        self._render()
        return updated

    def delete_todo(self, todo_id: str) -> bool:
        if self._service is not None:
            removed = self._service.delete(todo_id)
        else:
            removed = todo_id in self._items
        if not removed:
            return False
        self._items.pop(todo_id, None)
        self.todo_deleted.emit(todo_id)
        self.item_deleted.emit(todo_id)
        self._render()
        return True

    # Common CRUD aliases used by menu/controller code.
    add_item = add_todo
    create_todo = add_todo
    toggle = toggle_todo
    toggle_complete = toggle_todo
    delete_item = delete_todo
    remove = delete_todo

    def _create_from_input(self) -> None:
        self.add_todo(self.input.text())

    def _sync_filter_buttons(self) -> None:
        for key, button in self._filter_buttons.items():
            button.blockSignals(True)
            button.setChecked(key == self._filter)
            button.blockSignals(False)

    def _visible_items(self) -> list[TodoItem]:
        items = self.items()
        if self._filter == "pending":
            return [item for item in items if not item.completed]
        if self._filter == "completed":
            return [item for item in items if item.completed]
        return items

    def _render(self) -> None:
        # Preserve rows which remain visible so a checkbox click can update in
        # place. Recreating every row with ``deleteLater`` caused a one-frame
        # loss of its background and hover state.
        previous_rows = self._rows
        self._rows = {}
        while self._rows_layout.count():
            self._rows_layout.takeAt(0)
        visible = self._visible_items()
        for todo_item in visible:
            row = previous_rows.pop(todo_item.id, None)
            if row is None:
                row = TodoItemRow(todo_item, self._scroll_content)
                row.toggled.connect(self.toggle_todo)
                row.delete_requested.connect(self.delete_todo)
            else:
                row.set_item(todo_item)
            self._rows[todo_item.id] = row
            self._rows_layout.addWidget(row)
        for row in previous_rows.values():
            row.hide()
            row.deleteLater()
        self._rows_layout.addStretch()
        total = len(self._items)
        completed = sum(item.completed for item in self._items.values())
        pending = total - completed
        self.stats_label.setText(f"{pending} 项待处理 · {completed} 项已完成")
        if not visible:
            if not self._items:
                empty_title = "还没有待办"
                empty_hint = "先写下一件最想完成的小事吧。"
            elif self._filter == "pending":
                empty_title = "没有待处理事项"
                empty_hint = "太棒了，当前清单已经全部完成。"
            else:
                empty_title = "没有已完成事项"
                empty_hint = "完成一项后，它会出现在这里。"
            self.empty_title.setText(empty_title)
            self.empty_hint.setText(empty_hint)
        self._content_stack.setCurrentWidget(self._scroll_area if visible else self.empty_card)
        self.todo_list_card.updateGeometry()

    def _emit_created(self, item: TodoItem) -> None:
        self.todo_created.emit(item)
        self.item_created.emit(item)

    def _emit_updated(self, item: TodoItem) -> None:
        self.todo_updated.emit(item)
        self.item_toggled.emit(item)


# Explicit alias makes intent clear to callers that prefer the longer name.
TodoListDialog = TodoDialog


__all__ = ["TODO_STYLE", "TodoDialog", "TodoItemRow", "TodoListDialog"]
