"""Seed the database with the synthetic dataset if empty."""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import SourceDocument
from app.providers import get_llm_provider
from app.services.embeddings import index_document_embedding
from app.services.extraction import extract_email, extract_pdf, format_email_text, read_pdf_text
from app.services.reconcile import ingest_document, reconcile_all

ROOT = Path(__file__).resolve().parent.parent.parent.parent
DATA_DIR = ROOT / "data"
REFERENCE_TODAY = dt.date(2026, 12, 10)


def seed_fake_dataset_if_empty(session: Session, settings: Settings) -> bool:
    """Populate DB with fake emails and PDFs if no SourceDocuments exist yet."""
    count = session.scalar(select(func.count(SourceDocument.id))) or 0
    if count > 0:
        return False

    provider = get_llm_provider(settings)
    trusted = settings.trusted_domain_set

    emails_dir = DATA_DIR / "emails"
    if emails_dir.exists():
        for path in sorted(emails_dir.glob("email_*.json")):
            email_data = json.loads(path.read_text(encoding="utf-8"))
            extracted = extract_email(email_data, provider)
            doc = ingest_document(
                session,
                external_id=email_data["id"],
                source_type="email",
                filename=path.name,
                sender=email_data.get("sender"),
                recipient=email_data.get("recipient"),
                subject=email_data.get("subject"),
                raw_text=format_email_text(email_data),
                extracted=extracted,
                trusted_domains=trusted,
            )
            index_document_embedding(doc, provider)

    pdfs_dir = DATA_DIR / "pdfs"
    if pdfs_dir.exists():
        for path in sorted(pdfs_dir.glob("invoice_*.pdf")):
            extracted = extract_pdf(path, provider)
            doc = ingest_document(
                session,
                external_id=path.stem,
                source_type="pdf",
                filename=path.name,
                sender="pdf@local",
                recipient=None,
                subject=path.name,
                raw_text=read_pdf_text(path),
                extracted=extracted,
                trusted_domains=trusted,
            )
            index_document_embedding(doc, provider)

    reconcile_all(session, today=REFERENCE_TODAY, trusted_domains=trusted)
    return True
