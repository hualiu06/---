from datetime import UTC, datetime, timedelta

from pixel_pet.core.events import EventBus, PomodoroCompleted, RewardGranted, TodoCompleted
from pixel_pet.pomodoro.repository import JsonPomodoroRepository
from pixel_pet.pomodoro.service import PomodoroEvent, PomodoroService
from pixel_pet.rewards.model import RewardKind
from pixel_pet.rewards.repository import JsonRewardRepository
from pixel_pet.rewards.service import RewardService
from pixel_pet.todo.model import TodoItem
from pixel_pet.todo.repository import JsonTodoRepository
from pixel_pet.todo.service import TodoService


def test_event_bus_deduplicates_and_unsubscribes_handlers() -> None:
    bus = EventBus()
    received: list[TodoCompleted] = []

    bus.subscribe(TodoCompleted, received.append)
    bus.subscribe(TodoCompleted, received.append)
    event = TodoCompleted(TodoItem("todo", "测试"))
    bus.publish(event)
    assert received == [event]

    bus.unsubscribe(TodoCompleted, received.append)
    bus.publish(event)
    assert received == [event]


def test_todo_service_publishes_only_new_completion(tmp_path) -> None:
    bus = EventBus()
    events: list[TodoCompleted] = []
    bus.subscribe(TodoCompleted, events.append)
    service = TodoService(JsonTodoRepository(tmp_path / "todos.json"), event_bus=bus)
    item = service.create("事件测试")

    service.set_completed(item.id, True)
    service.set_completed(item.id, True)
    service.set_completed(item.id, False)
    service.set_completed(item.id, True)

    assert [event.item.id for event in events] == [item.id, item.id]


def test_pomodoro_service_publishes_completed_record(tmp_path) -> None:
    now = datetime(2026, 8, 28, 9, 0, tzinfo=UTC)
    current = [now]
    bus = EventBus()
    events: list[PomodoroCompleted] = []
    bus.subscribe(PomodoroCompleted, events.append)
    service = PomodoroService(
        JsonPomodoroRepository(tmp_path / "pomodoro.json"),
        clock=lambda: current[0],
        event_bus=bus,
    )
    service.start_focus("专注", 1, 1)
    current[0] += timedelta(minutes=1, seconds=1)

    assert service.tick() == PomodoroEvent.FOCUS_COMPLETED
    assert len(events) == 1
    assert events[0].record.task_name == "专注"
    assert events[0].record.planned_seconds == 60


def test_reward_service_subscribes_to_domain_events(tmp_path) -> None:
    bus = EventBus()
    granted: list[RewardGranted] = []
    bus.subscribe(RewardGranted, granted.append)
    rewards = RewardService(JsonRewardRepository(tmp_path / "rewards.json"), event_bus=bus)
    moment = datetime(2026, 8, 28, 10, 0, tzinfo=UTC)
    item = TodoItem("todo", "完成事件", completed=True, completed_at=moment)

    bus.publish(TodoCompleted(item))
    bus.publish(TodoCompleted(item))

    assert len(granted) == 1
    assert granted[0].outcome.points == 4
    assert rewards.entries()[0].kind == RewardKind.TODO
    rewards.close()


def test_reward_service_close_detaches_handlers(tmp_path) -> None:
    bus = EventBus()
    rewards = RewardService(JsonRewardRepository(tmp_path / "rewards.json"), event_bus=bus)
    rewards.close()
    bus.publish(
        TodoCompleted(
            TodoItem(
                "todo", "关闭后不处理", completed=True, completed_at=datetime.now(UTC)
            )
        )
    )
    assert rewards.entries() == []
