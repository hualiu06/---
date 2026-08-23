"""Credential storage adapters.

``keyring`` is optional so the application can still run in environments such
as tests or a portable build.  The in-memory implementation is useful for
tests and for an explicitly session-only key.
"""

from collections.abc import Mapping
from typing import Protocol


class SecretStoreError(RuntimeError):
    pass


class SecretStore(Protocol):
    def get(self, name: str) -> str | None: ...

    def set(self, name: str, value: str) -> None: ...

    def delete(self, name: str) -> None: ...


class MemorySecretStore:
    def __init__(self, values: Mapping[str, str] | None = None) -> None:
        self._values: dict[str, str] = dict(values or {})

    def get(self, name: str) -> str | None:
        return self._values.get(name)

    def set(self, name: str, value: str) -> None:
        self._values[name] = value

    def delete(self, name: str) -> None:
        self._values.pop(name, None)

    get_secret = get
    set_secret = set
    delete_secret = delete


class KeyringSecretStore:
    """Store secrets in the platform credential manager via ``keyring``."""

    def __init__(self, service_name: str = "pixel-pet") -> None:
        try:
            import keyring  # type: ignore[import-not-found]
        except ImportError as exc:
            raise SecretStoreError("keyring package is not installed") from exc
        self._keyring = keyring
        self._service_name = service_name

    def get(self, name: str) -> str | None:
        try:
            return self._keyring.get_password(self._service_name, name)
        except Exception as exc:  # keyring backends expose varied exceptions
            raise SecretStoreError("unable to read credential store") from exc

    def set(self, name: str, value: str) -> None:
        try:
            self._keyring.set_password(self._service_name, name, value)
        except Exception as exc:
            raise SecretStoreError("unable to write credential store") from exc

    def delete(self, name: str) -> None:
        try:
            self._keyring.delete_password(self._service_name, name)
        except Exception as exc:
            # Deleting a missing key is intentionally idempotent.
            if exc.__class__.__name__ != "PasswordDeleteError":
                raise SecretStoreError("unable to delete credential") from exc

    get_secret = get
    set_secret = set
    delete_secret = delete


__all__ = ["KeyringSecretStore", "MemorySecretStore", "SecretStore", "SecretStoreError"]
