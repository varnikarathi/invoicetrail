"""Extraction service: converts raw emails and PDFs into validated JSON."""

from __future__ import annotations

from pathlib import Path

from pypdf import PdfReader

from app.providers.base import LLMProvider
from app.schemas import ExtractedDocument


def read_pdf_text(pdf_path: Path) -> str:
    """Extract plain text from a PDF file."""
    reader = PdfReader(str(pdf_path))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def format_email_text(email_data: dict) -> str:
    """Format an email dict into a consistent untrusted text block."""
    return (
        f"From: {email_data.get('sender', '')}\n"
        f"To: {email_data.get('recipient', '')}\n"
        f"Date: {email_data.get('date', '')}\n"
        f"Subject: {email_data.get('subject', '')}\n\n"
        f"{email_data.get('body', '')}"
    )


def extract_email(email_data: dict, provider: LLMProvider) -> ExtractedDocument:
    """Extract and validate structured fields from an email payload."""
    raw_text = format_email_text(email_data)
    return provider.extract_document(
        raw_text,
        source_type="email",
        default_date=email_data.get("date"),
    )


def extract_pdf(pdf_path: Path, provider: LLMProvider) -> ExtractedDocument:
    """Extract and validate structured fields from a PDF invoice."""
    raw_text = read_pdf_text(pdf_path)
    return provider.extract_document(
        raw_text,
        source_type="pdf",
        default_date=None,
    )
