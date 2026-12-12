# Stage 7.11 — indexed local knowledge, answer matrix and validation hardening

Stage 7.11 продолжает развитие ASTRO AI без включения live Telegram, live payments и live OpenAI.

## Что добавлено

- Ускорен `LocalIntentRouter`: вместо полного линейного прохода по всем regex используется token-index кандидатов с ленивой regex-компиляцией.
- Добавлен `clear_analysis_runtime_caches()` для освобождения больших in-memory индексов перед тяжёлыми CLI/subprocess quality gates.
- Исправлен import cycle между answer orchestrator и answer matrix: сценарная матрица вынесена в `app/services/analysis/scenario_matrix.py` и используется оркестратором напрямую.
- Расширена локальная база ответов до `14754` prepared messages, `14703` intents и `25379` regex patterns.
- Добавлены явные локальные ответы для вопросов «где мой PDF?» и «как снизить расходы OpenAI/кэш?».
- Добавлены сценарная матрица ответов и offline evaluation suite:
  - `scripts/build_answer_matrix.py`
  - `scripts/answer_matrix_check.py`
  - `scripts/analysis_eval_suite.py`
  - `docs/ANSWER_SCENARIO_MATRIX.md`
  - `docs/analysis_eval_cases.json`
  - `docs/ANALYSIS_EVALUATION_SUITE.md`
- Оптимизирован `catalog_quality_audit.py`: audit обязательных тем больше не строит полный runtime token-index и потребляет меньше памяти.

## Локальная база ответов

Актуальный размер:

```text
prepared messages: 14754
intents:           14703
regex patterns:    25379
```

Каталог остаётся offline-first: неизвестный пользовательский текст не отправляется автоматически в OpenAI.

## Answer scenario matrix

Матрица покрывает продукты, каналы, intent families, order/payment/report statuses и AI policies.

```text
scenario_count: 190512
AI required by matrix: false
```

Матрица нужна не для генерации текста, а для выбора безопасных UI-actions, audit-tags и human-support escalation.

## Проверки, выполненные в текущей среде

Успешно выполнено:

```bash
python -m compileall -q app migrations tests scripts
python scripts/export_response_catalog.py --check
python scripts/catalog_quality_audit.py --min-messages 14000 --min-intents 14000
python scripts/static_docker_check.py
python scripts/comment_audit.py
python scripts/build_code_reference.py --check
python scripts/analysis_smoke_matrix.py --check
python scripts/answer_matrix_check.py --check
python scripts/analysis_eval_suite.py --check
python scripts/build_answer_matrix.py --check
python scripts/validate_migrations_sqlite.py
timeout 180 ./scripts/smoke_ai_report.sh
```

Также точечно выполнены новые pytest-файлы Stage 7.11:

```text
tests/test_stage7_11_answer_matrix_and_eval.py: 7 passed
tests/test_stage7_11_answer_quality.py: 7 passed
tests/test_stage7_11_cli_quality_gates.py: 1 passed
tests/test_stage7_11_router_performance.py: 4 passed
```

Общий collect-only результат:

```text
299 tests collected
```

Честное ограничение текущей sandbox-среды: полный единый pytest/chunked-run периодически прерывался системным SIGTERM из-за ограничений среды и больших subprocess quality-gates. Для этого добавлены cache reset и разделение тяжёлых проверок; на Docker/VPS нужно подтвердить полный run через `./scripts/staging_check.sh`.

## Docker / staging validation

Docker в текущей среде недоступен, поэтому статусы остаются:

```text
docker-validation-passed: no
staging-ready: no
production-ready: no
```

На сервере с Docker:

```bash
cp .env.staging.example .env
./scripts/staging_check.sh
```
