from __future__ import annotations

from owui_uploader.domain.file_status import (
    FileStatus,
    may_enqueue_ingest,
    may_transition_to,
)


def test_may_enqueue_only_unprocessed() -> None:
    assert may_enqueue_ingest(FileStatus.UNPROCESSED) is True
    assert may_enqueue_ingest(FileStatus.COMPLETED) is False
    assert may_enqueue_ingest(FileStatus.UPLOADING) is False


def test_fsm_transitions() -> None:
    assert may_transition_to(FileStatus.UNPROCESSED, FileStatus.UPLOADING) is True
    assert may_transition_to(FileStatus.UNPROCESSED, FileStatus.FAILED_POLICY) is True
    assert may_transition_to(FileStatus.UNPROCESSED, FileStatus.COMPLETED) is False
