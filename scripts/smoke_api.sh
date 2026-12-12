#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

read_env_value() {
  local key="$1"
  local default="$2"
  if [[ -n "${!key:-}" ]]; then
    printf '%s' "${!key}"
  elif [[ -f .env ]] && grep -q "^${key}=" .env; then
    grep "^${key}=" .env | tail -1 | cut -d= -f2-
  else
    printf '%s' "$default"
  fi
}

BASE_URL="$(read_env_value BASE_URL http://localhost:8000)"
BASE_URL="${BASE_URL%/}"
ADMIN_USERNAME="$(read_env_value ADMIN_USERNAME admin)"
ADMIN_PASSWORD="$(read_env_value ADMIN_PASSWORD admin-change-me)"

export BASE_URL ADMIN_USERNAME ADMIN_PASSWORD

echo "[smoke-api] health endpoints"
curl -fsS "$BASE_URL/health" >/dev/null
curl -fsS "$BASE_URL/api/health" >/dev/null
curl -fsS "$BASE_URL/health/db" >/dev/null

echo "[smoke-api] admin session login and pages"
python - <<'PYCODE'
import os
import re
import sys

import httpx

base_url = os.environ["BASE_URL"].rstrip("/")
username = os.environ["ADMIN_USERNAME"]
password = os.environ["ADMIN_PASSWORD"]
paths = ["/admin/", "/admin/bots", "/admin/users", "/admin/orders", "/admin/payments", "/admin/reports", "/admin/products", "/admin/payment-settings", "/admin/prompts", "/admin/report-settings", "/admin/ai", "/admin/logs"]
with httpx.Client(base_url=base_url, follow_redirects=False, timeout=20.0) as client:
    login_page = client.get("/admin/login")
    login_page.raise_for_status()
    match = re.search(r'name="csrf_token" value="([^"]+)"', login_page.text)
    if not match:
        raise SystemExit("CSRF token not found on login page")
    response = client.post("/admin/login", data={"username": username, "password": password, "csrf_token": match.group(1)})
    if response.status_code not in {302, 303}:
        print(response.text, file=sys.stderr)
        raise SystemExit(f"login failed: {response.status_code}")
    bot_list = None
    for path in paths:
        response = client.get(path)
        if response.status_code != 200:
            print(response.text[:500], file=sys.stderr)
            raise SystemExit(f"admin page failed: {path} -> {response.status_code}")
        if path == "/admin/bots":
            bot_list = response.text
        print(f"  OK {path}")
    if bot_list:
        match = re.search(r'/admin/bots/(\d+)/telegram', bot_list) or re.search(r'/admin/bots/(\d+)', bot_list)
        if match:
            path = f"/admin/bots/{match.group(1)}/telegram"
            response = client.get(path)
            if response.status_code != 200:
                print(response.text[:500], file=sys.stderr)
                raise SystemExit(f"admin telegram page failed: {path} -> {response.status_code}")
            print(f"  OK {path}")
PYCODE

echo "[smoke-api] completed successfully"
