"""Ask API endpoint."""

from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.deps import get_db
from app.providers import get_llm_provider
from app.services.ask import answer_question

router = APIRouter(prefix="/api/ask", tags=["ask"])
REFERENCE_TODAY = dt.date(2026, 12, 10)


class AskRequest(BaseModel):
    question: str


@router.post("")
def post_ask(
    body: AskRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    provider = get_llm_provider(settings)
    try:
        return answer_question(
            db,
            question=body.question,
            provider=provider,
            today=REFERENCE_TODAY,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
