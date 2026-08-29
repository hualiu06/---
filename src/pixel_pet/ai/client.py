"""Protocol and errors for chat backends."""

import threading
from collections.abc import Callable, Sequence
from typing import Any, Protocol

from .model import AiSettings, ChatMessage, ChatResponse


class ChatClientError(RuntimeError):
    """Base class for user-safe, non-secret chat errors."""


class ConfigurationError(ChatClientError):
    pass


class AuthenticationError(ChatClientError):
    pass


class RateLimitError(ChatClientError):
    pass


class ServerError(ChatClientError):
    pass


class RequestError(ChatClientError):
    pass


class CancelledError(ChatClientError):
    pass


class ChatClient(Protocol):
    def complete_response(
        self,
        messages: Sequence[ChatMessage],
        settings: AiSettings,
        *,
        api_key: str | None = None,
        tools: Sequence[dict[str, Any]] | None = None,
        on_delta: Callable[[str], None] | None = None,
        cancel_event: threading.Event | None = None,
    ) -> ChatResponse: ...

    def chat(
        self,
        messages: Sequence[ChatMessage],
        settings: AiSettings,
        *,
        api_key: str | None = None,
        on_delta: Callable[[str], None] | None = None,
        cancel_event: threading.Event | None = None,
    ) -> str: ...

    def stream_chat(
        self,
        messages: Sequence[ChatMessage],
        settings: AiSettings,
        *,
        api_key: str | None = None,
        on_delta: Callable[[str], None] | None = None,
        cancel_event: threading.Event | None = None,
    ) -> str: ...

    def close(self) -> None: ...

    async def aclose(self) -> None: ...

    def cancel(self) -> None: ...


__all__ = [
    "AuthenticationError",
    "CancelledError",
    "ChatClient",
    "ChatClientError",
    "ConfigurationError",
    "RateLimitError",
    "RequestError",
    "ServerError",
]
