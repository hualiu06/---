import json
from datetime import UTC, datetime

from pixel_pet.todo.model import TodoItem
from pixel_pet.todo.repository import JsonTodoRepository
from pixel_pet.todo.service import TodoService


def test_todo_repository_round_trip(tmp_path) -> None:
    repository = JsonTodoRepository(tmp_path / "todos.json")
    created_at = datetime(2026, 8, 23, 9, 0, tzinfo=UTC)
    item = TodoItem("one", "准备演示", created_at=created_at)

    repository.add(item)
    payload = json.loads((tmp_path / "todos.json").read_text(encoding="utf-8"))
    assert payload["version"] == 1
    assert len(payload["todos"]) == 1
    loaded = repository.get("one")

    assert loaded == item


def test_todo_service_toggles_completion_and_filters(tmp_path) -> None:
    service = TodoService(JsonTodoRepository(tmp_path / "todos.json"))
    first = service.create("先完成第一项")
    second = service.create("再完成第二项")

    completed = service.toggle(first.id)

    assert completed.completed
    assert [item.id for item in service.pending()] == [second.id]
    assert [item.id for item in service.completed()] == [first.id]
    assert service.get(first.id) == completed


def test_todo_repository_recovers_from_corrupt_or_partial_json(tmp_path) -> None:
    path = tmp_path / "todos.json"
    path.write_text(
        '[{"id": "good", "title": "保留这一项", '
        '"created_at": "2026-08-23T09:00:00+00:00"}, {"broken": true}]',
        encoding="utf-8",
    )

    repository = JsonTodoRepository(path)
    assert [item.id for item in repository.list_all()] == ["good"]

    path.write_text("not json", encoding="utf-8")
    assert repository.list_all() == []
