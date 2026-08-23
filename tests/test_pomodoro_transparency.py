from PySide6.QtCore import Qt

from pixel_pet.ui.pomodoro_dialog import (
    PomodoroHistoryDialog,
    PomodoroPromptDialog,
    PomodoroSetupDialog,
    PomodoroStatusDialog,
)


def test_all_pomodoro_dialogs_use_transparent_frameless_shell(qtbot) -> None:
    dialogs = [
        PomodoroSetupDialog(),
        PomodoroStatusDialog(),
        PomodoroPromptDialog(
            window_title="测试",
            icon="focus",
            eyebrow="TEST",
            title="测试提示",
            message="测试透明外壳。",
            primary_text="确定",
        ),
        PomodoroHistoryDialog([]),
    ]

    for dialog in dialogs:
        qtbot.addWidget(dialog)
        assert dialog.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        assert not dialog.autoFillBackground()
        assert dialog.windowFlags() & Qt.WindowType.FramelessWindowHint
        assert dialog.windowFlags() & Qt.WindowType.Tool
