from functools import lru_cache

from pydantic import AnyHttpUrl, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class AIOASettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="AIOA_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # config corresponding to sqlLite DB
    database_url: str = "sqlite:///./.runtime/aioa.db"

    # config corresponding to monitoring app
    monitoring_api_base_url: AnyHttpUrl = "http://127.0.0.1:8000"  # type: ignore[assignment]

    monitoring_timeout_seconds: float = Field(
        default=3.0,
        gt=0,
        description="HTTP timeout in seconds for monitoring API requests.",
    )
    
    max_recovery_attempts: int = Field(
        default=3,
        ge=0,
        description="maximum number of investigation recovery attempts allowed"
    )


@lru_cache
def get_settings() -> AIOASettings:
    return AIOASettings()
