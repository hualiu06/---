"""Data models used by the cloud chat integration."""

import json
import math
from dataclasses import dataclass
from typing import Any, Literal

from .tools import ToolCall

Role = Literal["system", "user", "assistant", "tool"]
_DEFAULT_PROVIDER = "OpenAI-compatible"
_DEFAULT_BASE_URL = "https://api.openai.com/v1"
_DEFAULT_MODEL = "gpt-4o-mini"
_DEFAULT_TIMEOUT = 30.0
_DEFAULT_MAX_TOKENS = 1024
_DEFAULT_TEMPERATURE = 0.7


@dataclass(frozen=True, slots=True)
class ChatMessage:
    role: Role
    content: str
    tool_calls: tuple[ToolCall, ...] = ()
    tool_call_id: str | None = None

    def __post_init__(self) -> None:
        if self.role not in ("system", "user", "assistant", "tool"):
            raise ValueError(f"unsupported message role: {self.role}")
        if self.tool_calls and self.role != "assistant":
            raise ValueError("only assistant messages may contain tool calls")
        if self.role == "tool" and not self.tool_call_id:
            raise ValueError("tool messages require a tool_call_id")
        if self.role != "tool" and self.tool_call_id is not None:
            raise ValueError("tool_call_id is only valid for tool messages")

    def to_dict(self) -> dict[str, Any]:
        value: dict[str, Any] = {"role": self.role, "content": self.content}
        if self.tool_calls:
            value["tool_calls"] = [call.to_dict() for call in self.tool_calls]
        if self.tool_call_id is not None:
            value["tool_call_id"] = self.tool_call_id
        return value

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "ChatMessage":
        raw_calls = value.get("tool_calls", ())
        calls: list[ToolCall] = []
        if isinstance(raw_calls, list):
            for index, raw_call in enumerate(raw_calls):
                if not isinstance(raw_call, dict):
                    continue
                function = raw_call.get("function", {})
                if not isinstance(function, dict):
                    continue
                arguments = function.get("arguments", {})
                if isinstance(arguments, str):
                    try:
                        arguments = json.loads(arguments)
                    except (TypeError, ValueError):
                        arguments = {}
                if not isinstance(arguments, dict):
                    arguments = {}
                calls.append(
                    ToolCall(
                        str(raw_call.get("id") or f"tool_call_{index}"),
                        str(function.get("name", "")),
                        arguments,
                    )
                )
        return cls(
            role=value["role"],  # type: ignore[arg-type]
            content=str(value.get("content") or ""),
            tool_calls=tuple(calls),
            tool_call_id=(
                str(value["tool_call_id"]) if value.get("tool_call_id") is not None else None
            ),
        )


@dataclass(frozen=True, slots=True)
class ChatResponse:
    content: str = ""
    tool_calls: tuple[ToolCall, ...] = ()


@dataclass(frozen=True, slots=True)
class AiSettings:
    """Non-secret AI connection settings.

    API keys are deliberately excluded from this model and are persisted by
    :class:`AiSettingsService` in the operating system credential store.
    """

    enabled: bool = False
    provider: str = "OpenAI-compatible"
    base_url: str = "https://api.openai.com/v1"
    model: str = "gpt-4o-mini"
    timeout_seconds: float = 30.0
    max_tokens: int = 1024
    temperature: float = 0.7

    def __post_init__(self) -> None:
        provider = str(self.provider).strip() or _DEFAULT_PROVIDER
        base_url = str(self.base_url).strip()
        model = str(self.model).strip()
        object.__setattr__(self, "provider", provider)
        object.__setattr__(self, "base_url", base_url)
        object.__setattr__(self, "model", model)
        if not base_url:
            raise ValueError("base_url must not be empty")
        if not model:
            raise ValueError("model must not be empty")
        if not math.isfinite(self.timeout_seconds) or self.timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        if self.max_tokens <= 0:
            raise ValueError("max_tokens must be positive")
        if not math.isfinite(self.temperature) or not 0 <= self.temperature <= 2:
            raise ValueError("temperature must be between 0 and 2")

    def to_dict(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "provider": self.provider,
            "base_url": self.base_url,
            "model": self.model,
            "timeout_seconds": self.timeout_seconds,
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
        }

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "AiSettings":
        try:
            enabled_value = value.get("enabled", False)
            if isinstance(enabled_value, str):
                enabled = enabled_value.strip().lower() in {"1", "true", "yes", "on"}
            else:
                enabled = bool(enabled_value)
            return cls(
                enabled=enabled,
                provider=str(value.get("provider", _DEFAULT_PROVIDER)),
                base_url=str(value.get("base_url", _DEFAULT_BASE_URL)),
                model=str(value.get("model", _DEFAULT_MODEL)),
                timeout_seconds=float(value.get("timeout_seconds", _DEFAULT_TIMEOUT)),
                max_tokens=int(value.get("max_tokens", _DEFAULT_MAX_TOKENS)),
                temperature=float(value.get("temperature", _DEFAULT_TEMPERATURE)),
            )
        except (TypeError, ValueError) as exc:
            raise ValueError("invalid AI settings") from exc


__all__ = ["AiSettings", "ChatMessage", "ChatResponse", "Role"]
