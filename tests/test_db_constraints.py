from __future__ import annotations

import uuid

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from owui_uploader.db.models import Base, FileRecord
from owui_uploader.domain.file_status import FileStatus


@pytest.mark.asyncio
async def test_duplicate_collection_path_rejected(tmp_path) -> None:
    db_path = tmp_path / "c.db"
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
                status=FileStatus.UNPROCESSED.value,
            )
        )
        await session.commit()
        session.add(
            FileRecord(
                collection_id=cid,
                relative_path="a.txt",
                size_bytes=2,
                status=FileStatus.UNPROCESSED.value,
            )
        )
        with pytest.raises(IntegrityError):
            await session.commit()

    await engine.dispose()
