"""Application settings loaded from environment variables (11 §7; AGENTS.md §5)."""

from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    app_env: str = "development"
    secret_key: str = "dev-insecure-change-me"  # noqa: S105 - dev default; real value from env
    database_url: str = "postgresql+asyncpg://app:app@localhost:5432/chatbot"
    redis_url: str | None = None

    # Access token stays short-lived (07 §1: ≤ 60 minutes); refresh is longer.
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60
    refresh_token_expire_days: int = 14

    # Login throttle (07 §3): 5 failures / 15 minutes per email+IP.
    login_max_failures: int = 5
    login_window_seconds: int = 900

    # Reply throttle (07 §8, E6-S6): max AI/echo replies per customer number per window.
    reply_throttle_max: int = 5
    reply_throttle_window_seconds: int = 60
    # Webhook throttle (07 §8): max inbound events per instance per window. Sized per outlet,
    # not per customer, so the default is well above a busy outlet's normal traffic — it is a
    # flood brake, not a business rule.
    webhook_throttle_max: int = 60
    webhook_throttle_window_seconds: int = 60
    # Observability (E7-S1, 03 §9 / 09 §6). JSON logs are for shippers; developers reading a
    # terminal set LOG_FORMAT=text.
    log_level: str = "INFO"
    log_format: str = "json"
    # How often the watchdog re-checks for disconnected WhatsApp instances, and how long a
    # disconnection has to last before it counts (09 §6 says 5 minutes).
    stale_instance_check_interval_seconds: int = 60
    stale_instance_threshold_seconds: int = 300
    # Retensi data pelanggan (PRD §12, keputusan 31 Jul 2026): percakapan yang menganggur
    # lebih lama dari ini dianonimkan — barisnya tetap ada supaya histori tetap terhitung.
    conversation_retention_days: int = 180
    retention_check_interval_seconds: int = 3600
    retention_batch_size: int = 500

    # Public origin of this API — WUZAPI must be able to reach {public_base_url}/api/v1/webhooks/…
    public_base_url: str = "http://localhost:8000"

    # External services — optional so the app boots without them; the reply pipeline then
    # answers with the fallback text instead of a generated one (E5-S2).
    openrouter_api_key: str = ""
    openrouter_default_model: str = ""  # swap models here, never in code (AGENTS.md §10 #2)
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    wuzapi_base_url: str = ""
    wuzapi_admin_token: str = ""
    # urlsafe base64 32-byte Fernet key; encrypts whatsapp_instances.wuzapi_token at rest (03 §8).
    encryption_key: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
