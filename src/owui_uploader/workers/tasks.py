from __future__ import annotations

import logging

from owui_uploader.adapters.owui_client import OwuiClient, OwuiError, OwuiNetworkError
from owui_uploader.config import get_settings
from owui_uploader.db.repository import FileRepository
from owui_uploader.db.session import async_session_maker
from owui_uploader.domain.file_status import FileStatus, is_terminal, may_continue_pipeline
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
    *,
    expect_current: FileStatus,
    cid: str,
) -> None:
    async with async_session_maker() as session:
        repo = FileRepository(session)
        ok = await repo.set_status(file_id, status, error=message, expect_current=expect_current)
    if ok:
        await _emit(file_id, collection_id, status, message)
    else:
        logger.warning(
            "[%s] _fail skipped (row not in %s; likely stale recovery race)",
            cid,
            expect_current.value,
        )


async def _process_owui_then_add_to_collection(
    file_id: int,
    collection_id: str,
    owui_id: str,
    *,
    cid: str,
    client: OwuiClient,
) -> None:
    """Poll OWUI until processed, add to knowledge, mark completed (shared by ingest + continue)."""
    await _emit(file_id, collection_id, FileStatus.PROCESSING_OWUI, None)

    async def _poll_tick() -> None:
        async with async_session_maker() as s:
            r = FileRepository(s)
            await r.touch_updated_at(file_id)

    async with async_session_maker() as session:
        repo = FileRepository(session)
        await repo.touch_updated_at(file_id)

    try:
        await client.wait_processing_complete(owui_id, on_poll_tick=_poll_tick)
    except OwuiNetworkError as e:
        await _fail(
            file_id,
            collection_id,
            FileStatus.FAILED_NETWORK,
            str(e),
            expect_current=FileStatus.PROCESSING_OWUI,
            cid=cid,
        )
        return
    except OwuiError as e:
        await _fail(
            file_id,
            collection_id,
            FileStatus.FAILED_OWUI,
            str(e),
            expect_current=FileStatus.PROCESSING_OWUI,
            cid=cid,
        )
        return

    async with async_session_maker() as session:
        repo = FileRepository(session)
        ok = await repo.set_status(
            file_id,
            FileStatus.ADDING_TO_COLLECTION,
            error=None,
            expect_current=FileStatus.PROCESSING_OWUI,
        )
    if not ok:
        logger.warning(
            "[%s] skip add-to-knowledge (not PROCESSING_OWUI)",
            cid,
        )
        return

    await _emit(file_id, collection_id, FileStatus.ADDING_TO_COLLECTION, None)

    async with async_session_maker() as session:
        repo = FileRepository(session)
        await repo.touch_updated_at(file_id)

    try:
        await client.add_file_to_knowledge(collection_id, owui_id)
    except OwuiNetworkError as e:
        await _fail(
            file_id,
            collection_id,
            FileStatus.FAILED_NETWORK,
            str(e),
            expect_current=FileStatus.ADDING_TO_COLLECTION,
            cid=cid,
        )
        return
    except OwuiError as e:
        await _fail(
            file_id,
            collection_id,
            FileStatus.FAILED_OWUI,
            str(e),
            expect_current=FileStatus.ADDING_TO_COLLECTION,
            cid=cid,
        )
        return

    async with async_session_maker() as session:
        repo = FileRepository(session)
        ok = await repo.set_status(
            file_id,
            FileStatus.COMPLETED,
            error=None,
            expect_current=FileStatus.ADDING_TO_COLLECTION,
        )
    if not ok:
        logger.warning("[%s] skip completed (not ADDING_TO_COLLECTION)", cid)
        return

    await _emit(file_id, collection_id, FileStatus.COMPLETED, None)


@broker.task(task_name="ingest_file")
async def ingest_file(file_id: int) -> None:
    settings = get_settings()
    cid = f"ingest-{file_id}"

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

    client = OwuiClient(settings, correlation_id=cid)

    await _emit(file_id, collection_id, FileStatus.UPLOADING, None)

    async with async_session_maker() as session:
        repo = FileRepository(session)
        await repo.touch_updated_at(file_id)

    try:
        owui_id = await client.upload_file(abs_path)
    except OwuiNetworkError as e:
        logger.warning("[%s] upload network error: %s", cid, e)
        await _fail(
            file_id,
            collection_id,
            FileStatus.FAILED_NETWORK,
            str(e),
            expect_current=FileStatus.UPLOADING,
            cid=cid,
        )
        return
    except OwuiError as e:
        logger.warning("[%s] upload failed: %s", cid, e)
        await _fail(
            file_id,
            collection_id,
            FileStatus.FAILED_OWUI,
            str(e),
            expect_current=FileStatus.UPLOADING,
            cid=cid,
        )
        return

    async with async_session_maker() as session:
        repo = FileRepository(session)
        promoted = await repo.promote_after_upload(file_id, owui_id)
    if not promoted:
        logger.warning(
            "[%s] promote_after_upload skipped (not UPLOADING; possible stale recovery)",
            cid,
        )
        return

    await _process_owui_then_add_to_collection(
        file_id,
        collection_id,
        owui_id,
        cid=cid,
        client=client,
    )


@broker.task(task_name="continue_file")
async def continue_file(file_id: int) -> None:
    """Resume poll/add after failure when OWUI already has a file id (no re-upload)."""
    settings = get_settings()
    cid = f"continue-{file_id}"

    async with async_session_maker() as session:
        repo = FileRepository(session)
        row = await repo.get_by_id(file_id)
        if row is None:
            logger.info("[%s] continue skipped (no row)", cid)
            return
        st = FileStatus(row.status)
        if not may_continue_pipeline(st, row.owui_file_id):
            logger.info(
                "[%s] continue skipped (status=%s owui_id=%s)",
                cid,
                st.value,
                row.owui_file_id,
            )
            return

        claimed = await repo.try_claim_for_continue(file_id)
        if claimed is None:
            logger.info("[%s] continue skipped (not claimable)", cid)
            return
        collection_id = claimed.collection_id
        owui_id = claimed.owui_file_id or ""

    client = OwuiClient(settings, correlation_id=cid)
    await _process_owui_then_add_to_collection(
        file_id,
        collection_id,
        owui_id,
        cid=cid,
        client=client,
    )
