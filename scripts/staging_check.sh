#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

BASE_URL="${BASE_URL:-http://localhost:8000}"
BASE_URL="${BASE_URL%/}"
CONTAINER_BASE_URL="${CONTAINER_BASE_URL:-http://localhost:8000}"
CONTAINER_BASE_URL="${CONTAINER_BASE_URL%/}"
LOG_DIR="${LOG_DIR:-.validation_logs}"
mkdir -p "$LOG_DIR"

step() { echo "[staging-check] ==> $*"; }
fail() { echo "[staging-check] FAIL $*" >&2; exit 1; }

on_error() {
  local exit_code=$?
  echo "[staging-check] failed with exit code $exit_code" >&2
  if command -v docker >/dev/null 2>&1 && docker compose version >/dev/null 2>&1; then
    echo "[staging-check] recent app logs:" >&2
    docker compose logs --tail=120 app >&2 || true
  fi
  exit "$exit_code"
}
trap on_error ERR

if [[ ! -f .env ]]; then
  if [[ -f .env.staging.example ]]; then
    cp .env.staging.example .env
    echo "[staging-check] created .env from .env.staging.example"
  elif [[ -f .env.example ]]; then
    cp .env.example .env
    echo "[staging-check] created .env from .env.example"
  else
    fail ".env is missing and no env template exists"
  fi
fi

step "preflight docker"
./scripts/preflight.sh --docker

step "docker compose config"
docker compose config

step "docker compose build"
docker compose build

step "start postgres and redis"
docker compose up -d postgres redis

step "run migrations"
docker compose run --rm app alembic upgrade head

step "seed demo data"
docker compose run --rm app python -m app.seed

step "compile sources"
docker compose run --rm app python -m compileall app migrations tests

step "response catalog sync"
docker compose run --rm app python scripts/export_response_catalog.py --check

step "catalog quality audit"
docker compose run --rm app python scripts/catalog_quality_audit.py --min-messages 14000 --min-intents 14000

step "answer golden matrix"
docker compose run --rm app python scripts/answer_matrix_check.py --check

step "offline analysis evaluation suite"
docker compose run --rm app python scripts/analysis_eval_suite.py --check

step "answer scenario matrix docs"
docker compose run --rm app python scripts/build_answer_matrix.py --check

step "pytest"
docker compose run --rm \
  -e APP_ENV=test \
  -e DEBUG=true \
  -e BOT_TEST_MODE=true \
  -e BOT_POLLING_ENABLED=false \
  -e BOT_WEBHOOK_ENABLED=false \
  -e ALLOW_LIVE_TELEGRAM_CALLS=false \
  -e ALLOW_LIVE_PAYMENT_CALLS=false \
  -e ALLOW_LIVE_AI_CALLS=false \
  -e PDF_RENDER_ENGINE=fallback \
  -e PDF_RENDERER=fallback \
  -e PDF_ENGINE=fallback \
  -e PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 \
  -e PYTEST_PLUGINS=pytest_asyncio.plugin \
  -e PYTHONFAULTHANDLER=1 \
  -e DATABASE_URL=sqlite+aiosqlite:///./test.db \
  app python -m pytest -q

step "start app"
docker compose up -d app

step "wait for healthcheck"
for attempt in $(seq 1 60); do
  if curl -fsS "$BASE_URL/health" >/dev/null; then
    break
  fi
  sleep 2
  if [[ "$attempt" -eq 60 ]]; then
    docker compose logs app >&2 || true
    fail "API did not become healthy at $BASE_URL/health"
  fi
done

step "healthchecks"
curl -f "$BASE_URL/health"
curl -f "$BASE_URL/api/health"
curl -f "$BASE_URL/health/db"

step "admin/API smoke"
docker compose exec -T app env BASE_URL="$CONTAINER_BASE_URL" ./scripts/smoke_api.sh

step "mock payment E2E"
docker compose exec -T app env BASE_URL="$CONTAINER_BASE_URL" ./scripts/smoke_mock_payment.sh

step "Telegram simulated smoke"
docker compose exec -T app env BASE_URL="$CONTAINER_BASE_URL" ./scripts/smoke_telegram_flow.sh

step "AI report smoke"
docker compose exec -T app ./scripts/smoke_ai_report.sh

step "capture logs"
docker compose logs --no-color app > "$LOG_DIR/app.log" || true
docker compose logs --no-color postgres > "$LOG_DIR/postgres.log" || true
docker compose logs --no-color redis > "$LOG_DIR/redis.log" || true

grep -E "Traceback|CRITICAL|Unhandled exception" "$LOG_DIR/app.log" && fail "critical app log entries found" || true
grep -E "PANIC|FATAL" "$LOG_DIR/postgres.log" && fail "critical postgres log entries found" || true
grep -E "CRITICAL|FATAL" "$LOG_DIR/redis.log" && fail "critical redis log entries found" || true

cat <<SUMMARY
[staging-check] summary
  docker compose config: passed
  docker compose build: passed
  migrations: passed
  seed: passed
  compileall: passed
  pytest: passed
  app startup: passed
  healthchecks: passed
  admin smoke: passed
  mock payment E2E: passed
  Telegram simulated smoke: passed
  AI report smoke: passed
  logs check: passed

[staging-check] validation completed successfully.
SUMMARY
