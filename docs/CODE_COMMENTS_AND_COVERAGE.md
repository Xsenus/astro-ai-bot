# Комментарии, тесты и покрытие кода

## Цель

Код должен быть понятен следующему разработчику без устного объяснения. Для этого в проекте приняты три уровня
документирования:

1. **Русский модульный docstring** в каждом Python-файле `app/`, `scripts/`, `tests/`.
2. **Локальные комментарии** рядом с нестандартной логикой: security boundary, fail-closed поведение, кэш,
   idempotency, fallback без внешних API.
3. **Runbook-документация** в `docs/`, чтобы оператор понимал, как запускать и проверять систему.

## Автоматическая проверка комментариев

Тест:

```text
tests/test_stage7_4_comment_coverage.py
```

проверяет, что каждый Python-файл в `app/`, `scripts/`, `tests/` содержит top-level docstring с русским текстом.
Это не заменяет осмысленные комментарии внутри функций, но гарантирует минимальное описание назначения файла.

## Тестовая стратегия

Тесты делятся по слоям:

```text
tests/test_stage2_flow.py                  базовый user/order/report flow
tests/test_stage3_admin.py                 admin CRUD/session/CSRF
tests/test_stage4_payments.py              sandbox providers/webhooks/idempotency
tests/test_stage5_telegram_runtime.py      multi-bot Telegram runtime simulation
tests/test_stage6_ai_reports.py            AI/report quality/PDF preview
tests/test_stage7_staging_validation.py    staging scripts/docs/env templates
tests/test_audit_cost_minimization.py      AI cache/security audit fixes
tests/test_stage7_4_analysis_catalog_docs.py offline/online analysis and catalog
tests/test_stage7_4_comment_coverage.py    Russian comments/docstrings contract
```

## Почему не заявляем production-ready по тестам

Локальный `pytest` подтверждает поведение Python-кода в sandbox/test-mode. Production-ready требует отдельного
набора проверок:

- реальный Docker build;
- PostgreSQL/Redis runtime;
- HTTPS reverse proxy;
- production secrets;
- backup/restore test;
- live Telegram validation;
- sandbox/live payment provider validation;
- optional live OpenAI validation;
- monitoring/rate limiting/security review.

Пока `./scripts/staging_check.sh` не прошёл на сервере с Docker, статус остаётся:

```text
staging-ready: no
production-ready: no
```

## Как запустить локальную регрессию

```bash
python -m compileall -q app migrations tests
python scripts/export_response_catalog.py --check
python scripts/static_docker_check.py
python -m pytest -q
./scripts/validate_local.sh
```

## Как получить coverage-отчёт

Если установлен `coverage`:

```bash
python -m coverage run -m pytest -q
python -m coverage report -m
python -m coverage html
# или готовый wrapper:
./scripts/coverage_report.sh
```

Coverage нужен как индикатор риска, но не как единственный критерий качества: security/idempotency сценарии важнее
слепой погони за процентом.


## Stage 7.5: расширенное правило комментариев

Теперь тесты проверяют не только module docstring, но и русские docstring для каждого класса, функции и async-функции в исходниках. Это даёт минимально обязательное объяснение «что делает блок» прямо рядом с кодом.

Команда проверки:

```bash
python -m pytest tests/test_stage7_4_comment_coverage.py -q
```

Если разработчик добавляет новый файл, класс или функцию без русского docstring, regression suite падает.


## CLI-аудит комментариев

Кроме pytest-контроля есть отдельная команда:

```bash
python scripts/comment_audit.py
```

Она проверяет module/class/function docstrings во всех Python-файлах `app/`, `scripts/`, `tests/`, `migrations/` и используется внутри `validate_local.sh`.


Stage 7.6 coverage wrapper использует `--fail-under=90`, чтобы случайно не снизить общий уровень покрытия без явного решения.
