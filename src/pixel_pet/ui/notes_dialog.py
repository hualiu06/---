"""Transparent sticky-note surfaces matching the Pomodoro visual language.

The dialogs intentionally do not own a ``NotesService``. They expose small
signals and value properties so the desktop-pet window can decide where data is
stored and can refresh the view after each operation.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import cast

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from pixel_pet.notes.model import Note
from pixel_pet.notes.service import NoteNotFoundError, NotesService
from pixel_pet.ui.pomodoro_dialog import (
    PomodoroDialog,
    _button,
    _label,
    position_dialog_near,
)
from pixel_pet.ui.pomodoro_style import POMODORO_STYLE

NOTES_STYLE = (
    POMODORO_STYLE
    + """
QFrame#noteCard {
    background-color: rgba(61, 48, 42, 238);
    border: 1px solid #745b4a;
    border-left: 4px solid #e9b44c;
    border-radius: 12px;
}

QFrame#notesListCard {
    background-color: rgba(44, 35, 39, 232);
    border: 1px solid #46373c;
    border-radius: 12px;
}

QFrame#noteCard[color="mint"] {
    border-left-color: #55b59f;
}

QFrame#noteCard[color="rose"] {
    border-left-color: #e47783;
}

QFrame#noteCard[color="sky"] {
    border-left-color: #6da8d8;
}

QFrame#noteCard[color="violet"] {
    border-left-color: #a88ad8;
}

QLabel#noteTitle {
    color: #fff6dc;
    font-size: 15px;
    font-weight: 800;
}

QLabel#noteContent {
    color: #e6d5c7;
    font-size: 13px;
}

QLabel#noteMeta {
    color: #bca89c;
    font-size: 11px;
}

QLabel#noteListHint {
    color: #bfaeaa;
    font-size: 11px;
    padding-left: 2px;
}

QLabel#pinBadge {
    color: #2b2116;
    background-color: #e9b44c;
    border-radius: 7px;
    padding: 2px 7px;
    font-size: 10px;
    font-weight: 800;
}

QPushButton#noteActionButton {
    min-height: 29px;
    padding: 0 10px;
    color: #d8c6ba;
    background-color: rgba(39, 30, 31, 185);
    border: 1px solid #66504a;
    border-radius: 7px;
    font-size: 12px;
}

QPushButton#noteActionButton:hover {
    color: #fff8ef;
    background-color: #4b3835;
    border-color: #aa8066;
}

QPushButton#noteDeleteButton {
    min-height: 29px;
    padding: 0 10px;
    color: #ffaaa0;
    background-color: rgba(57, 32, 32, 185);
    border: 1px solid #824d49;
    border-radius: 7px;
    font-size: 12px;
}

QPushButton#noteDeleteButton:hover {
    color: #ffe2dc;
    background-color: #643536;
    border-color: #e27769;
}

QTextEdit {
    min-height: 150px;
    padding: 9px 10px;
    color: #fff3e8;
    background-color: rgba(36, 29, 32, 232);
    border: 1px solid #58474c;
    border-radius: 8px;
    selection-background-color: #bd4635;
}

QTextEdit:focus {
    background-color: #282024;
    border: 2px solid #e85f4a;
    padding: 8px 9px;
}

QCheckBox#pinCheck {
    color: #e6d5c7;
    spacing: 8px;
    font-weight: 700;
}

QCheckBox#pinCheck::indicator {
    width: 18px;
    height: 18px;
    border-radius: 5px;
    background-color: #2c2326;
    border: 1px solid #66504a;
}

QCheckBox#pinCheck::indicator:checked {
    background-color: #e9b44c;
    border-color: #ffd879;
}

QLabel#errorText {
    color: #ff9a89;
    font-size: 12px;
}
"""
)


def _repolish(widget: QWidget) -> None:
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()


class NoteCard(QFrame):
    """One editable note row shown by :class:`NotesDialog`."""

    edit_requested = Signal(str)
    delete_requested = Signal(str)
    pin_requested = Signal(str)

    def __init__(self, note: Note, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.note = note.copy()
        self.setObjectName("noteCard")
        self.setProperty("color", self.note.color)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 12, 12)
        root.setSpacing(7)

        header = QHBoxLayout()
        header.setSpacing(8)
        title = _label(self.note.title or "无标题便签", "noteTitle")
        title.setWordWrap(True)
        header.addWidget(title, 1)
        if self.note.pinned:
            header.addWidget(_label("置顶", "pinBadge"), 0, Qt.AlignmentFlag.AlignTop)
        root.addLayout(header)

        content = _label(self._excerpt(self.note.content), "noteContent")
        content.setWordWrap(True)
        content.setMaximumHeight(52)
        root.addWidget(content)

        footer = QHBoxLayout()
        footer.setSpacing(6)
        modified = self.note.updated_at.astimezone().strftime("%m/%d %H:%M")
        footer.addWidget(_label(f"更新于 {modified}", "noteMeta"), 1)

        pin_label = "取消置顶" if self.note.pinned else "置顶"
        pin_button = QPushButton(pin_label)
        pin_button.setObjectName("noteActionButton")
        pin_button.setCursor(Qt.CursorShape.PointingHandCursor)
        pin_button.setToolTip("切换便签置顶状态")
        pin_button.clicked.connect(lambda: self.pin_requested.emit(self.note.id))
        footer.addWidget(pin_button)
        edit_button = QPushButton("编辑")
        edit_button.setObjectName("noteActionButton")
        edit_button.setCursor(Qt.CursorShape.PointingHandCursor)
        edit_button.clicked.connect(lambda: self.edit_requested.emit(self.note.id))
        footer.addWidget(edit_button)
        delete_button = QPushButton("删除")
        delete_button.setObjectName("noteDeleteButton")
        delete_button.setCursor(Qt.CursorShape.PointingHandCursor)
        delete_button.clicked.connect(lambda: self.delete_requested.emit(self.note.id))
        footer.addWidget(delete_button)
        root.addLayout(footer)

    @staticmethod
    def _excerpt(content: str) -> str:
        compact = " ".join(content.split())
        return compact if len(compact) <= 130 else f"{compact[:127]}..."

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.edit_requested.emit(self.note.id)
            event.accept()
            return
        super().mouseDoubleClickEvent(event)


class NotesDialog(PomodoroDialog):
    """Transparent note manager with create/edit/delete/pin signals."""

    create_requested = Signal()
    edit_requested = Signal(str)
    delete_requested = Signal(str)
    pin_requested = Signal(str)
    note_created = Signal(object)
    note_updated = Signal(object)
    note_deleted = Signal(str)
    note_pinned = Signal(object)

    def __init__(
        self,
        notes: Sequence[Note] | NotesService | None = None,
        parent=None,
        *,
        service: NotesService | None = None,
    ) -> None:
        if isinstance(notes, NotesService) and service is None:
            service = notes
            notes = None
        super().__init__(parent, title="桌面便签", minimum_width=500)
        self.setStyleSheet(NOTES_STYLE)
        self.setProperty("surface", "notes")
        self._service = service
        self._notes: list[Note] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 22, 22, 20)
        root.setSpacing(14)
        root.addWidget(
            self.hero(
                "history",
                "DESKTOP NOTES",
                "我的便签",
                "把灵感、提醒和小目标放在桌面上，随手就能看见。",
            )
        )

        notes_list_card = QFrame()
        notes_list_card.setObjectName("notesListCard")
        notes_list_layout = QVBoxLayout(notes_list_card)
        notes_list_layout.setContentsMargins(12, 10, 12, 12)
        notes_list_layout.setSpacing(8)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)
        toolbar.addWidget(_label("所有便签", "cardTitle"), 1)
        self.count_label = _label("0 条", "mutedText")
        toolbar.addWidget(self.count_label)
        create_button = _button("新建便签", "primaryButton")
        create_button.setObjectName("primaryButton")
        create_button.clicked.connect(self.create_requested.emit)
        toolbar.addWidget(create_button)
        notes_list_layout.addLayout(toolbar)

        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setMinimumHeight(250)
        self.scroll_area.setMaximumHeight(470)
        self.scroll_content = QWidget()
        self.notes_layout = QVBoxLayout(self.scroll_content)
        self.notes_layout.setContentsMargins(0, 0, 4, 0)
        self.notes_layout.setSpacing(9)
        self.scroll_area.setWidget(self.scroll_content)
        hint = _label("双击便签也可以打开编辑。", "helperText")
        hint.setObjectName("noteListHint")
        notes_list_layout.addWidget(hint)
        notes_list_layout.addWidget(self.scroll_area)
        self.notes_list_card = notes_list_card
        self.note_list_hint = hint
        root.addWidget(notes_list_card)

        if service is not None and notes is None:
            initial_notes: Sequence[Note] = service.list_notes()
        elif notes is None:
            initial_notes = ()
        else:
            initial_notes = cast(Sequence[Note], notes)
        self.refresh(initial_notes)

    @property
    def service(self) -> NotesService | None:
        return self._service

    @property
    def notes(self) -> list[Note]:
        return [note.copy() for note in self._notes]

    def items(self) -> list[Note]:
        """Alias used by list-oriented host windows."""

        return self.notes

    list_notes = items

    def refresh(self, notes: Sequence[Note] | None = None) -> None:
        """Replace rows after a service mutation."""

        if notes is None:
            notes = self._service.list_notes() if self._service is not None else ()
        self._notes = sorted(
            (note.copy() for note in notes),
            key=lambda note: (not note.pinned, -note.updated_at.timestamp()),
        )
        self.count_label.setText(f"{len(self._notes)} 条")
        while self.notes_layout.count():
            item = self.notes_layout.takeAt(0)
            if item is None:
                break
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

        if not self._notes:
            empty = QFrame()
            empty.setObjectName("contentCard")
            empty_layout = QVBoxLayout(empty)
            empty_layout.setContentsMargins(18, 34, 18, 34)
            empty_title = _label("还没有便签", "taskValue")
            empty_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty_hint = _label("记录一个想法，让小红马帮你记住它。", "mutedText")
            empty_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty_layout.addWidget(empty_title)
            empty_layout.addWidget(empty_hint)
            self.notes_layout.addWidget(empty)
        else:
            for note in self._notes:
                card = NoteCard(note)
                card.edit_requested.connect(self.edit_requested)
                card.delete_requested.connect(self.delete_requested)
                card.pin_requested.connect(self.pin_requested)
                self.notes_layout.addWidget(card)
        self.notes_layout.addStretch()

    def create_note(
        self,
        content: str,
        *,
        title: str = "",
        pinned: bool = False,
        color: str = "amber",
    ) -> Note | None:
        """Create a note through the optional service or in local view state."""

        if not content.strip():
            return None
        if self._service is not None:
            note = self._service.create(content, title=title, pinned=pinned, color=color)
        else:
            note = Note.create(content, title=title, pinned=pinned, color=color)
        self._notes.append(note)
        self.refresh(self._notes)
        self.note_created.emit(note.copy())
        return note.copy()

    add_note = create_note

    def update_note(
        self,
        note_id: str,
        *,
        title: str | None = None,
        content: str | None = None,
        pinned: bool | None = None,
        color: str | None = None,
    ) -> Note | None:
        """Update one note and redraw the list."""

        current = next((note for note in self._notes if note.id == note_id), None)
        if current is None and self._service is not None:
            current = self._service.get(note_id)
        if current is None:
            return None
        try:
            if self._service is not None:
                updated = self._service.update(
                    note_id,
                    title=title,
                    content=content,
                    pinned=pinned,
                    color=color,
                )
            else:
                updated = current.copy()
                updated.update(title=title, content=content, pinned=pinned, color=color)
        except (ValueError, NoteNotFoundError):
            return None
        self._notes = [updated if note.id == note_id else note for note in self._notes]
        self.refresh(self._notes)
        self.note_updated.emit(updated.copy())
        return updated.copy()

    def delete_note(self, note_id: str) -> bool:
        """Delete one note, returning whether it existed."""

        removed = (
            self._service.delete(note_id)
            if self._service is not None
            else any(note.id == note_id for note in self._notes)
        )
        if not removed:
            return False
        self._notes = [note for note in self._notes if note.id != note_id]
        self.refresh(self._notes)
        self.note_deleted.emit(note_id)
        return True

    remove_note = delete_note
    delete = delete_note

    def toggle_pin(self, note_id: str) -> Note | None:
        current = next((note for note in self._notes if note.id == note_id), None)
        if current is None and self._service is not None:
            current = self._service.get(note_id)
        if current is None:
            return None
        if self._service is not None:
            updated = self._service.toggle_pin(note_id)
        else:
            updated = current.copy()
            updated.update(pinned=not current.pinned)
        self._notes = [updated if note.id == note_id else note for note in self._notes]
        self.refresh(self._notes)
        self.note_pinned.emit(updated.copy())
        return updated.copy()


class NoteEditorDialog(PomodoroDialog):
    """Create/edit form for one note, using the same transparent shell."""

    def __init__(self, note: Note | QWidget | None = None, parent=None) -> None:
        # Accept ``NoteEditorDialog(parent)`` as a friendly Qt-style shorthand
        # in addition to the explicit ``NoteEditorDialog(note, parent)`` form.
        if isinstance(note, QWidget) and parent is None:
            parent = note
            note = None
        if note is not None and not isinstance(note, Note):
            raise TypeError("note must be a Note instance or None")
        self.note = note.copy() if note is not None else None
        title = "编辑便签" if self.note is not None else "新建便签"
        super().__init__(parent, title=title, minimum_width=460)
        self.setStyleSheet(NOTES_STYLE)
        self.setProperty("surface", "notes")

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 22, 22, 20)
        root.setSpacing(14)
        root.addWidget(
            self.hero(
                "history",
                "EDIT NOTE" if self.note is not None else "NEW NOTE",
                title,
                "写下重要的事，保存后它会一直留在你的桌面伙伴身边。",
            )
        )

        content_card = QFrame()
        content_card.setObjectName("contentCard")
        form = QVBoxLayout(content_card)
        form.setContentsMargins(17, 16, 17, 17)
        form.setSpacing(8)
        form.addWidget(_label("标题（可选）", "fieldLabel"))
        self.title_input = QLineEdit()
        self.title_input.setObjectName("noteTitleInput")
        self.title_input.setPlaceholderText("例如：演示时要记得的三件事")
        self.title_input.setMaxLength(120)
        if self.note is not None:
            self.title_input.setText(self.note.title)
        form.addWidget(self.title_input)
        form.addWidget(_label("内容", "fieldLabel"))
        self.content_input = QTextEdit()
        self.content_input.setObjectName("noteContentInput")
        self.content_input.setAcceptRichText(False)
        self.content_input.setPlaceholderText("写点什么吧……")
        if self.note is not None:
            self.content_input.setPlainText(self.note.content)
        self.content_edit = self.content_input
        form.addWidget(self.content_input)
        self.pin_check = QCheckBox("保存后置顶这条便签")
        self.pin_check.setObjectName("pinCheck")
        self.pin_check.setChecked(self.note.pinned if self.note is not None else False)
        self.pin_checkbox = self.pin_check
        form.addWidget(self.pin_check)
        self.error_text = _label("", "errorText")
        self.error_text.setWordWrap(True)
        self.error_text.hide()
        form.addWidget(self.error_text)
        root.addWidget(content_card)

        buttons = QHBoxLayout()
        buttons.addStretch()
        cancel_button = _button("取消", "secondaryButton")
        cancel_button.clicked.connect(self.reject)
        self.save_button = _button("保存便签", "primaryButton")
        self.save_button.setDefault(True)
        self.save_button.clicked.connect(self._accept_if_valid)
        buttons.addWidget(cancel_button)
        buttons.addWidget(self.save_button)
        root.addLayout(buttons)
        self.content_input.textChanged.connect(self._clear_error)

    @property
    def note_id(self) -> str | None:
        return self.note.id if self.note is not None else None

    @property
    def note_title(self) -> str:
        return self.title_input.text().strip()

    @property
    def note_content(self) -> str:
        return self.content_input.toPlainText().strip()

    @property
    def pinned(self) -> bool:
        return self.pin_check.isChecked()

    # Friendly aliases for callers that prefer ``title``/``content`` names.
    @property
    def title_text(self) -> str:
        return self.note_title

    @property
    def content_text(self) -> str:
        return self.note_content

    def _clear_error(self) -> None:
        if self.error_text.isVisible():
            self.error_text.clear()
            self.error_text.hide()

    def _accept_if_valid(self) -> None:
        content = self.note_content
        if not content:
            self.error_text.setText("内容不能为空，请写下一点内容再保存。")
            self.error_text.show()
            self.content_input.setFocus()
            return
        if len(content) > 20_000:
            self.error_text.setText("内容不能超过 20000 个字符，请删减后再保存。")
            self.error_text.show()
            self.content_input.setFocus()
            return
        self.accept()


# Aliases keep the feature discoverable under both concise and descriptive
# names while preserving one implementation.
StickyNotesDialog = NotesDialog
StickyNoteEditorDialog = NoteEditorDialog
NoteDialog = NoteEditorDialog
StickyNoteDialog = NoteEditorDialog
NoteListDialog = NotesDialog

__all__ = [
    "NOTES_STYLE",
    "NoteCard",
    "NoteDialog",
    "NoteEditorDialog",
    "NoteListDialog",
    "NotesDialog",
    "StickyNoteDialog",
    "StickyNoteEditorDialog",
    "StickyNotesDialog",
    "position_dialog_near",
]
