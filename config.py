"""Application configuration using Pydantic settings."""

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    ENVIRONMENT: str = Field(default="development", description="Application environment")
    DEBUG: bool = Field(default=False, description="Enable debug mode")

    # Server & benchmark contract
    HOST: str = Field(default="127.0.0.1", description="Server bind host")
    PORT: int = Field(default=8787, ge=1, le=65535, description="Server bind port")
    CONTRACT: str = Field(default="agent-search/1", description="Benchmark HTTP contract identifier")

    # Official benchmark limits
    REQUEST_TIMEOUT_SECONDS: float = Field(
        default=20.0, gt=0, description="Normal per-call timeout in seconds"
    )
    LARGE_SOURCE_TIMEOUT_SECONDS: float = Field(
        default=60.0, gt=0, description="Timeout in seconds for designated large sources"
    )
    FIND_INSPECT_MAX_BYTES: int = Field(
        default=65536, gt=0, description="Max response size in bytes for /find and /inspect (64 KiB)"
    )
    OPEN_MAX_BYTES: int = Field(
        default=262144, gt=0, description="Max response size in bytes for /open (256 KiB)"
    )

    # Provisional cache setting (default pending M2 confirmation)
    CACHE_TTL_SECONDS: int = Field(
        default=300,
        ge=0,
        description="Provisional cache TTL in seconds; pending M2 confirmation",
    )

    # M1 search (/find)
    YDC_API_KEY: str = Field(default="", description="You.com API key; set it in .env")
    SEARCH_URL: str = Field(default="https://ydc-index.io/v1/search")
    SEARCH_TIMEOUT_SECONDS: float = Field(default=8.0, gt=0)
    SEARCH_CANDIDATES: int = Field(default=20, ge=1, le=100)


settings = Settings()