# Server validation runbook — ASTRO AI Bot Stage 7

This runbook validates the project on a real VPS/staging/CI server with Docker Engine and the Docker Compose v2 plugin. Passing local tests is not enough to mark the project as staging-ready. The staging-ready status is allowed only after `./scripts/staging_check.sh` or `./scripts/validate_docker.sh` passes on the target server and manual smoke checks are reviewed.

## Обновление «АстроПочерка» на действующем VPS

Для установки с системными службами используйте [инструкцию переключения версий](ROLLING_RELEASE.md). Она сохраняет текущую БД, принимает веб-запросы во время запуска и передаёт polling одной версии за раз.

## 1. Prepare the server

```bash
unzip astro_ai_bot_stage7_staging_validation.zip
cd astro_ai_bot
cp .env.staging.example .env
```

Edit `.env` before running validation. For staging validation, keep live integrations disabled:

```env
APP_ENV=staging
DEBUG=false
BOT_POLLING_ENABLED=false
BOT_WEBHOOK_ENABLED=false
ALLOW_LIVE_TELEGRAM_CALLS=false
ALLOW_LIVE_PAYMENT_CALLS=false
ALLOW_LIVE_AI_CALLS=false
AI_PROVIDER=mock
DEFAULT_PAYMENT_PROVIDER=mock
STAGING_SMOKE_ENABLED=true
```

`STAGING_SMOKE_ENABLED=true` exposes development smoke endpoints for validation. Disable it after validation on any public staging system unless you intentionally keep a protected smoke environment.

## 2. Check Docker

```bash
docker --version
docker compose version
```

Both commands must succeed. The project uses the Compose v2 plugin syntax: `docker compose ...`.

## 3. Full one-command validation

```bash
./scripts/staging_check.sh
```

`./scripts/validate_docker.sh` is a compatibility wrapper around the same staging validation flow.

Expected final line:

```text
[staging-check] validation completed successfully.
```

## 4. Manual validation by steps

Use these commands when you need to isolate a failure:

```bash
docker compose config
docker compose build
docker compose up -d postgres redis
docker compose run --rm app alembic upgrade head
docker compose run --rm app python -m app.seed
docker compose run --rm app python -m compileall app migrations tests
docker compose run --rm app pytest -q
docker compose up -d app
```

## 5. Healthchecks

```bash
curl -f http://localhost:8000/health
curl -f http://localhost:8000/api/health
curl -f http://localhost:8000/health/db
```

All three commands must return HTTP 200. `/health/db` confirms that the app can query the configured database.

## 6. Admin smoke checks

Open:

```text
http://localhost:8000/admin
```

Authenticate with `ADMIN_USERNAME` and `ADMIN_PASSWORD` from `.env`, then verify:

```text
/admin/
/admin/bots
/admin/users
/admin/orders
/admin/payments
/admin/reports
/admin/products
/admin/payment-settings
/admin/prompts
/admin/report-settings
/admin/ai
/admin/logs
```

Or run:

```bash
./scripts/smoke_api.sh
```

## 7. Mock payment E2E

```bash
./scripts/smoke_mock_payment.sh
```

Successful result means:

- mock payment page opened;
- test payment POST succeeded;
- payment status is `succeeded`;
- order status is `completed`;
- report status is `ready`;
- `report_count` is `1` after repeated payment;
- PDF file exists on disk.

## 8. Telegram simulated runtime smoke

```bash
./scripts/smoke_telegram_flow.sh
```

This must use simulated delivery only. It should not call the live Telegram API when `ALLOW_LIVE_TELEGRAM_CALLS=false`.

## 9. AI report smoke

```bash
./scripts/smoke_ai_report.sh
```

This validates mock AI generation, quality check, `ai_generations` logging, and fallback PDF creation without live OpenAI calls.

## 10. Logs

```bash
docker compose logs app
docker compose logs postgres
docker compose logs redis
```

Critical failure indicators:

- Python `Traceback` during normal requests;
- `CRITICAL` or unhandled exception in app logs;
- PostgreSQL `PANIC` or `FATAL` during runtime;
- Redis fatal errors;
- repeated payment webhook signature failures;
- AI generation quality failures for normal smoke data;
- Telegram delivery errors when simulated delivery is expected;
- PDF generation failures without fallback output.

## 11. Cleanup

```bash
docker compose down
```

To remove database volumes as well:

```bash
docker compose down -v
```

## 12. Success criteria

The server validation is successful only when all of the following pass on the server:

- Docker version and Compose version are available;
- `docker compose config` passes;
- image builds;
- PostgreSQL and Redis become healthy;
- migrations pass;
- seed is idempotent;
- compileall passes;
- pytest passes;
- app starts;
- healthchecks pass;
- admin smoke passes;
- mock payment E2E passes;
- Telegram simulated smoke passes;
- AI report smoke passes;
- logs contain no critical errors.

## Stage 7.6 staging env note

`.env.staging.example` содержит валидные dummy-секреты, чтобы `cp .env.staging.example .env && ./scripts/staging_check.sh` мог пройти техническую Docker-проверку. Перед публичным staging/production запуском все секреты нужно заменить.
