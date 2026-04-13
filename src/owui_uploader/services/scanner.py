from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from owui_uploader.config import Settings
from owui_uploader.db.models import FileRecord
from owui_uploader.domain.file_status import FileStatus, is_terminal


def is_valid_uuid_dir(name: str) -> bool:
    """Folder name must be a UUID v4 (knowledge id in Open WebUI)."""
    try:
        u = uuid.UUID(name)
    except ValueError:
        return False
    return u.version == 4


async def scan_data_directory(session: AsyncSession, settings: Settings) -> list[str]:
    """
    Walk data_dir: each child directory named as UUID is a collection.
    Register new files as UNPROCESSED. Never reset terminal rows.
    Returns list of collection ids seen on disk (valid UUID folders only).
    """
    data_root = settings.data_dir.resolve()
    if not data_root.is_dir():
        data_root.mkdir(parents=True, exist_ok=True)

    collections: list[str] = []
    for child in sorted(data_root.iterdir()):
        if not child.is_dir():
            continue
        name = child.name
        if name.startswith("."):
            continue
        if not is_valid_uuid_dir(name):
            continue
        collections.append(name.lower())
        collection_id = name.lower()
        for file_path in child.rglob("*"):
            if not file_path.is_file():
                continue
            rel = str(file_path.relative_to(child)).replace("\\", "/")
            try:
                size = file_path.stat().st_size
            except OSError:
                continue
            await _upsert_scanned_file(session, collection_id, rel, size)

    await session.commit()
    return collections


async def _upsert_scanned_file(
    session: AsyncSession, collection_id: str, relative_path: str, size_bytes: int
) -> None:
    result = await session.execute(
        select(FileRecord).where(
            FileRecord.collection_id == collection_id,
            FileRecord.relative_path == relative_path,
        )
    )
    existing = result.scalar_one_or_none()
    if existing is None:
        session.add(
            FileRecord(
                collection_id=collection_id,
                relative_path=relative_path,
                size_bytes=size_bytes,
                status=FileStatus.UNPROCESSED.value,
            )
        )
        return

    st = FileStatus(existing.status)
    if is_terminal(st):
        return
    if st == FileStatus.UNPROCESSED:
        existing.size_bytes = size_bytes
        return
    # in-flight: do not touch path or reset status
