# Stage 7.15 validation report

Stage 7.15 продолжает quality/docs/analysis-разработку без live Telegram, live payments и live OpenAI. Цель этапа — расширить локальную базу ответов, добавить динамический offline-builder, проверить поведение системы при `allow_external_ai=false/true`, зафиксировать полноту базы ответов и обновить документацию API/routes.

## Новая реализация

- `app/services/analysis/dynamic_answer_builder.py` — динамический локальный конструктор ответов для свободных формулировок, если строгий regex-каталог не дал точного intent.
- `app/services/analysis/ai_toggle_comparison.py` — сравнение поведения анализа с выключенным и разрешённым AI-флагом.
- `app/services/analysis/response_database_completeness.py` — аудит полноты локального response catalog по обязательным темам.
- `scripts/dynamic_answer_demo.py` — примеры dynamic builder без OpenAI.
- `scripts/build_ai_toggle_comparison.py` — генератор `AI_TOGGLE_COMPARISON`.
- `scripts/build_response_database_completeness.py` — генератор completeness-аудита базы ответов.
- `scripts/build_api_reference.py` — статический справочник HTTP routes без импорта runtime app.
- `scripts/expand_response_database_stage7_15.py` — идемпотентное расширение response catalog.
- `tests/test_stage7_15_dynamic_answer_builder.py` — regression coverage dynamic builder и AI guard.
- `tests/test_stage7_15_ai_toggle_docs_completeness.py` — coverage AI toggle, API reference и completeness-аудита.

## Snapshot локальной базы ответов

```text
prepared messages: 56826
intent rules:      56775
regex patterns:    114697
```

## Offline/online analysis behavior

```text
commands/FSM/callbacks
  -> LocalIntentRouter
  -> LocalKnowledgeBaseService
  -> DynamicAnswerBuilder
  -> AnswerScenarioMatrixService
  -> AnswerQualityService
  -> safe fallback
  -> optional OpenAI only with explicit allow_external_ai=true + ALLOW_LIVE_AI_CALLS=true + AI_PROVIDER=openai
```

`DynamicAnswerBuilder` распознаёт продукты, платёжных провайдеров, runtime-компоненты, типы проблем, знаки и астрологические термины. Он объясняет безопасный следующий шаг, но не принимает платёжные решения, не раскрывает секреты и не присваивает `staging-ready`.

## Новые документы

```text
docs/DYNAMIC_ANSWER_BUILDER.md
docs/dynamic_answer_examples.json
docs/AI_TOGGLE_COMPARISON.md
docs/ai_toggle_comparison.json
docs/RESPONSE_DATABASE_COMPLETENESS.md
docs/response_database_completeness.json
docs/API_REFERENCE.md
docs/api_reference.json
```

## Required local gates

```bash
python -m compileall -q app migrations tests scripts
python scripts/export_response_catalog.py --check
python scripts/catalog_quality_audit.py --min-messages 50000 --min-intents 50000
python scripts/dynamic_answer_demo.py --check
python scripts/build_ai_toggle_comparison.py --check
python scripts/build_response_database_completeness.py --check
python scripts/build_api_reference.py --check
python scripts/answer_quality_audit.py --check
python scripts/static_docker_check.py
python scripts/comment_audit.py
python scripts/build_code_reference.py --check
python scripts/project_qa_manifest.py --check
python scripts/documentation_audit.py --check
python -m pytest -q tests/test_stage7_15_dynamic_answer_builder.py tests/test_stage7_15_ai_toggle_docs_completeness.py
```

## Honest limits

- Docker is not available in the current sandbox, so Docker validation is not passed.
- `staging-ready` and `production-ready` remain `no`.
- 100% line/branch coverage is not claimed; measurable gates and coverage tooling are present, but full CI/Docker validation must run on VPS/CI.

## Status

```text
local-quality-gates-prepared: yes
response-catalog-ready: yes
local-dynamic-answer-builder-ready: yes
ai-toggle-comparison-ready: yes
response-database-completeness-ready: yes
api-reference-docs-ready: yes
offline-analysis-ready: yes
online-analysis-guarded: yes
russian-code-comments-ready: yes
documentation-expanded: yes
docker-validation-passed: no
staging-ready: no
production-ready: no
```
