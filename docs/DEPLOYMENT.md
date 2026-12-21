# Production VPS Deployment Guide

This guide deploys the full **Telegram AI Assistant** stack on a Linux VPS (Ubuntu 22.04/24.04 or Debian 12) with Docker Compose, Nginx, Let's Encrypt HTTPS, Telegram Webhook mode, and automated PostgreSQL backups.

## 1. Prerequisites

- A VPS with at least 2 vCPU, 2 GB RAM, and 20 GB disk.
- A domain name (e.g. `bot.example.com`) with an **A record** pointing to the VPS public IP.
- Ports `80` and `443` open in your firewall (`ufw allow 80,443/tcp`).
- Docker Engine and Docker Compose plugin installed (`docker compose version`).

## 2. Clone & Configure `.env`

```bash
git clone <your-repo-url> /opt/telegram-ai
cd /opt/telegram-ai
cp .env.example .env
chmod 600 .env
```

Edit `.env` and set production values:

```env
ENVIRONMENT=production
DEBUG=false
LOG_LEVEL=INFO
DOMAIN=bot.example.com
CORS_ORIGINS=https://bot.example.com

POSTGRES_USER=telegram_ai
POSTGRES_PASSWORD=<strong-random-password>
POSTGRES_DB=telegram_ai

ENCRYPTION_KEY=<output of: python -m app.cli generate-key>
JWT_SECRET_KEY=<output of: python -m app.cli generate-secret>

TELEGRAM_BOT_TOKEN=<token from @BotFather>
BOT_MODE=webhook
WEBHOOK_BASE_URL=https://bot.example.com
WEBHOOK_PATH=/telegram/webhook
WEBHOOK_SECRET_TOKEN=<output of: python -m app.cli generate-secret>

GEMINI_API_KEY=<your-key>
INITIAL_ADMIN_EMAIL=admin@example.com
INITIAL_ADMIN_PASSWORD=<strong-password-10+-chars>
```

> **Important:** Back up `ENCRYPTION_KEY` in a secure password manager. Losing it means encrypted AI provider keys in PostgreSQL can no longer be decrypted.

## 3. Obtain the Initial Let's Encrypt Certificate

Start the stack once with the HTTP-only Nginx template so Certbot can complete the ACME HTTP-01 challenge:

```bash
NGINX_TEMPLATE=http-only.conf.template docker compose -f docker-compose.prod.yml up -d --build
```

Issue the SSL certificate:

```bash
docker compose -f docker-compose.prod.yml --profile ssl run --rm certbot \
  certonly --webroot -w /var/www/certbot \
  -d bot.example.com \
  --email admin@example.com --agree-tos --no-eff-email
```

Switch Nginx to the full HTTPS reverse proxy (`default.conf.template`):

```bash
docker compose -f docker-compose.prod.yml up -d --force-recreate nginx
```

## 4. Bootstrap Admin Account & AI Models

Create the initial `super_admin` user (uses `INITIAL_ADMIN_EMAIL` / `INITIAL_ADMIN_PASSWORD` from `.env`):

```bash
docker compose -f docker-compose.prod.yml exec api python -m app.cli create-admin
```

Import provider keys from `.env` and add models (or configure them directly in the web dashboard at `https://bot.example.com`):

```bash
docker compose -f docker-compose.prod.yml exec api python -m app.cli providers import-env
```

## 5. Verify Health & Webhook

```bash
curl -fsS https://bot.example.com/api/system/health
```

Expected: `{"status":"ok","database":"ok","redis":"ok"}`.
On startup in `BOT_MODE=webhook`, the `api` service automatically calls Telegram's `setWebhook` with `WEBHOOK_BASE_URL + WEBHOOK_PATH` and `WEBHOOK_SECRET_TOKEN`.

## 6. Automated Backups & SSL Renewal (Cron)

Add two cron jobs (`crontab -e`):

```cron
# Daily PostgreSQL backup at 02:30 UTC (keeps last 14 days)
30 2 * * * cd /opt/telegram-ai && ./scripts/backup-db.sh >> /var/log/telegram-ai-backup.log 2>&1

# Twice-daily Let's Encrypt renewal check + Nginx reload
0 3,15 * * * cd /opt/telegram-ai && docker compose -f docker-compose.prod.yml --profile ssl run --rm certbot renew --quiet && docker compose -f docker-compose.prod.yml exec -T nginx nginx -s reload
```

To restore a backup:

```bash
./scripts/restore-db.sh ./backups/telegram_ai_<timestamp>.sql.gz
```

## 7. Updating in Production

```bash
cd /opt/telegram-ai
git pull
./scripts/backup-db.sh
docker compose -f docker-compose.prod.yml up -d --build
```

The `api` container automatically runs `alembic upgrade head` on startup before serving traffic.
