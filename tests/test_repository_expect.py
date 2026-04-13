from __future__ import annotations

import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from owui_uploader.db.models import Base, FileRecord
from owui_uploader.db.repository import FileRepository
from owui_uploader.domain.file_status import FileStatus


@pytest.mark.asyncio
async def test_set_status_requires_expected_current(tmp_path) -> None:
    db_path = tmp_path / "r.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_path}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    Session = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    cid = str(uuid.uuid4())
    async with Session() as session:
        session.add(
            FileRecord(
                collection_id=cid,
                relative_path="a.txt",
                size_bytes=1,
                status=FileStatus.PROCESSING_OWUI.value,
            )
        )
        await session.commit()

    async with Session() as session:
        repo = FileRepository(session)
        ok = await repo.set_status(
            1,
            FileStatus.COMPLETED,
            expect_current=FileStatus.UPLOADING,
        )
        assert ok is False

    async with Session() as session:
        repo = FileRepository(session)
        ok = await repo.set_status(
            1,
            FileStatus.ADDING_TO_COLLECTION,
            expect_current=FileStatus.PROCESSING_OWUI,
        )
        assert ok is True

    await engine.dispose()
