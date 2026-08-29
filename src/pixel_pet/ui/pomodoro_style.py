POMODORO_STYLE = """
QDialog#pomodoroDialog {
    background-color: transparent;
    border: none;
    color: #fff3e8;
    font-family: "Microsoft YaHei UI", "Microsoft YaHei", "Noto Sans CJK SC", "SimSun", "Segoe UI";
    font-size: 14px;
}

QFrame#heroCard {
    background-color: rgba(52, 39, 44, 232);
    border: 1px solid #5a3d42;
    border-radius: 16px;
}

QFrame#contentCard, QFrame#summaryCard, QFrame#recordRow, QFrame#historyListCard {
    background-color: rgba(44, 35, 39, 232);
    border: 1px solid #46373c;
    border-radius: 12px;
}

QWidget#heroIcon {
    color: #fff3e8;
    background-color: #e84f38;
    border: 2px solid #ff8069;
    border-radius: 23px;
    font-size: 23px;
    font-weight: 800;
}

QLabel#eyebrow {
    color: #ff8069;
    font-size: 11px;
    font-weight: 800;
}

QLabel#dialogTitle {
    color: #fff3e8;
    font-size: 22px;
    font-weight: 800;
}

QLabel#dialogSubtitle, QLabel#helperText, QLabel#mutedText {
    color: #bfaeaa;
}

QLabel#fieldLabel, QLabel#cardTitle {
    color: #f5ded4;
    font-weight: 700;
}

QLabel#timerValue {
    color: #fff8f1;
    font-family: "Cascadia Mono", "Consolas";
    font-size: 42px;
    font-weight: 800;
}

QLabel#taskValue {
    color: #fff3e8;
    font-size: 15px;
    font-weight: 700;
}

QLabel#summaryValue {
    color: #fff3e8;
    font-size: 24px;
    font-weight: 800;
}

QLabel#phaseBadge {
    color: #fff8f1;
    background-color: #e84f38;
    border-radius: 10px;
    padding: 4px 10px;
    font-size: 12px;
    font-weight: 800;
}

QLabel#phaseBadge[phase="break"] {
    background-color: #3d9884;
}

QLabel#phaseBadge[phase="paused"] {
    color: #2b2116;
    background-color: #e9b44c;
}

QLineEdit, QSpinBox, QDoubleSpinBox {
    min-height: 24px;
    padding: 8px 10px;
    color: #fff3e8;
    background-color: rgba(36, 29, 32, 232);
    border: 1px solid #58474c;
    border-radius: 8px;
    selection-background-color: #bd4635;
}

QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus {
    background-color: #282024;
    border: 2px solid #e85f4a;
    padding: 7px 9px;
}

QSpinBox::up-button, QSpinBox::down-button,
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {
    width: 22px;
    border: none;
    background: transparent;
}

QPushButton {
    min-height: 40px;
    padding: 0 18px;
    border-radius: 9px;
    font-weight: 700;
}

QPushButton#primaryButton {
    color: #fffaf4;
    background-color: #e84f38;
    border: 1px solid #fa715d;
}

QPushButton#primaryButton:hover {
    background-color: #f05c45;
}

QPushButton#primaryButton:pressed {
    background-color: #c9402d;
}

QPushButton#secondaryButton {
    color: #f5ded4;
    background-color: #30272b;
    border: 1px solid #5a484e;
}

QPushButton#secondaryButton:hover {
    color: #fff7f0;
    background-color: #3a2e33;
    border-color: #85616a;
}

QPushButton#dangerButton {
    color: #ff9a89;
    background-color: #332427;
    border: 1px solid #88493f;
}

QPushButton#dangerButton:hover {
    color: #ffd7cf;
    background-color: #4a292a;
}

QPushButton#windowCloseButton {
    min-width: 28px;
    max-width: 28px;
    min-height: 28px;
    max-height: 28px;
    padding: 0;
    color: #cdbbb6;
    background-color: rgba(32, 26, 29, 150);
    border: 1px solid #5a484e;
    border-radius: 14px;
    font-family: "Segoe UI Symbol", "Segoe UI";
    font-size: 18px;
    font-weight: 400;
}

QPushButton#windowCloseButton:hover {
    color: #fff3e8;
    background-color: #74342f;
    border-color: #e86550;
}

QPushButton#presetButton {
    min-height: 32px;
    padding: 0 12px;
    color: #cdbbb6;
    background-color: #272023;
    border: 1px solid #4c3d42;
    border-radius: 8px;
    font-weight: 600;
}

QPushButton#presetButton:hover {
    color: #fff3e8;
    border-color: #a75c51;
    background-color: #38282b;
}

QPushButton#presetButton:checked {
    color: #fff3e8;
    background-color: #6c302c;
    border: 1px solid #e86550;
}

QProgressBar {
    min-height: 9px;
    max-height: 9px;
    background-color: #45373c;
    border: none;
    border-radius: 4px;
}

QProgressBar::chunk {
    background-color: #e84f38;
    border-radius: 4px;
}

QProgressBar[phase="break"]::chunk {
    background-color: #55b59f;
}

QProgressBar[phase="paused"]::chunk {
    background-color: #e9b44c;
}

QScrollArea {
    background: transparent;
    border: none;
}

QScrollArea > QWidget > QWidget {
    background: transparent;
}

QScrollArea QWidget#qt_scrollarea_viewport {
    background: transparent;
}

QScrollBar:vertical {
    width: 8px;
    background: transparent;
}

QScrollBar::handle:vertical {
    min-height: 28px;
    background: #5b494f;
    border-radius: 4px;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}
"""


POMODORO_MENU_STYLE = """
QMenu {
    color: #fff3e8;
    background-color: #241d20;
    border: 1px solid #5b474d;
    border-radius: 8px;
    padding: 7px;
    font-family: "Microsoft YaHei UI", "Microsoft YaHei", "Noto Sans CJK SC", "SimSun", "Segoe UI";
    font-size: 13px;
}

QMenu::item {
    min-width: 190px;
    padding: 8px 14px;
    border-radius: 5px;
}

QMenu::item:selected {
    color: #fff8f1;
    background-color: #74342f;
}

QMenu::separator {
    height: 1px;
    margin: 6px 8px;
    background-color: #49393e;
}
"""
