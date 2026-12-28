"""Uygulama yapılandırması (Pydantic Settings).

Hem `Trupt_kopya` hem `pazarlama_poc` `.env` değişken isimlerini destekler;
böylece kurumsal Azure OpenAI GPT-5.4 `.env` dosyası doğrudan takılıp çalışır.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "Rebul Satış Odaklı Mail Takip Asistanı (PoC)"
    APP_ENV: str = "development"
    TIMEZONE: str = "Europe/Istanbul"

    # Veritabanı: yerel geliştirme/test için SQLite, Docker'da PostgreSQL 16 + pgvector
    DATABASE_URL: str = "sqlite:///./data/rebul_mail_poc.db"
    ATTACHMENT_STORE_PATH: str = "./data/attachments"

    # Kimlik doğrulama
    AUTH_SECRET: str = Field(
        default="rebul-poc-dev-secret-change-in-prod",
        validation_alias=AliasChoices("AUTH_SECRET", "SECRET_KEY"),
    )
    AUTH_TOKEN_TTL_SECONDS: int = 60 * 60 * 24 * 7

    # Kurumsal iç domain'ler (virgülle ayrılmış)
    INTERNAL_DOMAINS: str = "rebul.com,atelierrebul.com,rebul.com.tr"

    # LLM Sağlayıcı: "auto" (Azure varsa azure, yoksa heuristic), "azure", "heuristic"
    LLM_PROVIDER: str = "auto"

    # Azure OpenAI GPT-5.4 (Trupt + pazarlama_poc alias uyumlu)
    AZURE_OPENAI_API_KEY: str = ""
    AZURE_OPENAI_ENDPOINT: str = ""
    AZURE_OPENAI_API_VERSION: str = "2024-12-01-preview"
    AZURE_OPENAI_CHAT_DEPLOYMENT: str = Field(
        default="gpt-5.4",
        validation_alias=AliasChoices("AZURE_OPENAI_CHAT_DEPLOYMENT", "AZURE_OPENAI_DEPLOYMENT"),
    )
    AZURE_OPENAI_REASONING_EFFORT: str = "low"
    AZURE_OPENAI_MAX_COMPLETION_TOKENS: int = 4096
    AZURE_OPENAI_EMBEDDING_DEPLOYMENT: str = ""
    AZURE_OPENAI_EMBEDDING_DIMENSIONS: int = 768

    # Microsoft Graph (Salt Okunur — Mail.Read, ASLA Mail.Send yok)
    GRAPH_TENANT_ID: str = ""
    GRAPH_CLIENT_ID: str = ""
    GRAPH_CLIENT_SECRET: str = ""
    GRAPH_MAILBOX: str = ""
    GRAPH_FOLDERS: str = "Inbox,SentItems"
    GRAPH_LOOKBACK_DAYS: int = 180
    GRAPH_MAX_PER_POLL: int = 50
    GRAPH_MARK_READ: bool = False  # Salt okunur kuralı

    # OCR / PaddleOCR (Trupt_kopya altyapısı)
    OCR_ENABLED: bool = True
    OCR_LANG: str = "tr"
    OCR_USE_GPU: bool = False
    OCR_MIN_TEXT_CHARS: int = 80
    OCR_MAX_PDF_PAGES: int = 5
    OCR_DPI: int = 200

    # Celery / Redis (Docker zamanlanmış işler)
    REDIS_URL: str = "redis://redis:6379/0"
    CELERY_BROKER_URL: str = "redis://redis:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://redis:6379/1"

    # İş kuralları varsayılanları
    DORMANT_IDLE_DAYS: int = 21
    AGING_FORGOTTEN_DAYS: int = 4
    SEED_DEMO_DATA: bool = True

    # Loglama & KVKK PII Maskeleme
    LOG_LEVEL: str = "INFO"
    LOG_FORMAT: str = "text"
    LOG_REDACT_PII: bool = True
    LOG_ACCESS_HEALTH: bool = False

    @property
    def internal_domain_set(self) -> set[str]:
        return {d.strip().lower() for d in self.INTERNAL_DOMAINS.split(",") if d.strip()}

    @property
    def azure_configured(self) -> bool:
        return bool(self.AZURE_OPENAI_API_KEY and self.AZURE_OPENAI_ENDPOINT)

    def ensure_dirs(self) -> None:
        if self.DATABASE_URL.startswith("sqlite:///"):
            db_path = Path(self.DATABASE_URL.replace("sqlite:///", "", 1))
            if str(db_path) != ":memory:":
                db_path.parent.mkdir(parents=True, exist_ok=True)
        Path(self.ATTACHMENT_STORE_PATH).mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
