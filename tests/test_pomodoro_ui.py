from datetime import UTC, datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QPushButton

from pixel_pet.pomodoro.model import PomodoroPhase, PomodoroStatus
from pixel_pet.pomodoro.repository import PomodoroRecord
from pixel_pet.ui.pomodoro_dialog import (
    PetRenameDialog,
    PomodoroHistoryDialog,
    PomodoroPromptDialog,
    PomodoroSetupDialog,
    PomodoroStatusDialog,
)


def test_setup_preset_updates_focus_duration(qtbot) -> None:
    dialog = PomodoroSetupDialog(focus_minutes=25)
    qtbot.addWidget(dialog)
    preset = next(
        button
        for button in dialog.findChildren(QPushButton, "presetButton")
        if button.text() == "45 分钟"
    )

    qtbot.mouseClick(preset, Qt.MouseButton.LeftButton)

    assert dialog.focus_minutes == 45
    assert preset.isChecked()


def test_status_dialog_reflects_pause_and_progress(qtbot) -> None:
    dialog = PomodoroStatusDialog()
    qtbot.addWidget(dialog)

    dialog.update_state(
        PomodoroPhase.FOCUS,
        PomodoroStatus.PAUSED,
        "完成界面优化",
        remaining_seconds=10 * 60,
        planned_seconds=25 * 60,
        remaining_ratio=10 / 25,
    )

    assert dialog.phase_badge.text() == "已暂停"
    assert dialog.timer_value.text() == "10:00"
    assert dialog.task_value.text() == "完成界面优化"
    assert dialog.progress.value() == 400
    assert dialog.pause_button.text() == "继续专注"


def test_history_dialog_renders_each_record(qtbot) -> None:
    now = datetime(2026, 8, 22, 10, 0, tzinfo=UTC)
    records = [
        PomodoroRecord("任务一", now, now, 25 * 60),
        PomodoroRecord("任务二", now, now, 45 * 60),
    ]
    dialog = PomodoroHistoryDialog(records)
    qtbot.addWidget(dialog)

    assert len(dialog.findChildren(QFrame, "recordRow")) == 2
    assert not any(button.text() == "完成" for button in dialog.findChildren(QPushButton))


def test_dangerous_prompt_defaults_to_continue(qtbot) -> None:
    dialog = PomodoroPromptDialog(
        window_title="结束本轮",
        icon="warning",
        eyebrow="END SESSION",
        title="要结束吗？",
        message="本轮不会计入完成记录。",
        primary_text="结束本轮",
        secondary_text="继续专注",
        dangerous=True,
    )
    qtbot.addWidget(dialog)
    continue_button = next(
        button for button in dialog.findChildren(QPushButton) if button.text() == "继续专注"
    )

    assert continue_button.isDefault()


def test_pet_rename_dialog_trims_and_requires_name(qtbot) -> None:
    dialog = PetRenameDialog("小红马")
    qtbot.addWidget(dialog)

    dialog.name_input.setText("  赤兔  ")
    assert dialog.pet_name == "赤兔"
    assert dialog.save_button.isEnabled()

    dialog.name_input.clear()
    assert not dialog.save_button.isEnabled()
