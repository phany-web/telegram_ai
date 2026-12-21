#!/usr/bin/env bash
# Daily PostgreSQL backup for production Docker Compose.
# Keeps the last 14 days of gzipped SQL dumps in ./backups/.
set -euo pipefail

COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.prod.yml}"
BACKUP_DIR="${BACKUP_DIR:-./backups}"
RETENTION_DAYS="${RETENTION_DAYS:-14}"

mkdir -p "$BACKUP_DIR"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUT_FILE="${BACKUP_DIR}/telegram_ai_${STAMP}.sql.gz"

echo "Creating backup: ${OUT_FILE}"
docker compose -f "$COMPOSE_FILE" exec -T postgres \
  sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner --no-acl' \
  | gzip -9 > "$OUT_FILE"

find "$BACKUP_DIR" -type f -name 'telegram_ai_*.sql.gz' -mtime +"$RETENTION_DAYS" -delete
echo "Backup complete ($(du -h "$OUT_FILE" | cut -f1))."
