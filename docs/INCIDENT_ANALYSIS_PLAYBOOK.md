# Incident analysis playbook

Русский комментарий: этот playbook описывает локальную диагностику логов и validation output без OpenAI.

```text
rules: 16
examples: 8
openai_required: false
```

## Правила

| Code | Component | Severity | Summary | Docs |
|---|---|---|---|---|
| `docker_command_missing` | `docker` | `critical` | Docker недоступен, поэтому server/staging validation невозможна. | docs/STAGING_DEPLOYMENT.md, docs/SERVER_VALIDATION.md |
| `compose_config_failed` | `docker-compose` | `error` | Docker Compose config не проходит статическую проверку. | docs/SERVER_VALIDATION.md |
| `docker_build_failed` | `docker-build` | `error` | Docker image не собирается из-за зависимости, системного пакета или Playwright/Chromium. | docs/TESTING_AND_QUALITY_GATES.md |
| `python_dependency_missing` | `python-runtime` | `error` | Python-зависимость отсутствует в текущем окружении. | docs/TESTING_AND_QUALITY_GATES.md |
| `postgres_connection_failed` | `postgres` | `error` | Приложение или Alembic не подключились к PostgreSQL. | docs/SERVER_VALIDATION.md, docs/BACKUP_RESTORE.md |
| `alembic_migration_failed` | `alembic` | `error` | Миграции Alembic не прошли. | docs/TESTING_AND_QUALITY_GATES.md |
| `health_db_failed` | `healthcheck` | `error` | DB healthcheck не проходит после запуска приложения. | docs/STAGING_DEPLOYMENT.md |
| `pdf_browser_missing` | `pdf-renderer` | `warning` | PDF renderer не нашёл браузер или ушёл в fallback. | docs/AI_OPERATING_RUNBOOK.md |
| `storage_permission_denied` | `storage` | `error` | Приложение не может записать отчёт или файл в storage. | docs/SECURITY_NOTES.md |
| `webhook_invalid_signature` | `payment-webhook` | `warning` | Webhook отклонён из-за неверной подписи или секрета. | docs/SECURITY_NOTES.md, docs/AI_COST_MINIMIZATION.md |
| `payment_amount_currency_mismatch` | `payment-processing` | `error` | Платёжное событие не совпало с заказом по сумме, валюте, order_id или bot_id. | docs/SECURITY_NOTES.md |
| `duplicate_webhook_or_payment` | `payment-processing` | `info` | Повторный webhook/платёж обработан идемпотентно. | docs/ANSWER_SCENARIO_MATRIX.md |
| `openai_live_blocked` | `ai-provider` | `info` | Live OpenAI отключён штатно; система должна использовать локальный каталог, шаблоны и кэш. | docs/AI_DECISION_ENGINE.md, docs/AI_COST_MINIMIZATION.md |
| `telegram_live_blocked` | `telegram-runtime` | `info` | Live Telegram calls отключены, доставка симулируется безопасно. | docs/STAGE5_TELEGRAM_RUNTIME_CHECKLIST.md |
| `production_secret_invalid` | `configuration` | `critical` | Production-конфигурация содержит placeholder, короткий секрет или неверный Fernet key. | docs/PRODUCTION_READINESS_CHECKLIST.md, docs/SECURITY_NOTES.md |
| `pytest_or_coverage_failed` | `tests` | `error` | Тесты или coverage gate не прошли. | docs/TESTING_AND_QUALITY_GATES.md, docs/TEST_COVERAGE_MATRIX.md |

## Проверочные примеры

### `docker_missing`

- status: `critical`
- severity: `critical`
- ai_used: `False`
- openai_required: `False`
- summary: Найдено сигналов: 1; максимальная серьёзность: critical; компоненты: docker.
- signals: `docker_command_missing`

### `dependency_missing`

- status: `needs_attention`
- severity: `error`
- ai_used: `False`
- openai_required: `False`
- summary: Найдено сигналов: 1; максимальная серьёзность: error; компоненты: python-runtime.
- signals: `python_dependency_missing`

### `db_health`

- status: `needs_attention`
- severity: `error`
- ai_used: `False`
- openai_required: `False`
- summary: Найдено сигналов: 1; максимальная серьёзность: error; компоненты: healthcheck.
- signals: `health_db_failed`

### `webhook_signature`

- status: `needs_attention`
- severity: `warning`
- ai_used: `False`
- openai_required: `False`
- summary: Найдено сигналов: 1; максимальная серьёзность: warning; компоненты: payment-webhook.
- signals: `webhook_invalid_signature`

### `payment_mismatch`

- status: `needs_attention`
- severity: `error`
- ai_used: `False`
- openai_required: `False`
- summary: Найдено сигналов: 1; максимальная серьёзность: error; компоненты: payment-processing.
- signals: `payment_amount_currency_mismatch`

### `pdf_fallback`

- status: `needs_attention`
- severity: `warning`
- ai_used: `False`
- openai_required: `False`
- summary: Найдено сигналов: 1; максимальная серьёзность: warning; компоненты: pdf-renderer.
- signals: `pdf_browser_missing`

### `live_ai_disabled`

- status: `needs_attention`
- severity: `info`
- ai_used: `False`
- openai_required: `False`
- summary: Найдено сигналов: 1; максимальная серьёзность: info; компоненты: ai-provider.
- signals: `openai_live_blocked`

### `production_secret`

- status: `critical`
- severity: `critical`
- ai_used: `False`
- openai_required: `False`
- summary: Найдено сигналов: 1; максимальная серьёзность: critical; компоненты: configuration.
- signals: `production_secret_invalid`
