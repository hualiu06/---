from datetime import UTC, datetime, timedelta

from pixel_pet.pomodoro.repository import PomodoroRecord
from pixel_pet.rewards.model import RewardKind, affection_level
from pixel_pet.rewards.repository import JsonRewardRepository
from pixel_pet.rewards.service import RewardService
from pixel_pet.todo.model import TodoItem
from pixel_pet.ui.rewards_dialog import RewardsDialog


def test_todo_reward_is_idempotent_and_unchecking_does_not_reward(tmp_path) -> None:
    service = RewardService(JsonRewardRepository(tmp_path / "rewards.json"))
    completed_at = datetime(2026, 8, 25, 9, 0, tzinfo=UTC)
    item = TodoItem("todo-1", "整理资料", completed=True, completed_at=completed_at)

    first = service.award_todo_completion(item)
    second = service.award_todo_completion(item)
    pending = service.award_todo_completion(item.with_completed(False))

    assert first.points == 4
    assert first.affection == 2
    assert second.points == 0
    assert not pending.awarded
    assert service.summary(on=completed_at.date()).points == 4


def test_pomodoro_and_daily_combo_rewards(tmp_path) -> None:
    service = RewardService(JsonRewardRepository(tmp_path / "rewards.json"))
    started = datetime(2026, 8, 25, 10, 0, tzinfo=UTC)
    completed = started + timedelta(minutes=25)
    record = PomodoroRecord("阅读", started, completed, 25 * 60)

    pomodoro = service.award_pomodoro_completion(record)
    todo = TodoItem("todo-2", "写摘要", completed=True, completed_at=completed)
    combo = service.award_todo_completion(todo)

    assert pomodoro.points == 5
    assert pomodoro.affection == 3
    assert combo.points == 14  # todo 4 + today's two-goal bonus 10
    assert combo.affection == 10  # todo 2 + today's two-goal bonus 8
    summary = service.summary(on=completed.date())
    assert summary.daily.combo_awarded
    assert summary.points == 19
    assert summary.affection == 13


def test_streak_milestones_are_awarded_once(tmp_path) -> None:
    service = RewardService(JsonRewardRepository(tmp_path / "rewards.json"))
    first = datetime(2026, 8, 20, 9, 0, tzinfo=UTC)
    for offset in range(3):
        day = first + timedelta(days=offset)
        item = TodoItem(
            f"todo-{offset}",
            f"任务 {offset}",
            completed=True,
            completed_at=day,
        )
        outcome = service.award_todo_completion(item)

    assert outcome.points == 9  # todo 4 + three-day streak 5
    assert outcome.affection == 4
    assert len([entry for entry in service.entries() if entry.kind == RewardKind.STREAK]) == 1
    assert service.summary(on=(first + timedelta(days=2)).date()).current_streak == 3


def test_weekly_reward_requires_any_two_goals(tmp_path) -> None:
    service = RewardService(JsonRewardRepository(tmp_path / "rewards.json"))
    monday = datetime(2026, 8, 24, 9, 0, tzinfo=UTC)
    for index in range(5):
        started = monday + timedelta(hours=index)
        service.award_pomodoro_completion(
            PomodoroRecord(
                f"专注 {index}", started, started + timedelta(minutes=25), 25 * 60
            )
        )
    for index in range(8):
        completed_at = monday + timedelta(hours=8 + index)
        service.award_todo_completion(
            TodoItem(
                f"todo-{index}",
                f"待办 {index}",
                completed=True,
                completed_at=completed_at,
            )
        )

    summary = service.summary(on=monday.date())
    assert summary.weekly.pomodoros == 5
    assert summary.weekly.todos == 8
    assert summary.weekly.completed_goals == 2
    assert summary.weekly.reward_awarded
    assert any(entry.kind == RewardKind.WEEKLY for entry in service.entries())


def test_affection_levels_have_progression() -> None:
    assert affection_level(0).level == 1
    assert affection_level(100).level == 2
    assert affection_level(3000).level == 10


def test_reward_repository_round_trip(tmp_path) -> None:
    path = tmp_path / "rewards.json"
    service = RewardService(JsonRewardRepository(path))
    moment = datetime(2026, 8, 25, 9, 0, tzinfo=UTC)
    service.award_todo_completion(
        TodoItem("todo-1", "记录", completed=True, completed_at=moment)
    )

    payload = path.read_text(encoding="utf-8")
    assert '"version": 1' in payload
    loaded = JsonRewardRepository(path).list_all()
    assert loaded[0].kind == RewardKind.TODO
    assert loaded[0].points == 4


def test_rewards_dialog_shows_summary_and_weekly_goals(qtbot, tmp_path) -> None:
    service = RewardService(JsonRewardRepository(tmp_path / "rewards.json"))
    moment = datetime(2026, 8, 25, 9, 0, tzinfo=UTC)
    service.award_todo_completion(
        TodoItem("todo-1", "记录", completed=True, completed_at=moment)
    )
    dialog = RewardsDialog(service)
    qtbot.addWidget(dialog)

    assert dialog.points_value.text() == "4"
    assert dialog.affection_value.text() == "2"
    assert dialog.level_value.text() == "Lv.1"
    assert "完成待办" in dialog.todo_goal.text()
    assert "最近奖励" in dialog.history_card.findChildren(type(dialog.level_name))[0].text()
