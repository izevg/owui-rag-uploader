from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from owui_uploader.config import Settings
from owui_uploader.db.models import FileRecord
from owui_uploader.db.session import async_session_maker
from owui_uploader.domain.file_status import FileStatus
from owui_uploader.services.redis_events import publish_file_event

logger = logging.getLogger(__name__)

_INFLIGHT: tuple[FileStatus, ...] = (
    FileStatus.UPLOADING,
    FileStatus.PROCESSING_OWUI,
    FileStatus.ADDING_TO_COLLECTION,
)


async def recover_stale_inflight(session: AsyncSession, settings: Settings) -> int:
    """
    Mark inflight rows older than cutoff as failed_network (worker crash / stuck).
    Emits one Redis event per row so the dashboard can update.
    """
    minutes = settings.stale_ingest_timeout_minutes
    if minutes <= 0:
        return 0
    cutoff = datetime.now(UTC) - timedelta(minutes=minutes)
    statuses = [s.value for s in _INFLIGHT]
    result = await session.execute(
        select(FileRecord.id, FileRecord.collection_id).where(
            FileRecord.status.in_(statuses),
            FileRecord.updated_at < cutoff,
        )
    )
    rows = list(result.all())
    if not rows:
        return 0
    ids = [r[0] for r in rows]
    msg = "Stale inflight state (timeout exceeded; worker may have crashed)"
    await session.execute(
        update(FileRecord)
        .where(FileRecord.id.in_(ids))
        .values(status=FileStatus.FAILED_NETWORK.value, last_error=msg)
    )
    await session.commit()
    for file_id, collection_id in rows:
        await publish_file_event(
            {
                "type": "file_status",
                "file_id": file_id,
                "collection_id": collection_id,
                "status": FileStatus.FAILED_NETWORK.value,
                "last_error": msg,
            }
        )
    logger.warning("marked %s stale inflight file(s) as failed_network", len(ids))
    return len(ids)


async def run_stale_recovery(settings: Settings) -> int:
    """Run stale recovery in a short-lived session (safe to call from HTTP handlers)."""
    async with async_session_maker() as session:
        return await recover_stale_inflight(session, settings)
