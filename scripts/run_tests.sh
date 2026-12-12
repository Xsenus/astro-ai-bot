#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

./scripts/preflight.sh --docker

if [[ ! -f .env ]]; then
  cp .env.example .env
  echo "Created .env from .env.example for tests."
fi

docker compose run --rm -e APP_ENV=test -e DEBUG=true -e BOT_TEST_MODE=true -e BOT_POLLING_ENABLED=false -e PDF_RENDER_ENGINE=fallback -e PDF_RENDERER=fallback -e PDF_ENGINE=fallback -e PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 -e PYTEST_PLUGINS=pytest_asyncio.plugin -e PYTHONFAULTHANDLER=1 -e DATABASE_URL=sqlite+aiosqlite:///./test.db app python scripts/run_tests_chunked.py
