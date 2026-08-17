from reverse_crypto.config import Settings


def test_settings_have_safe_public_data_defaults() -> None:
    settings = Settings(_env_file=None)

    assert settings.environment == "development"
    assert settings.llm_api_key is None
    assert settings.binance_api_key is None
    assert settings.database_url.startswith("sqlite+")

