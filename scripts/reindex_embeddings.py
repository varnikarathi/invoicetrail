"""Reindex all SourceDocument embeddings using the configured provider.

Usage:
    python scripts/reindex_embeddings.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.config import get_settings  # noqa: E402
from app.db import create_db_engine, create_session_factory, init_db, session_scope  # noqa: E402
from app.providers import get_llm_provider  # noqa: E402
from app.services.embeddings import reindex_all_embeddings  # noqa: E402


def main() -> None:
    settings = get_settings()
    provider = get_llm_provider(settings)
    engine = create_db_engine(settings.database_url)
    init_db(engine)
    factory = create_session_factory(settings.database_url)
    factory.configure(bind=engine)
    with session_scope(factory) as session:
        count = reindex_all_embeddings(session, provider)
    print(
        f"Reindexed {count} documents using provider={provider.name} "
        f"(model={provider.embedding_model_name})."
    )


if __name__ == "__main__":
    main()
