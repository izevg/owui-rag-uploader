from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from owui_uploader.config import Settings
from owui_uploader.db.models import Base, FileRecord
from owui_uploader.domain.file_status import FileStatus
from owui_uploader.services.scanner import is_valid_uuid_dir, scan_data_directory


@pytest.mark.asyncio
async def test_scan_registers_new_file(tmp_path) -> None:
    kid = str(uuid.uuid4())
    coll = tmp_path / kid
    coll.mkdir()
    (coll / "doc.txt").write_text("hi")

    db_path = tmp_path / "db.sqlite"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_path}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    settings = Settings(data_dir=tmp_path, database_url=f"sqlite+aiosqlite:///{db_path}")

    async with Session() as session:
        await scan_data_directory(session, settings)
        result = await session.execute(select(FileRecord))
        rows = list(result.scalars().all())
        assert len(rows) == 1
        assert rows[0].relative_path == "doc.txt"
        assert rows[0].status == FileStatus.UNPROCESSED.value
    await engine.dispose()


def test_uuid_dir_validation() -> None:
    assert is_valid_uuid_dir(str(uuid.uuid4())) is True
    assert is_valid_uuid_dir("not-a-uuid") is False
    assert is_valid_uuid_dir(str(uuid.uuid3(uuid.NAMESPACE_DNS, "x"))) is False
