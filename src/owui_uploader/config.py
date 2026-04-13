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
    # Max wall-clock time to wait for OWUI file processing (poll loop), default 30 min.
    owui_poll_timeout_sec: float = 1800.0
    # httpx timeouts for single long requests (default 30 min each).
    owui_upload_timeout_sec: float = 1800.0
    owui_add_timeout_sec: float = 1800.0
    # Per-request GET /process/status (each poll); total wait is owui_poll_timeout_sec.
    owui_status_request_timeout_sec: float = 120.0
    # Inflight rows without matching progress longer than this → failed_network. Default 120m so
    # a 30m upload + 30m add without mid-row DB touch does not false-positive (see README).
    stale_ingest_timeout_minutes: float = 120.0


def get_settings() -> Settings:
    return Settings()
