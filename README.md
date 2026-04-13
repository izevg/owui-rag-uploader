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

Long-running ingests: increase `STALE_INGEST_TIMEOUT_MINUTES` if a file can legitimately stay in `uploading` / `processing_*` longer than the default (stale rows are marked `failed_network` so the UI does not hang forever).
