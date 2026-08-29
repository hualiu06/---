from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel, QPushButton

from pixel_pet.todo.model import TodoItem
from pixel_pet.ui.todo_dialog import TodoDialog


def test_todo_dialog_is_transparent_and_adds_items(qtbot) -> None:
    dialog = TodoDialog()
    qtbot.addWidget(dialog)

    assert dialog.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    assert dialog.windowFlags() & Qt.WindowType.FramelessWindowHint
    assert not any(button.text() == "完成" for button in dialog.findChildren(QPushButton))
    assert any(label.text() == "待办" for label in dialog.findChildren(QLabel))
    assert dialog.add_button.objectName() == "primaryButton"

    dialog.add_todo("准备演示")
    assert len(dialog.items()) == 1
    assert dialog.items()[0].title == "准备演示"


def test_todo_dialog_toggles_checkbox_and_filters(qtbot) -> None:
    dialog = TodoDialog([TodoItem("one", "第一项"), TodoItem("two", "第二项")])
    qtbot.addWidget(dialog)

    dialog.toggle_todo("one", True)
    assert next(item for item in dialog.items() if item.id == "one").completed

    dialog.set_filter("pending")
    assert [item.id for item in dialog.items() if not item.completed] == ["two"]
    assert len(dialog._rows) == 1

    dialog.set_filter("all")
    assert len(dialog._rows) == 2


def test_todo_checkbox_click_marks_item_completed(qtbot) -> None:
    dialog = TodoDialog([TodoItem("one", "第一项")])
    qtbot.addWidget(dialog)
    dialog.show()

    original_row = dialog._rows["one"]
    qtbot.mouseClick(original_row.checkbox, Qt.MouseButton.LeftButton)

    assert dialog.items()[0].completed
    assert dialog._rows["one"] is original_row
    assert dialog._rows["one"].checkbox.isChecked()
    assert dialog._rows["one"].property("completed") == "true"


def test_todo_content_frame_stays_stable_when_filter_becomes_empty(qtbot) -> None:
    dialog = TodoDialog([TodoItem("one", "第一项")])
    dialog.set_filter("pending")
    qtbot.addWidget(dialog)
    dialog.show()
    QApplication.processEvents()
    original_dialog_size = dialog.size()
    original_card_size = dialog.todo_list_card.size()

    qtbot.mouseClick(dialog._rows["one"].checkbox, Qt.MouseButton.LeftButton)
    QApplication.processEvents()

    assert dialog._content_stack.currentWidget() is dialog.empty_card
    assert dialog.size() == original_dialog_size
    assert dialog.todo_list_card.size() == original_card_size
