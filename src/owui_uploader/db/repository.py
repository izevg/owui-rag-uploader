from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, cast

from sqlalchemy import CursorResult, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from owui_uploader.db.models import FileRecord
from owui_uploader.domain.file_status import FileStatus


class FileRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, file_id: int) -> FileRecord | None:
        result = await self._session.execute(select(FileRecord).where(FileRecord.id == file_id))
        return result.scalar_one_or_none()

    async def touch_updated_at(self, file_id: int) -> None:
        """Refresh liveness timestamp (long OWUI poll / upload)."""
        await self._session.execute(
            update(FileRecord).where(FileRecord.id == file_id).values(updated_at=datetime.now(UTC))
        )
        await self._session.commit()

    async def fail_unprocessed_missing_file(self, file_id: int, *, error: str) -> bool:
        """Mark UNPROCESSED row as FAILED_POLICY if file missing (no claim)."""
        result = cast(
            CursorResult[Any],
            await self._session.execute(
                update(FileRecord)
                .where(
                    FileRecord.id == file_id,
                    FileRecord.status == FileStatus.UNPROCESSED.value,
                )
                .values(status=FileStatus.FAILED_POLICY.value, last_error=error)
            ),
        )
        if result.rowcount != 1:
            await self._session.rollback()
            return False
        await self._session.commit()
        return True

    async def try_claim_for_ingest(self, file_id: int) -> FileRecord | None:
        """Atomically move UNPROCESSED -> UPLOADING if still eligible. Returns row or None."""
        result = cast(
            CursorResult[Any],
            await self._session.execute(
                update(FileRecord)
                .where(
                    FileRecord.id == file_id,
                    FileRecord.status == FileStatus.UNPROCESSED.value,
                )
                .values(status=FileStatus.UPLOADING.value)
            ),
        )
        if result.rowcount != 1:
            await self._session.rollback()
            return None
        await self._session.commit()
        return await self.get_by_id(file_id)

    async def try_claim_for_continue(self, file_id: int) -> FileRecord | None:
        """Atomically move FAILED_NETWORK/FAILED_OWUI (with owui_file_id) -> PROCESSING_OWUI."""
        result = cast(
            CursorResult[Any],
            await self._session.execute(
                update(FileRecord)
                .where(
                    FileRecord.id == file_id,
                    FileRecord.status.in_(
                        (FileStatus.FAILED_NETWORK.value, FileStatus.FAILED_OWUI.value)
                    ),
                    FileRecord.owui_file_id.is_not(None),
                    FileRecord.owui_file_id != "",
                )
                .values(status=FileStatus.PROCESSING_OWUI.value, last_error=None)
            ),
        )
        if result.rowcount != 1:
            await self._session.rollback()
            return None
        await self._session.commit()
        return await self.get_by_id(file_id)

    async def set_status(
        self,
        file_id: int,
        status: FileStatus,
        *,
        error: str | None = None,
        expect_current: FileStatus | None = None,
    ) -> bool:
        values: dict[str, Any] = {"status": status.value}
        if error is not None:
            values["last_error"] = error
        stmt = update(FileRecord).where(FileRecord.id == file_id)
        if expect_current is not None:
            stmt = stmt.where(FileRecord.status == expect_current.value)
        result = cast(CursorResult[Any], await self._session.execute(stmt.values(**values)))
        if result.rowcount != 1:
            await self._session.rollback()
            return False
        await self._session.commit()
        return True

    async def promote_after_upload(self, file_id: int, owui_file_id: str) -> bool:
        """UPLOADING -> PROCESSING_OWUI with owui_file_id (single atomic update)."""
        result = cast(
            CursorResult[Any],
            await self._session.execute(
                update(FileRecord)
                .where(
                    FileRecord.id == file_id,
                    FileRecord.status == FileStatus.UPLOADING.value,
                )
                .values(
                    owui_file_id=owui_file_id,
                    status=FileStatus.PROCESSING_OWUI.value,
                    last_error=None,
                )
            ),
        )
        if result.rowcount != 1:
            await self._session.rollback()
            return False
        await self._session.commit()
        return True

    async def list_by_collection(self, collection_id: str) -> list[FileRecord]:
        result = await self._session.execute(
            select(FileRecord)
            .where(FileRecord.collection_id == collection_id)
            .order_by(FileRecord.id)
        )
        return list(result.scalars().all())

    async def list_collections(self) -> list[str]:
        from sqlalchemy import distinct

        result = await self._session.execute(select(distinct(FileRecord.collection_id)))
        return [r[0] for r in result.all()]

    async def list_unprocessed_ids(self, collection_id: str) -> list[int]:
        result = await self._session.execute(
            select(FileRecord.id).where(
                FileRecord.collection_id == collection_id,
                FileRecord.status == FileStatus.UNPROCESSED.value,
            )
        )
        return [r[0] for r in result.all()]

    async def list_all_files(self) -> list[FileRecord]:
        result = await self._session.execute(
            select(FileRecord).order_by(FileRecord.collection_id, FileRecord.id)
        )
        return list(result.scalars().all())
