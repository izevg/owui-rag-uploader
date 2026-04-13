from __future__ import annotations

import pytest

from owui_uploader.domain.file_status import FileStatus


@pytest.mark.asyncio
async def test_ingest_skips_when_row_terminal(monkeypatch: pytest.MonkeyPatch) -> None:
    import owui_uploader.workers.tasks as tasks

    class Row:
        status = FileStatus.COMPLETED.value
        collection_id = "00000000-0000-4000-8000-000000000001"
        relative_path = "x.txt"

    class FakeRepo:
        def __init__(self, _session: object) -> None:
            pass

        async def get_by_id(self, _file_id: int) -> Row:
            return Row()

    class CM:
        async def __aenter__(self) -> object:
            return object()

        async def __aexit__(self, *_a: object) -> None:
            return None

    monkeypatch.setattr(tasks, "FileRepository", FakeRepo)
    monkeypatch.setattr(tasks, "async_session_maker", CM)

    await tasks.ingest_file(42)
