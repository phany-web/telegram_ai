import pytest
from pydantic import ValidationError

from app.core.config import BotMode, Environment, Settings


def make(**overrides) -> Settings:
    # _env_file=None: ignore the developer's .env so tests are deterministic.
    return Settings(_env_file=None, **overrides)


def test_cors_origins_accepts_comma_separated_string():
    s = make(cors_origins="http://a.test, http://b.test")
    assert s.cors_origins == ["http://a.test", "http://b.test"]


def test_cors_origins_accepts_json_list_string():
    s = make(cors_origins='["http://a.test"]')
    assert s.cors_origins == ["http://a.test"]


def test_database_url_built_from_parts():
    s = make(postgres_user="u", postgres_password="p", postgres_host="h", postgres_port=5555, postgres_db="d")
    assert s.sqlalchemy_database_url == "postgresql+asyncpg://u:p@h:5555/d"


def test_plain_postgres_url_is_converted_to_asyncpg():
    s = make(database_url="postgresql://u:p@h:5432/d")
    assert s.sqlalchemy_database_url.startswith("postgresql+asyncpg://")


def test_celery_urls_default_to_redis_url():
    s = make(redis_url="redis://r:6379/3")
    assert s.broker_url == s.result_backend == "redis://r:6379/3"


def test_production_rejects_missing_secrets():
    with pytest.raises(ValidationError) as exc:
        make(environment=Environment.PRODUCTION)
    message = str(exc.value)
    assert "POSTGRES_PASSWORD" in message
    assert "ENCRYPTION_KEY" in message
    assert "TELEGRAM_BOT_TOKEN" in message


def test_production_webhook_requires_https_and_secret():
    with pytest.raises(ValidationError) as exc:
        make(
            environment=Environment.PRODUCTION,
            postgres_password="a-real-password",
            encryption_key="k",
            jwt_secret_key="j",
            telegram_bot_token="t",
            bot_mode=BotMode.WEBHOOK,
            webhook_base_url="http://insecure.test",
        )
    assert "https://" in str(exc.value)
    assert "WEBHOOK_SECRET_TOKEN" in str(exc.value)


def test_valid_production_config_is_accepted():
    s = make(
        environment=Environment.PRODUCTION,
        postgres_password="a-real-password",
        encryption_key="k",
        jwt_secret_key="j",
        telegram_bot_token="t",
        bot_mode=BotMode.WEBHOOK,
        webhook_base_url="https://bot.example.com",
        webhook_secret_token="s",
    )
    assert s.is_production


def test_secrets_are_hidden_in_repr():
    s = make(telegram_bot_token="123456:SECRET")
    assert "SECRET" not in repr(s)
