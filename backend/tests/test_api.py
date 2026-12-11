"""Phase 4 API tests for overview, invoices, invoice detail, and review endpoints."""

from __future__ import annotations

import asyncio
from decimal import Decimal
from pathlib import Path

import httpx
import pytest

from app.config import get_settings
from app.db import init_db, session_scope
from app.main import create_app
from app.services.seed import seed_fake_dataset_if_empty


class _SyncASGITestClient:
    """Thin sync wrapper around httpx.AsyncClient + ASGITransport."""

    def __init__(self, app) -> None:
        self._app = app

    def request(self, method: str, path: str, **kwargs) -> httpx.Response:
        async def _run() -> httpx.Response:
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=self._app),
                base_url="http://test",
            ) as client:
                return await client.request(method, path, **kwargs)

        return asyncio.run(_run())

    def get(self, path: str, **kwargs) -> httpx.Response:
        return self.request("GET", path, **kwargs)

    def post(self, path: str, **kwargs) -> httpx.Response:
        return self.request("POST", path, **kwargs)


@pytest.fixture(scope="module")
def client(tmp_path_factory: pytest.TempPathFactory) -> _SyncASGITestClient:
    db_file = tmp_path_factory.mktemp("api") / "test_api.db"
    app = create_app(database_url=f"sqlite:///{db_file}", seed_on_startup=False)
    init_db(app.state.engine)
    with session_scope(app.state.session_factory) as session:
        seed_fake_dataset_if_empty(session, get_settings())
    return _SyncASGITestClient(app)


def test_overview_returns_currency_separated_totals_and_needs_attention(
    client: _SyncASGITestClient,
) -> None:
    resp = client.get("/api/overview")
    assert resp.status_code == 200
    data = resp.json()

    assert data["pending_review_count"] == 8
    currencies = {row["currency"]: row for row in data["totals_by_currency"]}
    assert {"USD", "EUR", "GBP"} <= set(currencies.keys())

    attn_by_no = {row["invoice_number"]: row for row in data["needs_attention"]}
    assert "INV-2026-007" in attn_by_no
    inv7 = attn_by_no["INV-2026-007"]
    assert inv7["status"] == "partly_paid"
    assert inv7["is_overdue"] is True
    assert inv7["days_overdue"] > 0
    assert Decimal(inv7["balance_remaining"]) == Decimal("1500.00")


def test_invoices_list_filter_and_search(client: _SyncASGITestClient) -> None:
    all_resp = client.get("/api/invoices")
    assert all_resp.status_code == 200
    assert all_resp.json()["total"] == 34

    overdue_resp = client.get("/api/invoices", params={"status": "overdue"})
    assert overdue_resp.status_code == 200
    overdue_nos = {i["invoice_number"] for i in overdue_resp.json()["invoices"]}
    assert "INV-2026-005" in overdue_nos
    assert "INV-2026-007" in overdue_nos

    search_resp = client.get("/api/invoices", params={"q": "Riverstone"})
    assert search_resp.status_code == 200
    assert all("Riverstone" in i["client"] for i in search_resp.json()["invoices"])


def test_invoice_detail_returns_payments_and_source_documents(
    client: _SyncASGITestClient,
) -> None:
    list_resp = client.get("/api/invoices", params={"q": "INV-2026-007"})
    inv_id = list_resp.json()["invoices"][0]["id"]

    detail_resp = client.get(f"/api/invoices/{inv_id}")
    assert detail_resp.status_code == 200
    detail = detail_resp.json()
    assert detail["invoice_number"] == "INV-2026-007"
    assert len(detail["payments"]) == 2
    assert len(detail["source_documents"]) >= 3

    missing = client.get("/api/invoices/999999")
    assert missing.status_code == 404


def test_review_queue_confirm_and_reject_persist(
    client: _SyncASGITestClient,
) -> None:
    rev_resp = client.get("/api/review")
    assert rev_resp.status_code == 200
    items = rev_resp.json()["items"]
    assert len(items) == 8

    untrusted = next(i for i in items if i["is_untrusted_sender"])
    dec_resp = client.post(
        f"/api/review/{untrusted['id']}/decision",
        json={"decision": "rejected"},
    )
    assert dec_resp.status_code == 200
    assert dec_resp.json()["pending_count"] == 7

    missing_inv = next(i for i in items if i["reason_code"] == "missing_invoice_number")
    cand_id = missing_inv["candidate_invoice"]["id"]
    dec_resp2 = client.post(
        f"/api/review/{missing_inv['id']}/decision",
        json={"decision": "confirmed"},
    )
    assert dec_resp2.status_code == 200
    assert dec_resp2.json()["pending_count"] == 6

    inv_detail = client.get(f"/api/invoices/{cand_id}").json()
    assert inv_detail["status"] == "paid"


def test_seed_fake_data_env_flag_disables_seeding(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SEED_FAKE_DATA", "false")
    get_settings.cache_clear()
    try:
        db_file = tmp_path / "no_seed.db"
        app = create_app(database_url=f"sqlite:///{db_file}", seed_on_startup=None)
        init_db(app.state.engine)
        assert get_settings().seed_fake_data is False
        c = _SyncASGITestClient(app)
        assert c.get("/api/invoices").json()["total"] == 0
    finally:
        get_settings.cache_clear()
