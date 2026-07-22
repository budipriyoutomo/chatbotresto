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

    # External services — not exercised until Sprint 2/3; optional so the app boots without them.
    openrouter_api_key: str = ""
    openrouter_default_model: str = ""
    wuzapi_base_url: str = ""
    wuzapi_admin_token: str = ""
    encryption_key: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
