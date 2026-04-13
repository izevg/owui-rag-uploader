# owui-uploader

Sidecar service: scan `data/<knowledge-uuid>/`, upload files to [Open WebUI](https://docs.openwebui.com/reference/api-endpoints/) RAG API, add them to the matching knowledge collection. No re-ingestion after completion (strict).

## Quick start

Redis must be running (for Taskiq and live status events). Example: `docker run -p 6379:6379 redis:7-alpine`.

```bash
cp .env.example .env
# edit WEBUI_URL, WEBUI_TOKEN, REDIS_URL, DATABASE_URL, DATA_DIR
task install
task dev
```

Worker (separate terminal):

```bash
task worker
```

Docker:

```bash
docker compose up --build
```

## Layout

- `data/<collection-uuid>/` — drop files here; folder name must be a **UUID v4** matching the OWUI knowledge id.

**Timeouts (defaults align with ~30 min per phase):** `OWUI_UPLOAD_TIMEOUT_SEC`, `OWUI_ADD_TIMEOUT_SEC`, and `OWUI_POLL_TIMEOUT_SEC` default to **1800** seconds (30 minutes). `OWUI_STATUS_REQUEST_TIMEOUT_SEC` is only the per-request GET timeout for `/process/status` (the overall processing wait is `OWUI_POLL_TIMEOUT_SEC`).

**Stale recovery:** rows stuck in `uploading` / `processing_owui` / `adding_to_collection` without progress longer than `STALE_INGEST_TIMEOUT_MINUTES` are marked `failed_network`. Defaults: **120** minutes so a 30‑minute upload or add without intermediate DB touches does not false‑positive; processing uses poll heartbeats. Tune all of these in `.env` if your OWUI is slower or faster.

**Architecture (v1):** flat modules under `owui_uploader/` (domain, `db/`, `adapters/`, `workers/`, `routers/`, `ui/`). No DI container; boundaries are enforced lightly via `import-linter`.

**Taskiq:** ingest tasks use `with_task_id("ingest-file-{id}")` so duplicate kicks share a stable id where the broker supports it; queue semantics remain broker-specific.
