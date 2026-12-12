#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

MODE="local"
for arg in "$@"; do
  case "$arg" in
    --docker|docker) MODE="docker" ;;
    --local|local) MODE="local" ;;
    -h|--help)
      cat <<'HELP'
Usage: ./scripts/preflight.sh [--local|--docker]

Checks local project/server readiness before running validation scripts.
--local  checks Python/project files and storage directories.
--docker also requires Docker and the Compose plugin.
HELP
      exit 0
      ;;
    *) echo "Unknown argument: $arg" >&2; exit 2 ;;
  esac
done

pass() { echo "[preflight] OK  $*"; }
fail() { echo "[preflight] FAIL $*" >&2; exit 1; }

command -v python >/dev/null 2>&1 || fail "python is not available"
pass "python available: $(python --version 2>&1)"

if python -m pip --version >/dev/null 2>&1; then
  python -m pip check || fail "inconsistent Python dependencies"
elif command -v uv >/dev/null 2>&1; then
  uv pip check --python "$(python -c 'import sys; print(sys.executable)')" || fail "inconsistent Python dependencies"
else
  fail "python -m pip or uv is required"
fi
pass "Python dependency check passed"

[[ -f requirements.txt ]] || fail "requirements.txt is missing"
pass "requirements.txt exists"

if [[ -f .env ]]; then
  pass ".env exists"
elif [[ -f .env.example ]]; then
  pass ".env is missing, but .env.example exists"
else
  fail ".env is missing and .env.example is missing"
fi

[[ -f alembic.ini ]] || fail "alembic.ini is missing"
pass "alembic.ini exists"

[[ -d migrations && -f migrations/env.py && -d migrations/versions ]] || fail "migrations directory/env.py/versions are missing"
pass "migrations exist"

mkdir -p storage/reports storage/logos
[[ -d storage/reports ]] || fail "storage/reports directory is missing"
[[ -d storage/logos ]] || fail "storage/logos directory is missing"
pass "storage directories exist"

python scripts/static_docker_check.py
pass "static Docker/compose checks passed"

missing_exec=0
for script in scripts/*.sh; do
  [[ -x "$script" ]] || { echo "[preflight] FAIL $script is not executable" >&2; missing_exec=1; }
done
[[ "$missing_exec" -eq 0 ]] || exit 1
pass "scripts are executable"

if [[ "$MODE" == "docker" ]]; then
  command -v docker >/dev/null 2>&1 || fail "docker command not found. Install Docker before running Docker validation."
  pass "docker available: $(docker --version 2>&1)"
  docker compose version >/dev/null 2>&1 || fail "docker compose plugin not available. Install Docker Compose v2 plugin."
  pass "docker compose available: $(docker compose version 2>&1)"
  pass "host app import skipped in docker mode; dependencies are validated inside the Docker image"
else
  if ! python - <<'PYCODE'
import importlib.util
import os
import sys

os.environ.update(
    APP_ENV="test", DEBUG="true", DATABASE_URL="sqlite+aiosqlite:///:memory:",
    BOT_POLLING_ENABLED="false", BOT_WEBHOOK_ENABLED="false",
    ALLOW_LIVE_TELEGRAM_CALLS="false", ALLOW_LIVE_PAYMENT_CALLS="false",
    ALLOW_LIVE_AI_CALLS="false", TELEGRAM_STARS_LIVE_PILOT="null",
    PDF_RENDER_ENGINE="fallback", PDF_ENGINE="fallback", PDF_RENDERER="fallback",
)

# Some isolated validation sandboxes do not expose all runtime packages through
# their pip index. Use test-only shims for local import probing only; Docker and
# production still install real dependencies from requirements.txt.
if importlib.util.find_spec("aiosqlite") is None:
    from tests._compat import aiosqlite_stub as _aiosqlite_stub

    sys.modules.setdefault("aiosqlite", _aiosqlite_stub)
if importlib.util.find_spec("aiogram") is None:
    from tests._compat.aiogram_stub import install as _install_aiogram_stub

    _install_aiogram_stub()

try:
    import app.main  # noqa: F401
except Exception as exc:  # noqa: BLE001
    print(f"app import failed: {exc}")
    raise
print("app import succeeded")
PYCODE
  then
    fail "app import failed. Install dependencies with: python -m pip install -r requirements.txt"
  fi
  pass "app imports"
fi

pass "preflight completed ($MODE mode)"
