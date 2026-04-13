"""Human-readable labels for dashboard."""

from __future__ import annotations

from owui_uploader.db.models import FileRecord
from owui_uploader.domain.file_status import FileStatus, may_continue_pipeline

FILE_STATUS_DISPLAY: dict[str, str] = {
    FileStatus.UNPROCESSED.value: "Queued",
    FileStatus.UPLOADING.value: "Uploading to Open WebUI",
    FileStatus.PROCESSING_OWUI.value: "Processing in Open WebUI",
    FileStatus.ADDING_TO_COLLECTION.value: "Adding to knowledge collection",
    FileStatus.COMPLETED.value: "Completed",
    FileStatus.FAILED_NETWORK.value: "Failed (network/transport)",
    FileStatus.FAILED_OWUI.value: "Failed (Open WebUI error)",
    FileStatus.FAILED_POLICY.value: "Failed (policy / missing file)",
}


def label_file_status(value: str) -> str:
    return FILE_STATUS_DISPLAY.get(value, value)


def file_may_continue(record: FileRecord) -> bool:
    return may_continue_pipeline(FileStatus(record.status), record.owui_file_id)
