"""Cloud AI integration for Pixel Pet.

The package intentionally depends only on the OpenAI-compatible HTTP API.  A
provider can therefore be selected by changing the base URL and model in the
settings dialog.
"""

from .client import (
    AuthenticationError,
    CancelledError,
    ChatClient,
    ChatClientError,
    ConfigurationError,
    RateLimitError,
    RequestError,
    ServerError,
)
from .model import AiSettings, ChatMessage
from .openai_compatible import OpenAICompatibleChatClient, OpenAICompatibleClient
from .secrets import KeyringSecretStore, MemorySecretStore, SecretStore, SecretStoreError
from .service import ChatService
from .settings import AiSettingsService, default_ai_settings_path

__all__ = [
    "AiSettings",
    "AiSettingsService",
    "AuthenticationError",
    "CancelledError",
    "ChatClient",
    "ChatClientError",
    "ChatMessage",
    "ChatService",
    "ConfigurationError",
    "KeyringSecretStore",
    "MemorySecretStore",
    "OpenAICompatibleChatClient",
    "OpenAICompatibleClient",
    "RateLimitError",
    "RequestError",
    "SecretStore",
    "SecretStoreError",
    "ServerError",
    "default_ai_settings_path",
]
