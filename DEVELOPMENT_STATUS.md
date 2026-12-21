# Development Status

Last updated: 2026-12-20

## Summary

| Phase | Status |
|---|---|
| 1. Planning & architecture | ✅ Done |
| 2. Backend foundation | ✅ Done |
| 3. Telegram bot | ✅ Done |
| 4. AI provider integration | ✅ Done |
| 5. AI conversation | ✅ Done |
| 6. Advanced AI tools | ✅ Done |
| 7. User settings | ✅ Done |
| 8. Admin dashboard | ✅ Done |
| 9. Monitoring & security | ✅ Done |
| 10. Testing | ✅ Done (303 tests across all phases) |
| 11. Deployment | ✅ Done |

## Phase 1: Planning & architecture (done)

- [x] Requirements analysed. Free-access rule recorded: no payment, subscription or credit code anywhere.
- [x] Architecture: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- [x] Database ERD: [docs/ERD.md](docs/ERD.md)
- [x] Roadmap: [docs/ROADMAP.md](docs/ROADMAP.md)
- [x] Folder structure created
- [x] README.md, `.env.example`, `.gitignore`

## Phase 2: Backend foundation (done)

- [x] Python 3.13 virtual environment, pinned `requirements.txt` / `requirements-dev.txt`
- [x] Settings from environment (`app/core/config.py`); production start is refused when secrets are missing
- [x] Fernet encryption for provider API keys, Argon2id password hashing (`app/core/security.py`)
- [x] Logging with secret redaction (`app/core/logging.py`)
- [x] Async SQLAlchemy engine/session, Redis client
- [x] All 15 tables as ORM models (13 from the spec plus `document_chunks` and `announcement_deliveries`)
- [x] Alembic (async) with initial migration `328c9f1ddfab`
- [x] FastAPI app with `GET /api/system/health` (checks PostgreSQL and Redis, returns 503 when degraded)
- [x] Celery app configured (Redis broker)
- [x] CLI: `generate-key`, `generate-secret`, `check`
- [x] Docker Compose: PostgreSQL 17, Redis 7, API; backend Dockerfile (non-root user, health check)
- [x] `scripts/setup-dev.ps1` one-step Windows setup

### Verification (2026-12-19)

| Check | Result |
|---|---|
| `pytest`: 34 tests (24 unit, 10 integration on real PostgreSQL/Redis) | ✅ 34 passed |
| `ruff check .` and `ruff format --check .` | ✅ clean |
| `alembic upgrade head` → `downgrade base` → `upgrade head` | ✅ |
| `alembic check` (models match migrations) | ✅ no drift |
| Live `uvicorn`, `GET /api/system/health` | ✅ 200, database and Redis ok |
| `docker compose up api` (image build, migrations at start, health) | ✅ 200 |
| Celery broker connection | ✅ |
| `scripts/setup-dev.ps1` (both the existing-`.env` and the new-`.env` paths) | ✅ |

Bugs found by the tests and fixed:
- `CORS_ORIGINS` as a comma-separated string crashed settings loading (pydantic-settings JSON-decodes list fields). Fixed with `NoDecode`.
- Log redaction missed bot tokens inside Telegram API URLs (`/bot123:AA…`). Fixed the regex.

## Phase 3: Telegram bot (done)

- [x] aiogram 3 bot and dispatcher factory (`app/bot/factory.py`), HTML parse mode, Redis FSM storage
- [x] Polling runner `python -m app.bot`; refuses to run when `BOT_MODE=webhook`; clear errors for an invalid token or an unreachable Telegram
- [x] Automatic registration on every interaction (race-safe PostgreSQL upsert); `user_settings` created for new users; name fields and `last_active_at` refreshed; the user's chosen language is never overwritten
- [x] Interface language detected from Telegram (`km` gives Khmer, anything else English); full Khmer and English texts (`app/bot/i18n.py`)
- [x] Banned and deactivated users are stopped with a message in their language
- [x] Private chats only; group messages are ignored and nobody in a group is registered
- [x] `/start`, `/menu`, `/help`, `/language`; inline main menu with all 11 items; Settings → Language
- [x] Features from later phases answer "not available yet" honestly (`app/bot/handlers/features.py`)
- [x] Global error handler: logs the error, sends a generic message, rolls back the transaction
- [x] Command menu registered in English (default) and Khmer
- [x] Optional `TELEGRAM_PROXY` (HTTP/SOCKS5) for networks that block Telegram
- [x] `bot` service in Docker Compose

### Verification (2026-12-19)

| Check | Result |
|---|---|
| `pytest`: 108 tests (70 unit, 38 integration) | ✅ 108 passed |
| Bot tests push real `Update` objects through the real dispatcher, middlewares, handlers and PostgreSQL; only Telegram's HTTP layer is faked | ✅ |
| Mutation check: disabling the ban check or the language validation makes tests fail | ✅ |
| `ruff check` / `ruff format --check` | ✅ clean |
| Docker image rebuild with new dependencies | ✅ |
| Live run against Telegram | ✅ (later, when the network allowed it) Bot @superthink_ai_bot started, commands registered, and a real `/start` registered a user in PostgreSQL |

## Phase 4: AI provider integration (done)

- [x] Provider interface `AIProvider` with capability flags; typed errors (auth, rate limit, quota, timeout, unavailable, model not found, bad request, content blocked)
- [x] `GeminiProvider` (REST v1beta): text, streaming (SSE), model discovery with pagination; skips "thought" parts and counts thinking tokens as output
- [x] `OpenAIProvider` and `OpenRouterProvider` (Chat Completions): text, streaming, model discovery; OpenRouter prices imported as cost per 1M tokens
- [x] API keys sent in headers, never in URLs; keys decrypted only inside the backend (`ProviderRegistry`, which caches adapters and rebuilds them when a key changes)
- [x] **AI Router** (`app/services/ai/router.py`): resolves the requested model, then the user's default, then the global default, each followed by its fallback chain; timeout; retry on transient errors; immediate fallback on rate limit, quota, missing model or bad request; disables a provider whose key is rejected; never falls back on a safety block; every attempt written to `usage_logs` with tokens, estimated cost, latency, status
- [x] Model types are not hardcoded: discovery suggests a type from the provider's live list, and adding a model fails unless the provider really offers that identifier
- [x] Management service + CLI: `providers import-env | list | test`, `models discover | add | list | update | remove`, `ai ask`
- [x] Bot: 🧠 AI Models menu lists only usable text models; the choice is saved as the user's default; forged or disabled model ids are refused

### Configured on this machine

| Id | Model | Identifier | Category | Notes |
|---|---|---|---|---|
| 1 | Gemini Flash | `gemini-flash-latest` | general | default; falls back to 2 |
| 2 | Gemini Flash-Lite | `gemini-flash-lite-latest` | fast | |
| 3 | Gemini Pro | `gemini-pro-latest` | reasoning | falls back to 1; **your key has no quota for it** (free tier). Consider `python -m app.cli models update 3 --disable` |

No prices are set, so cost estimates are 0 until real prices are entered (`models update <id> --input-cost … --output-cost …`).

### Verification (2026-12-19)

| Check | Result |
|---|---|
| `pytest`: 184 tests (122 unit, 62 integration) | ✅ 184 passed |
| Adapter tests against a fake HTTP transport (request format, parsing, streaming, error mapping) for all three providers | ✅ |
| Router tests: resolution order, skipping unusable models, fallback cycles, retry, fallback, provider disabling, safety stop, timeout, usage logging | ✅ |
| Mutation check: removing the model-id validation in the bot makes a test fail | ✅ |
| `ruff`, `alembic check` (no schema change this phase) | ✅ |
| **Live Gemini**: key validated, 75 models discovered, 3 models added after validation, unknown identifier refused | ✅ |
| **Live router**: English answer (Flash), Khmer answer (Flash-Lite), and a real failure chain (Pro quota exceeded, then Flash 503, retry, timeout, then Flash-Lite answered), all six attempts logged | ✅ |
| Live OpenAI / OpenRouter calls | ❌ Not tested: no keys. Covered only by adapter tests against recorded formats (OpenRouter's public model list format was checked live) |
| Live bot with the new 🧠 AI Models menu | ❌ Not verified: Telegram became unreachable from this network again when restarting the bot |

Bug found and fixed: when a provider's key was rejected, the "error" status was only saved if the caller committed. It is now flushed immediately.

## Phase 5: AI conversation (done)

- [x] Markdown-to-Telegram-HTML formatter and Markdown-safe long-message splitter (`app/bot/formatting.py`): escapes raw HTML, converts headings/bold/italic/strikethrough/links/inline & fenced code blocks, closes and reopens code fences across splits, guarantees every chunk is `<= 4096` characters
- [x] `ConversationRepository` (`app/repositories/conversations.py`): full conversation & message CRUD and pagination, strictly scoped by `user_id` on every query
- [x] `ChatService` (`app/services/chat.py`): input validation (`max_chat_input_chars`), context window (`user_settings.context_messages`), response style (`user_settings.response_style`), `save_history` preference, auto-titling from first message, persists user + assistant pair only after AI succeeds, never pins a temporary fallback model as the conversation's permanent model
- [x] Bot chat flow (`app/bot/handlers/chat.py`, `app/bot/states.py`): `💬 AI Chat` screen, `/new` command and `➕ New Chat` button, direct plain-text chatting, continuous typing indicator (`send_typing_loop`), HTML-to-plain fallback on Telegram entity errors, subtle fallback model notice, polite localized errors for unavailable/blocked/too-long input
- [x] Mid-chat model switching (`app/bot/handlers/models.py`): selecting a model updates both `user_settings.default_model_id` and the active conversation's `model_id`
- [x] `🗂 Conversation History` (`app/bot/handlers/history.py`): paginated list (5 per page), conversation detail preview, continue conversation (restores context), delete with confirmation, cross-user isolation
- [x] Full English & Khmer translations (`app/bot/i18n.py`) and `/new` added to bot command menu

### Verification (2026-12-20)

| Check | Result |
|---|---|
| `pytest`: 230 tests (unit + PostgreSQL/Redis integration) | ✅ 230 passed |
| Formatting & splitting unit tests (HTML escaping, code-fence preservation, HTML expansion re-splitting) | ✅ |
| Repository & `ChatService` integration tests (user isolation, context window, `save_history=False`, failure atomicity) | ✅ |
| End-to-end bot handler tests (chat, typing indicator, `/new`, mid-chat model switch, long reply splitting, HTML fallback, history pagination/view/continue/delete/isolation) | ✅ |
| `ruff check .`, `ruff format --check .`, `alembic check` | ✅ clean |

Bug found by the tests and fixed: when a brand-new conversation hit a temporary fallback model on its first turn, `ChatService` was pinning that fallback model as `conversation.model_id` for future turns. Fixed so temporary fallbacks do not permanently override the conversation's model.

## Phase 6: Advanced AI tools (done)

- [x] Extended provider adapters (`GeminiProvider`, `OpenAIProvider`) and `AIRouter` with `generate_image()`, `transcribe_audio()`, and `text_to_speech()`, sharing the same timeout, retry, fallback, and `usage_logs` pipeline
- [x] Media repositories (`app/repositories/media.py`): `ImageRepository` and `DocumentRepository`, strictly scoped by `user_id`
- [x] **Image generation** (`app/services/images/service.py`, `app/bot/handlers/images.py`): checks for usable `image` models before offering the flow, validates prompt length, records `image_generations` (`processing` → `completed` / `failed`), sends photo with `UPLOAD_PHOTO` action, saves `telegram_file_id`
- [x] **Document assistant** (`app/services/documents/extractor.py`, `app/services/documents/service.py`, `app/bot/handlers/documents.py`):
  - Extension allow-list (`.pdf`, `.docx`, `.txt`, `.csv`, `.xlsx`), size limit, and magic-byte / OOXML content validation (rejects spoofed extensions and binary files)
  - Extracts text from PDF (`pypdf`), DOCX (`python-docx`, paragraphs + tables), XLSX (`openpyxl`, all sheets), CSV, and TXT
  - Saves temp uploads under a random UUID in a per-user directory and always deletes them in `finally` (clearing `file_path`)
  - Splits into overlapping chunks (`document_chunks`), ranks relevant excerpts with TF-IDF + substring boost (Khmer-friendly), supports Q&A, summary, document list, and deletion
- [x] **Translation & Coding assistant** (`app/services/tools.py`, `app/bot/handlers/tools.py`):
  - Translation with 8 target options (including automatic Khmer ↔ English) logged as `RequestType.TRANSLATION`
  - Coding assistant with Write / Explain / Debug / Review modes logged as `RequestType.CODING`
- [x] **Voice assistant** (`app/services/voice/service.py`, `app/bot/handlers/voice.py`): voice/audio → transcription → AI answer → optional TTS toggle (only shown when a TTS model is enabled; gracefully returns text if TTS fails)
- [x] Full English & Khmer translations (`app/bot/i18n.py`) and state-aware router ordering (`app/bot/handlers/__init__.py`)

### Verification (2026-12-20)

| Check | Result |
|---|---|
| `pytest`: 268 tests (unit + PostgreSQL/Redis integration) | ✅ 268 passed |
| Document fixture tests: real generated PDF, DOCX, XLSX, CSV, TXT extraction + spoofed magic-byte / binary / size rejection | ✅ |
| Adapter tests: Gemini image & transcription, OpenAI image, transcription & TTS | ✅ |
| Service & bot handler tests: image generation, document upload/Q&A/summarize/delete/isolation/temp-cleanup, translation, coding, voice + optional TTS | ✅ |
| `ruff check .` & `ruff format --check .` (100 files) | ✅ clean |

## Phase 7: User settings (done)

- [x] Extended `UserRepository` (`app/repositories/users.py`) with `get_settings`, `set_response_style`, `set_save_history`, `set_context_messages`, `get_profile_stats`, and `delete_user_data` (strictly scoped by `user_id`)
- [x] **`👤 My Profile`** (`app/bot/handlers/settings.py`): shows name, `@username`, Telegram ID, language, default model, response style, history preference, and personal counts (conversations, messages, documents, images)
- [x] **`⚙️ Settings`** (`app/bot/handlers/settings.py`):
  - Language picker (English / Khmer)
  - Default model shortcut (`🧠 AI Models`)
  - Response style picker (Balanced / Concise / Detailed) with forged-value rejection
  - Save conversation history toggle (ON / OFF)
  - Context window picker (5 / 10 / 20 / 40 messages) with forged-value rejection
  - **Delete My Data**: shows exact counts, requires explicit confirmation, deletes only the caller's conversations, messages, documents, chunks, and images, and clears FSM state
- [x] All 11 main menu buttons are now implemented (`PENDING_FEATURES` is empty)
- [x] Full English & Khmer translations (`app/bot/i18n.py`)

### Verification (2026-12-20)

| Check | Result |
|---|---|
| `pytest`: 289 tests (unit + PostgreSQL/Redis integration) | ✅ 289 passed |
| Profile stats, response style, save history toggle, context window, forged-callback rejection, and isolated Delete My Data tests | ✅ |
| `ruff check .` & `ruff format --check .` (100 files) | ✅ clean |

## Phase 8: Admin dashboard (done)

- [x] **JWT auth & RBAC** (`app/core/security.py`, `app/api/deps.py`, `app/api/auth.py`, `app/cli.py`):
  - HS256 JWT issuance/verification (`PyJWT`), Argon2id password verification + auto-rehash, `POST /api/auth/login`, `GET /api/auth/me`
  - `python -m app.cli create-admin` command for bootstrapping the first `super_admin`
  - Role enforcement across `super_admin`, `admin`, and `support` on every route
  - Automatic `audit_logs` recording on every admin write action (never logging secrets)
- [x] **Admin REST API & Pydantic schemas** (`app/schemas/admin.py`, `app/api/admin_*.py`):
  - Overview KPIs & usage analytics (totals, daily series, breakdown by request type and model)
  - Telegram users (search, status filter, ban/unban/deactivate)
  - AI providers (masked `api_key_hint` only — plaintext keys never returned; create, update, test health, remote model discovery)
  - AI models (list, add with remote validation, update, toggle enabled/default, delete)
  - Conversations (paginated list, view messages, delete), generated images, uploaded documents (list, delete)
  - Announcements (list, create draft/scheduled, cancel, delete), audit logs, administrators (`super_admin` only, self-disable blocked), system settings (`PUT /api/admin/settings/{key}`)
- [x] **React + TypeScript + Tailwind CSS v4 frontend** (`frontend/`):
  - Login screen, responsive sidebar + mobile drawer (`AdminLayout`), reusable UI primitives (`StatusBadge`, `Card`, `DataState`, `Modal`, `PaginationBar`)
  - All 12 dashboard views: Overview, Users, AI Providers, AI Models, Conversations, Images, Documents, Analytics, Announcements, Audit Logs, Administrators (`super_admin`), and Settings

### Verification (2026-12-20)

| Check | Result |
|---|---|
| `pytest`: 292 tests (unit + PostgreSQL/Redis integration, including auth, RBAC, secret safety, CRUD, and audit trail in `tests/test_admin_api.py`) | ✅ 292 passed |
| `npm run build` (`tsc -b && vite build`) | ✅ clean (2.27s) |
| `ruff check .` & `ruff format --check .` (109 files) | ✅ clean |

## Phase 9: Monitoring & security (done)

- [x] **Rate limiting, concurrency & abuse cooldown** (`app/services/limits.py`, `app/core/config.py`):
  - Redis sliding-window per-user RPM (`user_rpm`) and global AI RPM (`global_rpm`), overridable live via `system_settings`
  - Abuse detection: repeated rate-limit hits trigger a temporary per-user cooldown (`abuse_violation_threshold`, `abuse_cooldown_seconds`)
  - Concurrency control: per-process `asyncio.Semaphore` + Redis in-flight counter (`max_concurrent_ai`)
  - Fails open gracefully if Redis is momentarily unreachable
- [x] **Bot rate-limit middleware** (`app/bot/middlewares/rate_limit.py`, `app/bot/factory.py`, `app/bot/i18n.py`):
  - Enforces per-user sliding-window limit & cooldown right after `UserMiddleware`, replying with polite English/Khmer notices
- [x] **Provider daily quotas in AI Router** (`app/services/ai/router.py`):
  - Checks `provider_daily_limit_<provider_id>` (or global `provider_daily_request_limit`) against today's `usage_logs`, records `QUOTA_EXCEEDED`, and seamlessly falls back to the next candidate model
- [x] **System logs & usage logs endpoints** (`app/core/logging.py`, `app/api/admin_ops.py`):
  - In-memory redacted `RingBufferHandler` (500 recent entries, passed through `RedactSecretsFilter`) exposed at `GET /api/admin/system-logs` (`admin` / `super_admin` only)
  - Paginated, filterable `GET /api/admin/usage-logs` for inspecting token usage, latency, errors, and cost

### Verification (2026-12-20)

| Check | Result |
|---|---|
| `pytest`: 300 tests (unit + PostgreSQL/Redis integration, including user/global RPM, abuse cooldown, concurrency guard, provider daily quota fallback, bot flood middleware, system-logs RBAC & secret redaction in `tests/test_phase9_security.py`) | ✅ 300 passed |
| `ruff check .` & `ruff format --check .` (112 files) | ✅ clean |

## Phase 11: Deployment (done)

- [x] **Production Telegram webhook endpoint** (`app/api/webhook.py`, `app/main.py`):
  - `POST /telegram/webhook` active only when `BOT_MODE=webhook` (returns 404 in polling mode)
  - Constant-time `X-Telegram-Bot-Api-Secret-Token` validation (`hmac.compare_digest`, returns 403 on mismatch)
  - Automatic `set_webhook` + `set_bot_commands` on startup and clean session/storage shutdown in FastAPI lifespan
- [x] **Celery maintenance tasks & beat schedule** (`app/tasks/maintenance.py`, `app/tasks/celery_app.py`):
  - Hourly stale temp-upload cleanup (`cleanup_temp_uploads`) and 30-minute provider health checks (`check_providers_health`)
- [x] **Production Docker & Nginx stack** (`docker-compose.prod.yml`, `docker/frontend.Dockerfile`, `docker/nginx/default.conf.template`, `docker/nginx/http-only.conf.template`):
  - Full services: `postgres`, `redis`, `api` (webhook mode), `worker`, `beat`, `frontend` (multi-stage Vite build -> Nginx), `nginx` (TLS 1.2/1.3, HSTS, security headers, `/api/` & `/telegram/webhook` proxy), and `certbot` (`ssl` profile)
- [x] **Backups & VPS guide** (`scripts/backup-db.sh`, `scripts/restore-db.sh`, `docs/DEPLOYMENT.md`):
  - Gzipped `pg_dump` backups with 14-day retention pruning, safe single-transaction restore script, and full VPS + Let's Encrypt + cron deployment guide

### Verification (2026-12-20)

| Check | Result |
|---|---|
| `pytest`: 303 tests (unit + PostgreSQL/Redis integration, including webhook mode/secret validation and temp-upload cleanup in `tests/test_webhook.py`) | ✅ 303 passed |
| `docker compose -f docker-compose.prod.yml config --quiet` | ✅ valid |
| `npm run build` (`frontend/`) | ✅ clean |
| `ruff check .` & `ruff format --check .` (115 files) | ✅ clean |
- Bot/worker/beat/frontend/Nginx containers, webhook mode, SSL, backups (Phase 11)

## Known environment notes

- `api.telegram.org` is reachable from this network only some of the time (it was blocked, then worked, then was blocked again). Use a VPN or `TELEGRAM_PROXY` when it's blocked.
- Google's `gemini-flash-latest` was slow during testing (50 s, then a 503 and a timeout). The router's fallback handled it.
- On this machine port 6379 is used by another project's Redis container, so the local `.env` sets `REDIS_PORT=6380`.

## What's needed from the project owner for upcoming phases

- ✅ `TELEGRAM_BOT_TOKEN` is set and validated
- ✅ `GEMINI_API_KEY` is set and working. `OPENAI_API_KEY` / `OPENROUTER_API_KEY` are optional (another provider would give real cross-provider fallback)
