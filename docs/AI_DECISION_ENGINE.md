# AI Decision Engine

Stage 7.13 добавляет единый локальный слой принятия решения: можно ли сейчас делать внешний OpenAI-compatible вызов или нужно использовать локальный ответ, существующий отчёт, application cache либо пересборку PDF.

## Главная идея

`app/services/ai/decision.py` не вызывает сеть и не знает API-ключи. Он получает только безопасные признаки:

```text
product_code
operation
provider_name
call_policy
allow_live_ai_calls
external_product_codes
cache_hit
existing_report_status
quality_status
manual_regenerate
```

На выходе получается `AIExecutionDecision`:

```text
should_call_external_ai
generation_source
provider_kind
reason_codes
cost_risk
recommended_action
```

Эти поля можно безопасно писать в `raw_payload`, admin logs и диагностику: они не содержат prompt text, API key, Telegram token, DATABASE_URL или PII.

## Fail-closed правила

Внешний AI не вызывается, если выполняется хотя бы одно условие:

```text
cache_hit=true
готовый report уже есть
операция resend/status_check/support_lookup/preview
операция pdf_rerender/pdf_resend
report.status=failed_quality_check без manual_regenerate
prompt не готов
AI_CALL_POLICY=template_only
AI_PROVIDER != openai
ALLOW_LIVE_AI_CALLS=false
AI_CALL_POLICY=hybrid и product_code не в AI_EXTERNAL_PRODUCT_CODES
```

Внешний AI разрешается только когда одновременно:

```text
AI_PROVIDER=openai
ALLOW_LIVE_AI_CALLS=true
AI_CALL_POLICY=hybrid или openai_only
product_code разрешён политикой hybrid/openai_only
нет cache hit
нет готового отчёта
это не resend/status check/PDF rerender
нет failed_quality_check auto retry
```

## Интеграция с генерацией отчёта

`ReportGenerator.get_provider_decision()` теперь выбирает provider через `AIExecutionDecisionService`. Даже если включить OpenAI в staging/sandbox, решение попадает в `raw_payload.ai_decision`, поэтому администратор видит причину выбора:

```text
provider_not_openai
live_ai_disabled
hybrid_product_not_allowlisted
external_ai_allowed_by_policy
cache_hit
pdf_rerender_only
quality_failed_no_auto_retry
```

## Документированная матрица

Матрица обязательных сценариев генерируется командой:

```bash
python scripts/build_ai_mode_matrix.py
python scripts/build_ai_mode_matrix.py --check
```

Файлы:

```text
docs/AI_MODE_ANALYSIS_MATRIX.md
docs/ai_mode_matrix.json
```

Эта проверка полностью offline: OpenAI, Telegram и платёжные API не вызываются.
