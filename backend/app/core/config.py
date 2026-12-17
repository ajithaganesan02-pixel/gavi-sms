"""Application settings loaded from environment variables and .env."""

import json
import secrets
from functools import lru_cache
from pathlib import Path
from typing import List, Union

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_ENV_PATH = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    """Centralized configuration for GaviSMS Platform."""

    app_name: str = "GaviSMS Platform"
    app_version: str = "1.0.0"
    app_env: str = "development"
    app_port: int = 8003
    app_debug: bool = True

    database_url: str = "sqlite:///./gavisms_local.db"

    def model_post_init(self, __context) -> None:
        if self.database_url.startswith("postgres://"):
            self.database_url = self.database_url.replace("postgres://", "postgresql://", 1)

    jwt_secret: str = Field(default_factory=lambda: secrets.token_hex(32))
    jwt_algorithm: str = "HS256"
    jwt_expiration_hours: int = 24

    default_admin_username: str = "admin"
    default_admin_password: str = "gavi_sms_admin_2026"

    # Android SMS Gateway defaults (overridable dynamically in DB via UI)
    smsgate_local_url: str = "http://192.168.1.100:8080"
    smsgate_username: str = "sms"
    smsgate_password: str = ""
    smsgate_sim_number: int = 1
    smsgate_enabled: bool = True
    smsgate_timeout: float = 8.0
    gateway_mode: str = "LIVE_ONLY"

    queue_poll_interval_seconds: float = 1.5
    cors_origins: Union[str, List[str]] = ["*"]

    model_config = SettingsConfigDict(
        env_file=str(_ENV_PATH) if _ENV_PATH.exists() else ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @field_validator("jwt_secret", mode="before")
    @classmethod
    def _ensure_jwt_secret(cls, value: str) -> str:
        if not value or not str(value).strip():
            return secrets.token_hex(32)
        return str(value).strip()

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _parse_cors_origins(cls, value):
        if isinstance(value, str):
            raw = value.strip()
            if not raw:
                return ["*"]
            if raw.startswith("["):
                parsed = json.loads(raw)
                return [str(item).strip() for item in parsed if str(item).strip()] or ["*"]
            parts = [item.strip() for item in raw.split(",") if item.strip()]
            return parts or ["*"]
        return value


@lru_cache()
def get_settings() -> Settings:
    """Return cached singleton settings instance."""
    return Settings()
