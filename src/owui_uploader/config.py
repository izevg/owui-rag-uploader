from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    webui_url: str = "http://localhost:3000"
    webui_token: str = ""
    database_url: str = "sqlite+aiosqlite:///./var/app.db"
    redis_url: str = "redis://localhost:6379/0"
    data_dir: Path = Path("./data")
    owui_poll_interval_sec: float = 2.0
    owui_poll_timeout_sec: float = 300.0
    # Rows stuck in uploading/processing_* longer than this are marked failed_network (recovery).
    stale_ingest_timeout_minutes: float = 15.0


def get_settings() -> Settings:
    return Settings()
