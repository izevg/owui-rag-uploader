from __future__ import annotations

from typing import cast

from fastapi import APIRouter, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from owui_uploader.config import get_settings
from owui_uploader.db.repository import FileRepository
from owui_uploader.deps import SessionDep
from owui_uploader.domain.file_status import FileStatus, may_continue_pipeline, may_enqueue_ingest
from owui_uploader.services.redis_events import publish_file_event
from owui_uploader.services.scanner import scan_data_directory
from owui_uploader.services.stale_recovery import run_stale_recovery
from owui_uploader.ui.labels import FILE_STATUS_DISPLAY, file_may_continue, label_file_status
from owui_uploader.workers.tasks import continue_file, ingest_file

router = APIRouter(tags=["admin"])


def _templates(request: Request) -> Jinja2Templates:
    return cast(Jinja2Templates, request.app.state.templates)


@router.get("/", response_class=HTMLResponse)
async def dashboard(request: Request, session: SessionDep) -> HTMLResponse:
    settings = get_settings()
    await run_stale_recovery(settings)
    repo = FileRepository(session)
    rows = await repo.list_all_files()
    return _templates(request).TemplateResponse(
        request,
        "index.html",
        {
            "files": rows,
            "data_dir": str(settings.data_dir.resolve()),
            "title": "OWUI RAG Uploader",
            "status_label": label_file_status,
            "status_labels": FILE_STATUS_DISPLAY,
            "status_unprocessed": FileStatus.UNPROCESSED.value,
            "can_continue": file_may_continue,
        },
    )


@router.post("/admin/scan", status_code=status.HTTP_303_SEE_OTHER)
async def admin_scan(session: SessionDep) -> RedirectResponse:
    settings = get_settings()
    await run_stale_recovery(settings)
    await scan_data_directory(session, settings)
    await publish_file_event({"type": "scan_complete"})
    return RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/admin/files/{file_id}/continue", status_code=status.HTTP_303_SEE_OTHER)
async def admin_continue_one(file_id: int, session: SessionDep) -> RedirectResponse:
    repo = FileRepository(session)
    row = await repo.get_by_id(file_id)
    if row is not None and may_continue_pipeline(FileStatus(row.status), row.owui_file_id):
        await continue_file.kicker().with_task_id(f"continue-file-{file_id}").kiq(file_id)
    return RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/admin/files/{file_id}/ingest", status_code=status.HTTP_303_SEE_OTHER)
async def admin_ingest_one(file_id: int, session: SessionDep) -> RedirectResponse:
    repo = FileRepository(session)
    row = await repo.get_by_id(file_id)
    if row is not None and may_enqueue_ingest(FileStatus(row.status)):
        await ingest_file.kicker().with_task_id(f"ingest-file-{file_id}").kiq(file_id)
    return RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/admin/collections/{collection_id}/ingest-all", status_code=status.HTTP_303_SEE_OTHER)
async def admin_ingest_collection(collection_id: str, session: SessionDep) -> RedirectResponse:
    repo = FileRepository(session)
    for fid in await repo.list_unprocessed_ids(collection_id):
        await ingest_file.kicker().with_task_id(f"ingest-file-{fid}").kiq(fid)
    return RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)
