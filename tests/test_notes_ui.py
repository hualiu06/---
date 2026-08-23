from datetime import UTC, datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QPushButton

from pixel_pet.notes.model import Note
from pixel_pet.ui.notes_dialog import NoteEditorDialog, NotesDialog


def _note(note_id: str, *, pinned: bool = False) -> Note:
    now = datetime(2026, 8, 23, 9, 0, tzinfo=UTC)
    return Note(
        id=note_id,
        title="演示清单",
        content="准备幻灯片和现场演示",
        created_at=now,
        updated_at=now,
        pinned=pinned,
    )


def test_notes_dialog_is_transparent_and_emits_actions(qtbot) -> None:
    dialog = NotesDialog([_note("a"), _note("b", pinned=True)])
    qtbot.addWidget(dialog)
    assert dialog.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    assert not dialog.autoFillBackground()
    assert dialog.windowFlags() & Qt.WindowType.FramelessWindowHint
    assert len(dialog.notes) == 2
    assert not any(button.text() == "完成" for button in dialog.findChildren(QPushButton))
    assert dialog.note_list_hint.parent() is dialog.notes_list_card

    created: list[bool] = []
    dialog.create_requested.connect(lambda: created.append(True))
    create_button = next(
        button for button in dialog.findChildren(QPushButton) if button.text() == "新建便签"
    )
    qtbot.mouseClick(create_button, Qt.MouseButton.LeftButton)
    assert created == [True]


def test_note_editor_exposes_values_and_rejects_empty_content(qtbot) -> None:
    dialog = NoteEditorDialog(_note("a", pinned=True))
    qtbot.addWidget(dialog)
    assert dialog.note_id == "a"
    assert dialog.note_title == "演示清单"
    assert dialog.note_content == "准备幻灯片和现场演示"
    assert dialog.pinned
    assert dialog.findChild(QCheckBox, "pinCheck") is dialog.pin_check

    dialog.content_input.clear()
    save_button = next(
        button for button in dialog.findChildren(QPushButton) if button.text() == "保存便签"
    )
    qtbot.mouseClick(save_button, Qt.MouseButton.LeftButton)
    assert dialog.error_text.text()
