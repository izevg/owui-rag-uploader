from __future__ import annotations

from enum import StrEnum


class FileStatus(StrEnum):
    """Lifecycle for a file row. Terminal states block any new ingest."""

    UNPROCESSED = "unprocessed"
    UPLOADING = "uploading"
    PROCESSING_OWUI = "processing_owui"
    ADDING_TO_COLLECTION = "adding_to_collection"
    COMPLETED = "completed"
    FAILED_NETWORK = "failed_network"
    FAILED_OWUI = "failed_owui"
    FAILED_POLICY = "failed_policy"


TERMINAL_STATUSES: frozenset[FileStatus] = frozenset(
    {
        FileStatus.COMPLETED,
        FileStatus.FAILED_NETWORK,
        FileStatus.FAILED_OWUI,
        FileStatus.FAILED_POLICY,
    }
)


def is_terminal(status: FileStatus) -> bool:
    return status in TERMINAL_STATUSES


def may_enqueue_ingest(status: FileStatus) -> bool:
    """Only unprocessed rows can be queued; never re-ingest after any other state."""
    return status == FileStatus.UNPROCESSED


def may_continue_pipeline(status: FileStatus, owui_file_id: str | None) -> bool:
    """
    Resume OWUI poll/add after a transport or server-side failure.
    Requires an existing OWUI file id (upload already succeeded on OWUI).
    """
    if not owui_file_id or not owui_file_id.strip():
        return False
    return status in (FileStatus.FAILED_NETWORK, FileStatus.FAILED_OWUI)


def may_transition_to(current: FileStatus, target: FileStatus) -> bool:
    """Document expected transitions (worker + stale recovery). Not enforced at runtime."""
    allowed: dict[FileStatus, frozenset[FileStatus]] = {
        FileStatus.UNPROCESSED: frozenset({FileStatus.UPLOADING, FileStatus.FAILED_POLICY}),
        FileStatus.UPLOADING: frozenset(
            {
                FileStatus.PROCESSING_OWUI,
                FileStatus.FAILED_NETWORK,
                FileStatus.FAILED_OWUI,
            }
        ),
        FileStatus.PROCESSING_OWUI: frozenset(
            {
                FileStatus.ADDING_TO_COLLECTION,
                FileStatus.FAILED_OWUI,
                FileStatus.FAILED_NETWORK,
            }
        ),
        FileStatus.ADDING_TO_COLLECTION: frozenset(
            {
                FileStatus.COMPLETED,
                FileStatus.FAILED_OWUI,
                FileStatus.FAILED_NETWORK,
            }
        ),
        FileStatus.FAILED_NETWORK: frozenset({FileStatus.PROCESSING_OWUI}),
        FileStatus.FAILED_OWUI: frozenset({FileStatus.PROCESSING_OWUI}),
    }
    return target in allowed.get(current, frozenset())
