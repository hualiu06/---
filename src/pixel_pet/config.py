from pathlib import Path

from platformdirs import user_data_dir
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings; all values can be overridden with PIXEL_PET_* env vars."""

    model_config = SettingsConfigDict(
        env_prefix="PIXEL_PET_",
        env_file=(".env", ".env.local"),
        extra="ignore",
    )

    library_base_url: str | None = None
    library_timeout_seconds: float = 10.0
    data_dir: Path = Path(user_data_dir("PixelPet", "PixelPet"))


settings = Settings()
