"""Application configuration.

All settings come from environment variables (or a `.env` file in development).
Nothing secret is hardcoded here: every secret has no default, or a default that
only works for local development and is rejected in production by `validate_production`.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from enum import StrEnum
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# backend/ directory (…/backend/app/core/config.py -> parents[2])
BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_DIR.parent


def normalize_asyncpg_url(raw_url: str) -> tuple[str, dict[str, Any]]:
    """Convert a PostgreSQL URL (e.g. Neon) into an asyncpg-compatible URL and connect_args.

    asyncpg rejects libpq query parameters like ``sslmode`` and ``channel_binding``.
    This strips them from the URL and translates ``sslmode`` into ``connect_args["ssl"]``.
    For Neon PgBouncer pooler endpoints (``-pooler``), it disables asyncpg's prepared
    statement cache to avoid ``DuplicatePreparedStatementError``.
    """
    url = raw_url.strip()
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql+asyncpg://", 1)
    elif url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+asyncpg://", 1)

    parts = urlsplit(url)
    query_pairs = parse_qsl(parts.query, keep_blank_values=True)
    kept_pairs: list[tuple[str, str]] = []
    connect_args: dict[str, Any] = {}

    for key, val in query_pairs:
        lower = key.lower()
        if lower == "sslmode":
            if val.lower() in {"require", "verify-ca", "verify-full"}:
                connect_args["ssl"] = "require"
            elif val.lower() == "disable":
                connect_args["ssl"] = False
            continue
        if lower == "channel_binding":
            # Not supported as a keyword argument by asyncpg.
            continue
        kept_pairs.append((key, val))

    hostname = (parts.hostname or "").lower()
    if "-pooler." in hostname or hostname.endswith("-pooler"):
        connect_args.setdefault("statement_cache_size", 0)

    clean_url = urlunsplit(
        (parts.scheme, parts.netloc, parts.path, urlencode(kept_pairs), parts.fragment)
    )
    return clean_url, connect_args


def _ensure_celery_rediss_ssl(url: str) -> str:
    """Celery requires ``ssl_cert_reqs`` on ``rediss://`` URLs (e.g. Upstash Redis)."""
    if not url.startswith("rediss://"):
        return url
    parts = urlsplit(url)
    query_keys = {k.lower() for k, _ in parse_qsl(parts.query, keep_blank_values=True)}
    if "ssl_cert_reqs" in query_keys:
        return url
    sep = "&" if parts.query else ""
    return urlunsplit(
        (parts.scheme, parts.netloc, parts.path, f"{parts.query}{sep}ssl_cert_reqs=CERT_NONE", parts.fragment)
    )


class Environment(StrEnum):
    DEVELOPMENT = "development"
    TEST = "test"
    PRODUCTION = "production"


class BotMode(StrEnum):
    POLLING = "polling"  # development: the bot asks Telegram for updates
    WEBHOOK = "webhook"  # production: Telegram pushes updates to our HTTPS endpoint


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        # The root .env is shared by docker compose and the backend.
        env_file=(PROJECT_ROOT / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # --- General ---------------------------------------------------------
    app_name: str = "Telegram AI Assistant"
    environment: Environment = Environment.DEVELOPMENT
    debug: bool = False
    log_level: str = "INFO"
    api_prefix: str = "/api"
    # NoDecode: accept a comma-separated string, split by the validator below.
    cors_origins: Annotated[list[str], NoDecode] = Field(default_factory=lambda: ["http://localhost:5173"])

    # --- Database --------------------------------------------------------
    postgres_user: str = "telegram_ai"
    postgres_password: SecretStr = SecretStr("telegram_ai_dev_password")
    postgres_db: str = "telegram_ai"
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    # If set, overrides the individual POSTGRES_* values.
    database_url: str | None = None
    database_echo: bool = False
    database_pool_size: int = 10
    database_max_overflow: int = 20

    # --- Redis -----------------------------------------------------------
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str | None = None
    celery_result_backend: str | None = None

    # --- Security --------------------------------------------------------
    # Fernet key used to encrypt provider API keys at rest.
    # Generate with: python -m app.cli generate-key
    encryption_key: SecretStr | None = None
    # Secret for signing admin JWTs.
    jwt_secret_key: SecretStr | None = None
    jwt_algorithm: str = "HS256"
    jwt_access_token_minutes: int = 60

    # --- Telegram --------------------------------------------------------
    telegram_bot_token: SecretStr | None = None
    bot_mode: BotMode = BotMode.POLLING
    webhook_base_url: str | None = None  # e.g. https://bot.example.com
    webhook_path: str = "/telegram/webhook"
    webhook_secret_token: SecretStr | None = None
    # Optional proxy for reaching api.telegram.org, e.g. socks5://127.0.0.1:1080 or http://host:3128.
    # Secret because a proxy URL can contain a username and password.
    telegram_proxy: SecretStr | None = None

    # --- AI providers (optional; can also be added from the admin dashboard) ---
    gemini_api_key: SecretStr | None = None
    openai_api_key: SecretStr | None = None
    openrouter_api_key: SecretStr | None = None

    # --- AI requests -------------------------------------------------------
    ai_request_timeout_seconds: float = 60.0
    # Extra attempts on the same model after a timeout or a provider outage (5xx/network).
    ai_transient_retries: int = 1
    # How many fallback hops the router may follow from the chosen model.
    ai_max_fallback_depth: int = 3
    # Maximum length of a single user chat message.
    max_chat_input_chars: int = 8000

    # --- Rate limits & abuse protection (overridable via system_settings) --
    user_rate_limit_rpm: int = 20
    global_rate_limit_rpm: int = 200
    max_concurrent_ai_requests: int = 20
    abuse_violation_threshold: int = 5
    abuse_cooldown_seconds: int = 300
    provider_daily_request_limit: int = 0  # 0 = unlimited

    # --- Files -----------------------------------------------------------
    storage_dir: Path = BACKEND_DIR / "storage"
    frontend_dist_dir: Path = PROJECT_ROOT / "frontend" / "dist"
    max_document_size_mb: int = 20

    # --- First super admin (used once by the create-admin command) ---------
    initial_admin_email: str | None = None
    initial_admin_password: SecretStr | None = None

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        # Allow CORS_ORIGINS="http://a,http://b" as well as a JSON list.
        if isinstance(value, str):
            if value.strip().startswith("["):
                return json.loads(value)
            return [v.strip() for v in value.split(",") if v.strip()]
        return value

    @model_validator(mode="after")
    def validate_production(self) -> Settings:
        """Refuse to start in production with missing or development-only secrets."""
        # On Render, RENDER_EXTERNAL_URL is injected automatically (e.g. https://app.onrender.com).
        render_url = os.getenv("RENDER_EXTERNAL_URL", "").strip().rstrip("/")
        if render_url:
            if not self.webhook_base_url:
                self.webhook_base_url = render_url
            if render_url not in self.cors_origins:
                self.cors_origins.append(render_url)

        if self.environment != Environment.PRODUCTION:
            return self
        problems: list[str] = []
        if self.postgres_password.get_secret_value() == "telegram_ai_dev_password" and not self.database_url:
            problems.append("POSTGRES_PASSWORD must be changed from the development default")
        for name in ("encryption_key", "jwt_secret_key", "telegram_bot_token"):
            if getattr(self, name) is None:
                problems.append(f"{name.upper()} is required")
        if self.bot_mode == BotMode.WEBHOOK:
            if not self.webhook_base_url or not self.webhook_base_url.startswith("https://"):
                problems.append("WEBHOOK_BASE_URL must be an https:// URL in webhook mode")
            if self.webhook_secret_token is None:
                problems.append("WEBHOOK_SECRET_TOKEN is required in webhook mode")
        if self.debug:
            problems.append("DEBUG must be false in production")
        if problems:
            raise ValueError("Invalid production configuration: " + "; ".join(problems))
        return self

    @property
    def sqlalchemy_database_url(self) -> str:
        """Async SQLAlchemy URL (postgresql+asyncpg://…)."""
        if self.database_url:
            clean_url, _ = normalize_asyncpg_url(self.database_url)
            return clean_url
        password = self.postgres_password.get_secret_value()
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def sqlalchemy_connect_args(self) -> dict[str, Any]:
        """Extra asyncpg connect_args (SSL, PgBouncer pooler compatibility)."""
        if self.database_url:
            _, connect_args = normalize_asyncpg_url(self.database_url)
            return connect_args
        return {}

    @property
    def broker_url(self) -> str:
        return _ensure_celery_rediss_ssl(self.celery_broker_url or self.redis_url)

    @property
    def result_backend(self) -> str:
        return _ensure_celery_rediss_ssl(self.celery_result_backend or self.redis_url)

    @property
    def telegram_webhook_secret(self) -> str | None:
        """Return a Telegram-safe webhook secret (``[A-Za-z0-9_-]{1,256}``).

        Hosts like Render ``generateValue: true`` may produce base64 containing ``+/=``,
        which Telegram's ``setWebhook`` rejects. In that case, derive a deterministic
        hex digest so registration and request verification always agree.
        """
        if self.webhook_secret_token is None:
            return None
        raw = self.webhook_secret_token.get_secret_value().strip()
        if not raw:
            return None
        if re.fullmatch(r"[A-Za-z0-9_-]{1,256}", raw):
            return raw
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    @property
    def is_production(self) -> bool:
        return self.environment == Environment.PRODUCTION


@lru_cache
def get_settings() -> Settings:
    """Cached settings instance. Tests can call `get_settings.cache_clear()`."""
    return Settings()
