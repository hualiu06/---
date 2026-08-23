"""Data models used by the cloud chat integration."""

import math
from dataclasses import dataclass
from typing import Any, Literal

Role = Literal["system", "user", "assistant"]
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

    def __post_init__(self) -> None:
        if self.role not in ("system", "user", "assistant"):
            raise ValueError(f"unsupported message role: {self.role}")

    def to_dict(self) -> dict[str, str]:
        return {"role": self.role, "content": self.content}

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "ChatMessage":
        return cls(role=value["role"], content=str(value.get("content", "")))  # type: ignore[arg-type]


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


__all__ = ["AiSettings", "ChatMessage", "Role"]
