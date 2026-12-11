"""Application configuration loaded from environment variables."""

from __future__ import annotations

from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "postgresql+psycopg://invoicetrail:invoicetrail@localhost:5432/invoicetrail"
    seed_fake_data: bool = True
    llm_provider: str = "mock"
    gemini_api_key: str = ""
    gemini_llm_model: str = "gemini-2.5-flash"
    gemini_embedding_model: str = "text-embedding-004"
    ollama_base_url: str = "http://localhost:11434"
    ollama_llm_model: str = "llama3.2"
    ollama_embedding_model: str = "nomic-embed-text"

    trusted_sender_domains: str = (
        "freelancer.example,"
        "northstar-pay.example,"
        "harbor-pay.example,"
        "blueoak-finance.example,"
        "crescent-ap.example,"
        "brightpath-billing.example,"
        "maple-payments.example,"
        "riverstone-ap.example,"
        "summit-pay.example,"
        "veridian-finance.example,"
        "acme-payments.example"
    )
    trusted_client_domains: str = ""
    trusted_payment_notifier_domains: str = ""

    gmail_enabled: bool = False
    allow_real_mail_to_remote_llm: bool = False
    gmail_query: str = "newer_than:90d label:invoices"
    gmail_client_id: str = ""
    gmail_client_secret: str = ""
    gmail_redirect_uri: str = "http://localhost:8000/api/gmail/callback"
    gmail_token_path: str = "~/.config/invoicetrail/gmail_token.json"

    sync_enabled: bool = False
    sync_interval_minutes: int = 60

    # Single-user access guard (empty in local dev; required in production)
    app_access_token: str = ""

    @property
    def trusted_domain_set(self) -> set[str]:
        combined = ",".join(
            part
            for part in (
                self.trusted_sender_domains,
                self.trusted_client_domains,
                self.trusted_payment_notifier_domains,
            )
            if part
        )
        return {d.strip().lower() for d in combined.split(",") if d.strip()}

    @property
    def gmail_allowlisted_domains(self) -> set[str]:
        parts = [
            d.strip().lower()
            for part in (self.trusted_client_domains, self.trusted_payment_notifier_domains)
            for d in part.split(",")
            if d.strip()
        ]
        return set(parts) if parts else self.trusted_domain_set


@lru_cache
def get_settings() -> Settings:
    return Settings()
