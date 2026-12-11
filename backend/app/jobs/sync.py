"""Idempotent sync job: extraction, reconciliation, and reminder draft generation.

Logs counts only (never email content). Can be run via CLI:
    python -m app.jobs.sync
"""

from __future__ import annotations

import datetime as dt
import logging

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import create_db_engine, create_session_factory, init_db, session_scope
from app.models import Invoice, SourceDocument, SyncRun
from app.providers import get_llm_provider
from app.services.reconcile import reconcile_all
from app.services.reminders import generate_missing_reminder_drafts
from app.services.seed import REFERENCE_TODAY, seed_fake_dataset_if_empty

logger = logging.getLogger("invoicetrail.sync")


def run_sync(
    session: Session,
    settings: Settings,
    *,
    today: dt.date = REFERENCE_TODAY,
) -> SyncRun:
    """Run one idempotent sync cycle and record a SyncRun row."""
    started = dt.datetime.now(dt.timezone.utc)
    before_docs = session.scalar(select(func.count(SourceDocument.id))) or 0

    if settings.seed_fake_data:
        seed_fake_dataset_if_empty(session, settings)

    reconcile_all(session, today=today, trusted_domains=settings.trusted_domain_set)

    provider = get_llm_provider(settings)
    drafts_created = generate_missing_reminder_drafts(
        session,
        provider=provider,
        trusted_domains=settings.trusted_domain_set,
    )

    after_docs = session.scalar(select(func.count(SourceDocument.id))) or 0
    inv_count = session.scalar(select(func.count(Invoice.id))) or 0
    ingested = max(0, after_docs - before_docs)
    finished = dt.datetime.now(dt.timezone.utc)

    run = SyncRun(
        started_at=started,
        finished_at=finished,
        status="ok",
        documents_ingested=ingested,
        invoices_updated=inv_count,
        drafts_created=drafts_created,
        note=f"ingested={ingested}, invoices={inv_count}, drafts={drafts_created}",
    )
    session.add(run)
    session.flush()

    logger.info(
        "Sync complete: ingested=%d invoices=%d drafts_created=%d",
        ingested,
        inv_count,
        drafts_created,
    )
    return run


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    settings = get_settings()
    engine = create_db_engine(settings.database_url)
    init_db(engine)
    factory = create_session_factory(settings.database_url)
    factory.configure(bind=engine)
    with session_scope(factory) as session:
        run = run_sync(session, settings)
        print(f"SyncRun id={run.id} status={run.status} {run.note}")


if __name__ == "__main__":
    main()
