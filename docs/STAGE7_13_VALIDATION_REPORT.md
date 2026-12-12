# Stage 7.13 Validation Report

Stage 7.13 усиливает качество без добавления продуктовых фич и без live-интеграций. Основной фокус: единый AI decision layer, readiness self-check, расширенная локальная база ответов, новые тесты и документация.

## Что добавлено

- `app/services/ai/decision.py` — локальный fail-closed decision engine для OpenAI/report generation.
- `app/services/analysis/ai_mode_matrix.py` — матрица проверки режимов `без AI / hybrid / OpenAI allowed`.
- `scripts/build_ai_mode_matrix.py` — генерация `docs/AI_MODE_ANALYSIS_MATRIX.md` и `docs/ai_mode_matrix.json`.
- `scripts/expand_response_database_stage7_13.py` — идемпотентное расширение локального каталога ответов.
- `tests/test_stage7_13_ai_decision_matrix.py` — тесты AI decision layer, docs matrix и устойчивого chunked pytest retry.

## Текущий локальный каталог

```text
prepared messages: 22206
intent rules:      22155
regex patterns:    42983
```

## AI/offline контракт

```text
cache_hit              -> no OpenAI
ready report/resend    -> no OpenAI
status check/support   -> no OpenAI
PDF rerender           -> no OpenAI
failed_quality_check   -> no automatic retry
AI_PROVIDER != openai  -> no OpenAI
ALLOW_LIVE_AI_CALLS=false -> no OpenAI
hybrid non-allowlisted product -> no OpenAI
hybrid VIP allowlisted + live enabled -> one bounded external provider call may be allowed
```

## Quality gates

Stage 7.13 добавляет в `validate_local.sh`:

```text
catalog_quality_audit --min-messages 20000 --min-intents 20000
analysis_readiness_report.py --check
build_ai_mode_matrix.py --check
```

## Docker статус

Docker в текущей sandbox-среде недоступен, поэтому Stage 7.13 не присваивает `staging-ready`.

```text
docker-validation-passed: no
staging-ready: no
production-ready: no
```

На VPS/CI с Docker нужно выполнить:

```bash
cp .env.staging.example .env
./scripts/staging_check.sh
```

## Реально выполненные проверки в sandbox

Успешно выполнены quality gates:

```bash
python -m compileall -q app migrations tests scripts
python scripts/export_response_catalog.py --check
python scripts/catalog_quality_audit.py --min-messages 20000 --min-intents 20000
python scripts/static_docker_check.py
python scripts/comment_audit.py
python scripts/build_code_reference.py --check
python scripts/validate_migrations_sqlite.py
python scripts/analysis_smoke_matrix.py --check
python scripts/answer_matrix_check.py --check
python scripts/analysis_eval_suite.py --check
python scripts/analysis_readiness_report.py --check
python scripts/build_answer_matrix.py --check
python scripts/build_ai_mode_matrix.py --check
python scripts/answer_quality_audit.py --check
./scripts/smoke_ai_report.sh
```

Результаты:

```text
comment audit: passed for 231 Python files
response catalog: 22206 / 22155 / 42983
answer quality audit: passed, issues=0
analysis readiness: 8/8 offline cases, OpenAI required=false
answer matrix: 20/20
answer scenario matrix: 190512 scenarios
AI mode matrix: 8/8 cases
SQLite migration/seed idempotency: passed
smoke_ai_report: completed successfully
```

Pytest:

```text
pytest --collect-only: 324 tests collected
all 43 test files: passed in segmented sandbox runs
```

Ограничение: единый длинный `./scripts/validate_local.sh` в текущем инструментальном sandbox может обрываться по лимиту длительности процесса, поэтому полный набор был проверен сегментами по test files и отдельными quality gates. Скрипт `run_tests_chunked.py` усилен retry-механизмом и node-mode, чтобы на VPS/CI он проходил стабильнее.
