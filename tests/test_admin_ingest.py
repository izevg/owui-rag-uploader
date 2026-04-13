from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from owui_uploader.db.models import FileRecord
from owui_uploader.db.session import async_session_maker, init_db
from owui_uploader.domain.file_status import FileStatus
from owui_uploader.main import app


@pytest.mark.asyncio
async def test_admin_ingest_enqueues_unprocessed() -> None:
    await init_db()
    async with async_session_maker() as session:
        cid = str(uuid4())
        rec = FileRecord(
            collection_id=cid,
            relative_path="enqueue.txt",
            size_bytes=1,
            status=FileStatus.UNPROCESSED.value,
        )
        session.add(rec)
        await session.commit()
        await session.refresh(rec)
        fid = rec.id

    kiq = AsyncMock()
    mock_ingest = MagicMock()
    mock_ingest.kicker.return_value.with_task_id.return_value.kiq = kiq

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        with patch("owui_uploader.routers.admin.ingest_file", mock_ingest):
            r = await client.post(f"/admin/files/{fid}/ingest", follow_redirects=False)

    assert r.status_code == 303
    mock_ingest.kicker.assert_called_once()
    mock_ingest.kicker.return_value.with_task_id.assert_called_once_with(f"ingest-file-{fid}")
    kiq.assert_awaited_once_with(fid)


@pytest.mark.asyncio
async def test_admin_ingest_skips_when_not_unprocessed() -> None:
    await init_db()
    async with async_session_maker() as session:
        cid = str(uuid4())
        rec = FileRecord(
            collection_id=cid,
            relative_path="skip.txt",
            size_bytes=1,
            status=FileStatus.COMPLETED.value,
        )
        session.add(rec)
        await session.commit()
        await session.refresh(rec)
        fid = rec.id

    kiq = AsyncMock()
    mock_ingest = MagicMock()
    mock_ingest.kicker.return_value.with_task_id.return_value.kiq = kiq

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        with patch("owui_uploader.routers.admin.ingest_file", mock_ingest):
            r = await client.post(f"/admin/files/{fid}/ingest", follow_redirects=False)

    assert r.status_code == 303
    mock_ingest.kicker.assert_not_called()
    kiq.assert_not_awaited()


@pytest.mark.asyncio
async def test_admin_continue_enqueues_failed_with_owui_id() -> None:
    await init_db()
    async with async_session_maker() as session:
        cid = str(uuid4())
        rec = FileRecord(
            collection_id=cid,
            relative_path="resume.txt",
            size_bytes=1,
            status=FileStatus.FAILED_NETWORK.value,
            owui_file_id="owui-99",
        )
        session.add(rec)
        await session.commit()
        await session.refresh(rec)
        fid = rec.id

    kiq = AsyncMock()
    mock_continue = MagicMock()
    mock_continue.kicker.return_value.with_task_id.return_value.kiq = kiq

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        with patch("owui_uploader.routers.admin.continue_file", mock_continue):
            r = await client.post(f"/admin/files/{fid}/continue", follow_redirects=False)

    assert r.status_code == 303
    mock_continue.kicker.assert_called_once()
    mock_continue.kicker.return_value.with_task_id.assert_called_once_with(f"continue-file-{fid}")
    kiq.assert_awaited_once_with(fid)


@pytest.mark.asyncio
async def test_admin_continue_skips_without_eligibility() -> None:
    await init_db()
    async with async_session_maker() as session:
        cid = str(uuid4())
        rec = FileRecord(
            collection_id=cid,
            relative_path="no-resume.txt",
            size_bytes=1,
            status=FileStatus.FAILED_NETWORK.value,
            owui_file_id=None,
        )
        session.add(rec)
        await session.commit()
        await session.refresh(rec)
        fid = rec.id

    kiq = AsyncMock()
    mock_continue = MagicMock()
    mock_continue.kicker.return_value.with_task_id.return_value.kiq = kiq

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        with patch("owui_uploader.routers.admin.continue_file", mock_continue):
            r = await client.post(f"/admin/files/{fid}/continue", follow_redirects=False)

    assert r.status_code == 303
    mock_continue.kicker.assert_not_called()
    kiq.assert_not_awaited()
