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

tmp_create="$(mktemp)"
tmp_pay="$(mktemp)"
tmp_status="$(mktemp)"
cleanup() { rm -f "$tmp_create" "$tmp_pay" "$tmp_status"; }
trap cleanup EXIT

echo "[smoke-payment] create demo order/payment"
curl -fsS -X POST "$BASE_URL/dev/create-demo-order" > "$tmp_create"
PAYMENT_ID="$(python - <<'PYCODE' "$tmp_create"
import json, sys
print(json.load(open(sys.argv[1]))["payment_id"])
PYCODE
)"
ORDER_ID="$(python - <<'PYCODE' "$tmp_create"
import json, sys
print(json.load(open(sys.argv[1]))["order_id"])
PYCODE
)"
echo "[smoke-payment] order=$ORDER_ID payment=$PAYMENT_ID"

echo "[smoke-payment] open mock payment page"
curl -fsS "$BASE_URL/mock-payments/$PAYMENT_ID" | grep -q "Оплатить тестово\|Оплачен\|Тестовая оплата"

echo "[smoke-payment] pay mock payment"
curl -fsS -X POST "$BASE_URL/mock-payments/$PAYMENT_ID/pay" > "$tmp_pay"
grep -q "Оплата успешна\|Отчёт\|Оплата получена" "$tmp_pay"

echo "[smoke-payment] repeat payment to check idempotency"
curl -fsS -X POST "$BASE_URL/mock-payments/$PAYMENT_ID/pay" >/dev/null

echo "[smoke-payment] verify order/payment/report/pdf"
curl -fsS "$BASE_URL/dev/mock-payment-status/$PAYMENT_ID" > "$tmp_status"
python - <<'PYCODE' "$tmp_status"
import json
import sys

payload = json.load(open(sys.argv[1]))
checks = {
    "payment succeeded": payload.get("payment_status") == "succeeded",
    "order completed": payload.get("order_status") == "completed",
    "report exists": bool(payload.get("report_id")),
    "report ready": payload.get("report_status") == "ready",
    "single report": payload.get("report_count") == 1,
    "pdf path filled": bool(payload.get("pdf_file_path")),
    "pdf file exists": payload.get("pdf_file_exists") is True,
}
failed = [name for name, ok in checks.items() if not ok]
if failed:
    print("Mock payment smoke failed: " + ", ".join(failed), file=sys.stderr)
    print(json.dumps(payload, ensure_ascii=False, indent=2), file=sys.stderr)
    raise SystemExit(1)
print(json.dumps(payload, ensure_ascii=False, indent=2))
PYCODE

echo "[smoke-payment] completed successfully"
