from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from owui_uploader.services.redis_events import subscribe_events

logger = logging.getLogger(__name__)

router = APIRouter(tags=["events"])


async def _sse_stream() -> AsyncIterator[bytes]:
    yield b": connected\n\n"
    try:
        async for payload in subscribe_events():
            yield f"data: {payload}\n\n".encode()
    except asyncio.CancelledError:
        raise
    except Exception:
        logger.exception("SSE stream failed")
        yield b'data: {"type":"error"}\n\n'


@router.get("/events/stream")
async def events_stream() -> StreamingResponse:
    return StreamingResponse(_sse_stream(), media_type="text/event-stream")


@router.get("/events")
async def events_alias() -> StreamingResponse:
    """Plan-compatible alias; same payload as /events/stream."""
    return StreamingResponse(_sse_stream(), media_type="text/event-stream")
