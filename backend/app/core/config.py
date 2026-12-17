from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    DATABASE_URL: str = "postgresql+asyncpg://clothss:clothss@localhost:5432/clothss"
    REDIS_URL: str = "redis://localhost:6379/0"

    # ML inference — change this one var to point at self-hosted CLIP
    CLASSIFIER_BASE_URL: str = "https://api-inference.huggingface.co"
    HF_API_KEY: str = ""

    # Storage
    R2_BUCKET: str = ""
    R2_ACCOUNT_ID: str = ""
    R2_ACCESS_KEY_ID: str = ""
    R2_SECRET_ACCESS_KEY: str = ""
    R2_PUBLIC_URL: str = ""

    FRONTEND_URL: str = "http://localhost:5173"
    SECRET_KEY: str = "change_me_in_production"
    ENVIRONMENT: str = "development"

    # Where products come from: "stores" (brands' public shop pages), "feeds"
    # (files partners supply, listed in FEEDS_FILE), or both
    CATALOG_SOURCES: str = "stores,feeds"
    FEEDS_FILE: str = "feeds.json"

    # Scraper settings
    DEFAULT_RPS: float = 0.5          # requests per second per domain
    MAX_RETRIES: int = 3

    # Optional Discord or Slack webhook that upkeep problems are sent to
    ALERT_WEBHOOK_URL: str = ""


settings = Settings()
