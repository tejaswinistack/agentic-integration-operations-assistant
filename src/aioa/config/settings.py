from functools import lru_cache

from pydantic import AnyHttpUrl, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class AIOASettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="AIOA_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # config corresponding to sqlLite DB for AIOA business data persistance
    database_url: str = "sqlite:///./.runtime/aioa.db"

    # config corresponding to sqlLite DB for langgraph workflow data persistance
    checkpoint_database_path: str = "./.runtime/aioa_checkpoints.db"

    # config corresponding to monitoring app
    monitoring_api_base_url: AnyHttpUrl = "http://127.0.0.1:8001"  # type: ignore[assignment]

    monitoring_timeout_seconds: float = Field(
        default=3.0,
        gt=0,
        description="HTTP timeout in seconds for monitoring API requests.",
    )

    # config corresponding to investigation runtime
    max_recovery_attempts: int = Field(
        default=3, ge=0, description="maximum number of investigation recovery attempts allowed"
    )

    max_investigation_iterations: int = Field(
        default=100,
        ge=1,
        description="Maximum number of reasoning cycles allowed per investigation",
    )

    # LLM configuration
    openai_api_key: SecretStr | None = None

    openai_model: str = Field(
        default="gpt-6.2-sol",
        min_length=1,
        description="OpenAI Model identifier used for investigation reasoning",
    )


@lru_cache
def get_settings() -> AIOASettings:
    return AIOASettings()
