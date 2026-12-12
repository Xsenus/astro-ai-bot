#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

BACKUP_DIR="${BACKUP_DIR:-backups}"
POSTGRES_SERVICE="${POSTGRES_SERVICE:-postgres}"
POSTGRES_USER="${POSTGRES_USER:-astro}"
POSTGRES_DB="${POSTGRES_DB:-astro_ai_bot}"
TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
BACKUP_FILE="$BACKUP_DIR/astro_ai_bot_${TIMESTAMP}.sql"

mkdir -p "$BACKUP_DIR"

command -v docker >/dev/null 2>&1 || { echo "[backup] docker command not found" >&2; exit 1; }
docker compose version >/dev/null 2>&1 || { echo "[backup] docker compose plugin not available" >&2; exit 1; }

echo "[backup] creating PostgreSQL backup: $BACKUP_FILE"
docker compose exec -T "$POSTGRES_SERVICE" pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" > "$BACKUP_FILE"

test -s "$BACKUP_FILE" || { echo "[backup] backup file is empty: $BACKUP_FILE" >&2; exit 1; }
chmod 600 "$BACKUP_FILE"
echo "[backup] completed: $BACKUP_FILE"
