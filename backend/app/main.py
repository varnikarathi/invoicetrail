"""FastAPI application entrypoint for InvoiceTrail."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.invoices import router as invoices_router
from app.api.overview import router as overview_router
from app.api.review import router as review_router
from app.config import get_settings
from app.db import create_db_engine, create_session_factory, init_db, session_scope
from app.services.seed import seed_fake_dataset_if_empty


def create_app(
    *,
    database_url: str | None = None,
    seed_on_startup: bool = True,
) -> FastAPI:
    settings = get_settings()
    engine = create_db_engine(database_url or settings.database_url)
    session_factory = create_session_factory(database_url or settings.database_url)
    session_factory.configure(bind=engine)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        init_db(engine)
        if seed_on_startup:
            with session_scope(session_factory) as session:
                seed_fake_dataset_if_empty(session, settings)
        yield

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

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(overview_router)
    app.include_router(invoices_router)
    app.include_router(review_router)
    return app


app = create_app()
