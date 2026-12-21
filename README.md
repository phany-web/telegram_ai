# Telegram AI Assistant

A free, open AI assistant for Telegram. Users can chat with several AI models, generate images, ask questions about documents, translate (Khmer, English, Chinese, Japanese and more), get coding help and send voice messages. An admin web dashboard manages users, AI providers, models, usage and announcements.

**The bot is free for every user.** There are no payments, subscriptions, credits or premium tiers. Administrators can set technical limits (rate limits, quotas, file sizes) to keep the service available and control API costs.

> Status: Phases 1–4 (architecture, backend foundation, Telegram bot core, AI providers) are complete. See [DEVELOPMENT_STATUS.md](DEVELOPMENT_STATUS.md).

## Documentation

| Document | Contents |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Components, layers, AI provider design, security, cost protection |
| [docs/ERD.md](docs/ERD.md) | Database diagram and delete behaviour |
| [docs/ROADMAP.md](docs/ROADMAP.md) | Phase-by-phase implementation plan |
| [DEVELOPMENT_STATUS.md](DEVELOPMENT_STATUS.md) | What is done and what remains |

## Tech stack

Python 3.12+ · FastAPI · aiogram 3 · SQLAlchemy 2 (async) · Alembic · PostgreSQL 17 · Redis 7 · Celery · React + TypeScript + Vite + Tailwind (dashboard, Phase 8) · Docker · Nginx

## Project structure

```
telegram_ai/
├── backend/
│   ├── app/
│   │   ├── api/            REST API routes (FastAPI)
│   │   ├── bot/            Telegram bot: handlers, keyboards, middlewares, filters
│   │   ├── core/           settings, security (encryption, password hashing), logging
│   │   ├── database/       SQLAlchemy base, async session, Redis client
│   │   ├── models/         database tables (SQLAlchemy ORM)
│   │   ├── schemas/        request/response validation (Pydantic)
│   │   ├── repositories/   database queries
│   │   ├── services/       business logic (ai/, documents/, images/, voice/)
│   │   ├── tasks/          Celery background jobs
│   │   ├── utils/
│   │   ├── cli.py          management commands
│   │   └── main.py         FastAPI app
│   ├── migrations/         Alembic database migrations
│   ├── tests/              pytest
│   ├── alembic.ini
│   ├── pyproject.toml      pytest + ruff configuration
│   └── requirements*.txt
├── frontend/               admin dashboard (Phase 8)
├── docker/                 Dockerfiles, Nginx config
├── scripts/                helper scripts (setup-dev.ps1)
├── docs/
├── .env.example
└── docker-compose.yml
```

## Local development (Windows 11, PowerShell)

### Requirements

* Python 3.12 or newer (`py --version`)
* Docker Desktop, running
* Git

### Option A: one command

From the project root:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\setup-dev.ps1
```

This creates `backend\.venv`, installs dependencies, creates `.env` with random secrets if it doesn't exist yet, starts PostgreSQL and Redis, and applies the migrations.

### Option B: step by step

```powershell
# 1. Python environment
cd backend
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt

# 2. Configuration
Copy-Item ..\.env.example ..\.env
python -m app.cli generate-key      # paste into ENCRYPTION_KEY in .env
python -m app.cli generate-secret   # paste into JWT_SECRET_KEY in .env
# Also set POSTGRES_PASSWORD in .env to a long random value.

# 3. Database and Redis
cd ..
docker compose up -d --wait postgres redis
cd backend

# 4. Create the tables
alembic upgrade head

# 5. Check connections
python -m app.cli check
```

If `Activate.ps1` is blocked, run this once: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

### Run the API

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload
```

* Health check: http://127.0.0.1:8000/api/system/health
* Interactive API docs (development only): http://127.0.0.1:8000/api/docs

### Run the Telegram bot (development, long polling)

1. Create a bot with [@BotFather](https://t.me/BotFather) and put the token in `.env` as `TELEGRAM_BOT_TOKEN`.
2. Make sure PostgreSQL and Redis are running and migrations are applied (see above).
3. Start the bot:

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
python -m app.bot
```

Open your bot in Telegram and send `/start`. Stop the bot with `Ctrl+C`.

Available now: `/start` (registers you automatically), `/menu`, `/help`, `/language`, the main menu, Settings → Language (English / Khmer) and 🧠 AI Models. Main-menu features from later phases tell you they're not available yet.

**"Cannot reach api.telegram.org"**: some networks block Telegram's API. Use a VPN, or point the bot at a proxy in `.env`:

```
TELEGRAM_PROXY=socks5://127.0.0.1:1080
```

(`http://` proxies work too.) A VPS normally doesn't need this.

### Configure AI providers and models

Put at least one provider key in `.env` (`GEMINI_API_KEY`, `OPENAI_API_KEY` or `OPENROUTER_API_KEY`), then:

```powershell
cd backend
.\.venv\Scripts\Activate.ps1

# Store the keys from .env in the database (encrypted) and test them
python -m app.cli providers import-env
python -m app.cli providers list

# See which models your key can use (the type column is a suggestion)
python -m app.cli models discover gemini --type text

# Add models (each identifier is checked against the provider's live list)
python -m app.cli models add gemini gemini-flash-latest --name "Gemini Flash" --type text --category general --default
python -m app.cli models add gemini gemini-flash-lite-latest --name "Gemini Flash-Lite" --type text --category fast

# Fallback: if model 1 fails (busy, quota), model 2 answers
python -m app.cli models update 1 --fallback 2
python -m app.cli models list

# Optional: prices for cost estimates, in USD per 1M tokens.
# The numbers below are placeholders: copy the real ones from your provider's pricing page.
python -m app.cli models update 1 --input-cost 1.00 --output-cost 2.00

# Send a real request through the AI Router
python -m app.cli ai ask "Hello! Who are you?"
```

Categories: `general`, `reasoning`, `coding`, `fast`, `other`. Users choose among enabled text models in the bot under 🧠 AI Models. These commands will also be available in the admin dashboard (Phase 8).

### Run the tests

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
pytest                     # all tests; integration tests are skipped if PostgreSQL isn't running
pytest -m "not integration"   # unit tests only, nothing needs to be running
ruff check .; ruff format --check .
```

Integration tests use a separate `telegram_ai_test` database, which they drop and recreate. Your development data isn't touched.

### Port already in use?

If another program already uses port 5432 or 6379, change the host port in `.env`:

```
POSTGRES_PORT=5433
REDIS_PORT=6380
REDIS_URL=redis://localhost:6380/0
```

Then run `docker compose up -d postgres redis` again.

## Database migrations

```powershell
cd backend
alembic upgrade head                              # apply all migrations
alembic revision --autogenerate -m "describe change"   # after changing models
alembic downgrade -1                              # undo the last migration
alembic current                                   # show current version
alembic check                                     # fail if models and migrations differ
```

## Management commands

```powershell
python -m app.cli generate-key      # new ENCRYPTION_KEY
python -m app.cli generate-secret   # new random secret (JWT / webhook)
python -m app.cli check             # test PostgreSQL and Redis
python -m app.cli providers --help  # AI providers (import-env, list, test)
python -m app.cli models --help     # AI models (discover, add, list, update, remove)
python -m app.cli ai ask "..."      # real request through the AI Router
```

## Running in Docker

```powershell
docker compose up -d --build api bot
docker compose logs -f api bot
```

The `api` container applies migrations on startup, and `bot` waits for it. Production deployment (Nginx, SSL, webhook, backups) is documented in Phase 11.

## Security notes

* Never commit `.env`. It's in `.gitignore`.
* Keep `ENCRYPTION_KEY` safe and backed up. Without it, stored provider API keys can't be decrypted.
* With `ENVIRONMENT=production`, the app refuses to start if required secrets are missing or still at development defaults.
