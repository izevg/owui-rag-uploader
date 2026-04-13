from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator
from typing import Any

import redis.asyncio as aioredis

from owui_uploader.config import get_settings

logger = logging.getLogger(__name__)

CHANNEL = "owui_uploader:file_events"


def _redis() -> aioredis.Redis:
    settings = get_settings()
    return aioredis.from_url(settings.redis_url, decode_responses=True)


async def publish_file_event(payload: dict[str, Any]) -> None:
    try:
        r = _redis()
        await r.publish(CHANNEL, json.dumps(payload))
        await r.aclose()
    except Exception:
        logger.exception("redis publish failed")


async def subscribe_events() -> AsyncIterator[str]:
    """Yield JSON payloads from Redis pubsub (for SSE)."""
    r = _redis()
    pubsub = r.pubsub()
    try:
        await pubsub.subscribe(CHANNEL)
        async for msg in pubsub.listen():
            if msg["type"] == "message" and isinstance(msg["data"], str):
                yield msg["data"]
    finally:
        await pubsub.unsubscribe(CHANNEL)
        await pubsub.close()
        await r.aclose()
