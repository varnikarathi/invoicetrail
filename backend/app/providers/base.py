"""Abstract interface for LLM extraction and text embeddings."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Literal

from app.schemas import ExtractedDocument


class LLMProvider(ABC):
    """Interface implemented by MockLLMProvider and GeminiLLMProvider."""

    name: str

    @abstractmethod
    def extract_document(
        self,
        raw_text: str,
        *,
        source_type: Literal["email", "pdf"],
        default_date: str | None = None,
    ) -> ExtractedDocument:
        """Extract structured fields from untrusted email or PDF text."""

    @abstractmethod
    def embed_text(self, text: str) -> list[float]:
        """Return an embedding vector for semantic search."""
