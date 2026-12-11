"""Gmail read-only OAuth status, connect URL, and disconnect/delete endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.deps import get_db
from app.services.gmail import (
    GMAIL_READONLY_SCOPE,
    build_oauth_authorize_url,
    disconnect_and_delete_gmail_data,
    is_gmail_connected,
)

router = APIRouter(prefix="/api/gmail", tags=["gmail"])


class DisconnectRequest(BaseModel):
    confirm: bool = False


@router.get("/status")
def gmail_status(settings: Settings = Depends(get_settings)) -> dict:
    provider = settings.llm_provider.strip().lower()
    is_remote_llm = provider not in {"mock", "ollama"}
    return {
        "enabled": settings.gmail_enabled,
        "connected": is_gmail_connected(settings),
        "scope": GMAIL_READONLY_SCOPE,
        "query": settings.gmail_query,
        "llm_provider": provider,
        "is_remote_llm": is_remote_llm,
        "allow_real_mail_to_remote_llm": settings.allow_real_mail_to_remote_llm,
        "remote_llm_warning": (
            "Warning: Free LLM tiers must NOT receive real financial email. "
            "Switch to local Ollama (LLM_PROVIDER=ollama) or explicitly confirm "
            "ALLOW_REAL_MAIL_TO_REMOTE_LLM=true."
            if is_remote_llm
            else None
        ),
    }


@router.get("/connect-url")
def gmail_connect_url(settings: Settings = Depends(get_settings)) -> dict:
    if not settings.gmail_enabled:
        raise HTTPException(status_code=400, detail="GMAIL_ENABLED is false.")
    if not settings.gmail_client_id:
        raise HTTPException(
            status_code=400,
            detail="GMAIL_CLIENT_ID is not configured. See docs/GMAIL_SETUP.md.",
        )
    return {"url": build_oauth_authorize_url(settings)}


@router.post("/disconnect")
def gmail_disconnect(
    body: DisconnectRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    if not body.confirm:
        raise HTTPException(
            status_code=400,
            detail="Confirmation required to disconnect Gmail and delete imported data.",
        )
    res = disconnect_and_delete_gmail_data(db, settings)
    db.commit()
    return {"disconnected": True, **res}
