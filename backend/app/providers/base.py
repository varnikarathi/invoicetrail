"""Abstract interface for LLM extraction and text embeddings."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Literal

from app.schemas import AskPlan, ExtractedDocument


class LLMProvider(ABC):
    """Interface implemented by MockLLMProvider and GeminiLLMProvider."""

    name: str

    @property
    @abstractmethod
    def embedding_model_name(self) -> str:
        """Identifier for the active embedding model (stored with vectors)."""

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

    @abstractmethod
    def plan_ask(self, question: str, *, known_clients: list[str]) -> AskPlan:
        """Route a user question into a validated AskPlan (never writes SQL)."""

    @abstractmethod
    def draft_reminder_wording(
        self,
        *,
        client: str,
        invoice_number: str,
        balance_remaining: str,
        currency: str,
        due_date: str,
        days_overdue: int,
    ) -> str:
        """Draft polite reminder body text containing the exact DB figures."""
