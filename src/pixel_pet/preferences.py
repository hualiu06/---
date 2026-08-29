import json
import math
from pathlib import Path
from typing import Protocol


class Preferences(Protocol):
    def get_float(self, key: str, default: float) -> float: ...

    def set_float(self, key: str, value: float) -> None: ...

    def get_string(self, key: str, default: str) -> str: ...

    def set_string(self, key: str, value: str) -> None: ...


class JsonPreferences:
    """Tiny fault-tolerant preference store for desktop UI choices."""

    def __init__(self, path: Path | str) -> None:
        self._path = Path(path)

    @property
    def path(self) -> Path:
        return self._path

    def get_float(self, key: str, default: float) -> float:
        try:
            payload = self._read()
            value = payload.get(key, default)
            result = float(str(value))
            return result if math.isfinite(result) else default
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            return default

    def set_float(self, key: str, value: float) -> None:
        try:
            numeric_value = float(value)
            if not math.isfinite(numeric_value):
                return
            self._write_value(key, numeric_value)
        except (OSError, TypeError, ValueError):
            # Preferences are best-effort; a read-only profile must not stop
            # the user from resizing the pet for the current session.
            return

    def get_string(self, key: str, default: str) -> str:
        try:
            value = self._read().get(key, default)
            return value if isinstance(value, str) else default
        except (OSError, UnicodeError, json.JSONDecodeError):
            return default

    def set_string(self, key: str, value: str) -> None:
        if not isinstance(value, str):
            return
        try:
            self._write_value(key, value)
        except (OSError, TypeError, ValueError):
            return

    def _write_value(self, key: str, value: object) -> None:
        payload = self._read()
        payload[key] = value
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self._path.with_suffix(f"{self._path.suffix}.tmp")
        temporary.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        temporary.replace(self._path)

    def _read(self) -> dict[str, object]:
        if not self._path.exists():
            return {}
        try:
            payload = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            return {}
        return payload if isinstance(payload, dict) else {}


def default_preferences_path(data_dir: Path | str | None = None) -> Path:
    """Return the conventional preferences path for an application profile."""

    if data_dir is None:
        from platformdirs import user_data_dir

        data_dir = user_data_dir("PixelPet", "PixelPet")
    return Path(data_dir) / "preferences.json"


__all__ = ["JsonPreferences", "Preferences", "default_preferences_path"]
