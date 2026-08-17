"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings with safe defaults for local research."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="REVERSE_CRYPTO_",
        extra="ignore",
    )

    environment: str = "development"
    log_level: str = "INFO"
    database_url: str = "sqlite+aiosqlite:///data/reverse_crypto.db"

    llm_api_key: SecretStr | None = None
    llm_base_url: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-5.6-luna"

    binance_api_key: SecretStr | None = None
    binance_api_secret: SecretStr | None = None
    coinbase_api_key: SecretStr | None = None
    coinbase_api_secret: SecretStr | None = None
    kraken_api_key: SecretStr | None = None
    kraken_api_secret: SecretStr | None = None

    def ensure_local_directories(self) -> None:
        """Create only application-owned local data directories."""

        Path("data").mkdir(exist_ok=True)
        Path("data/raw").mkdir(exist_ok=True)
        Path("data/exports").mkdir(exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    """Return a cached settings instance."""

    return Settings()
