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
    # Max wall-clock time to wait for OWUI file processing (poll loop). Default ~33 min so the
    # client does not stop exactly when OWUI may still report "up to 30 min" processing.
    owui_poll_timeout_sec: float = 1980.0
    # httpx timeouts for single long requests (default 30 min each).
    owui_upload_timeout_sec: float = 1800.0
    owui_add_timeout_sec: float = 1800.0
    # Per-request GET /process/status (each poll); total wait is owui_poll_timeout_sec.
    owui_status_request_timeout_sec: float = 120.0
    # Retry Open WebUI HTTP 5xx and 429 with exponential backoff (per logical request).
    # Total attempts = 1 + owui_http_max_retries.
    owui_http_max_retries: int = 4
    owui_http_retry_base_sec: float = 1.0
    owui_http_retry_max_sec: float = 60.0
    # Inflight rows without matching progress longer than this → failed_network. Default 120m so
    # a 30m upload + 30m add without mid-row DB touch does not false-positive (see README).
    stale_ingest_timeout_minutes: float = 120.0


def get_settings() -> Settings:
    return Settings()
