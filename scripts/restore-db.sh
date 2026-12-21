#!/usr/bin/env bash
# Restore a gzipped PostgreSQL backup created by scripts/backup-db.sh.
# Usage: ./scripts/restore-db.sh ./backups/telegram_ai_20261220T020000Z.sql.gz
set -euo pipefail

if [ $# -lt 1 ]; then
  echo "Usage: $0 <backup.sql.gz>" >&2
  exit 1
fi

BACKUP_FILE="$1"
COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.prod.yml}"

if [ ! -f "$BACKUP_FILE" ]; then
  echo "Backup file not found: $BACKUP_FILE" >&2
  exit 1
fi

echo "Restoring ${BACKUP_FILE} into PostgreSQL..."
gunzip -c "$BACKUP_FILE" \
  | docker compose -f "$COMPOSE_FILE" exec -T postgres \
      sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" --single-transaction'
echo "Restore complete."
