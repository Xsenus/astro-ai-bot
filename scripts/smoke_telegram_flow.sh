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
export BASE_URL

echo "[smoke-telegram] create demo order to ensure seed/demo bot exists"
CREATE_JSON="$(curl -fsS -X POST "$BASE_URL/dev/create-demo-order")"
export CREATE_JSON
BOT_ID="$(python - <<'PY'
import json, os
print(json.loads(os.environ['CREATE_JSON'])['bot_id'])
PY
)"
export BOT_ID

echo "[smoke-telegram] simulate /start update for bot_id=$BOT_ID"
python - <<'PY'
import json
import os
import time

import httpx

base = os.environ['BASE_URL'].rstrip('/')
bot_id = int(os.environ['BOT_ID'])
payload = {
    "update_id": int(time.time()),
    "message": {
        "message_id": 1,
        "date": int(time.time()),
        "chat": {"id": 910000001, "type": "private", "first_name": "Smoke"},
        "from": {"id": 910000001, "is_bot": False, "first_name": "Smoke", "last_name": "Telegram", "username": "smoke_telegram"},
        "text": "/start",
        "entities": [{"type": "bot_command", "offset": 0, "length": 6}],
    },
}
with httpx.Client(base_url=base, timeout=30.0) as client:
    response = client.post(f"/dev/telegram/update/{bot_id}", json=payload)
    if response.status_code != 200:
        raise SystemExit(f"telegram update failed: {response.status_code} {response.text[:500]}")
    data = response.json()
    if data.get("status") != "ok" or not data.get("simulated"):
        raise SystemExit(f"unexpected simulation response: {json.dumps(data, ensure_ascii=False)}")
    if data.get("user_count", 0) < 1:
        raise SystemExit(f"user was not created: {json.dumps(data, ensure_ascii=False)}")
    if data.get("simulated_call_count", 0) < 1:
        raise SystemExit(f"Telegram dry-run did not record delivery calls: {json.dumps(data, ensure_ascii=False)}")
    print(json.dumps(data, ensure_ascii=False))
PY

echo "[smoke-telegram] completed successfully"
