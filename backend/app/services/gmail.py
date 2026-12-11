"""Optional read-only Gmail import service (off by default).

Uses gmail.readonly scope ONLY. Never imports or calls Gmail send, modify,
or delete APIs. Stores OAuth tokens outside the repository.
"""

from __future__ import annotations

import base64
import datetime as dt
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol
from urllib.parse import urlencode

import httpx
from pypdf import PdfReader
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import (
    GmailSyncState,
    Invoice,
    Payment,
    ReminderDraft,
    ReviewItem,
    SourceDocument,
)
from app.providers.base import LLMProvider
from app.services.embeddings import index_document_embedding
from app.services.extraction import format_email_text
from app.services.reconcile import ingest_document, reconcile_all
from app.services.sender_trust import is_trusted_gmail_sender

GMAIL_READONLY_SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
MAX_PDF_ATTACHMENT_BYTES = 2 * 1024 * 1024  # 2 MB


@dataclass
class GmailMessage:
    message_id: str
    history_id: str | None
    label_ids: list[str]
    sender: str | None
    recipient: str | None
    subject: str | None
    date: str | None
    auth_results: str | None
    body_text: str
    pdf_attachments: list[tuple[str, bytes]]


class GmailClient(Protocol):
    def list_messages(
        self, *, query: str, start_history_id: str | None
    ) -> tuple[list[GmailMessage], str | None]:
        """Return (messages, latest_history_id)."""


class HttpGmailClient:
    """Read-only Gmail REST API client (GET requests only)."""

    def __init__(self, access_token: str) -> None:
        self._token = access_token
        self._base = "https://gmail.googleapis.com/gmail/v1/users/me"

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._token}"}

    def list_messages(
        self, *, query: str, start_history_id: str | None
    ) -> tuple[list[GmailMessage], str | None]:
        msg_ids: list[str] = []
        latest_history_id: str | None = start_history_id

        with httpx.Client(timeout=30.0) as client:
            if start_history_id:
                resp = client.get(
                    f"{self._base}/history",
                    headers=self._headers(),
                    params={"startHistoryId": start_history_id, "historyTypes": "messageAdded"},
                )
                resp.raise_for_status()
                data = resp.json()
                latest_history_id = str(data.get("historyId") or start_history_id)
                for h in data.get("history", []):
                    for added in h.get("messagesAdded", []):
                        mid = added.get("message", {}).get("id")
                        if mid and mid not in msg_ids:
                            msg_ids.append(mid)
            else:
                resp = client.get(
                    f"{self._base}/messages",
                    headers=self._headers(),
                    params={"q": query, "maxResults": 50},
                )
                resp.raise_for_status()
                data = resp.json()
                for m in data.get("messages", []):
                    if m.get("id"):
                        msg_ids.append(m["id"])

            messages: list[GmailMessage] = []
            for mid in msg_ids:
                m_resp = client.get(
                    f"{self._base}/messages/{mid}",
                    headers=self._headers(),
                    params={"format": "full"},
                )
                m_resp.raise_for_status()
                raw = m_resp.json()
                if raw.get("historyId"):
                    latest_history_id = str(raw["historyId"])
                payload = raw.get("payload", {})
                headers = {
                    h["name"].lower(): h["value"]
                    for h in payload.get("headers", [])
                    if "name" in h and "value" in h
                }
                body_text = _extract_plain_body(payload)
                messages.append(
                    GmailMessage(
                        message_id=mid,
                        history_id=str(raw.get("historyId") or ""),
                        label_ids=list(raw.get("labelIds", [])),
                        sender=headers.get("from"),
                        recipient=headers.get("to"),
                        subject=headers.get("subject"),
                        date=headers.get("date"),
                        auth_results=headers.get("authentication-results"),
                        body_text=body_text,
                        pdf_attachments=[],
                    )
                )
        return messages, latest_history_id


def _extract_plain_body(payload: dict) -> str:
    if payload.get("mimeType") == "text/plain" and payload.get("body", {}).get("data"):
        raw = payload["body"]["data"]
        return base64.urlsafe_b64decode(raw + "==").decode("utf-8", errors="replace")
    for part in payload.get("parts", []):
        found = _extract_plain_body(part)
        if found:
            return found
    return ""


def get_token_path(settings: Settings) -> Path:
    return Path(settings.gmail_token_path).expanduser()


def is_gmail_connected(settings: Settings) -> bool:
    return get_token_path(settings).exists()


def build_oauth_authorize_url(settings: Settings, state: str = "invoicetrail") -> str:
    params = urlencode(
        {
            "client_id": settings.gmail_client_id,
            "redirect_uri": settings.gmail_redirect_uri,
            "response_type": "code",
            "scope": GMAIL_READONLY_SCOPE,
            "access_type": "offline",
            "prompt": "consent",
            "state": state,
        }
    )
    return f"https://accounts.google.com/o/oauth2/v2/auth?{params}"


def save_oauth_token(settings: Settings, token_payload: dict) -> Path:
    path = get_token_path(settings)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(token_payload), encoding="utf-8")
    return path


def check_remote_llm_allowed(settings: Settings) -> None:
    """Refuse remote LLM processing of real Gmail unless explicitly confirmed."""
    provider_name = settings.llm_provider.strip().lower()
    if provider_name not in {"mock", "ollama"} and not settings.allow_real_mail_to_remote_llm:
        raise PermissionError(
            "Refusing to send real Gmail messages to a remote LLM. "
            "Use LLM_PROVIDER=ollama (local) or set ALLOW_REAL_MAIL_TO_REMOTE_LLM=true "
            "after confirming you are not using a free LLM tier."
        )


def import_gmail_messages(
    session: Session,
    *,
    settings: Settings,
    gmail_client: GmailClient,
    provider: LLMProvider,
    today: dt.date,
) -> dict[str, int | str | None]:
    """Incrementally import read-only Gmail messages, reconcile, and update historyId."""
    if not settings.gmail_enabled:
        raise PermissionError("Gmail import is disabled (set GMAIL_ENABLED=true to enable).")
    check_remote_llm_allowed(settings)

    state = session.scalar(
        select(GmailSyncState).where(GmailSyncState.account_label == "default")
    )
    start_history = state.history_id if state else None
    messages, latest_history_id = gmail_client.list_messages(
        query=settings.gmail_query,
        start_history_id=start_history,
    )

    client_domains = {
        d.strip().lower()
        for d in settings.trusted_client_domains.split(",")
        if d.strip()
    } or settings.trusted_domain_set
    notifier_domains = {
        d.strip().lower()
        for d in settings.trusted_payment_notifier_domains.split(",")
        if d.strip()
    }

    imported = 0
    for msg in messages:
        ext_id = f"gmail:{msg.message_id}"
        if session.scalar(select(SourceDocument).where(SourceDocument.external_id == ext_id)):
            continue

        is_sent = "SENT" in msg.label_ids
        direction = "outgoing" if is_sent else "incoming"
        trusted = (
            True
            if is_sent
            else is_trusted_gmail_sender(
                msg.sender,
                msg.auth_results,
                client_domains=client_domains,
                notifier_domains=notifier_domains,
            )
        )

        # Combine body + small PDF attachment text if present
        attachment_texts: list[str] = []
        for att_name, att_bytes in msg.pdf_attachments:
            if len(att_bytes) <= MAX_PDF_ATTACHMENT_BYTES:
                from io import BytesIO

                reader = PdfReader(BytesIO(att_bytes))
                txt = "\n".join(page.extract_text() or "" for page in reader.pages)
                if txt.strip():
                    attachment_texts.append(f"[Attachment: {att_name}]\n{txt}")

        combined_body = msg.body_text
        if attachment_texts:
            combined_body = combined_body + "\n\n" + "\n\n".join(attachment_texts)

        email_dict = {
            "sender": msg.sender or "",
            "recipient": msg.recipient or "",
            "date": (msg.date or today.isoformat())[:10],
            "subject": msg.subject or "",
            "body": combined_body,
        }
        raw_text = format_email_text(email_dict)
        extracted = provider.extract_document(
            raw_text,
            source_type="email",
            default_date=today.isoformat(),
        )
        doc = ingest_document(
            session,
            external_id=ext_id,
            source_type="email",
            filename=f"gmail_{msg.message_id}.json",
            sender=msg.sender,
            recipient=msg.recipient,
            subject=msg.subject,
            raw_text=raw_text,
            extracted=extracted,
            trusted_domains=settings.trusted_domain_set,
            origin="gmail",
            direction=direction,  # type: ignore[arg-type]
            trusted_override=trusted,
        )
        index_document_embedding(doc, provider)
        imported += 1

    reconcile_all(session, today=today, trusted_domains=settings.trusted_domain_set)

    now = dt.datetime.now(dt.timezone.utc)
    if state is None:
        state = GmailSyncState(
            account_label="default",
            history_id=latest_history_id,
            last_synced_at=now,
        )
        session.add(state)
    else:
        state.history_id = latest_history_id or state.history_id
        state.last_synced_at = now
    session.flush()
    return {"imported": imported, "history_id": state.history_id}


def disconnect_and_delete_gmail_data(session: Session, settings: Settings) -> dict[str, int]:
    """Remove local OAuth token and delete all Gmail-imported records."""
    token_path = get_token_path(settings)
    if token_path.exists():
        token_path.unlink()

    gmail_doc_ids = list(
        session.scalars(
            select(SourceDocument.id).where(SourceDocument.origin == "gmail")
        ).all()
    )
    deleted_docs = len(gmail_doc_ids)

    if gmail_doc_ids:
        gmail_inv_ids = list(
            session.scalars(
                select(Invoice.id).where(Invoice.source_document_id.in_(gmail_doc_ids))
            ).all()
        )
        if gmail_inv_ids:
            session.execute(
                delete(ReminderDraft).where(ReminderDraft.invoice_id.in_(gmail_inv_ids))
            )
            session.execute(
                delete(ReviewItem).where(ReviewItem.candidate_invoice_id.in_(gmail_inv_ids))
            )
            session.execute(
                delete(Payment).where(Payment.invoice_id.in_(gmail_inv_ids))
            )
        session.execute(
            delete(ReviewItem).where(ReviewItem.source_document_id.in_(gmail_doc_ids))
        )
        session.execute(
            delete(Payment).where(Payment.source_document_id.in_(gmail_doc_ids))
        )
        session.execute(
            delete(Invoice).where(Invoice.source_document_id.in_(gmail_doc_ids))
        )
        session.execute(
            delete(SourceDocument).where(SourceDocument.id.in_(gmail_doc_ids))
        )

    session.execute(delete(GmailSyncState))
    session.flush()
    return {"deleted_documents": deleted_docs}
