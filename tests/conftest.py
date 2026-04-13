"""Pytest fixtures. Set env before importing the application."""

from __future__ import annotations

import os

os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///./tests/test_app.db")
os.environ.setdefault("REDIS_URL", "redis://127.0.0.1:6379/15")
os.environ.setdefault("WEBUI_TOKEN", "test-token")
os.environ.setdefault("WEBUI_URL", "http://test-owui")
