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
    llm_provider: str = "mock"
    gemini_api_key: str = ""
    gemini_llm_model: str = "gemini-2.5-flash"
    gemini_embedding_model: str = "text-embedding-004"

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

    gmail_import_enabled: bool = False
    gmail_client_id: str = ""
    gmail_client_secret: str = ""
    gmail_redirect_uri: str = "http://localhost:8000/api/gmail/callback"

    @property
    def trusted_domain_set(self) -> set[str]:
        return {
            d.strip().lower()
            for d in self.trusted_sender_domains.split(",")
            if d.strip()
        }


@lru_cache
def get_settings() -> Settings:
    return Settings()
