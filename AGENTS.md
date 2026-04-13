# AGENTS.md — контекст для AI-агентов

Кратко: **owui-uploader** — sidecar на Python: сканирует `DATA_DIR/<uuid-коллекции>/`, грузит файлы в Open WebUI (RAG API), добавляет в knowledge. Повторная успешная ингестия одного и того же файла **запрещена** (жёсткое правило домена).

## Стек и точки входа

- **Python** ≥ 3.12, **FastAPI**, **Taskiq** + **Redis**, **SQLite** (async, `aiosqlite`), UI — **Jinja2** + статика в `src/owui_uploader/templates/`, `static/`.
- Приложение: `owui_uploader.main:app` (uvicorn).
- Настройки: `owui_uploader.config` — `pydantic-settings`, переменные из `.env` (шаблон — `.env.example`).

## Команды (Task)

| Задача | Команда |
|--------|---------|
| Зависимости | `task install` (`uv sync --all-extras`) |
| API с reload | `task dev` (порт **8080**, нужен Redis отдельно + worker) |
| Воркер | `task worker` |
| Тесты | `task test` |
| Линт | `task lint` |
| Типы | `task mypy` |
| Границы импортов | `task import-boundary` |

Локально Redis, например: `docker run -p 6379:6379 redis:7-alpine`. Полный стек: `docker compose up --build` (см. `docker-compose.yml`, порт приложения на хосте **8881**).

## Структура кода

- `src/owui_uploader/domain/` — доменные типы и правила **без** импорта адаптеров/деталей БД (проверяется `import-linter`).
- `src/owui_uploader/adapters/` — HTTP к Open WebUI (`owui_client` и т.д.), внешние API.
- `src/owui_uploader/db/` — модели, репозиторий, сессия.
- `src/owui_uploader/workers/` — Taskiq broker и задачи ингеста.
- `src/owui_uploader/routers/` — HTTP (admin, health, SSE events).
- `tests/` — pytest-asyncio; моки OWUI, без обязательного реального Redis/OWUI в CI.

При изменении зависимостей между слоями — прогнать `task import-boundary`.

## Соглашения по изменениям

- Соблюдать **ruff** и **mypy strict**; не ослаблять типы без необходимости.
- Не коммитить секреты: **`.env` в `.gitignore`**; в репозитории только `.env.example` с плейсхолдерами.
- Меняя поведение ингеста, учитывать **идемпотентность и запрет повторной выдачи в воркеры** для уже завершённых записей — это часть контракта продукта.
- UI без встроенной авторизации; не добавлять «временные» обходы безопасности в публичных эндпоинтах без явного запроса.

## Документация для людей

Пользовательский обзор и quick start — **`README.md`**. Лицензия — **`LICENSE`** (MIT).
