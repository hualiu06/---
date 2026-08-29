"""Structured tools exposed by cloud chat to the desktop-pet application.

Only the schemas and validation rules live here.  Actual Qt and persistence
operations stay in the application window and therefore always run on the GUI
thread.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class ToolCall:
    id: str
    name: str
    arguments: Mapping[str, Any]

    def __post_init__(self) -> None:
        if not self.id.strip():
            raise ValueError("tool call id must not be empty")
        if not self.name.strip():
            raise ValueError("tool name must not be empty")

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "type": "function",
            "function": {
                "name": self.name,
                "arguments": json.dumps(
                    dict(self.arguments), ensure_ascii=False, separators=(",", ":")
                ),
            },
        }


@dataclass(frozen=True, slots=True)
class ToolResult:
    ok: bool
    message: str
    data: Mapping[str, Any] | None = None

    def to_content(self) -> str:
        payload: dict[str, Any] = {"ok": self.ok, "message": self.message}
        if self.data:
            payload.update(self.data)
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


@dataclass(frozen=True, slots=True)
class ToolSpec:
    name: str
    description: str
    parameters: Mapping[str, Any]
    requires_confirmation: bool = False

    def to_api_dict(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": dict(self.parameters),
            },
        }


_EMPTY_PARAMETERS = {
    "type": "object",
    "properties": {},
    "additionalProperties": False,
}

INTERNAL_TOOL_SPECS: tuple[ToolSpec, ...] = (
    ToolSpec(
        "open_pomodoro",
        "打开桌面宠物的番茄钟界面；有计时则显示状态，否则显示新建番茄钟界面。",
        _EMPTY_PARAMETERS,
    ),
    ToolSpec(
        "open_notes",
        "打开桌面宠物的便签界面。",
        _EMPTY_PARAMETERS,
    ),
    ToolSpec(
        "open_todos",
        "打开桌面宠物的待办界面。",
        _EMPTY_PARAMETERS,
    ),
    ToolSpec(
        "open_rewards",
        "打开桌面宠物的成长与积分界面。",
        _EMPTY_PARAMETERS,
    ),
    ToolSpec(
        "open_shop",
        "打开桌面宠物的积分商店界面。",
        _EMPTY_PARAMETERS,
    ),
    ToolSpec(
        "create_note",
        "创建一条本地便签。仅在用户明确要求记录内容时调用。",
        {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "可选的便签标题，最多 120 字。"},
                "content": {"type": "string", "description": "便签正文，不能为空。"},
                "pinned": {"type": "boolean", "description": "是否置顶，默认 false。"},
            },
            "required": ["content"],
            "additionalProperties": False,
        },
        requires_confirmation=True,
    ),
    ToolSpec(
        "create_todo",
        "创建一条本地待办事项。仅在用户明确要求添加任务时调用。",
        {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "待办内容，最多 200 字。"},
            },
            "required": ["title"],
            "additionalProperties": False,
        },
        requires_confirmation=True,
    ),
    ToolSpec(
        "set_todo_completed",
        "按标题将一条本地待办设为已完成或未完成；标题必须能唯一匹配。",
        {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "需要操作的待办标题。"},
                "completed": {"type": "boolean", "description": "true 为完成，false 为恢复。"},
            },
            "required": ["title", "completed"],
            "additionalProperties": False,
        },
        requires_confirmation=True,
    ),
    ToolSpec(
        "start_pomodoro",
        "立即启动一轮本地番茄钟。只有用户给出或同意任务和时长后才调用。",
        {
            "type": "object",
            "properties": {
                "task_name": {"type": "string", "description": "本轮专注任务。"},
                "focus_minutes": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 180,
                    "description": "专注分钟数。",
                },
                "break_minutes": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 60,
                    "description": "休息分钟数。",
                },
            },
            "required": ["task_name", "focus_minutes", "break_minutes"],
            "additionalProperties": False,
        },
        requires_confirmation=True,
    ),
)

INTERNAL_TOOL_DEFINITIONS: tuple[dict[str, Any], ...] = tuple(
    spec.to_api_dict() for spec in INTERNAL_TOOL_SPECS
)
_SPECS_BY_NAME = {spec.name: spec for spec in INTERNAL_TOOL_SPECS}

INTERNAL_TOOLS_SYSTEM_PROMPT = (
    "你可以使用桌面宠物提供的工具打开番茄钟、便签和待办界面，也可以创建便签、"
    "成长与积分界面和积分商店，创建或更新待办、启动番茄钟。需要操作应用时请调用工具，不要声称已经完成尚未"
    "调用的操作。创建和修改本地数据、启动计时会由应用向用户确认。不要索要或输出 "
    "API Key。除工具结果明确返回的数据外，不要假设本地数据内容。"
)


def tool_spec(name: str) -> ToolSpec | None:
    return _SPECS_BY_NAME.get(name)


def validate_tool_call(call: ToolCall) -> ToolCall:
    """Validate untrusted model arguments and return normalized values."""

    spec = tool_spec(call.name)
    if spec is None:
        raise ValueError(f"不支持的内部功能：{call.name}")
    arguments = dict(call.arguments)
    allowed = set(spec.parameters.get("properties", {}))
    unknown = set(arguments) - allowed
    if unknown:
        raise ValueError(f"工具参数包含未知字段：{', '.join(sorted(unknown))}")

    if call.name in {
        "open_pomodoro",
        "open_notes",
        "open_todos",
        "open_rewards",
        "open_shop",
    }:
        if arguments:
            raise ValueError("打开界面不需要额外参数")
        normalized: dict[str, Any] = {}
    elif call.name == "create_note":
        content = _required_text(arguments, "content", 20_000)
        title = _optional_text(arguments, "title", 120)
        pinned = _boolean(arguments, "pinned", default=False)
        normalized = {"title": title, "content": content, "pinned": pinned}
    elif call.name == "create_todo":
        normalized = {"title": _required_text(arguments, "title", 200)}
    elif call.name == "set_todo_completed":
        normalized = {
            "title": _required_text(arguments, "title", 200),
            "completed": _boolean(arguments, "completed"),
        }
    elif call.name == "start_pomodoro":
        normalized = {
            "task_name": _required_text(arguments, "task_name", 120),
            "focus_minutes": _integer(arguments, "focus_minutes", 1, 180),
            "break_minutes": _integer(arguments, "break_minutes", 1, 60),
        }
    else:  # pragma: no cover - the whitelist above is exhaustive
        raise ValueError(f"不支持的内部功能：{call.name}")
    return ToolCall(call.id, call.name, normalized)


def describe_tool_call(call: ToolCall) -> tuple[str, str]:
    arguments = call.arguments
    if call.name == "create_note":
        title = str(arguments.get("title", "")).strip() or "无标题便签"
        content = str(arguments.get("content", "")).strip()
        preview = content if len(content) <= 180 else content[:177] + "…"
        return "创建便签", f"{title}\n\n{preview}"
    if call.name == "create_todo":
        return "添加待办", str(arguments.get("title", ""))
    if call.name == "set_todo_completed":
        action = "标记为已完成" if arguments.get("completed") else "恢复为未完成"
        return "更新待办", f"{arguments.get('title', '')}\n\n{action}"
    if call.name == "start_pomodoro":
        return (
            "启动番茄钟",
            (
                f"任务：{arguments.get('task_name', '')}\n"
                f"专注 {arguments.get('focus_minutes')} 分钟 · "
                f"休息 {arguments.get('break_minutes')} 分钟"
            ),
        )
    return "使用内部功能", call.name


def _required_text(arguments: Mapping[str, Any], name: str, maximum: int) -> str:
    value = arguments.get(name)
    if not isinstance(value, str):
        raise TypeError(f"参数 {name} 必须是文本")
    normalized = value.strip()
    if not normalized:
        raise ValueError(f"参数 {name} 不能为空")
    if len(normalized) > maximum:
        raise ValueError(f"参数 {name} 最多 {maximum} 个字符")
    return normalized


def _optional_text(arguments: Mapping[str, Any], name: str, maximum: int) -> str:
    value = arguments.get(name, "")
    if not isinstance(value, str):
        raise TypeError(f"参数 {name} 必须是文本")
    normalized = value.strip()
    if len(normalized) > maximum:
        raise ValueError(f"参数 {name} 最多 {maximum} 个字符")
    return normalized


def _boolean(arguments: Mapping[str, Any], name: str, *, default: bool | None = None) -> bool:
    if name not in arguments and default is not None:
        return default
    value = arguments.get(name)
    if not isinstance(value, bool):
        raise TypeError(f"参数 {name} 必须是布尔值")
    return value


def _integer(arguments: Mapping[str, Any], name: str, minimum: int, maximum: int) -> int:
    value = arguments.get(name)
    if not isinstance(value, int) or isinstance(value, bool):
        raise TypeError(f"参数 {name} 必须是整数")
    if value < minimum or value > maximum:
        raise ValueError(f"参数 {name} 必须在 {minimum} 到 {maximum} 之间")
    return value


def tool_definitions() -> Sequence[dict[str, Any]]:
    """Return a copy-friendly view for callers that should not mutate the catalog."""

    return INTERNAL_TOOL_DEFINITIONS


__all__ = [
    "INTERNAL_TOOLS_SYSTEM_PROMPT",
    "INTERNAL_TOOL_DEFINITIONS",
    "INTERNAL_TOOL_SPECS",
    "ToolCall",
    "ToolResult",
    "ToolSpec",
    "describe_tool_call",
    "tool_definitions",
    "tool_spec",
    "validate_tool_call",
]
