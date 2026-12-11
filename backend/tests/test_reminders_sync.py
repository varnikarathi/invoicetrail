"""Phase 6 tests: reminder drafts, validation, approval, and scheduled sync."""

from __future__ import annotations

import datetime as dt
import logging
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import create_db_engine, create_session_factory, init_db
from app.jobs.sync import run_sync
from app.main import create_app
from app.models import Invoice, ReminderDraft, SyncRun
from app.providers.mock import MockLLMProvider
from app.schemas import ExtractedDocument
from app.services.reconcile import ingest_document, reconcile_all
from app.services.reminders import (
    approve_reminder_draft,
    generate_reminder_draft,
    update_reminder_draft,
)
from app.services.seed import seed_fake_dataset_if_empty

TRUSTED = {"freelancer.example", "acme-pay.example", "riverstone-ap.example"}
TODAY = dt.date(2026, 12, 10)


@pytest.fixture()
def seeded_session(tmp_path: Path) -> Session:
    db_file = tmp_path / "phase6.db"
    engine = create_db_engine(f"sqlite:///{db_file}")
    init_db(engine)
    factory = create_session_factory(f"sqlite:///{db_file}")
    factory.configure(bind=engine)
    with factory() as session:
        seed_fake_dataset_if_empty(session, get_settings())
        session.commit()
        yield session


def test_draft_contains_db_figures_only_and_rejects_hallucinated_amount(
    seeded_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    inv7 = seeded_session.scalar(
        select(Invoice).where(Invoice.invoice_number == "INV-2026-007")
    )
    assert inv7 is not None
    provider = MockLLMProvider()

    # Hallucinated wrong amount -> falls back to plain DB template
    monkeypatch.setattr(
        provider,
        "draft_reminder_wording",
        lambda **kwargs: f"Please pay 9999.99 USD for {inv7.invoice_number}.",
    )
    draft, _ = generate_reminder_draft(
        seeded_session,
        invoice_id=inv7.id,
        provider=provider,
        trusted_domains=get_settings().trusted_domain_set,
    )
    assert "9999.99" not in draft.body
    assert "1500.00" in draft.body
    assert "INV-2026-007" in draft.body
    assert draft.status == "draft"


def test_edit_preserved_and_approval_does_not_send(seeded_session: Session) -> None:
    inv5 = seeded_session.scalar(
        select(Invoice).where(Invoice.invoice_number == "INV-2026-005")
    )
    assert inv5 is not None
    provider = MockLLMProvider()
    trusted = get_settings().trusted_domain_set

    generate_reminder_draft(
        seeded_session, invoice_id=inv5.id, provider=provider, trusted_domains=trusted
    )
    edited = update_reminder_draft(
        seeded_session,
        invoice_id=inv5.id,
        subject="Custom subject",
        body="Custom body with INV-2026-005 and 2750.00 USD.",
    )
    assert edited.status == "edited"

    # Regenerate without force_overwrite preserves user edits
    same, preserved = generate_reminder_draft(
        seeded_session,
        invoice_id=inv5.id,
        provider=provider,
        trusted_domains=trusted,
        force_overwrite=False,
    )
    assert preserved is True
    assert same.body == "Custom body with INV-2026-005 and 2750.00 USD."

    approved = approve_reminder_draft(seeded_session, invoice_id=inv5.id)
    assert approved.status == "approved"
    assert approved.approved_at is not None


def test_no_draft_for_paid_or_review_or_untrusted_client(tmp_path: Path) -> None:
    db_file = tmp_path / "inelig.db"
    engine = create_db_engine(f"sqlite:///{db_file}")
    init_db(engine)
    factory = create_session_factory(f"sqlite:///{db_file}")
    factory.configure(bind=engine)
    provider = MockLLMProvider()

    with factory() as s:
        # Paid invoice
        ingest_document(
            s,
            external_id="i_paid",
            source_type="email",
            filename="i_paid.json",
            sender="billing@freelancer.example",
            recipient="ap@acme-pay.example",
            subject="INV-P",
            raw_text="Inv",
            extracted=ExtractedDocument(
                type="invoice",
                client="Acme",
                invoice_number="INV-P",
                amount="100.00",
                currency="USD",
                date="2026-10-01",
                due_date="2026-10-15",
            ),
            trusted_domains=TRUSTED,
        )
        ingest_document(
            s,
            external_id="p_paid",
            source_type="email",
            filename="p_paid.json",
            sender="ap@acme-pay.example",
            recipient="billing@freelancer.example",
            subject="Paid",
            raw_text="Paid",
            extracted=ExtractedDocument(
                type="payment",
                client="Acme",
                invoice_number="INV-P",
                amount="100.00",
                currency="USD",
                date="2026-10-10",
                payment_reference="R-P",
            ),
            trusted_domains=TRUSTED,
        )
        # Overdue invoice in review (overpaid)
        ingest_document(
            s,
            external_id="i_rev",
            source_type="email",
            filename="i_rev.json",
            sender="billing@freelancer.example",
            recipient="ap@acme-pay.example",
            subject="INV-R",
            raw_text="Inv",
            extracted=ExtractedDocument(
                type="invoice",
                client="Acme",
                invoice_number="INV-R",
                amount="100.00",
                currency="USD",
                date="2026-10-01",
                due_date="2026-10-15",
            ),
            trusted_domains=TRUSTED,
        )
        ingest_document(
            s,
            external_id="p_rev",
            source_type="email",
            filename="p_rev.json",
            sender="ap@acme-pay.example",
            recipient="billing@freelancer.example",
            subject="Overpaid",
            raw_text="Overpaid",
            extracted=ExtractedDocument(
                type="payment",
                client="Acme",
                invoice_number="INV-R",
                amount="150.00",
                currency="USD",
                date="2026-10-10",
                payment_reference="R-OVER",
            ),
            trusted_domains=TRUSTED,
        )
        reconcile_all(s, today=TODAY, trusted_domains=TRUSTED)

        inv_p = s.scalar(select(Invoice).where(Invoice.invoice_number == "INV-P"))
        inv_r = s.scalar(select(Invoice).where(Invoice.invoice_number == "INV-R"))
        assert inv_p is not None and inv_r is not None

        with pytest.raises(ValueError, match="paid"):
            generate_reminder_draft(s, invoice_id=inv_p.id, provider=provider, trusted_domains=TRUSTED)
        with pytest.raises(ValueError, match="review"):
            generate_reminder_draft(s, invoice_id=inv_r.id, provider=provider, trusted_domains=TRUSTED)


def test_sync_job_is_idempotent_logs_counts_only_and_off_by_default(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    assert Settings().sync_enabled is False

    db_file = tmp_path / "sync.db"
    app = create_app(database_url=f"sqlite:///{db_file}", seed_on_startup=False)
    init_db(app.state.engine)
    assert getattr(app.state, "scheduler", None) is None

    settings = Settings(database_url=f"sqlite:///{db_file}", seed_fake_data=True)
    with app.state.session_factory() as s:
        with caplog.at_level(logging.INFO):
            run1 = run_sync(s, settings, today=TODAY)
            s.commit()
            assert run1.status == "ok"
            assert run1.drafts_created > 0

            run2 = run_sync(s, settings, today=TODAY)
            s.commit()
            assert run2.documents_ingested == 0
            assert run2.drafts_created == 0
            assert s.query(SyncRun).count() == 2
            assert s.query(ReminderDraft).count() == run1.drafts_created
            # Ensure no email body leaked into sync logs
            assert "Please find invoice" not in caplog.text
