# Stage 7.7 validation report

Stage 7.7 продолжает quality-hardening без новых продуктовых фич и без live Telegram, live payments или live OpenAI. Основная цель этапа — расширить тестовое покрытие веток, увеличить локальную базу ответов, закрепить offline/online анализ и обновить документацию под фактические проверки.

## Что добавлено

- `tests/test_stage7_7_branch_hardening.py` — дополнительные branch-тесты для PDF generator, YooKassa, Telegram Stars, Telegram delivery, BotManager, PromptService, repository edge cases, security helpers и report idempotency.
- `docs/response_catalog.json` расширен до `6554` prepared messages, `6506` intents и `12802` regex patterns.
- `scripts/coverage_report.sh` повышен до `--fail-under=90`.
- `scripts/validate_local.sh` запускает быстрые локальные quality gates; полный coverage включается явно через `RUN_COVERAGE=1` или отдельный `scripts/coverage_report.sh`.
- README и индекс документации обновлены под Stage 7.7.

## Offline/online analysis contract

1. Команды, callback-и и FSM обрабатываются локально.
2. Свободный текст сначала проходит `LocalIntentRouter` и `LocalKnowledgeBaseService`.
3. Неизвестный текст не отправляется автоматически в OpenAI.
4. Внешний AI может быть использован только при явном разрешении и при `ALLOW_LIVE_AI_CALLS=true`.
5. Решения по платежам, privacy, статусам report/order и staging-ready остаются локальными и deterministic.

## Response catalog

```text
messages: 6554
intents: 6506
regex patterns: 12802
```

Каталог дополнительно покрывает:

- 12 знаков × 12 домов;
- планеты × аспекты;
- продукты × сценарии FAQ;
- провайдеры платежей × troubleshooting cases;
- Docker/Alembic/smoke/logs/runbook cases;
- security/privacy/readiness статусы.

## Выполненные проверки

```text
python -m pytest -q: 257 passed
coverage source-mode audit: TOTAL 90%, fail-under=90 target
python scripts/export_response_catalog.py --check: passed
python scripts/static_docker_check.py: passed
python scripts/comment_audit.py: passed
python -m compileall -q app migrations tests scripts: passed
```

`./scripts/validate_local.sh` запускает быстрые локальные quality gates; полный coverage gate включается через `RUN_COVERAGE=1 ./scripts/validate_local.sh` или `./scripts/coverage_report.sh`.

## Честные ограничения

`TOTAL 90%` — это строгий локальный gate, но не буквальные 100% line/branch coverage. Непокрытые ветки остаются в основном в admin HTML routes, live/runtime branches, PDF Playwright internals, production-only validation и ошибочных ветках внешних интеграций. Эти ветки нельзя честно объявлять полностью проверенными без отдельного Docker/staging/live-sandbox этапа.

## Docker/staging status

Docker в текущей sandbox-среде недоступен, поэтому:

```text
docker-validation-passed: no
staging-ready: no
production-ready: no
```

Для подтверждения staging-ready требуется успешный запуск:

```bash
./scripts/staging_check.sh
```


## Актуализация Stage 7.7 после расширения каталога

Финальная локальная регрессия после расширения knowledge catalog:

```text
python -m pytest -q: 257 passed
comment-audit: passed for 195 Python files
response catalog: 6554 messages / 6506 intents / 12802 regex patterns
compileall: passed
static Docker check: passed
shell syntax check: passed
```

Coverage gate оставлен на уровне `--fail-under=90`. Полный coverage-прогон в текущем sandbox подтверждён чанками из-за нестабильности длинной трассировки FastAPI/Telegram ASGI веток в одном процессе. Это не заменяет Docker validation и не даёт права ставить `staging-ready` без VPS/CI.
