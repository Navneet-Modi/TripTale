"""Application configuration loaded via pydantic-settings."""

import json
from functools import lru_cache
from typing import Annotated, Any, Literal
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Typed environment settings for TripTale backend."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "TripTale"
    app_env: Literal["development", "test", "staging", "production"] = "development"
    debug: bool = True
    api_v1_prefix: str = "/api/v1"

    database_url: str = Field(
        default="postgresql+asyncpg://triptale:triptale_dev_password@localhost:5433/triptale"
    )
    database_echo: bool = False

    jwt_secret_key: str = Field(
        default="dev-only-change-this-secret-key-before-production-32bytes",
        min_length=16,
    )
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 14

    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:3000/auth/google/callback"

    storage_backend: Literal["local", "s3"] = "local"
    storage_local_dir: str = "./storage_local"
    s3_endpoint_url: str = ""
    s3_bucket_name: str = ""
    s3_access_key_id: str = ""
    s3_secret_access_key: str = ""
    s3_region: str = "auto"

    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://127.0.0.1:3000"]
    )

    @field_validator("database_url", mode="before")
    @classmethod
    def _normalize_database_url(cls, value: Any) -> Any:
        if isinstance(value, str):
            trimmed = value.strip()
            if trimmed.startswith("postgres://"):
                trimmed = "postgresql+asyncpg://" + trimmed.removeprefix("postgres://")
            elif trimmed.startswith("postgresql://"):
                trimmed = "postgresql+asyncpg://" + trimmed.removeprefix("postgresql://")

            if trimmed.startswith("postgresql+asyncpg://") and "?" in trimmed:
                parts = urlsplit(trimmed)
                params = parse_qsl(parts.query, keep_blank_values=True)
                has_ssl = any(k.lower() == "ssl" for k, _ in params)
                cleaned: list[tuple[str, str]] = []
                for key, val in params:
                    lowered = key.lower()
                    if lowered == "channel_binding":
                        # asyncpg rejects psycopg's channel_binding parameter
                        continue
                    if lowered == "sslmode":
                        if not has_ssl:
                            cleaned.append(("ssl", val))
                            has_ssl = True
                        continue
                    cleaned.append((key, val))
                return urlunsplit(parts._replace(query=urlencode(cleaned)))
            return trimmed
        return value

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _parse_cors_origins(cls, value: Any) -> Any:
        if isinstance(value, str):
            raw = value.strip()
            if not raw:
                return ["http://localhost:3000", "http://127.0.0.1:3000"]
            if raw.startswith("["):
                parsed = json.loads(raw)
                if isinstance(parsed, list):
                    return [str(item).strip().rstrip("/") for item in parsed if str(item).strip()]
            return [item.strip().rstrip("/") for item in raw.split(",") if item.strip()]
        if isinstance(value, list):
            return [str(item).strip().rstrip("/") for item in value if str(item).strip()]
        return value

    # Creative AI & Audio/Video API keys (optional; graceful fallbacks when unset)
    gemini_api_key: str = ""
    groq_api_key: str = ""
    openrouter_api_key: str = ""
    jamendo_client_id: str = ""
    freesound_api_key: str = ""
    elevenlabs_api_key: str = ""
    hf_token: str = ""
    # Render 720p reels to fit comfortably inside constrained 512 MB containers
    reel_low_memory_mode: bool = False


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
