"""FastAPI application entrypoint for InvoiceTrail."""

from __future__ import annotations

import secrets
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.ask import router as ask_router
from app.api.gmail import router as gmail_router
from app.api.invoices import router as invoices_router
from app.api.overview import router as overview_router
from app.api.review import router as review_router
from app.api.sync import router as sync_router
from app.config import get_settings
from app.db import create_db_engine, create_session_factory, init_db, session_scope
from app.jobs.sync import run_sync
from app.services.seed import seed_fake_dataset_if_empty


def create_app(
    *,
    database_url: str | None = None,
    seed_on_startup: bool | None = None,
) -> FastAPI:
    settings = get_settings()
    engine = create_db_engine(database_url or settings.database_url)
    session_factory = create_session_factory(database_url or settings.database_url)
    session_factory.configure(bind=engine)
    should_seed = settings.seed_fake_data if seed_on_startup is None else seed_on_startup

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        init_db(engine)
        if should_seed:
            with session_scope(session_factory) as session:
                seed_fake_dataset_if_empty(session, settings)
        scheduler = None
        if settings.sync_enabled:
            from apscheduler.schedulers.background import BackgroundScheduler

            def _scheduled_job() -> None:
                with session_scope(session_factory) as session:
                    run_sync(session, settings)

            scheduler = BackgroundScheduler()
            scheduler.add_job(
                _scheduled_job,
                "interval",
                minutes=max(1, settings.sync_interval_minutes),
            )
            scheduler.start()
        app.state.scheduler = scheduler
        try:
            yield
        finally:
            if scheduler is not None:
                scheduler.shutdown(wait=False)

    app = FastAPI(title="InvoiceTrail API", version="0.1.0", lifespan=lifespan)
    app.state.engine = engine
    app.state.session_factory = session_factory

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def single_user_access_guard(request: Request, call_next):
        token = settings.app_access_token.strip()
        if (
            token
            and request.url.path.startswith("/api/")
            and request.url.path != "/api/health"
        ):
            auth = request.headers.get("authorization", "")
            bearer = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
            header_tok = request.headers.get("x-access-token", "").strip()
            provided = bearer or header_tok
            if not provided or not secrets.compare_digest(provided, token):
                return JSONResponse(
                    status_code=401,
                    content={"detail": "Unauthorized: valid access token required."},
                )
        return await call_next(request)

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(overview_router)
    app.include_router(invoices_router)
    app.include_router(review_router)
    app.include_router(ask_router)
    app.include_router(sync_router)
    app.include_router(gmail_router)
    return app


app = create_app()
