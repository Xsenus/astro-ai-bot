# Stage 7.10 — сценарная оркестрация, аудит каталога и расширение базы ответов

Stage 7.10 продолжает развитие ASTRO AI без включения live Telegram, live payments и live OpenAI.

## Что добавлено

- `AnswerOrchestrator` — единый план ответа с `ui_actions`, `audit_tags`, `ai_used` и safe metadata.
- `ScenarioPlanner` — пошаговый сценарий обработки обращения для Telegram/admin/support.
- `ResponseCatalogAuditService` — программный аудит полноты локальной базы ответов.
- `scripts/analysis_smoke_matrix.py` — smoke matrix для проверки offline-first анализа.
- `scripts/response_catalog_audit.py` — JSON/CLI аудит обязательных тем локального каталога.
- Расширение `docs/response_catalog.json` до `9644 / 9589 / 17374`.

## Почему это снижает обращения к OpenAI

Система сначала классифицирует сообщение локально, затем строит сценарий. Для типовых вопросов про платежи, отчёты, privacy, OpenAI-cost, Docker/staging и астрологические термины внешний AI не нужен. Даже неизвестный текст получает локальный fallback и может быть передан оператору.

## Quality gates

Локальная проверка теперь включает:

```text
compileall
response catalog sync
catalog quality audit >= 9500/9500
static Docker check
Russian docstring audit
CODE_REFERENCE sync
SQLite migration/seed idempotency
analysis smoke matrix
chunked pytest
AI report smoke
```

## Честный статус

Docker в sandbox недоступен, поэтому `docker-validation-passed`, `staging-ready` и `production-ready` не присваиваются до реального `./scripts/staging_check.sh` на VPS/CI.

## Фактически выполненные проверки в sandbox

```text
python -m compileall -q app migrations tests scripts: passed
python scripts/export_response_catalog.py --check: passed
python scripts/catalog_quality_audit.py --min-messages 9500 --min-intents 9500: passed
python scripts/response_catalog_audit.py: passed
python scripts/static_docker_check.py: passed
python scripts/comment_audit.py: passed for 207 Python files
python scripts/build_code_reference.py --check: passed
bash -n scripts/*.sh: passed
python scripts/analysis_smoke_matrix.py --json --check: 7/7 ok, ai_used=false
./scripts/smoke_ai_report.sh: passed, live_ai_calls=false
./scripts/preflight.sh --local: passed
pytest collection: 280 tests collected
pytest execution: all 36 test files passed in isolated/chunked runs
```

`./scripts/validate_local.sh` дошёл до chunked pytest и был остановлен ограничением tool timeout текущей среды; его отдельные шаги были выполнены вручную и прошли. Это не Docker validation.

## Docker status

`./scripts/staging_check.sh` остановился на реальной причине:

```text
[preflight] FAIL docker command not found. Install Docker before running Docker validation.
```

Поэтому `docker-validation-passed=no`, `staging-ready=no`, `production-ready=no`.
