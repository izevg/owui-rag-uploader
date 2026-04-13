from __future__ import annotations

import logging

from owui_uploader.adapters.owui_client import OwuiClient, OwuiError, OwuiNetworkError
from owui_uploader.config import get_settings
from owui_uploader.db.repository import FileRepository
from owui_uploader.db.session import async_session_maker
from owui_uploader.domain.file_status import FileStatus, is_terminal
from owui_uploader.services.redis_events import publish_file_event
from owui_uploader.workers.broker import broker

logger = logging.getLogger(__name__)


async def _emit(
    file_id: int,
    collection_id: str,
    status: FileStatus,
    last_error: str | None,
) -> None:
    await publish_file_event(
        {
            "type": "file_status",
            "file_id": file_id,
            "collection_id": collection_id,
            "status": status.value,
            "last_error": last_error,
        }
    )


async def _fail(
    file_id: int,
    collection_id: str,
    status: FileStatus,
    message: str,
) -> None:
    async with async_session_maker() as session:
        repo = FileRepository(session)
        await repo.set_status(file_id, status, error=message)
    await _emit(file_id, collection_id, status, message)


@broker.task(task_name="ingest_file")
async def ingest_file(file_id: int) -> None:
    settings = get_settings()
    cid = f"ingest-{file_id}"
    client = OwuiClient(settings, correlation_id=cid)

    async with async_session_maker() as session:
        repo = FileRepository(session)
        row = await repo.get_by_id(file_id)
        if row is None:
            logger.info("[%s] ingest skipped (no row)", cid)
            return
        st = FileStatus(row.status)
        if is_terminal(st):
            logger.info("[%s] ingest skipped (terminal %s)", cid, st.value)
            return
        if st != FileStatus.UNPROCESSED:
            logger.info("[%s] ingest skipped (status=%s)", cid, st.value)
            return

        collection_id = row.collection_id
        rel = row.relative_path
        abs_path = (settings.data_dir / collection_id / rel).resolve()

        if not abs_path.is_file():
            err = "File not found on disk before claim"
            if await repo.fail_unprocessed_missing_file(file_id, error=err):
                await _emit(file_id, collection_id, FileStatus.FAILED_POLICY, err)
            return

        claimed = await repo.try_claim_for_ingest(file_id)
        if claimed is None:
            logger.info("[%s] ingest skipped (not claimable)", cid)
            return
        collection_id = claimed.collection_id

    await _emit(file_id, collection_id, FileStatus.UPLOADING, None)

    try:
        owui_id = await client.upload_file(abs_path)
    except OwuiNetworkError as e:
        logger.warning("[%s] upload network error: %s", cid, e)
        await _fail(file_id, collection_id, FileStatus.FAILED_NETWORK, str(e))
        return
    except OwuiError as e:
        logger.warning("[%s] upload failed: %s", cid, e)
        await _fail(file_id, collection_id, FileStatus.FAILED_OWUI, str(e))
        return

    async with async_session_maker() as session:
        repo = FileRepository(session)
        await repo.set_owui_file_id(file_id, owui_id)
        await repo.set_status(file_id, FileStatus.PROCESSING_OWUI, error=None)

    await _emit(file_id, collection_id, FileStatus.PROCESSING_OWUI, None)

    try:
        await client.wait_processing_complete(owui_id)
    except OwuiNetworkError as e:
        await _fail(file_id, collection_id, FileStatus.FAILED_NETWORK, str(e))
        return
    except OwuiError as e:
        await _fail(file_id, collection_id, FileStatus.FAILED_OWUI, str(e))
        return

    async with async_session_maker() as session:
        repo = FileRepository(session)
        await repo.set_status(file_id, FileStatus.ADDING_TO_COLLECTION, error=None)

    await _emit(file_id, collection_id, FileStatus.ADDING_TO_COLLECTION, None)

    try:
        await client.add_file_to_knowledge(collection_id, owui_id)
    except OwuiNetworkError as e:
        await _fail(file_id, collection_id, FileStatus.FAILED_NETWORK, str(e))
        return
    except OwuiError as e:
        await _fail(file_id, collection_id, FileStatus.FAILED_OWUI, str(e))
        return

    async with async_session_maker() as session:
        repo = FileRepository(session)
        await repo.set_status(file_id, FileStatus.COMPLETED, error=None)

    await _emit(file_id, collection_id, FileStatus.COMPLETED, None)
