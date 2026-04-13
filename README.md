# owui-uploader

Sidecar service: scan `data/<knowledge-uuid>/`, upload files to [Open WebUI](https://openwebui.com/) via its [RAG API](https://docs.openwebui.com/reference/api-endpoints/), add them to the matching knowledge collection. Completed ingests are never repeated (strict constraint).

**Stack:** Python 3.12+, FastAPI, Taskiq + Redis, SQLite (async), Jinja2 UI.

## Prerequisites

- [Open WebUI](https://docs.openwebui.com/) with API access and a **knowledge collection** id (UUID).
- **Redis** (broker/events for workers).
- **[uv](https://docs.astral.sh/uv/)** for local development (or use Docker only).

## Quick start (local)

1. Copy environment template and set variables (at minimum `WEBUI_URL`, `WEBUI_TOKEN`, `REDIS_URL`):

   ```bash
   cp .env.example .env
   ```

2. Start Redis, for example:

   ```bash
   docker run -d --name owui-redis -p 6379:6379 redis:7-alpine
   ```

3. Install and run the API:

   ```bash
   task install
   task dev
   ```

   The app listens on **http://0.0.0.0:8080** by default.

4. In a **second** terminal, start the worker:

   ```bash
   task worker
   ```

5. Under `data/`, create a subfolder named with your **knowledge collection UUID** (v4), put files there, open the web UI, and trigger ingest from the dashboard.

## Quick start (Docker Compose)

Build and run app + worker + Redis (API mapped to host port **8881**):

```bash
cp .env.example .env
# edit WEBUI_URL, WEBUI_TOKEN — other vars are overridden in docker-compose for Redis/DB paths
docker compose up --build
```

Mount `./data` into the container; structure is the same as locally (`data/<collection-uuid>/...`).

## Configuration

All options are documented in [`.env.example`](.env.example). Notable defaults:

| Variable | Role |
| -------- | ---- |
| `WEBUI_URL` | Base URL of Open WebUI (no trailing slash). |
| `WEBUI_TOKEN` | API key from Open WebUI settings. |
| `DATA_DIR` | Root folder scanned for per-collection subfolders (folder name = knowledge UUID). |
| `OWUI_*_TIMEOUT_*` / `OWUI_POLL_*` | Upload, add-to-knowledge, and processing poll limits. |
| `STALE_INGEST_TIMEOUT_MINUTES` | Stuck ingest recovery threshold. |

**Timeouts:** `OWUI_UPLOAD_TIMEOUT_SEC` and `OWUI_ADD_TIMEOUT_SEC` default to **1800** s (30 minutes). `OWUI_POLL_TIMEOUT_SEC` defaults to **1980** s (~33 minutes) so the poll loop does not stop on the same wall clock as a nominal 30-minute OWUI processing window. `OWUI_STATUS_REQUEST_TIMEOUT_SEC` is only the per-request GET timeout for `/process/status`; the overall processing wait is governed by `OWUI_POLL_TIMEOUT_SEC`.

**Stale recovery:** rows stuck in `uploading` / `processing_owui` / `adding_to_collection` without progress longer than `STALE_INGEST_TIMEOUT_MINUTES` are marked `failed_network`. Default **120** minutes avoids false positives during long uploads; tune in `.env` if needed.

## Project layout

- `data/<collection-uuid>/` — drop files here; the folder name must match the OWUI knowledge id.
- `src/owui_uploader/` — app code (domain, `db/`, `adapters/`, `workers/`, `routers/`, `ui/`). Boundaries are checked with `import-linter`.
- `tests/` — unit tests (mocks; no bundled OWUI).

## Development

| Command | Description |
| ------- | ----------- |
| `task install` | `uv sync --all-extras` |
| `task dev` | API with reload |
| `task worker` | Taskiq worker |
| `task test` | Pytest |
| `task lint` | Ruff check + format check |
| `task mypy` | Typecheck |
| `task import-boundary` | Import linter contracts |

There is no automated e2e job against a real Open WebUI instance; use Compose or a manual stack for full-stack checks.

## Security

- **Never commit `.env`** or real API keys. Use `.env.example` as a template only.
- This service is intended for **trusted networks**; the dashboard has **no built-in authentication** — protect it with your reverse proxy or network policy if exposed.

## License

[MIT](LICENSE)
