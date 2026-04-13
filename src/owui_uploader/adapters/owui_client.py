from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any, cast

import httpx

from owui_uploader.config import Settings

logger = logging.getLogger(__name__)

# Open WebUI process/status API payload values (strings).
OWUI_FILE_STATUS_COMPLETED = "completed"
OWUI_FILE_STATUS_FAILED = "failed"


class OwuiError(Exception):
    """OWUI API returned an error."""


class OwuiNetworkError(OwuiError):
    """Transport/HTTP layer failure (timeouts, connection)."""


def _is_retryable_status_code(code: int) -> bool:
    return code == 429 or 500 <= code < 600


class OwuiClient:
    def __init__(
        self,
        settings: Settings,
        *,
        correlation_id: str | None = None,
    ) -> None:
        self._base = settings.webui_url.rstrip("/")
        self._token = settings.webui_token
        self._poll_interval = settings.owui_poll_interval_sec
        self._poll_timeout = settings.owui_poll_timeout_sec
        self._upload_timeout = settings.owui_upload_timeout_sec
        self._add_timeout = settings.owui_add_timeout_sec
        self._status_req_timeout = settings.owui_status_request_timeout_sec
        self._max_retries = settings.owui_http_max_retries
        self._retry_base = settings.owui_http_retry_base_sec
        self._retry_max = settings.owui_http_retry_max_sec
        self._cid = correlation_id

    def _log(self, level: int, msg: str, *args: object) -> None:
        if self._cid:
            msg = f"[cid={self._cid}] {msg}"
        logger.log(level, msg, *args)

    def _headers(self, *, json_body: bool = False) -> dict[str, str]:
        h: dict[str, str] = {
            "Authorization": f"Bearer {self._token}",
            "Accept": "application/json",
        }
        if json_body:
            h["Content-Type"] = "application/json"
        return h

    async def _sleep_backoff(self, attempt: int) -> None:
        delay = min(self._retry_max, self._retry_base * (2**attempt))
        self._log(
            logging.WARNING,
            "OWUI transient error; sleeping %.1fs before retry (attempt %s)",
            delay,
            attempt + 1,
        )
        await asyncio.sleep(delay)

    async def upload_file(self, path: Path) -> str:
        url = f"{self._base}/api/v1/files/"
        for attempt in range(self._max_retries + 1):
            try:
                with path.open("rb") as fh:
                    async with httpx.AsyncClient(timeout=self._upload_timeout) as client:
                        response = await client.post(
                            url,
                            headers=self._headers(),
                            files={"file": (path.name, fh, "application/octet-stream")},
                        )
            except OSError as e:
                raise OwuiError(f"Cannot read file: {e}") from e
            except httpx.HTTPError as e:
                if attempt < self._max_retries:
                    await self._sleep_backoff(attempt)
                    continue
                raise OwuiNetworkError(f"Upload request failed: {e}") from e

            if response.status_code == 200:
                data: dict[str, Any] = response.json()
                file_id = data.get("id")
                if not file_id:
                    raise OwuiError("Upload response missing id")
                return str(file_id)

            if _is_retryable_status_code(response.status_code) and attempt < self._max_retries:
                self._log(
                    logging.WARNING,
                    "upload HTTP %s: %s",
                    response.status_code,
                    response.text[:500],
                )
                await self._sleep_backoff(attempt)
                continue

            self._log(logging.WARNING, "upload failed: %s", response.text)
            raise OwuiError(f"Upload failed: {response.status_code} {response.text}")

        raise RuntimeError("upload_file: retry loop exhausted")

    async def _get_process_status_response(
        self, client: httpx.AsyncClient, owui_file_id: str
    ) -> httpx.Response:
        url = f"{self._base}/api/v1/files/{owui_file_id}/process/status"
        for attempt in range(self._max_retries + 1):
            try:
                response = await client.get(url, headers=self._headers())
            except httpx.HTTPError as e:
                if attempt < self._max_retries:
                    await self._sleep_backoff(attempt)
                    continue
                raise OwuiNetworkError(f"Status poll failed: {e}") from e

            if response.status_code == 200:
                return response

            if _is_retryable_status_code(response.status_code) and attempt < self._max_retries:
                self._log(
                    logging.WARNING,
                    "process/status HTTP %s: %s",
                    response.status_code,
                    response.text[:500],
                )
                await self._sleep_backoff(attempt)
                continue

            return response

        raise RuntimeError("_get_process_status_response: retry loop exhausted")

    async def wait_processing_complete(
        self,
        owui_file_id: str,
        *,
        on_poll_tick: Callable[[], Awaitable[None]] | None = None,
    ) -> None:
        """Poll OWUI until completed/failed. on_poll_tick refreshes DB liveness each loop."""
        loop = asyncio.get_running_loop()
        deadline = loop.time() + self._poll_timeout
        async with httpx.AsyncClient(timeout=self._status_req_timeout) as client:
            while True:
                if on_poll_tick is not None:
                    await on_poll_tick()
                if loop.time() > deadline:
                    raise OwuiError("File processing timed out")
                response = await self._get_process_status_response(client, owui_file_id)
                if response.status_code != 200:
                    raise OwuiError(f"Status poll failed: {response.status_code} {response.text}")
                data: dict[str, Any] = response.json()
                status = data.get("status")
                if status == OWUI_FILE_STATUS_COMPLETED:
                    return
                if status == OWUI_FILE_STATUS_FAILED:
                    err = data.get("error", "unknown")
                    raise OwuiError(f"Processing failed: {err}")
                await asyncio.sleep(self._poll_interval)

    async def add_file_to_knowledge(self, knowledge_id: str, file_id: str) -> dict[str, Any]:
        url = f"{self._base}/api/v1/knowledge/{knowledge_id}/file/add"
        for attempt in range(self._max_retries + 1):
            try:
                async with httpx.AsyncClient(timeout=self._add_timeout) as client:
                    response = await client.post(
                        url,
                        headers=self._headers(json_body=True),
                        json={"file_id": file_id},
                    )
            except httpx.HTTPError as e:
                if attempt < self._max_retries:
                    await self._sleep_backoff(attempt)
                    continue
                raise OwuiNetworkError(f"Add to knowledge request failed: {e}") from e

            if response.status_code == 200:
                return cast(dict[str, Any], response.json())

            if _is_retryable_status_code(response.status_code) and attempt < self._max_retries:
                self._log(
                    logging.WARNING,
                    "add to knowledge HTTP %s: %s",
                    response.status_code,
                    response.text[:500],
                )
                await self._sleep_backoff(attempt)
                continue

            raise OwuiError(f"Add to knowledge failed: {response.status_code} {response.text}")

        raise RuntimeError("add_file_to_knowledge: retry loop exhausted")
