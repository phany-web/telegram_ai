# System Architecture

## 1. Overview

```mermaid
flowchart LR
    TG[Telegram users] -->|updates| TGAPI[Telegram Bot API]
    TGAPI -->|webhook (prod) / long polling (dev)| BOT[Bot worker<br/>aiogram 3]
    ADMIN[Administrators] -->|HTTPS| NGINX[Nginx<br/>TLS, static files]
    NGINX --> FE[Admin dashboard<br/>React + Vite build]
    NGINX -->|/api| API[FastAPI API]
    NGINX -->|/telegram/webhook| API

    BOT --> SVC[Service layer<br/>chat, documents, images, voice]
    API --> SVC
    SVC --> ROUTER[AI Router<br/>model selection, fallback,<br/>rate limits, usage & cost]
    ROUTER --> GEM[GeminiProvider]
    ROUTER --> OAI[OpenAIProvider]
    ROUTER --> ORT[OpenRouterProvider]

    SVC --> REPO[Repositories<br/>SQLAlchemy 2 async]
    REPO --> PG[(PostgreSQL)]
    SVC --> RD[(Redis<br/>cache, rate limits,<br/>bot FSM state)]
    API -->|enqueue| CEL[Celery worker + beat<br/>broadcasts, doc processing,<br/>cleanup, health checks]
    CEL --> RD
    CEL --> REPO
    CEL --> TGAPI
```

## 2. Processes

| Process | Command | Purpose |
|---|---|---|
| `api` | `uvicorn app.main:app` | Admin REST API, health check, Telegram webhook endpoint (prod) |
| `bot` | `python -m app.bot` *(Phase 3)* | Long polling in development; in production updates arrive through the API webhook |
| `worker` | `celery -A app.tasks.celery_app worker` | Background jobs: announcements, large documents, cleanup |
| `beat` | `celery -A app.tasks.celery_app beat` | Scheduled jobs: scheduled announcements, provider health checks, temp-file cleanup |
| `postgres`, `redis` | Docker images | Storage |

All Python processes share one codebase and one Docker image.

## 3. Backend layers

```
handlers (bot)  /  api routes (FastAPI)     <- input/output only: parse, validate, reply
        │
    services                                 <- business rules (chat, documents, images, voice, usage)
        │                 │
  repositories        services/ai (AI Router + provider adapters)
        │
   models (SQLAlchemy) -> PostgreSQL
```

* **Handlers and routes stay thin.** They never call an AI SDK or write SQL directly.
* **Repositories always take `user_id`** for user-owned data, so a query can't accidentally read another user's conversations.
* **Schemas** (Pydantic) define everything the API accepts and returns. Provider API keys never appear in a response schema.

## 4. AI provider architecture

```
AIProvider (abstract)
  capabilities: set[Capability]      # TEXT, STREAMING, IMAGE, TRANSCRIPTION, TTS, VISION
  generate_text() / stream_text() / generate_image() / transcribe_audio() / text_to_speech()
  validate_configuration() / list_models()
    ├── GeminiProvider
    ├── OpenAIProvider
    └── OpenRouterProvider
```

* A method a provider doesn't support raises `CapabilityNotSupported`. Features check capabilities before they offer an option, so image generation only appears when an enabled model of type `image` exists.
* Models live in the `ai_models` table. Admins add a model identifier, and the backend checks it against the provider's live model list (`list_models()`). Model names are never hardcoded.
* **AI Router** flow for each request:
  1. Check the user's status and rate limit, the global limit, and the concurrency semaphore.
  2. Resolve the model: the conversation's model, else the user's default, else the global default for that model type.
  3. Call the provider with a timeout.
  4. On a retryable failure (timeout, 5xx, rate limit or quota error), record it and try `fallback_model_id`.
  5. If nothing is available, show a polite "temporarily unavailable" message. Never return a fake answer, and never ask the user to pay.
  6. Write a `usage_logs` row with tokens, estimated cost, latency and status.

## 5. Free access and cost protection

There are no payment, subscription, credit or premium modules. Cost protection is technical only, and admins configure it through `system_settings`:

| Control | Where enforced |
|---|---|
| Requests per minute per user | Redis sliding window in bot middleware |
| Global requests per minute | Redis counter in AI Router |
| Max concurrent AI calls | Per-process semaphore plus Redis counter |
| Max input length, document size, processing time | Handlers and services |
| Provider daily quota threshold | AI Router (sums `usage_logs`), switches to fallback |
| Abuse detection | Repeated limit hits lead to temporary cooldown; admins can ban |

## 6. Security

* Secrets come only from environment variables. In production, startup fails if a secret is missing or still at its development default.
* Provider API keys are encrypted with Fernet (`ENCRYPTION_KEY`). The dashboard only sees a hint such as `••••abcd`.
* Admin passwords are hashed with Argon2id. Admin API access uses short-lived JWTs, with role checks (`super_admin`, `admin`, `support`) on every route.
* The production Telegram webhook checks the `X-Telegram-Bot-Api-Secret-Token` header.
* Uploads have an extension and size allow-list and are checked by content (magic bytes), not by name. Each file is stored under a random name in a per-user folder, never executed, and deleted after processing. File contents are never logged.
* Logs are filtered to redact bot tokens and API keys. API errors return generic messages.
* Every admin change writes a row to `audit_logs`.

## 7. Telegram modes

| | Development | Production |
|---|---|---|
| Mode | `BOT_MODE=polling` | `BOT_MODE=webhook` |
| Needs public HTTPS | No | Yes (`WEBHOOK_BASE_URL`) |
| Secret token | optional | required |

## 8. Data model

See [ERD.md](ERD.md).
