"""Application service coordinating settings, credentials and chat client."""

import threading
from collections.abc import Callable, Sequence

from .client import ChatClient, ConfigurationError
from .model import AiSettings, ChatMessage
from .settings import AiSettingsService


class ChatService:
    def __init__(self, settings_service: AiSettingsService, client: ChatClient) -> None:
        self.settings_service = settings_service
        self.client = client

    def settings(self) -> AiSettings:
        return self.settings_service.load()

    def complete(
        self,
        messages: Sequence[ChatMessage],
        *,
        on_delta: Callable[[str], None] | None = None,
        cancel_event: threading.Event | None = None,
    ) -> str:
        settings = self.settings()
        if not settings.enabled:
            raise ConfigurationError("AI 功能尚未启用")
        return self.client.chat(
            messages,
            settings,
            api_key=self.settings_service.get_api_key(),
            on_delta=on_delta,
            cancel_event=cancel_event,
        )

    stream_chat = complete
    chat = complete

    def cancel(self) -> None:
        cancel = getattr(self.client, "cancel", None)
        if callable(cancel):
            cancel()


__all__ = ["ChatService"]
