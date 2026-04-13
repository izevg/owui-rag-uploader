FROM python:3.12-slim

RUN pip install --no-cache-dir uv
WORKDIR /app

COPY pyproject.toml uv.lock README.md ./
COPY src ./src

RUN uv sync --frozen --all-extras --no-dev

ENV PYTHONPATH=src
ENV PATH="/app/.venv/bin:$PATH"

EXPOSE 8080

CMD ["uv", "run", "uvicorn", "owui_uploader.main:app", "--host", "0.0.0.0", "--port", "8080"]
