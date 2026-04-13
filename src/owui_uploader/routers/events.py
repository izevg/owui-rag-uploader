from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from owui_uploader.services.redis_events import subscribe_events

router = APIRouter(tags=["events"])


@router.get("/events/stream")
async def events_stream() -> StreamingResponse:
    async def gen() -> AsyncIterator[bytes]:
        yield b": connected\n\n"
        try:
            async for payload in subscribe_events():
                yield f"data: {payload}\n\n".encode()
        except asyncio.CancelledError:
            raise
        except Exception:
            yield b'data: {"type":"error"}\n\n'

    return StreamingResponse(gen(), media_type="text/event-stream")
