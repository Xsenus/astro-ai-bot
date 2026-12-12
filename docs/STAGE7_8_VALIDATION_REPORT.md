# Stage 7.8 validation report

Stage 7.8 продолжает hardening без live Telegram, live payments и live OpenAI. Цель этапа — расширить offline/online анализ, увеличить локальную базу ответов, добавить тесты для нового composite layer и актуализировать документацию.

## Реализовано

- Добавлен `app/services/analysis/composite.py`.
- Экспортированы `CompositeAnalysisRequest`, `CompositeAnalysisResult`, `CompositeAnalysisService`.
- Добавлены тесты `tests/test_stage7_8_composite_analysis.py`.
- Локальный каталог расширен до `6554` prepared messages, `6506` intents и `12802` regex patterns.
- Добавлены ответы по planet-in-sign, planet-in-house, aspect/product, Docker/Alembic/healthcheck/webhook/OpenAI/PDF/storage/backup troubleshooting.
- Добавлена документация `docs/COMPOSITE_ANALYSIS_ENGINE.md`.

## Offline/online режим

Composite layer работает полностью offline. AI-ветка разрешается только при одновременном выполнении:

```text
allow_external_ai=true
ALLOW_LIVE_AI_CALLS=true
AI_PROVIDER=openai
```

Локальные правила всегда первичны. AI не принимает решения по деньгам, privacy, quality check, staging-ready или production-ready.

## Docker статус

Docker в текущей среде недоступен, поэтому `docker-validation-passed`, `staging-ready` и `production-ready` не выставляются. Реальная проверка остаётся:

```bash
./scripts/staging_check.sh
```


## Проверки Stage 7.8

В текущей sandbox-среде выполнено:

```text
python -m pytest -q: 257 passed
./scripts/validate_local.sh: passed
./scripts/coverage_report.sh: configured for TOTAL >=90%; latest source-mode audit displayed 90%
comment audit: passed for 195 Python files
response catalog: 6554 messages / 6506 intents / 12802 patterns
code reference: docs/CODE_REFERENCE.md in sync
SQLite migration/seed idempotency: passed
```

Исправлен локальный migration-check cleanup: перед SQLite-проверкой удаляются не только основной `.db`, но и `-journal`, `-wal`, `-shm`, чтобы повторный запуск после аварийного завершения не давал ложную ошибку readonly database.

Добавлены admin regression tests для session-login/logout, bot runtime actions, protected report downloads, payment settings, prompt lifecycle, report/order resend и 404 веток.

- Добавлены runtime branch coverage tests для Telegram middlewares, dry-run delivery, config helpers и message analyzer fallback paths.

## Stage 7.8 continuation update

В этом проходе дополнительно реализовано:

- `MessageAnalysisService` теперь после строгого `LocalIntentRouter` использует `LocalKnowledgeBaseService` token-search. Это закрывает больше свободных формулировок локально и не вызывает OpenAI.
- `LocalIntentRouter` и `LocalKnowledgeBaseService` получили кэш компилированных regex/index структур, чтобы большая база ответов не замедляла runtime и тесты.
- Добавлен `scripts/build_code_reference.py` и сгенерирован `docs/CODE_REFERENCE.md`: документация по модулям/классам/функциям строится из русских docstring-комментариев.
- `validate_local.sh` теперь проверяет синхронность `docs/CODE_REFERENCE.md`.
- Добавлены regression-тесты для knowledge-search ветки, code-reference CLI, Telegram dry-run session, BotContextMiddleware, BotManager веток, message analyzer AI-error/plain-text fallback и Pydantic schemas.

Фактические проверки после продолжения Stage 7.8:

```text
python -m pytest -q: 257 passed
./scripts/validate_local.sh: passed
python -m coverage report --fail-under=90: TOTAL 90% / 90.04% exact
comment audit: passed for 195 Python files
response catalog: 6554 messages / 6506 intents / 12802 patterns
code reference: docs/CODE_REFERENCE.md in sync
SQLite migration/seed idempotency: passed
```

Честное ограничение: это всё ещё не 100% line/branch coverage. Оставшиеся ветки в основном относятся к admin HTML branches, production-only validation, PDF/Playwright edge cases, live/runtime integration paths и редким ошибкам внешних провайдеров. Они не включались в этом sandbox, потому что live Telegram, live payments, live OpenAI и Docker недоступны/отключены.
