"""Persistence for AI settings and their separate API key."""

import json
from pathlib import Path

from .model import AiSettings
from .secrets import KeyringSecretStore, MemorySecretStore, SecretStore, SecretStoreError


class AiSettingsService:
    def __init__(
        self,
        path: Path | str | None = None,
        secret_store: SecretStore | None = None,
        credential_name: str = "cloud-api-key",
    ) -> None:
        self._path = Path(path) if path is not None else default_ai_settings_path()
        self._session_only = False
        if secret_store is not None:
            self._secret_store = secret_store
            self._session_only = isinstance(secret_store, MemorySecretStore)
        else:
            try:
                self._secret_store = KeyringSecretStore()
            except SecretStoreError:
                # Portable/test environments may not provide a keyring backend.
                self._secret_store = MemorySecretStore()
                self._session_only = True
        self._credential_name = credential_name

    @property
    def path(self) -> Path:
        return self._path

    @property
    def secret_store(self) -> SecretStore:
        return self._secret_store

    @property
    def uses_session_only_credentials(self) -> bool:
        """Whether the current credential adapter survives app restarts."""

        return self._session_only

    def load(self) -> AiSettings:
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
            return AiSettings.from_dict(raw) if isinstance(raw, dict) else AiSettings()
        except (OSError, UnicodeError, json.JSONDecodeError, ValueError, TypeError):
            return AiSettings()

    load_settings = load

    def save(self, settings: AiSettings, api_key: str | None = None) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self._path.with_suffix(f"{self._path.suffix}.tmp")
        temporary.write_text(
            json.dumps(settings.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
        )
        temporary.replace(self._path)
        if api_key is not None:
            self.set_api_key(api_key)

    save_settings = save

    def get_api_key(self) -> str | None:
        return self._secret_store.get(self._credential_name)

    def set_api_key(self, api_key: str) -> None:
        value = api_key.strip()
        if value:
            self._secret_store.set(self._credential_name, value)

    def clear_api_key(self) -> None:
        self._secret_store.delete(self._credential_name)


def default_ai_settings_path(data_dir: Path | str | None = None) -> Path:
    """Return the conventional non-secret settings path."""

    if data_dir is None:
        from platformdirs import user_data_dir

        data_dir = user_data_dir("PixelPet", "PixelPet")
    return Path(data_dir) / "ai_settings.json"


__all__ = ["AiSettingsService", "default_ai_settings_path"]
