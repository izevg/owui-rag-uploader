from __future__ import annotations

from pathlib import Path

import httpx
import pytest
import respx

from owui_uploader.adapters.owui_client import OwuiClient, OwuiError, OwuiNetworkError
from owui_uploader.config import Settings


@pytest.fixture
def settings() -> Settings:
    return Settings(
        webui_url="http://owui",
        webui_token="tok",
        owui_poll_interval_sec=0.01,
        owui_poll_timeout_sec=1.0,
        owui_http_max_retries=0,
    )


@pytest.mark.asyncio
@respx.mock
async def test_upload_and_poll_and_add_happy_path(settings: Settings, tmp_path: Path) -> None:
    f = tmp_path / "a.txt"
    f.write_bytes(b"hello")

    respx.post("http://owui/api/v1/files/").mock(
        return_value=httpx.Response(200, json={"id": "file-1"})
    )
    respx.get("http://owui/api/v1/files/file-1/process/status").mock(
        return_value=httpx.Response(200, json={"status": "completed"})
    )
    respx.post("http://owui/api/v1/knowledge/k1/file/add").mock(
        return_value=httpx.Response(200, json={"ok": True})
    )

    client = OwuiClient(settings)
    fid = await client.upload_file(f)
    assert fid == "file-1"
    ticks: list[int] = []

    async def tick() -> None:
        ticks.append(1)

    await client.wait_processing_complete(fid, on_poll_tick=tick)
    assert len(ticks) >= 1
    out = await client.add_file_to_knowledge("k1", fid)
    assert out == {"ok": True}


@pytest.mark.asyncio
@respx.mock
async def test_upload_http_error(settings: Settings, tmp_path: Path) -> None:
    f = tmp_path / "b.txt"
    f.write_bytes(b"x")
    respx.post("http://owui/api/v1/files/").mock(return_value=httpx.Response(500, text="no"))
    client = OwuiClient(settings)
    with pytest.raises(OwuiError, match="Upload failed"):
        await client.upload_file(f)


@pytest.mark.asyncio
@respx.mock
async def test_add_to_knowledge_premature_returns_400(settings: Settings) -> None:
    respx.post("http://owui/api/v1/knowledge/k1/file/add").mock(
        return_value=httpx.Response(400, text="processing not complete")
    )
    client = OwuiClient(settings, correlation_id="t-add")
    with pytest.raises(OwuiError, match="Add to knowledge failed: 400"):
        await client.add_file_to_knowledge("k1", "file-1")


@pytest.mark.asyncio
@respx.mock
async def test_upload_retries_503_then_ok(tmp_path: Path) -> None:
    settings = Settings(
        webui_url="http://owui",
        webui_token="tok",
        owui_poll_interval_sec=0.01,
        owui_poll_timeout_sec=1.0,
        owui_http_max_retries=4,
        owui_http_retry_base_sec=0.0,
        owui_http_retry_max_sec=0.0,
    )
    f = tmp_path / "r.txt"
    f.write_bytes(b"z")
    respx.post("http://owui/api/v1/files/").mock(
        side_effect=[
            httpx.Response(503, text="busy"),
            httpx.Response(200, json={"id": "file-retry"}),
        ]
    )
    client = OwuiClient(settings)
    assert await client.upload_file(f) == "file-retry"


@pytest.mark.asyncio
@respx.mock
async def test_upload_network_error(settings: Settings, tmp_path: Path) -> None:
    f = tmp_path / "c.txt"
    f.write_bytes(b"x")
    respx.post("http://owui/api/v1/files/").mock(side_effect=httpx.ConnectError("down"))
    client = OwuiClient(settings)
    with pytest.raises(OwuiNetworkError):
        await client.upload_file(f)
