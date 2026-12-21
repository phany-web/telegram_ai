# Implementation Roadmap

Each phase ends with passing tests and an update to `DEVELOPMENT_STATUS.md`.

| Phase | Scope | Main deliverables | Verified by |
|---|---|---|---|
| 1 | Planning & architecture | Architecture, ERD, folder structure, README, `.env.example` | docs review |
| 2 | Backend foundation | Config, DB engine, Redis, all models, initial migration, health API, Docker Compose (Postgres/Redis/API) | unit + integration tests, migration round trip |
| 3 | Telegram bot | aiogram setup, polling runner, `/start` registration, `/help`, inline main menu, Khmer/English i18n, language selection, banned-user middleware, Redis FSM storage | handler tests with mocked Bot |
| 4 | AI providers | Provider interface and capabilities, Gemini, OpenAI and OpenRouter adapters, model discovery and validation, AI Router with timeout, retry, fallback and usage logging, provider seeding from env | adapter tests with mocked HTTP; manual check with real keys |
| 5 | AI conversation | Chat flow, context window, conversation CRUD, history with pagination, model picker, Markdown-safe long-message splitting, typing indicator | service + handler tests |
| 6 | Advanced tools | Image generation, document assistant (PDF/DOCX/TXT/CSV/XLSX extraction, chunking, retrieval), translation, coding assistant, voice (transcribe → AI → optional TTS) | tests with fixture files and mocked providers |
| 7 | User settings | Profile, language, default model, response style, history preference, delete my data | handler tests |
| 8 | Admin dashboard | JWT auth and RBAC API; React + Tailwind dashboard: overview, users, providers, models, conversations, images, documents, usage analytics, announcements, audit logs, administrators, settings | API tests, frontend build, browser check |
| 9 | Monitoring & security | Rate limits (user, global, concurrency), provider quotas, abuse cooldown, cost tracking, audit logging, system logs endpoint | rate-limit and permission tests |
| 10 | Testing | Coverage pass over all features, isolation and security tests | full `pytest` run |
| 11 | Deployment | Production compose (bot, worker, beat, frontend, Nginx), webhook mode, SSL (Let's Encrypt), backups, VPS guide | deploy dry run |
