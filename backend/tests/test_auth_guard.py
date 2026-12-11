"""Phase 8 tests: single-user APP_ACCESS_TOKEN access guard."""

from __future__ import annotations

import asyncio
from pathlib import Path

import httpx
import pytest

from app.config import get_settings
from app.db import init_db
from app.main import create_app


def _req(app, method: str, path: str, headers: dict | None = None) -> httpx.Response:
    async def _run() -> httpx.Response:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            return await client.request(method, path, headers=headers)

    return asyncio.run(_run())


def test_access_guard_blocks_unauthenticated_when_configured(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("APP_ACCESS_TOKEN", "secret-token-123")
    monkeypatch.setenv("SEED_FAKE_DATA", "false")
    get_settings.cache_clear()
    try:
        app = create_app(
            database_url=f"sqlite:///{tmp_path / 'auth.db'}",
            seed_on_startup=False,
        )
        init_db(app.state.engine)

        assert _req(app, "GET", "/api/health").status_code == 200
        assert _req(app, "GET", "/api/overview").status_code == 401
        assert (
            _req(app, "GET", "/api/overview", headers={"Authorization": "Bearer wrong"}).status_code
            == 401
        )
        assert (
            _req(app, "GET", "/api/overview", headers={"Authorization": "Bearer secret-token-123"}).status_code
            == 200
        )
        assert (
            _req(app, "GET", "/api/overview", headers={"X-Access-Token": "secret-token-123"}).status_code
            == 200
        )
    finally:
        get_settings.cache_clear()
