"""Manual sync trigger API endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.deps import get_db
from app.jobs.sync import run_sync

router = APIRouter(prefix="/api/sync", tags=["sync"])


@router.post("")
def trigger_sync(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    run = run_sync(db, settings)
    db.commit()
    return {
        "id": run.id,
        "status": run.status,
        "documents_ingested": run.documents_ingested,
        "invoices_updated": run.invoices_updated,
        "drafts_created": run.drafts_created,
        "finished_at": run.finished_at.isoformat(),
    }
