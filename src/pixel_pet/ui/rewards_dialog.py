"""Transparent points and affection overview."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from pixel_pet.rewards.model import RewardEntry, RewardKind
from pixel_pet.rewards.service import RewardService
from pixel_pet.ui.pomodoro_dialog import PomodoroDialog, _label
from pixel_pet.ui.pomodoro_style import POMODORO_STYLE

REWARDS_STYLE = """
QLabel#rewardNumber { color: #fff8f1; font-size: 27px; font-weight: 800; }
QLabel#rewardCaption, QLabel#rewardMeta { color: #bfaeaa; font-size: 12px; }
QLabel#rewardGoalDone { color: #74d3b5; font-weight: 700; }
QLabel#rewardGoalPending { color: #d9c6c0; }
QFrame#rewardEntry {
    background-color: rgba(36, 29, 32, 220);
    border: 1px solid #4d3e43;
    border-radius: 9px;
}
"""

_KIND_LABELS = {
    RewardKind.TODO: "待办",
    RewardKind.POMODORO: "专注",
    RewardKind.DAILY_COMBO: "每日奖励",
    RewardKind.STREAK: "连续活跃",
    RewardKind.WEEKLY: "每周奖励",
}


class RewardsDialog(PomodoroDialog):
    def __init__(self, service: RewardService, parent: QWidget | None = None) -> None:
        super().__init__(parent, title="成长与积分", minimum_width=480)
        self.service = service
        self.setStyleSheet(POMODORO_STYLE + REWARDS_STYLE)

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 22, 22, 20)
        root.setSpacing(13)
        root.addWidget(
            self.hero(
                "growth",
                "GROW TOGETHER",
                "成长与积分",
                "完成待办与专注，让坚持变成看得见的成长。",
            )
        )

        summary_card = QFrame()
        summary_card.setObjectName("summaryCard")
        summary_layout = QGridLayout(summary_card)
        summary_layout.setContentsMargins(16, 14, 16, 14)
        summary_layout.setHorizontalSpacing(22)
        summary_layout.setVerticalSpacing(5)
        self.points_value = _label("0", "rewardNumber")
        self.affection_value = _label("0", "rewardNumber")
        self.level_value = _label("Lv.1", "rewardNumber")
        for column, (value, caption) in enumerate(
            (
                (self.points_value, "累计积分"),
                (self.affection_value, "好感度"),
                (self.level_value, "当前等级"),
            )
        ):
            value.setAlignment(Qt.AlignmentFlag.AlignCenter)
            summary_layout.addWidget(value, 0, column)
            label = _label(caption, "rewardCaption")
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            summary_layout.addWidget(label, 1, column)
        root.addWidget(summary_card)

        level_card = QFrame()
        level_card.setObjectName("contentCard")
        level_layout = QVBoxLayout(level_card)
        level_layout.setContentsMargins(16, 13, 16, 14)
        level_layout.setSpacing(7)
        level_header = QHBoxLayout()
        self.level_name = _label("初次见面", "cardTitle")
        self.streak_label = _label("连续活跃 0 天", "phaseBadge")
        level_header.addWidget(self.level_name)
        level_header.addStretch()
        level_header.addWidget(self.streak_label)
        level_layout.addLayout(level_header)
        self.level_progress = QProgressBar()
        self.level_progress.setRange(0, 1000)
        self.level_progress.setTextVisible(False)
        level_layout.addWidget(self.level_progress)
        self.level_hint = _label("", "helperText")
        self.level_hint.setWordWrap(True)
        level_layout.addWidget(self.level_hint)
        root.addWidget(level_card)

        goals_card = QFrame()
        goals_card.setObjectName("contentCard")
        goals_layout = QVBoxLayout(goals_card)
        goals_layout.setContentsMargins(16, 13, 16, 14)
        goals_layout.setSpacing(7)
        goals_layout.addWidget(_label("本周目标 · 完成任意 2 项得 50 积分与 10 好感", "cardTitle"))
        self.pomodoro_goal = _label("", "rewardGoalPending")
        self.todo_goal = _label("", "rewardGoalPending")
        self.active_goal = _label("", "rewardGoalPending")
        for goal in (self.pomodoro_goal, self.todo_goal, self.active_goal):
            goals_layout.addWidget(goal)
        self.daily_combo_label = _label("", "helperText")
        self.daily_combo_label.setWordWrap(True)
        goals_layout.addWidget(self.daily_combo_label)
        root.addWidget(goals_card)

        history_card = QFrame()
        history_card.setObjectName("historyListCard")
        self.history_card = history_card
        history_layout = QVBoxLayout(history_card)
        history_layout.setContentsMargins(13, 12, 10, 12)
        history_layout.setSpacing(8)
        history_layout.addWidget(_label("最近奖励", "cardTitle"))
        self.history_scroll = QScrollArea()
        self.history_scroll.setWidgetResizable(True)
        self.history_scroll.setMinimumHeight(135)
        self.history_scroll.setMaximumHeight(230)
        self.history_content = QWidget()
        self.history_rows = QVBoxLayout(self.history_content)
        self.history_rows.setContentsMargins(0, 0, 4, 0)
        self.history_rows.setSpacing(7)
        self.history_scroll.setWidget(self.history_content)
        history_layout.addWidget(self.history_scroll)
        root.addWidget(history_card)
        self.refresh()

    def refresh(self) -> None:
        summary = self.service.summary()
        self.points_value.setText(str(summary.points))
        self.affection_value.setText(str(summary.affection))
        self.level_value.setText(f"Lv.{summary.level.level}")
        self.level_name.setText(summary.level.name)
        self.streak_label.setText(f"连续活跃 {summary.current_streak} 天")
        current, span = summary.level.progress(summary.affection)
        self.level_progress.setValue(1000 if span == 0 else round(current / span * 1000))
        if summary.level.next_minimum is None:
            level_text = summary.level.benefit
        else:
            remaining = summary.level.next_minimum - summary.affection
            level_text = f"距下一级还需 {remaining} 好感度 · {summary.level.benefit}"
        self.level_hint.setText(level_text)

        weekly = summary.weekly
        self._set_goal(self.pomodoro_goal, "完成番茄钟", weekly.pomodoros, 5)
        self._set_goal(self.todo_goal, "完成待办", weekly.todos, 8)
        self._set_goal(self.active_goal, "活跃天数", weekly.active_days, 5, suffix="天")
        if weekly.reward_awarded:
            self.daily_combo_label.setText("本周奖励已领取 · 做得很好，继续按自己的节奏来。")
        else:
            daily = summary.daily
            todo_state = "✓" if daily.completed_todo else "○"
            focus_state = "✓" if daily.completed_pomodoro else "○"
            combo = "今日双目标奖励已领取" if daily.combo_awarded else "两项都完成可获额外奖励"
            self.daily_combo_label.setText(
                f"今日：{todo_state} 待办  {focus_state} 番茄钟 · {combo}"
            )
        self._render_entries(self.service.entries(limit=20))

    @staticmethod
    def _set_goal(
        label: QLabel,
        title: str,
        current: int,
        target: int,
        *,
        suffix: str = "个",
    ) -> None:
        done = current >= target
        label.setObjectName("rewardGoalDone" if done else "rewardGoalPending")
        label.setText(f"{'✓' if done else '○'} {title} {min(current, target)}/{target} {suffix}")
        label.style().unpolish(label)
        label.style().polish(label)

    def _render_entries(self, entries: list[RewardEntry]) -> None:
        while self.history_rows.count():
            item = self.history_rows.takeAt(0)
            if item is None:
                continue
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        if not entries:
            empty = _label("还没有奖励记录，先完成一个待办或番茄钟吧。", "helperText")
            empty.setWordWrap(True)
            self.history_rows.addWidget(empty)
        for entry in entries:
            row = QFrame()
            row.setObjectName("rewardEntry")
            layout = QHBoxLayout(row)
            layout.setContentsMargins(11, 8, 11, 8)
            copy = QVBoxLayout()
            copy.setSpacing(2)
            copy.addWidget(_label(entry.title, "cardTitle"))
            timestamp = entry.occurred_at.astimezone().strftime("%m-%d %H:%M")
            copy.addWidget(_label(f"{_KIND_LABELS[entry.kind]} · {timestamp}", "rewardMeta"))
            layout.addLayout(copy, 1)
            value = _label(f"+{entry.points} 分  +{entry.affection} 好感", "phaseBadge")
            layout.addWidget(value)
            self.history_rows.addWidget(row)
        self.history_rows.addStretch()


__all__ = ["REWARDS_STYLE", "RewardsDialog"]
