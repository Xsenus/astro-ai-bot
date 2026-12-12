#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

BACKUP_FILE="${1:-}"
POSTGRES_SERVICE="${POSTGRES_SERVICE:-postgres}"
POSTGRES_USER="${POSTGRES_USER:-astro}"
POSTGRES_DB="${POSTGRES_DB:-astro_ai_bot}"

if [[ -z "$BACKUP_FILE" ]]; then
  echo "Usage: ./scripts/restore_postgres.sh backups/astro_ai_bot_YYYYmmddTHHMMSSZ.sql" >&2
  exit 2
fi

[[ -f "$BACKUP_FILE" ]] || { echo "[restore] backup file not found: $BACKUP_FILE" >&2; exit 1; }

command -v docker >/dev/null 2>&1 || { echo "[restore] docker command not found" >&2; exit 1; }
docker compose version >/dev/null 2>&1 || { echo "[restore] docker compose plugin not available" >&2; exit 1; }

if [[ "${RESTORE_CONFIRM:-}" != "yes" ]]; then
  cat <<WARN >&2
[restore] This will restore SQL into database '$POSTGRES_DB' on service '$POSTGRES_SERVICE'.
[restore] Existing rows may be overwritten or duplicated depending on the dump contents.
[restore] Re-run with RESTORE_CONFIRM=yes to continue.
WARN
  exit 2
fi

echo "[restore] restoring $BACKUP_FILE into $POSTGRES_DB"
docker compose exec -T "$POSTGRES_SERVICE" psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" < "$BACKUP_FILE"
echo "[restore] completed"
